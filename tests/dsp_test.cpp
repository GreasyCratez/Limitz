// dsp_test.cpp - Limitz engine tests. SPDX-License-Identifier: MIT
//   dsp_test            everything      dsp_test ceiling|cell|meter|bent|robust|programs   one group (run_tests.py runs them side by side)
#include "probe.h"
#include <chrono>
#include <string>

static int bad = 0, count = 0;
static void in(const char* what, double got, double lo, double hi)
{ const bool ok = got >= lo && got <= hi; ++count; if (!ok) ++bad; std::printf("%s  %-66s %9.3f  (%g .. %g)\n", ok ? "ok  " : "FAIL", what, got, lo, hi); }

// true peak of a finished render: 16 points between samples, 48-tap windowed sinc (independent of the engine's own detector)
static double truePeak(const std::vector<float>& x, size_t from)
{
    double best = 0;
    for (size_t i = from + 24; i + 25 < x.size(); ++i)
    {
        if (std::max(std::fabs(x[i]), std::fabs(x[i + 1])) < 0.7) continue;
        for (int f = 0; f < 16; ++f)
        {
            double y = 0;
            for (int k = -23; k <= 24; ++k) { const double d = k - f / 16.0, p = 3.14159265358979 * d; y += x[(size_t)((long)i + k)] * (std::fabs(d) < 1e-9 ? 1.0 : std::sin(p) / p * (0.5 + 0.5 * std::cos(p / 24.5))); }
            best = std::max(best, std::fabs(y));
        }
    }
    return best;
}
static void ceilings()
{
    { Settings s = base(); Run r; r.go(s, 1, sine(1000, 0.25)); in("under the ceiling: gain, dB", toDb(r.rms(r.L, 0.5, 1) * 1.41421 / 0.25), -0.02, 0.02); }
    for (double hz : { 25.0, 10000.0, 18000.0 }) { Run r; r.go(base(), 1, sine(hz, 0.25)); in("under the ceiling: response, dB", toDb(r.rms(r.L, 0.4, 1) * 1.41421 / 0.25), -0.5, 0.05); }
    { Run r; std::vector<float> n(48000); Rng q(4); for (float& x : n) x = 0.2f * q.next(); size_t at = 0; r.go(base(), 0.5, [&](double, float& l, float& rr) { l = rr = n[at++]; });
      double best = 1e9; int lag = 0; for (int d = 0; d < 200; ++d) { double e = 0; for (size_t i = 8000; i < 16000; ++i) { const double k = r.L[i] - n[i - (size_t)d]; e += k * k; } if (e < best) { best = e; lag = d; } }
      in("the sound leaves this much later, ms", lag / 48.0, 1.2, 2.0); }
    Rng q(11);
    const Source kinds[5] = {
        sine(997, 1.0),
        [](double t, float& l, float& r) { loop(t, l, r); },
        [&q](double t, float& l, float& r) { const float g = std::fmod(t, 0.2) < 0.02 ? 1.0f : 0.05f; l = g * q.next(); r = g * q.next(); },
        [](double t, float& l, float& r) { l = std::fmod(t, 0.01) < 0.005 ? 0.9f : -0.9f; r = -l; },
        sine(11025, 0.99) };                       // peaks fall between the samples
    const char* nm[5] = { "sine", "loop", "noise bursts", "square", "11 kHz between samples" };
    double worst = -99, worstTp = -99, worstNoise = -99; int over = 0;
    for (int k = 0; k < 5; ++k)
        for (int st = 0; st < kNumStyles; ++st)
            for (float cl : { 0.0f, 100.0f })
            {
                Settings s = with(with(with(with(base(), kStyle, (float)st), kClip, cl), kCeiling, -1), kInput, 18);
                Run r; r.go(s, 0.6, kinds[k]);
                const double p = toDb(r.peak()) + 1, tp = std::max(toDb(truePeak(r.L, 0)), toDb(truePeak(r.R, 0))) + 1;
                if (p > 0.001) ++over;
                worst = std::max(worst, p);
                if (tp > 0.3) std::printf("      %s, style %d, clip %g: true peak %+.2f dB re the ceiling\n", nm[k], st, (double)cl, tp);
                (k == 2 ? worstNoise : worstTp) = std::max(k == 2 ? worstNoise : worstTp, tp);
            }
    in("50 loud renders at +18 dB: samples over the ceiling", over, 0, 0);
    in("  the highest sample, dB re the ceiling", worst, -0.5, 0.001);
    in("  the highest true peak, dB re the ceiling", worstTp, -0.5, 0.7); in("  the same for clipped white noise (all treble, no music does this)", worstNoise, -0.4, 1.4);
    { Settings s = with(with(base(), kCeiling, -6), kInput, 12); Run r; r.go(s, 1, sine(500, 0.9)); in("a loud tone sits just under a -6 dB ceiling, dB", toDb(r.peak(0.5)), -9.5, -5.99); }
    { Settings s = with(with(base(), kOutput, -6), kInput, 12); Run r; r.go(s, 1, sine(500, 0.9)); in("OUTPUT works after the ceiling, dB", toDb(r.peak(0.5)), -9.5, -5.99); }
    { Settings s = with(with(with(base(), kStyle, 0), kInput, 12), kRelease, 60); Run r; r.go(s, 1, [](double t, float& l, float& rr) { sine(1000, t < 0.5 ? 0.9 : 0.1)(t, l, rr); });
      in("the gain comes back: 300 ms after a loud passage, dB re the dial", toDb(r.rms(r.L, 0.8, 0.9) * 1.41421 / 0.1) - 12, -5, 0.05); in("  and after 450 ms", toDb(r.rms(r.L, 0.95, 1) * 1.41421 / 0.1) - 12, -4, 0.05); }
    { double d[2]; for (int k = 0; k < 2; ++k) { Settings s = with(with(base(), kClip, k ? 100.0f : 0.0f), kInput, 6); Run r; r.go(s, 1, [&](double t, float& l, float& rr) { loop(t, l, rr); }); r.e->screen(); d[k] = r.e->screen().cutMax.load(); }
      in("CLIP takes work off the limiter: less reduction, dB", d[0] - d[1], 0.2, 12); }
}
static void cell()
{
    // static curves: how much a steady tone 12 dB over the ceiling is held back before the brickwall. Read with the ceiling low.
    const double want[kNumStyles][2] = { { 0, 2 }, { -1.2, 1.2 }, { -2, 1 }, { -1, 1 }, { -1.5, 1.5 } };
    for (int st = 0; st < kNumStyles; ++st)
    {
        Settings s = with(with(with(with(base(), kStyle, (float)st), kCeiling, 0), kAttack, 1), kAuto, 0);
        const Style& y = kStyles[st]; const double lev = y.thr - 1;           // a tone a little above the knee's middle
        for (double d : { -20.0, 0.0 })
        {
            Run r; const double a = fromDb(lev + d); r.go(s, 2, sine(1000, a));
            const double o = -1 + d, half = 0.5 * y.knee, red = o <= -half ? 0 : o >= half ? y.slope * o : y.slope * (o + half) * (o + half) / (2 * y.knee);
            char nm[80]; std::snprintf(nm, sizeof nm, "style %d at %+.0f dB: gain minus the curve's, dB", st, lev + d);
            in(nm, toDb(r.rms(r.L, 1.5, 2) * 1.41421 / a) - (makeupOf(y) - red), -1.3, 1.3);
        }
    }
    (void)want;
    auto after = [](Settings s, double wait) { Run r; r.go(s, 0.5, sine(1000, 0.9)); r.go(s, 1, sine(1000, 0.05)); return toDb(r.rms(r.L, 0.5 + wait, 0.5 + wait + 0.02) * 1.41421 / 0.05); };
    Settings p = with(with(with(base(), kStyle, 4), kAuto, 0), kRelease, 40);
    in("RELEASE: 100 ms on, short minus long, dB", after(p, 0.1) - after(with(p, kRelease, 1200), 0.1), 2, 12);
    Settings w = with(with(base(), kStyle, 3), kInput, 10);
    { auto first = [](Settings s) { Run r; r.go(s, 0.3, sine(1000, 0.02)); r.go(s, 0.3, sine(1000, 0.6)); return toDb(r.rms(r.L, 0.303, 0.309)) - toDb(r.rms(r.L, 0.5, 0.6)); };
      Settings a = with(with(with(base(), kStyle, 4), kRelease, 300), kAttack, 0.1f); in("ATTACK: a slow one lets the hit through, dB more", first(with(a, kAttack, 50)) - first(a), 0.8, 10); }
    { Settings s = with(with(with(w, kStyle, 1), kCeiling, 0), kAttack, 1); s.v[kInput] = 0; auto lev = [](Settings q) { Run r; r.go(q, 1.5, sine(40, 0.8)); return toDb(r.rms(r.L, 1, 1.5)); };
      in("BASS SAFE: a 40 Hz tone is pushed down less, dB", lev(with(s, kBassSafe, 300)) - lev(s), 0.8, 8); }
    for (int link = 0; link < 2; ++link)
    {
        Settings s = with(with(with(base(), kStyle, 3), kLink, link ? 100.0f : 0.0f), kInput, 12); Run r;
        r.go(s, 1, [](double t, float& l, float& rr) { const double q = std::sin(6283.185307 * t); l = (float)(0.8 * q); rr = (float)(0.05 * q); });
        const double gl = toDb(r.rms(r.L, 0.7, 1) * 1.41421 / 0.8), gr = toDb(r.rms(r.R, 0.7, 1) * 1.41421 / 0.05);
        if (link) in("LINK 100: left minus right gain, dB", gl - gr, -0.05, 0.05); else in("LINK 0: the quiet side is left alone, dB", gr - 12 - makeupOf(kStyles[3]), -0.05, 0.05);
    }
    { Settings s = with(with(with(program(13), kMatch, 1), kInput, 14), kHearCut, 0); Run r; r.go(s, 8, loop); double e = 0; for (int i = 0; i < 48000 * 3; ++i) { float a, b; loop(i / 48000.0, a, b); e += a * a; }
      in("MATCH: loudness follows the input at +14 dB, rms dB re dry", toDb(r.rms(r.L, 5, 8)) - toDb(std::sqrt(e / 144000)), -4, 3); in("  never above the ceiling, dB", toDb(r.peak()), -60, -0.1); }
    { Settings s = with(base(), kHearCut, 1); Run r; r.go(s, 1, sine(1000, 0.25)); in("HEAR CUT: nothing taken, nothing heard, dBFS", toDb(r.peak(0.2)), -200, -60);
      s = with(with(s, kInput, 12), kStyle, 3); Run q; q.go(s, 1, sine(1000, 0.5)); in("HEAR CUT: a loud tone, dBFS", toDb(q.rms(q.L, 0.5, 1)), -20, 0); }
    { auto thd = [](Settings s) { Run r; r.go(s, 2, sine(1000, 0.5)); double re[6] = {}, im[6] = {}; for (int i = 0; i < 48000; ++i) for (int h = 1; h < 6; ++h) { const double a = 6.283185307179586 * 1000 * h * i / 48000; re[h] += r.L[(size_t)(48000 + i)] * std::cos(a); im[h] += r.L[(size_t)(48000 + i)] * std::sin(a); }
        double q = 0; for (int h = 2; h < 6; ++h) q += re[h] * re[h] + im[h] * im[h]; return 100 * std::sqrt(q) / std::hypot(re[1], im[1]); };
      in("HEAT off: distortion of a -6 dBFS tone, %", thd(base()), 0, 0.05); in("HEAT full: %", thd(with(base(), kHeat, 100)), 1, 15); in("HEAT at 20: %", thd(with(base(), kHeat, 20)), 0.02, 2); }
}
static void meter()
{
    // BS.1770: a 997 Hz sine at 0 dBFS in one channel is -3.01 LUFS; at -23 dBFS in both it is -23.0
    { Run r; r.go(base(), 5, sine(997, fromDb(-23))); in("-23 dBFS stereo sine: integrated, LUFS", r.e->screen().integrated.load(), -23.1, -22.9); in("  short term", r.e->screen().shortTerm.load(), -23.1, -22.9); in("  momentary", r.e->screen().momentary.load(), -23.1, -22.9); }
    { Run r(44100); r.go(base(), 5, sine(997, fromDb(-33))); in("-33 dBFS at 44.1 kHz: integrated, LUFS", r.e->screen().integrated.load(), -33.1, -32.9); }
    { Run r; r.go(base(), 24, [](double t, float& l, float& rr) { sine(997, fromDb(t < 4 || t > 20 ? -36 : -23))(t, l, rr); }); in("EBU 3341 case 3 style: the quiet ends are gated out, LUFS", r.e->screen().integrated.load(), -23.2, -22.8); }
    { Run r; r.go(base(), 2, sine(997, 0.1)); r.go(base(), 0.05, sine(997, fromDb(-30))); r.e->zero(); r.go(base(), 2, sine(997, fromDb(-30))); in("ZERO starts again, LUFS", r.e->screen().integrated.load(), -30.2, -25); in("  and the peak", r.e->screen().peakMax.load(), -30.2, -29.8); }
    { Run r; r.go(base(), 1, [](double t, float& l, float& rr) { l = rr = (float)(0.7 * std::sin(6.283185307179586 * 12000 * t + 0.7853981634)); }); in("true peak: 12 kHz at -3.1 dBFS, sampled 3 dB low, dB", r.e->screen().peakMax.load(), -3.7, -2.5); }
    { Run r; r.go(base(), 4.05, loop); in("history columns after 4 s", r.e->screen().count.load(), 9, 11); }
    in("the needle: 0 VU", needleOf(0), 0.70, 0.72); in("the needle: -20 VU", needleOf(-20), 0.05, 0.09);
}
static void bent()
{
    Rng q(77); auto noise = [&](double t, float& l, float& r) { const float e = (float)std::exp(-8.0 * std::fmod(t, 0.25)); l = 0.8f * e * q.next(); r = 0.6f * e * q.next(); };
    double diff = 0;
    for (int k = 0; k < kNumProgs; ++k)
    {
        Settings a = program(k); a.v[kBend] = 0; Settings b = a; for (int i = kStairs; i < kFet; ++i) { a.v[i] = 0; b.v[i] = 37.0f + (float)i; } a.v[kFet] = 0; b.v[kFet] = 2;
        Run x, y; q = Rng(77); x.go(a, 0.5, noise); q = Rng(77); y.go(b, 0.5, noise);
        for (size_t i = 0; i < x.L.size(); ++i) diff += (x.L[i] != y.L[i]) + (x.R[i] != y.R[i]);
    }
    in("BEND off: samples that differ, whatever the bend knobs say", diff, 0, 0);
    Settings off = program(2); for (int i = kStairs; i <= kFet; ++i) off.v[i] = 0; Settings on = with(off, kBend, 1);
    { Run x, y; q = Rng(77); x.go(on, 0.5, noise); q = Rng(77); y.go(off, 0.5, noise); double d = 0; for (size_t i = 0; i < x.L.size(); ++i) d += x.L[i] != y.L[i]; in("BEND on with every bend at zero: samples that differ", d, 0, 0); }
    for (int i = kStairs; i <= kFet; ++i) for (int hi = 0; hi < 2; ++hi)
    {
        Settings s = with(on, i, i == kFet ? 1.0f + (float)hi : hi ? 100.0f : 40.0f); Run x, y; q = Rng(77); x.go(s, 1.5, noise); q = Rng(77); y.go(off, 1.5, noise);
        double d = 0, e = 0; for (size_t k = 0; k < x.L.size(); ++k) { const double m = x.L[k] - y.L[k], w = x.R[k] - y.R[k]; d += m * m + w * w; e += (double)y.L[k] * y.L[k] + (double)y.R[k] * y.R[k]; }
        char nm[80]; std::snprintf(nm, sizeof nm, "bend %d at %g is heard: difference re the stock sound, dB", i - kStairs, (double)s.v[i]); in(nm, 10 * std::log10(d / e + 1e-12), -40, 10);
        in("  and stays under the ceiling, dB", toDb(x.peak()), -40, -0.299);
    }
}
static void robust()
{
    Rng q(5); double worst = -99; int nan = 0;
    const float span[kNumUser][2] = { { -24, 0 }, { -12, 24 }, { -12, 0 }, { .1f, 50 }, { 20, 1500 }, { 0, 4 }, { 0, 100 }, { 0, 100 }, { 20, 300 }, { 0, 100 }, { 0, 1 }, { 0, 1 }, { 0, 0 }, { 0, 3 }, { 0, 5 }, { 0, 1 },
        { 0, 100 }, { 0, 100 }, { 0, 100 }, { 0, 100 }, { 0, 100 }, { 0, 100 }, { 0, 2 }, { 0, 1 } };
    for (float fs : { 44100.0f, 48000.0f, 96000.0f })
    {
        Run r(fs); r.clk.valid = r.clk.playing = true;
        for (int k = 0; k < 2500; ++k)
        {
            Settings s; for (int i = 0; i < kNumUser; ++i) { const float u = q.uni(); s.v[i] = span[i][0] + (span[i][1] - span[i][0]) * (u < 0.1f ? 0 : u > 0.9f ? 1 : u); }
            for (int i : { kStyle, kFet, kMeter, kTarget }) s.v[i] = std::floor(s.v[i]);
            s.v[kOutput] = 0; const int kind = k % 7; const float a = kind == 3 ? 40.0f : 1.0f;
            r.L.clear(); r.R.clear();
            r.go(s, (32 + (k * 37) % 480) / (double)fs, [&](double, float& l, float& rr) { l = kind == 0 ? 0.0f : kind == 5 ? NAN : kind == 6 ? INFINITY : a * q.next(); rr = kind == 1 ? 1.0f : a * q.next(); }, 512);
            for (float x : r.L) if (!std::isfinite(x)) ++nan;
            for (float x : r.R) if (!std::isfinite(x)) ++nan;
            worst = std::max(worst, toDb(r.peak()));
        }
        Settings s = program(0); r.L.clear(); r.R.clear(); r.go(s, 3, [](double, float& l, float& rr) { l = rr = 0; });
        in("after 2500 random blocks, 3 s of silence is silent, dBFS", toDb(r.rms(r.L, 2, 3)), -200, -90);
        r.L.clear(); r.R.clear(); r.t = 0; r.go(base(), 1, sine(1000, 0.3)); in("... and it works again: unity, dB", toDb(r.rms(r.L, 0.7, 1) * 1.41421 / 0.3), -0.5, 0.1);
    }
    in("NaN or infinite samples", nan, 0, 0); in("largest sample of all, dBFS (inputs up to +32 dBFS)", worst, -10, 0.001);
    Run a, b; std::vector<float> n(48000); q = Rng(9); for (float& x : n) x = q.next() * 0.9f; auto src = [&](double t, float& l, float& r) { l = r = n[(size_t)(t * 48000 + 0.5) % n.size()]; };
    a.go(program(2), 1, src, 32); b.go(program(2), 1, src, 480); double d = 0; for (size_t i = 0; i < 47000; ++i) d = std::max(d, (double)std::fabs(a.L[i] - b.L[i])); in("block size 32 against 480: largest difference", d, 0, 1e-6);
}
#if defined(__SANITIZE_ADDRESS__)
constexpr double kCpuLimit = 100;      // the sanitizers slow the code several times over: only "keeps up" can be asked here
#else
constexpr double kCpuLimit = 8;
#endif
static void programs()
{
    double e = 0; for (int i = 48000; i < 192000; ++i) { float l, r; loop(i / 48000.0, l, r); e += l * l; } const double dry = toDb(std::sqrt(e / 144000));
    std::printf("loop: %.1f dBFS rms\n", dry); double cpu = 0;
    for (int k = 0; k < kNumProgs; ++k)
    {
        Run r; r.clk.valid = r.clk.playing = true; const auto t0 = std::chrono::steady_clock::now(); r.go(program(k), 6, loop);
        cpu = std::max(cpu, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() / 6);
        char nm[96]; std::snprintf(nm, sizeof nm, "%-20s level re dry, dB (peak %.2f, cut %.1f, %.1f LUFS)", kProgs[k].name, r.peak(), (double)r.e->screen().cutMax.load(), (double)r.e->screen().integrated.load());
        in(nm, toDb(r.rms(r.L, 3, 6)) - dry, k == 15 ? -40 : -5, 4);
    }
    in("CPU, worst program, % of one core here (test build)", cpu * 100, 0, kCpuLimit);
}
int main(int argc, char** argv)
{
    const std::string g = argc > 1 ? argv[1] : "";
    if (g.empty() || g == "ceiling") ceilings();
    if (g.empty() || g == "cell") cell();
    if (g.empty() || g == "meter") meter();
    if (g.empty() || g == "bent") bent();
    if (g.empty() || g == "robust") robust();
    if (g.empty() || g == "programs") programs();
    std::printf("%s: %d checks, %d failed\n", g.empty() ? "all" : g.c_str(), count, bad);
    return bad ? 1 : 0;
}
