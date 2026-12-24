// screen_test.cpp - Limitz: the displays, end to end. Plays a loop through the real plugin object at real speed with a fake
// host that counts announcements, then silence. SPDX-License-Identifier: MIT
#include "../src/Limitz.cpp"

static std::atomic<int> told{ 0 };
static VstIntPtr hostCall(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{ if (op == audioMasterAutomate) told.fetch_add(1); return op == audioMasterVersion ? 2400 : 0; }

int main()
{
    int bad = 0;
    auto check = [&](bool ok, const char* what, double got) { if (!ok) ++bad; std::printf("%s  %-58s %8.2f\n", ok ? "ok  " : "FAIL", what, got); };
    AEffect* e = VSTPluginMain(hostCall);
    auto call = [&](VstInt32 op, VstInt32 i = 0, VstIntPtr v = 0, void* p = nullptr, float o = 0) { return e->dispatcher(e, op, i, v, p, o); };
    call(effOpen); call(effSetSampleRate, 0, 0, nullptr, 48000.0f); call(effSetBlockSize, 0, 128); call(effMainsChanged, 0, 1);
    e->setParameter(e, kInput, 0.66f);                                                            // about +12 dB into it
    std::vector<float> l(128), r(128); float* io[2] = { l.data(), r.data() };
    int n = 0; float lo = 2, hi = -1, loud = 0, cut = 0;
    auto run = [&](double sec, float amp)
    {
        const auto t0 = std::chrono::steady_clock::now(); const int from = n;
        while (n - from < (int)(sec * 48000))
        {
            for (int i = 0; i < 128; ++i, ++n) l[(size_t)i] = r[(size_t)i] = amp * std::exp(-(float)(n % 24000) / 7000.0f) * std::sin((float)n * 0.03f);
            e->processReplacing(e, io, io, 128);
            lo = std::min(lo, e->getParameter(e, kNeedle)); hi = std::max(hi, e->getParameter(e, kNeedle));
            loud = std::max(loud, e->getParameter(e, kHistLoud0 + kColumns - 1)); cut = std::max(cut, e->getParameter(e, kHistCut0 + kColumns - 1));
            std::this_thread::sleep_until(t0 + std::chrono::duration<double>((n - from) / 48000.0));
        }
    };
    char text[64] = {};
    auto shown = [&](int p) { std::fill(text, text + 64, '\0'); call(effGetParamDisplay, p, 0, text); return (double)std::atof(text); };
    run(1.0, 0.5f); lo = 2; hi = -1; loud = cut = 0;
    told = 0; run(4.0, 0.5f); const int busy = told;
    check(hi - lo > 0.10f, "the needle swings", hi - lo);
    check(loud > 0.4f, "history: newest column, loudness", loud); check(cut > 0.05f, "history: newest column, cut", cut);
    check(shown(kIntegrated) < -4 && shown(kIntegrated) > -30, "integrated reads LUFS", shown(kIntegrated));
    check(shown(kShort) < -4 && shown(kShort) > -30, "short term reads LUFS", shown(kShort));
    check(shown(kPeakMax) <= -0.2 && shown(kPeakMax) > -4, "true peak sits at the ceiling", shown(kPeakMax));
    check(shown(kCutMax) > 2, "most cut", shown(kCutMax));
    check(busy > 40 && busy < 4 * 400, "announcements a second, playing", busy / 4.0);
    run(17.0, 0.0f); told = 0; run(1.0, 0.0f);
    check(told <= 14, "announcements a second, silence", told);
    call(effMainsChanged, 0, 0); call(effClose);
    std::printf("screen: %d failed\n", bad);
    return bad ? 1 : 0;
}
