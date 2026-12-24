// lim_engine.h - Limitz: a peak limiter for the end of a mix, with a soft clipper and a loudness meter.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (both channels):
//
//   in > INPUT > [ gain cell: STYLE, ATTACK, RELEASE ] > HEAT > CLIP > [ brickwall: 1.5 ms look-ahead ] > ceiling > OUTPUT > MATCH > out
//                     ^ detector: BASS SAFE, LINK        (at twice the rate)     ^ peaks between the samples count too
//
//   * The gain cell is a feed-forward compressor in decibels; the five styles are five sets of numbers (kStyles).
//   * CLIP rounds off what still sticks out before the brickwall has to duck it. At 100 % it does all the work.
//   * The brickwall holds the largest reduction any sample in its window asks for and averages it twice over that window,
//     so the gain is always low enough when the peak arrives: the ceiling cannot be passed, whatever comes in.
//   * AUTO release: short peaks let go fast, long loud passages let go slowly.
//   * Loudness is ITU-R BS.1770: K-weighted, 400 ms and 3 s windows, and the gated integrated figure since the last ZERO.
//   * All the bends work in the gain cell, in front of the brickwall: bent or not, nothing leaves above the ceiling.
//
// The sound leaves about 1.6 ms late. The plugin reports no latency (see docs/DESIGN.md).
// Realtime: no allocation, locks or calls out. Settings are read once a block.
#ifndef LIM_ENGINE_H
#define LIM_ENGINE_H

#include "gc_dyn.h"
#include "lim_params.h"

#include <atomic>

namespace lim {
using namespace gcd;

struct Settings { float v[kNumUser]; };
struct Clock { bool valid = false; bool playing = false; double bpm = 120.0, ppq = 0.0; };

struct Style { float thr, slope, knee, att, rel, heat; bool rms; };
constexpr Style kStyles[kNumStyles] = {
    //  thr   slope  knee  att   rel   heat   rms          thr: dB re the ceiling; slope 1 = a wall, 0.5 = 2:1
    {   0.0f, 0.90f,  4.0f, 1.0f, 1.0f, 0.6f, false },   // Clean: only the tops
    {  -8.0f, 0.50f, 12.0f, 3.0f, 1.6f, 1.0f, true  },   // Glue: 2:1, wide knee, listens to power
    {  -3.0f, 0.75f,  4.0f, 4.0f, 0.7f, 1.0f, false },   // Punch: 4:1, the attack gets through to the clipper
    {  -1.0f, 1.00f,  1.0f, 0.3f, 0.5f, 1.0f, false },   // Wall: everything stops
    { -10.0f, 0.92f,  6.0f, 1.0f, 1.0f, 2.2f, false },   // All In: 12:1 far down, hot cells, a gain that overshoots
};
inline float makeupOf(const Style& s) { return -0.5f * s.thr * s.slope; }      // half of what a full-scale tone loses

struct Screen                                   // audio thread writes, screen thread reads; whole values, relaxed
{
    std::atomic<float> gr{ 0.0f }, inPeak{ -90.0f }, outPeak{ -90.0f }, momentary{ -90.0f }, shortTerm{ -90.0f }, integrated{ -90.0f },
        peakMax{ -90.0f }, cutMax{ 0.0f };
    static constexpr int kRing = 64;
    std::atomic<float> loud[kRing], cut[kRing];
    std::atomic<uint32_t> count{ 0 }, tick{ 0 };
    Screen() { for (int i = 0; i < kRing; ++i) { loud[i].store(-90.0f); cut[i].store(0.0f); } }
};

// Largest value of the last `len` samples, one push at a time (a monotonic queue).
struct HoldMax
{
    static constexpr int kMax = 512;
    float val[kMax];
    int at[kMax];
    int head = 0, size = 0;
    void clear() { head = size = 0; }
    inline float push(float v, int now, int len)
    {
        while (size > 0 && val[(head + size - 1) & (kMax - 1)] <= v) --size;
        const int e = (head + size) & (kMax - 1);
        val[e] = v; at[e] = now; ++size;
        while (now - at[head] >= len) { head = (head + 1) & (kMax - 1); --size; }
        return val[head];
    }
};
struct Box                                      // running mean in whole numbers, so it never drifts
{
    static constexpr int kMax = 256;
    int32_t b[kMax];
    int64_t sum = 0;
    int pos = 0, len = 1;
    void clear(int n) { len = std::min(std::max(n, 1), kMax); for (int32_t& x : b) x = kOne; sum = (int64_t)kOne * len; pos = 0; }
    static constexpr int32_t kOne = 1 << 28;
    inline int32_t tick(int32_t x)
    {
        sum += (int64_t)x - b[pos]; b[pos] = x;
        if (++pos >= len) pos = 0;
        return (int32_t)(sum / len);
    }
};

// Gated loudness since the last zero: a histogram of 400 ms windows in 0.1 LU steps, so an hour costs no more than a second.
struct Gated
{
    static constexpr int kBins = 800;           // -70 .. +10 LUFS
    uint32_t n[kBins] = {};
    double e[kBins] = {};
    void clear() { std::fill(n, n + kBins, 0u); std::fill(e, e + kBins, 0.0); }
    void add(double power, double lufs)
    {
        if (!(lufs > -70.0)) return;
        const int i = std::min((int)((lufs + 70.0) * 10.0), kBins - 1);
        ++n[i]; e[i] += power;
    }
    double value() const
    {
        double p = 0; uint64_t k = 0;
        for (int i = 0; i < kBins; ++i) { p += e[i]; k += n[i]; }
        if (k == 0) return -90.0;
        const double gate = lufsOf(p / (double)k) - 10.0;
        const int from = std::max(0, (int)std::ceil((gate + 70.0) * 10.0));
        p = 0; k = 0;
        for (int i = from; i < kBins; ++i) { p += e[i]; k += n[i]; }
        return k ? lufsOf(p / (double)k) : -90.0;
    }
    static double lufsOf(double power) { return power > 1e-12 ? -0.691 + 10.0 * std::log10(power) : -90.0; }
};

class Engine
{
public:
    void prepare(float hostRate)
    {
        fs_ = clampf(hostRate, 8000.0f, 192000.0f);
        look_ = std::min(std::max((int)(0.0015f * fs_), 8), 400) | 1;       // odd, so that two equal means span it exactly
        makeInterp();
        kIn_.prepare(fs_); kOut_.prepare(fs_);
        blockLen_ = std::max((int)(0.1f * fs_ + 0.5f), 1);
        reset();
    }
    void reset()
    {
        for (Chan& c : ch_) c.clear((look_ + 1) / 2);
        now_ = 0; wr_ = 0; first_ = true;
        kIn_.clear(); kOut_.clear();
        rng_ = Rng(0x7e11a5u);
        pumpEnv_ = 0; howl_ = 0; hum_ = 0; wander_ = wanderTo_ = 0; wanderIn_ = 0; drop_ = dropTo_ = 0; dropIn_ = 0; freePpq_ = 0;
        blockAt_ = 0; accIn_ = accOut_ = 0; blocks_ = 0; histIn_ = 0; histCut_ = 0; histLoud_ = -90; matchDb_ = 0; matchIn_ = matchOut_ = 0;
        std::fill(ring_, ring_ + 30, 0.0);
        grShow_ = 0; peakIn_ = peakOut_ = 0;
        zero();
    }
    void zero()                                 // ZERO: the integrated figure and the two maxima start again
    {
        gated_.clear(); peakMax_ = peakOut_ = 0; cutMax_ = 0;
        screen_.integrated.store(-90.0f, std::memory_order_relaxed);
        screen_.peakMax.store(-90.0f, std::memory_order_relaxed);
        screen_.cutMax.store(0.0f, std::memory_order_relaxed);
    }
    Screen& screen() { return screen_; }
    int delay() const { return look_ - 1 + kTapHalf; }

    void process(const Settings& s, const Clock& clk, const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        setup(s, clk);
        for (int i = 0; i < n; ++i)
        {
            float x[2] = { finite(inL[i]), finite(inR[i]) };
            accIn_ += sq(kIn_.tick(0, x[0])) + sq(kIn_.tick(1, x[1]));
            in_.tick(kFast_); ceil_.tick(kFast_); out_.tick(kFast_); cutMix_.tick(kFast_);
            match_.tick(kSlow_);
            x[0] *= in_.y; x[1] *= in_.y;
            peakIn_ = std::max(peakIn_, std::max(std::fabs(x[0]), std::fabs(x[1])));

            float gr[2];
            cell(x, gr);                                                          // dB of reduction per channel, bends included
            float y[2], dry[2], need[2];
            for (int c = 0; c < 2; ++c)
            {
                Chan& h = ch_[c];
                const float g = dbToAmp(makeup_ - gr[c]);
                float a, b, a2, b2;
                h.up.up(x[c], a, b);
                dry[c] = h.dryDown.down(a, b);                                    // what came in, through the same filters: HEAR CUT
                a2 = shape(h, a * g); b2 = shape(h, b * g);
                y[c] = h.down.down(a2, b2);
                if (hot_) { h.dc += (y[c] - h.dc) * kDc_; y[c] -= h.dc; }
                need[c] = between(h, y[c], 0.45f * ceil_.y);                                       // the peak around the sample kTapHalf ago
            }
            const float top = ceil_.y * 0.9772f;                                 // 0.2 dB aside for peaks the detector reads low
            const float both = std::max(need[0], need[1]);
            float cutDb = 0.0f;
            const int at = wr_, rd = (wr_ - delay()) & (kRing - 1);
            for (int c = 0; c < 2; ++c)
            {
                Chan& h = ch_[c];
                h.wet[at] = y[c]; h.raw[at] = dry[c];
                const float p = need[c] + (both - need[c]) * link_;
                const float over = p > top ? p / top : 1.0f;                      // how many times too loud
                const float held = h.hold.push(over, now_, look_);
                h.fast = std::max(held, h.fast + (1.0f - h.fast) * kBrick_);      // lets go fast ...
                h.slow += (h.fast - h.slow) * (h.fast > h.slow ? kSlowUp_ : kSlowDown_);
                const float env = std::max(h.fast, 1.0f + (h.slow - 1.0f) * auto_ * 0.75f);   // ... but not all the way after a loud passage
                const int32_t q = h.b2.tick(h.b1.tick((int32_t)((float)Box::kOne / env)));
                const float g = (float)q * (1.0f / (float)Box::kOne);
                float w = h.wet[rd] * g;
                w = clampf(w, -ceil_.y, ceil_.y);
                cutDb = std::max(cutDb, gr[c] - 6.02059991f * fastLog2(std::max(g, 1e-6f)));
                const float diff = h.raw[rd] - w;                                 // HEAR CUT: what the limiter took (or added)
                y[c] = w;
                dry[c] = clampf(diff, -1.0f, 1.0f);
            }
            wr_ = (wr_ + 1) & (kRing - 1);
            now_ = (now_ + 1) & 0x3fffffff;
            if (now_ == 0) for (Chan& h : ch_) h.hold.clear();

            const float level = out_.y;
            const float o0 = y[0] * level, o1 = y[1] * level;
            const float tp = std::max(between(outTap_[0], o0, 0.6f * peakOut_), between(outTap_[1], o1, 0.6f * peakOut_));   // the true peak that leaves
            peakOut_ = std::max(peakOut_, tp);
            accOut_ += sq(kOut_.tick(0, o0)) + sq(kOut_.tick(1, o1));
            grShow_ = std::max(cutDb, grShow_ + (cutDb - grShow_) * kShow_);
            const float mg = match_.y;
            outL[i] = mixf(o0 * mg, dry[0] * level, cutMix_.y);
            outR[i] = mixf(o1 * mg, dry[1] * level, cutMix_.y);
            histCut_ = std::max(histCut_, cutDb);
            if (++blockAt_ >= blockLen_) tenth();
        }
        screen_.gr.store(grShow_, std::memory_order_relaxed);
        screen_.inPeak.store(ampToDb(peakIn_), std::memory_order_relaxed);
        screen_.outPeak.store(ampToDb(peakOut_), std::memory_order_relaxed);
        const float fall = std::exp(-(float)n / (0.12f * fs_));
        cutMax_ = std::max(cutMax_, grShow_);
        peakMax_ = std::max(peakMax_, peakOut_);
        screen_.cutMax.store(cutMax_, std::memory_order_relaxed);
        screen_.peakMax.store(ampToDb(peakMax_), std::memory_order_relaxed);
        peakIn_ *= fall; peakOut_ *= fall;
        screen_.tick.fetch_add(1, std::memory_order_release);
    }

private:
    static constexpr int kRing = 1024, kTaps = 16, kTapHalf = 8;
    static inline double sq(double x) { return x * x; }

    struct Tap { float z[kTaps * 2] = {}; int p = 0; };
    struct Chan : Tap
    {
        HalfBand up, down, dryDown;
        float hp = 0, hp2 = 0, pow = 0, env = 0, slowEnv = 0, dc = 0, fast = 1, slow = 1;
        HoldMax hold; Box b1, b2;
        float wet[kRing], raw[kRing];
        void clear(int half)
        {
            static_cast<Tap&>(*this) = Tap(); up = down = dryDown = HalfBand();
            hp = hp2 = pow = env = slowEnv = dc = 0; fast = slow = 1;
            hold.clear(); b1.clear(half); b2.clear(half);
            std::fill(wet, wet + kRing, 0.0f); std::fill(raw, raw + kRing, 0.0f);
        }
    };

    void makeInterp()                           // seven points between two samples: windowed sinc, 16 taps
    {
        for (int f = 0; f < 7; ++f)
        {
            double sum = 0, t[kTaps];
            for (int k = 0; k < kTaps; ++k)
            {
                const double x = (double)(k - kTapHalf + 1) - (f < 3 ? (f + 1) * 0.25 : (f - 3) * 0.25 + 0.125), px = 3.14159265358979 * x;
                const double win = 0.5 + 0.5 * std::cos(px / kTapHalf);
                t[k] = std::fabs(x) >= kTapHalf ? 0.0 : std::sin(px) / px * win;
                sum += t[k];
            }
            for (int k = 0; k < kTaps; ++k) taps_[f][k] = (float)(t[k] / sum);
        }
        for (Tap& t : outTap_) t = Tap();
    }
    // Takes one sample; gives the largest height at and between the samples kTapHalf - 1 and kTapHalf back.
    inline float between(Tap& t, float x, float quiet) const
    {
        t.p = t.p == 0 ? kTaps - 1 : t.p - 1;
        t.z[t.p] = t.z[t.p + kTaps] = x;
        const float* z = t.z + t.p;             // z[0] is the newest
        float best = std::max(std::fabs(z[kTapHalf]), std::fabs(z[kTapHalf - 1]));
        if (best < quiet) return best;          // far below what matters: no need to look closer
        for (int f = 0; f < 7; ++f)
        {
            if (f == 3 && best < 1.6f * quiet) break;                             // quarters first, eighths only near the top
            float a = 0;
            for (int k = 0; k < kTaps; ++k) a += taps_[f][k] * z[k];
            best = std::max(best, std::fabs(a));
        }
        return best;
    }

    inline float pole(float sec) const { return 1.0f - std::exp(-1.0f / (std::max(sec, 1e-6f) * fs_)); }

    void setup(const Settings& s, const Clock& clk)
    {
        const float* v = s.v;
        const int st = std::min(std::max((int)(v[kStyle] + 0.5f), 0), kNumStyles - 1);
        const Style& y = kStyles[st];
        const bool bend = v[kBend] >= 0.5f;
        const float cz = v[kCeiling];
        thr_ = cz + y.thr; slope_ = y.slope; knee_ = y.knee; rms_ = y.rms;
        allIn_ = st == 4;
        makeup_ = makeupOf(y);
        att_ = pole(v[kAttack] * 0.001f * y.att);
        rel_ = pole(v[kRelease] * 0.001f * y.rel);
        kPow_ = pole(0.008f);
        kHp_ = v[kBassSafe] > 20.5f ? pole(1.0f / (6.2832f * v[kBassSafe])) : 0.0f;
        link_ = v[kLink] * 0.01f;
        auto_ = v[kAuto] >= 0.5f ? 1.0f : 0.0f;
        kBrick_ = pole(clampf(v[kRelease] * 0.0004f * y.rel, 0.012f, 0.35f));
        kSlowUp_ = pole(0.25f); kSlowDown_ = pole(0.35f);
        kFast_ = pole(0.008f); kSlow_ = pole(0.12f); kDc_ = pole(0.03f); kShow_ = pole(0.09f);
        const int fet = bend ? (int)(v[kFet] + 0.5f) : 0;
        const float heat = v[kHeat] * 0.01f;
        const float drive = heat * 1.1f * y.heat + (fet == 1 ? 1.6f : 0.0f);
        warm_.set(drive, 0.35f * std::min(1.0f, drive));
        hot_ = drive > 1e-4f || fet == 2;
        blown_ = fet == 2 ? 0.45f : 1.0f;
        const float c = v[kClip] * 0.01f, room = 12.0f * std::pow(1.0f - c, 1.5f);
        clipTop_ = c < 0.005f ? 0.0f : dbToAmp(cz + room);
        in_.target = dbToAmp(v[kInput]); ceil_.target = dbToAmp(cz); out_.target = dbToAmp(v[kOutput]);
        cutMix_.target = v[kHearCut] >= 0.5f ? 1.0f : 0.0f;
        matchOn_ = v[kMatch] >= 0.5f;
        if (first_)
        {
            first_ = false;
            in_.y = in_.target; ceil_.y = ceil_.target; out_.y = out_.target; cutMix_.y = cutMix_.target;
            matchDb_ = matchOn_ ? -std::max(v[kInput] + makeup_, 0.0f) : 0.0f;
            match_.y = dbToAmp(matchDb_);
        }
        match_.target = matchOn_ ? dbToAmp(matchDb_) : 1.0f;

        bend_ = bend;
        stairs_ = bend ? v[kStairs] * 0.06f : 0.0f;                              // up to 6 dB a step
        pump_ = bend ? v[kPump] * 0.14f : 0.0f;
        howlAmt_ = bend ? v[kHowl] * 0.01f : 0.0f;
        rust_ = bend ? v[kRust] * 0.01f : 0.0f;
        wanderAmt_ = bend ? v[kWander] * 0.06f : 0.0f;
        humAmt_ = bend ? v[kHum] * 0.01f : 0.0f;
        const double bpm = clk.bpm > 20.0 && clk.bpm < 400.0 ? clk.bpm : 120.0;
        ppqInc_ = bpm / 60.0 / (double)fs_;
        if (clk.valid && clk.playing) freePpq_ = clk.ppq;
        kPumpUp_ = pole(0.004f);
        kWander_ = pole(0.35f); kDrop_ = pole(0.0015f);
    }

    inline float curve(float level) const       // dB of reduction for a level in dB: soft knee, then the slope
    {
        const float o = level - thr_;
        if (o <= -0.5f * knee_) return 0.0f;
        if (o >= 0.5f * knee_) return slope_ * o;
        const float t = o + 0.5f * knee_;
        return slope_ * t * t / (2.0f * knee_);
    }

    inline void cell(const float* x, float* gr)
    {
        float lev[2];
        for (int c = 0; c < 2; ++c)
        {
            Chan& h = ch_[c];
            float k = x[c];
            if (kHp_ > 0.0f) { h.hp += (k - h.hp) * kHp_; k -= h.hp; h.hp2 += (k - h.hp2) * kHp_; k -= h.hp2; }
            if (rms_) { h.pow += (2.0f * k * k - h.pow) * kPow_; lev[c] = powToDb(h.pow); }     // a sine reads its peak
            else lev[c] = ampToDb(std::fabs(k));
        }
        const float top = std::max(lev[0], lev[1]);
        for (int c = 0; c < 2; ++c)
        {
            Chan& h = ch_[c];
            const float want = curve(lev[c] + (top - lev[c]) * link_);
            if (want > h.env) h.env += (want - h.env) * att_;
            else
            {
                h.slowEnv += (std::min(h.env, 10.0f) - h.slowEnv) * (h.env > h.slowEnv ? kSlowUp_ : kSlowDown_);
                const float rest = std::max(want, h.slowEnv * 0.6f * auto_);      // AUTO: down to here at once, the rest with the slow one
                if (h.env > rest) h.env += (rest - h.env) * rel_;
                else h.env += (want - h.env) * rel_ * 0.25f;
            }
            gr[c] = h.env;
            if (allIn_) gr[c] = h.env * (1.0f + 0.12f * clampf(want - h.env, 0.0f, 3.0f));      // the overshoot of four buttons at once
        }
        if (bend_) bends(x, gr);
    }

    inline void bends(const float* x, float* gr)
    {
        const float loud = std::min(std::max(std::fabs(x[0]), std::fabs(x[1])), 1.0f);
        if (pump_ > 0.0f)                       // PUMP: the MPC's beat pulls the gain down
        {
            freePpq_ += ppqInc_;
            const float ph = (float)(freePpq_ - std::floor(freePpq_)), t = 1.0f - ph;
            pumpEnv_ += (t * t - pumpEnv_) * kPumpUp_;
            gr[0] += pump_ * pumpEnv_; gr[1] += pump_ * pumpEnv_;
        }
        if (howlAmt_ > 0.0f)                    // HOWL: the detector oscillates, faster when it is loud
        {
            howlEnv_ += (loud - howlEnv_) * (loud > howlEnv_ ? 0.01f : 0.0004f);
            howl_ += (70.0f + 700.0f * howlEnv_ * howlEnv_) / fs_;
            if (howl_ >= 1.0f) howl_ -= 1.0f;
            const float tri = howl_ < 0.5f ? 4.0f * howl_ - 1.0f : 3.0f - 4.0f * howl_;
            const float a = howlAmt_ * 9.0f * (1.0f + tri * (1.5f - 0.5f * tri * tri));
            gr[0] += a; gr[1] += a;
        }
        if (rust_ > 0.0f)                       // RUST: a contact that lets go for a moment
        {
            if (--dropIn_ <= 0)
            {
                const bool open = dropTo_ > 0.0f;
                dropTo_ = open ? 0.0f : (0.4f + 0.6f * rng_.uni()) * 26.0f;
                dropIn_ = (int)(fs_ * (open ? (0.03f + 0.9f * rng_.uni() * rng_.uni()) * (1.25f - rust_) : 0.004f + 0.05f * rust_ * rng_.uni()));
            }
            drop_ += (dropTo_ - drop_) * kDrop_;
            gr[0] += drop_ * rust_; gr[1] += drop_ * rust_;
        }
        if (wanderAmt_ > 0.0f)                  // WANDER: the two sides drift apart
        {
            if (--wanderIn_ <= 0) { wanderTo_ = rng_.next(); wanderIn_ = (int)(fs_ * (0.3f + 0.9f * rng_.uni())); }
            wander_ += (wanderTo_ - wander_) * kWander_;
            gr[0] += wanderAmt_ * std::max(wander_, 0.0f) * 1.6f; gr[1] += wanderAmt_ * std::max(-wander_, 0.0f) * 1.6f;
        }
        if (humAmt_ > 0.0f)                     // HUM: mains on the control line
        {
            hum_ += 60.0f / fs_;
            if (hum_ >= 1.0f) hum_ -= 1.0f;
            const float t = hum_ < 0.5f ? 4.0f * hum_ - 1.0f : 3.0f - 4.0f * hum_;
            gr[0] += humAmt_ * 7.0f * (1.0f + t); gr[1] += humAmt_ * 7.0f * (1.0f + t);
        }
        if (stairs_ > 0.0f)                     // STAIRS: the gain can only stand on whole steps
            for (int c = 0; c < 2; ++c)
            {
                const float want = std::ceil(gr[c] / stairs_ - 0.05f) * stairs_;
                stair_[c] += (want - stair_[c]) * kDrop_;
                gr[c] = stair_[c];
            }
    }

    inline float shape(Chan&, float x) const    // HEAT, then CLIP, at twice the host's rate
    {
        if (blown_ < 1.0f && x < 0.0f) x *= blown_;
        x = warm_(x);
        return clipTop_ > 0.0f ? softClip(x, clipTop_) : x;
    }

    void tenth()                                // every 100 ms: the loudness windows and the history
    {
        const double pIn = accIn_ / blockAt_, pOut = accOut_ / blockAt_;
        accIn_ = accOut_ = 0; blockAt_ = 0;
        ring_[blocks_ % 30] = pOut;
        ++blocks_;
        double m = 0, sh = 0;
        for (int k = 0; k < 30; ++k) { const double q = ring_[(blocks_ + 29 - k) % 30]; if (k < 4) m += q; sh += q; }
        const double lm = Gated::lufsOf(m / 4), ls = Gated::lufsOf(sh / 30);
        if (blocks_ >= 4) gated_.add(m / 4, lm);
        screen_.momentary.store((float)lm, std::memory_order_relaxed);
        screen_.shortTerm.store((float)ls, std::memory_order_relaxed);
        screen_.integrated.store((float)gated_.value(), std::memory_order_relaxed);
        // MATCH: how much louder the limited sound is than what came in, over about a second and a half
        matchIn_ += (pIn - matchIn_) * 0.07; matchOut_ += (pOut - matchOut_) * 0.07;
        if (matchIn_ > 1e-6 && matchOut_ > 1e-6)
        {
            const float d = (float)(10.0 * std::log10(matchIn_ / matchOut_));
            matchDb_ += (clampf(d, -36.0f, 0.0f) - matchDb_) * 0.35f;             // never above 0: the ceiling holds
        }
        histLoud_ = std::max(histLoud_, (float)lm);
        if (++histIn_ >= 4)
        {
            const uint32_t n = screen_.count.load(std::memory_order_relaxed);
            screen_.loud[n % Screen::kRing].store(histLoud_, std::memory_order_relaxed);
            screen_.cut[n % Screen::kRing].store(histCut_, std::memory_order_relaxed);
            screen_.count.store(n + 1, std::memory_order_release);
            histIn_ = 0; histCut_ = 0; histLoud_ = -90;
        }
    }

    float fs_ = 48000.0f;
    int look_ = 73, now_ = 0, wr_ = 0;
    Chan ch_[2];
    Tap outTap_[2];
    float taps_[7][kTaps] = {};
    Smooth in_, ceil_, out_, cutMix_, match_;
    bool first_ = true, rms_ = false, allIn_ = false, hot_ = false, bend_ = false, matchOn_ = false;
    float thr_ = 0, slope_ = 1, knee_ = 1, makeup_ = 0, att_ = 0.1f, rel_ = 0.001f, kPow_ = 0, kHp_ = 0, link_ = 1, auto_ = 1;
    float kBrick_ = 0, kSlowUp_ = 0, kSlowDown_ = 0, kFast_ = 0, kSlow_ = 0, kDc_ = 0, kShow_ = 0, blown_ = 1, clipTop_ = 0;
    Warm warm_;
    float stairs_ = 0, pump_ = 0, howlAmt_ = 0, rust_ = 0, wanderAmt_ = 0, humAmt_ = 0;
    float stair_[2] = {}, pumpEnv_ = 0, howl_ = 0, howlEnv_ = 0, hum_ = 0, wander_ = 0, wanderTo_ = 0, drop_ = 0, dropTo_ = 0, kPumpUp_ = 0, kWander_ = 0, kDrop_ = 0;
    int wanderIn_ = 0, dropIn_ = 0;
    double freePpq_ = 0, ppqInc_ = 0;
    Rng rng_{ 0x7e11a5u };
    KWeight kIn_, kOut_;
    int blockLen_ = 4800, blockAt_ = 0, histIn_ = 0;
    uint32_t blocks_ = 0;
    double accIn_ = 0, accOut_ = 0, ring_[30] = {}, matchIn_ = 0, matchOut_ = 0;
    float matchDb_ = 0, histCut_ = 0, histLoud_ = -90, grShow_ = 0, peakIn_ = 0, peakOut_ = 0, peakMax_ = 0, cutMax_ = 0;
    Gated gated_;
    Screen screen_;
};

}  // namespace lim
#endif
