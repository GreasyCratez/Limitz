// Limitz.cpp - Limitz: a peak limiter for the end of a mix: ceiling, soft clip, loudness meter. Insert / master effect for
// standalone MPCs.
//
// SPDX-License-Identifier: MIT
//
// The sound is in src/lim_engine.h (signal flow in its header); the parameter list, the value texts and the programs are in
// src/lim_params.h. This file feeds the engine and moves the needle, the four numbers and the 40-column loudness history.
// Those are read-only parameters appended after the controls; nothing in the sound reads them.
//
// Threads: a screen thread writes and announces those parameters (the Pumpz / Clampz pattern, tested on a Key 61). The
// needle moves at most 15 times a second, the numbers 4 times, the history 2.5 times: at most about 230 announcements a
// second, and none in silence. process() never calls the host (the exception: the short report after a preset pick,
// gc_preset_report.h) and shares only relaxed atomics with the screen thread.
//
// prepare() / reset() may arrive on another thread while process() runs, so they only raise a flag.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "lim_engine.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace lim;

class Limitz : public mpc::Plugin
{
public:
    Limitz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        for (int p = kOutput; p <= kRelease; ++p) knob(p);
        list("style", "Style", { "Clean", "Glue", "Punch", "Wall", "All In" }, 0);
        for (int p = kClip; p <= kLink; ++p) knob(p);
        addParam(boolParam("auto", "Auto Release", true));         // short peaks let go fast, loud passages slowly
        addParam(boolParam("match", "Match", false));              // as loud out as in: judge the sound, not the level
        addParam(boolParam("hearcut", "Hear Cut", false));         // only what the limiter takes away
        list("meter", "Meter", { "Cut", "Loud", "Peak", "In" }, 0);
        list("target", "Target", { "-6 LUFS", "-8 LUFS", "-9 LUFS", "-11 LUFS", "-14 LUFS", "-16 LUFS" }, 4);
        addParam(boolParam("zero", "Zero", false));                // any change starts the integrated loudness again
        for (int p = kStairs; p <= kHum; ++p) knob(p);             // BENT
        list("b_fet", "FET", { "Q1", "Hot", "Blown" }, 0);
        addParam(boolParam("bend", "Bend", false));
        auto show = [this](const char* i, const char* n, float lo, float hi) { Param p = floatParam(i, n, lo, hi, lo, "", 4); p.automatable = false; addParam(p); };
        show("d_needle", "Needle", 0, 1);
        show("d_int", "Integrated", kLoudLo, kLoudHi); show("d_short", "Short Term", kLoudLo, kLoudHi); show("d_peak", "True Peak", kLoudLo, kLoudHi);
        show("d_cut", "Most Cut", 0, 30);
        char id[16], name[20];
        for (int i = 0; i < kColumns; ++i) { std::snprintf(id, sizeof id, "d_l%02d", i); std::snprintf(name, sizeof name, "History %d", i + 1); show(id, name, 0, 1); }
        for (int i = 0; i < kColumns; ++i) { std::snprintf(id, sizeof id, "d_c%02d", i); std::snprintf(name, sizeof name, "Cut %d", i + 1); show(id, name, 0, 1); }
        if (numParams() != kNumParams) mpc::log("Limitz: parameter count mismatch");
        for (const Prog& p : kProgs)
        {
            std::vector<float> v((size_t)kNumParams, 0.0f);
            std::copy(p.v, p.v + kNumUser, v.begin());
            v[kIntegrated] = v[kShort] = v[kPeakMax] = kLoudLo;
            addProgram(p.name, v);
        }
        for (int i = 0; i < kNumUser; ++i)                         // the grids, so process() needs no pow()
        {
            const int c = controlOf(i);
            if (c < 0) continue;
            grid_[i].resize((size_t)kCtl[c].steps);
            for (int k = 0; k < kCtl[c].steps; ++k) grid_[i][(size_t)k] = valueAt(kCtl[c], k);
        }
        std::fill(std::begin(shown_), std::end(shown_), -1.0f);
    }

    ~Limitz() override { stopScreen(); }

    // Called by the entry point below: the thread never sees a half-built or half-deleted plugin.
    void startScreen()
    {
#if !defined(__wasm__)
        if (!screen_.joinable()) screen_ = std::thread([this] { screenLoop(); });
#endif
    }
    void stopScreen()
    {
        { std::lock_guard<std::mutex> lk(mutex_); stop_.store(true); }
        wake_.notify_all();
        if (screen_.joinable()) screen_.join();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 44100.0, std::memory_order_release);
    }
    void reset() override
    {
        resetPending_.store(true, std::memory_order_release);
        resync_.store(true, std::memory_order_release);            // a load: show everything again
    }

    void process(mpc::ProcessContext& ctx) override
    {
        mpc::ScopedDenormalsOff noDenormals;
        const double fs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (fs > 0.0) { engine_.prepare((float)fs); resetPending_.store(false, std::memory_order_relaxed); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();
        if (ctx.numInputs < 1 || ctx.numOutputs < 1) return;
        Settings s;
        for (int i = 0; i < kNumUser; ++i)
            s.v[i] = grid_[i].empty() ? get(i) : grid_[i][(size_t)gridStep(i)];
        Clock clk;
        clk.valid = ctx.transport.ppqValid;
        clk.playing = ctx.transport.playing;
        clk.bpm = ctx.transport.tempoValid ? ctx.transport.bpm : 120.0;
        clk.ppq = ctx.transport.ppqPos;
        const bool key = s.v[kZero] >= 0.5f;
        if (key != zeroWas_ || (clk.playing && !playedLast_)) engine_.zero();      // the key, or PLAY: measure from here
        zeroWas_ = key; playedLast_ = clk.playing;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : inL;
        for (int pos = 0; pos < ctx.numFrames; pos += kScratch)
        {
            const int n = std::min(kScratch, ctx.numFrames - pos);
            engine_.process(s, clk, inL + pos, inR + pos, ctx.outputs[0] + pos, ctx.numOutputs > 1 ? ctx.outputs[1] + pos : scratch_, n);
            clk.ppq += clk.bpm / 60.0 * n / ctx.sampleRate;
        }
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char b[16];
        if (index == kIntegrated || index == kShort || index == kPeakMax)
        {
            if (v < kLoudLo + 0.05f) { out = "--"; return true; }
            std::snprintf(b, sizeof b, "%.1f", (double)v); out = b; return true;
        }
        if (index == kCutMax) { std::snprintf(b, sizeof b, "%.1f", (double)v); out = b; return true; }
        if (index >= kNumUser) { out.clear(); return true; }
        const int c = controlOf(index);
        if (c < 0) return false;
        out = textOf(kCtl[c], valueAt(kCtl[c], stepOf(kCtl[c], v)));
        return true;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Limitz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('L', 'm', 't', 'z');   // == "uid" in plugin.json
        i.version = 1000;                                 // 0.1.0 = X*10000 + Y*1000 + Z*10
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void knob(int p)
    {
        const Control& k = kCtl[controlOf(p)];
        addParam(mpc::floatParam(k.id, k.name, k.lo, k.hi, k.def, "", 2, k.skew));
    }
    void list(const char* id, const char* name, std::vector<std::string> items, int def) { addParam(mpc::choiceParam(id, name, std::move(items), def)); }
    int gridStep(int i) const
    {
        const int last = (int)grid_[i].size() - 1;
        return std::min(std::max((int)(getNormalised(i) * (float)last + 0.5f), 0), last);
    }

    // ---- screen thread ----
    static constexpr int kShownCount = kNumParams - kNumUser;

    void screenLoop()
    {
        std::unique_lock<std::mutex> lk(mutex_);
        while (!stop_.load())
        {
            wake_.wait_for(lk, std::chrono::milliseconds(30), [this] { return stop_.load(); });
            if (!stop_.load()) screenTick();
        }
    }

    void show(int p, float norm)       // announced only when it changed (or something else wrote it)
    {
        const int i = p - kNumUser;
        if (getNormalised(p) == norm && shown_[i] == norm) return;
        setNormalised(p, norm);
        shown_[i] = norm;
        notifyHostParameterChanged(p);
    }

    void number(int p, float v, float lo, float hi)      // a tenth of a dB at a time
    {
        const int steps = (int)std::lround((hi - lo) * 10.0f), k = (int)std::lround((v - lo) * 10.0f);
        show(p, (float)std::min(std::max(k, 0), steps) / (float)steps);
    }

    void screenTick()
    {
        const bool again = resync_.exchange(false, std::memory_order_acq_rel);
        if (again) std::fill(std::begin(shown_), std::end(shown_), -1.0f);
        Screen& sc = engine_.screen();
        ++beat_;
        if (again || beat_ % 2 == 0)                               // every 66 ms: the needle
        {
            const int mode = (int)(get(kMeter) + 0.5f), target = std::min(std::max((int)(get(kTarget) + 0.5f), 0), 5);
            float vu = 0.0f;                                       // what 0 on the scale stands for:
            if (mode == 0) vu = -sc.gr.load(std::memory_order_relaxed);                                  // nothing taken away
            else if (mode == 1) vu = sc.momentary.load(std::memory_order_relaxed) - kTargets[target];    // the target loudness
            else vu = (mode == 2 ? sc.outPeak : sc.inPeak).load(std::memory_order_relaxed) - get(kCeiling);   // the ceiling
            show(kNeedle, std::floor(needleOf(vu) * (float)(kNeedleFrames - 1) + 0.5f) / (float)(kNeedleFrames - 1));
        }
        if (again || beat_ % 8 == 0)                               // four times a second: the numbers
        {
            number(kIntegrated, sc.integrated.load(std::memory_order_relaxed), kLoudLo, kLoudHi);
            number(kShort, sc.shortTerm.load(std::memory_order_relaxed), kLoudLo, kLoudHi);
            number(kPeakMax, sc.peakMax.load(std::memory_order_relaxed), kLoudLo, kLoudHi);
            number(kCutMax, sc.cutMax.load(std::memory_order_relaxed), 0.0f, 30.0f);
        }
        const uint32_t count = sc.count.load(std::memory_order_acquire);
        if (count == lastCount_ && !again) return;
        lastCount_ = count;
        for (int i = 0; i < kColumns; ++i)                         // the newest on the right
        {
            const uint32_t back = (uint32_t)(kColumns - i), at = (count - back) % (uint32_t)Screen::kRing;
            const bool have = count >= back;
            const float loud = have ? (sc.loud[at].load(std::memory_order_relaxed) - kHistLo) / (kHistHi - kHistLo) : 0.0f;
            const float cut = have ? sc.cut[at].load(std::memory_order_relaxed) / (float)kCutRows : 0.0f;       // a row per dB
            show(kHistLoud0 + i, std::floor(clampf(loud, 0, 1) * (float)kLoudRows + 0.5f) / (float)kLoudRows);
            show(kHistCut0 + i, std::floor(clampf(cut, 0, 1) * (float)kCutRows + 0.5f) / (float)kCutRows);
        }
    }

    static constexpr int kScratch = 1024;
    Engine engine_;
    std::vector<float> grid_[kNumUser];
    std::atomic<double> pendingFs_{ 44100.0 };
    std::atomic<bool> resetPending_{ false };
    float scratch_[kScratch] = {};
    bool zeroWas_ = false, playedLast_ = false;

    // screen thread only, apart from the atomics
    float shown_[kShownCount];
    uint32_t lastCount_ = 0, beat_ = 0;

    std::thread screen_;
    std::mutex mutex_;
    std::condition_variable wake_;
    std::atomic<bool> stop_{ false }, resync_{ false };
};

// Entry: GC_PLUGIN_ENTRY's (gc_preset_report.h), plus the screen thread: started once the plugin object is completely
// built, stopped on effClose before it is deleted.
namespace {
VstIntPtr limitzDispatcher(AEffect* e, VstInt32 opcode, VstInt32 index, VstIntPtr value, void* ptr, float opt)
{
    if (opcode == effClose && e != nullptr && e->object != nullptr)
        static_cast<Limitz*>(static_cast<mpc::Plugin*>(e->object))->stopScreen();
    return gc::PresetReporting<Limitz>::dispatcher(e, opcode, index, value, ptr, opt);
}
}  // namespace

extern "C" MPC_EXPORT AEffect* VSTPluginMain(audioMasterCallback host)
{
    AEffect* e = gc::PresetReporting<Limitz>::create(host);
    if (e == nullptr) return nullptr;
    e->dispatcher = &limitzDispatcher;
    if (e->object != nullptr) static_cast<Limitz*>(static_cast<mpc::Plugin*>(e->object))->startScreen();
    return e;
}
#if defined(__APPLE__)
extern "C" MPC_EXPORT AEffect* main_macho(audioMasterCallback host) { return VSTPluginMain(host); }
#endif
