// gc_dyn.h - the small tools Limitz and Otterz share: fast dB maths, a half-band pair, a K-weighting filter.
// THE SAME FILE IN BOTH PLUGINS (the master is Limitz/src). SPDX-License-Identifier: MIT
#ifndef GC_DYN_H
#define GC_DYN_H

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace gcd {

inline float fastLog2(float x)                       // x > 0, relative error under 1e-4
{
    uint32_t i;
    std::memcpy(&i, &x, 4);
    const int e = (int)(i >> 23) - 127;
    i = (i & 0x007fffffu) | 0x3f800000u;
    float m;
    std::memcpy(&m, &i, 4);
    const float t = (m - 1.0f) / (m + 1.0f), t2 = t * t;
    return (float)e + 2.885390082f * t * (1.0f + t2 * (0.333333333f + t2 * (0.2f + t2 * 0.142857143f)));
}
inline float fastExp2(float x)
{
    x = std::min(std::max(x, -120.0f), 120.0f);
    const float fl = std::floor(x), f = x - fl;
    const uint32_t i = (uint32_t)((int)fl + 127) << 23;
    float p;
    std::memcpy(&p, &i, 4);
    return p * (1.0f + f * (0.693147181f + f * (0.240226507f + f * (0.0555041087f + f * (0.00961812911f + f * 0.00133335581f)))));
}
inline float ampToDb(float a) { return 6.02059991f * fastLog2(std::max(a, 1e-10f)); }
inline float powToDb(float p) { return 3.01029996f * fastLog2(std::max(p, 1e-20f)); }
inline float dbToAmp(float d) { return fastExp2(d * 0.166096405f); }
inline float finite(float x) { return x > -64.0f && x < 64.0f ? x : 0.0f; }        // NaN fails both comparisons
inline float clampf(float x, float lo, float hi) { return x > lo ? (x < hi ? x : hi) : lo; }
inline float mixf(float a, float b, float t) { return a + (b - a) * t; }

struct HalfBand                                       // Valenzuela & Constantinides, 80 dB, no latency
{
    float x[6] = {}, y[6] = {};
    static constexpr float c[6] = { 0.060297391f, 0.215971445f, 0.41259072f, 0.604358626f, 0.772715654f, 0.923886139f };
    inline float branch(int first, float in)
    {
        for (int k = first; k < 6; k += 2)
        {
            const float o = x[k] + c[k] * (in - y[k]);
            x[k] = in; y[k] = o; in = o;
        }
        return in;
    }
    inline void up(float in, float& a, float& b) { a = branch(0, in); b = branch(1, in); }
    inline float down(float a, float b) { const float u = branch(0, b), v = branch(1, a); return 0.5f * (u + v); }
};

struct Rng
{
    uint32_t s;
    explicit Rng(uint32_t seed) : s(seed) {}
    inline float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(int32_t)s * 4.6566129e-10f; }   // -1..1
    inline float uni() { return 0.5f + 0.5f * next(); }
};

struct Smooth
{
    float y = 0.0f, target = 0.0f;
    inline void tick(float k) { y += (target - y) * k; }
};

// ITU-R BS.1770 K-weighting (high shelf, then high-pass), derived for any sample rate.
struct KWeight
{
    struct Coef { double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0; };
    struct State { double z1 = 0, z2 = 0; };
    Coef c[2];
    State s[2][2];
    void prepare(double fs)
    {
        const double pi = 3.14159265358979323846;
        {
            const double k = std::tan(pi * 1681.974450955533 / fs), q = 0.7071752369554196, g = 3.999843853973347;
            const double vh = std::pow(10.0, g / 20.0), vb = std::pow(vh, 0.4996667741545416), a0 = 1.0 + k / q + k * k;
            c[0] = { (vh + vb * k / q + k * k) / a0, 2.0 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0 };
        }
        {
            const double k = std::tan(pi * 38.13547087602444 / fs), q = 0.5003270373238773, a0 = 1.0 + k / q + k * k;
            c[1] = { 1.0, -2.0, 1.0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0 };
        }
        clear();
    }
    void clear() { for (auto& ch : s) for (State& q : ch) q = State(); }
    inline double tick(int ch, double x)
    {
        for (int i = 0; i < 2; ++i)
        {
            State& q = s[ch][i];
            const Coef& k = c[i];
            const double y = k.b0 * x + q.z1;
            q.z1 = k.b1 * x - k.a1 * y + q.z2;
            q.z2 = k.b2 * x - k.a2 * y;
            x = y;
        }
        return x;
    }
};

// Soft saturation with a slope of exactly 1 at zero: warm, a little uneven (bias), never more than it was.
struct Warm
{
    float d = 0.0f, b = 0.0f, f0 = 0.0f, norm = 1.0f;
    void set(float drive, float bias)
    {
        d = drive; b = bias;
        const float r = 1.0f + b * b;
        f0 = b / std::sqrt(r);
        norm = d > 1e-4f ? r * std::sqrt(r) / d : 1.0f;
    }
    inline float operator()(float x) const
    {
        if (d <= 1e-4f) return x;
        const float w = x * d + b;
        return (w / std::sqrt(1.0f + w * w) - f0) * norm;
    }
};
// Soft clip: straight up to half of `top`, then bends over and stops at `top`.
inline float softClip(float x, float top)
{
    const float a = std::fabs(x), k = 0.5f * top;
    if (a <= k) return x;
    const float o = (a - k) / (top - k);              // 1 at `top` on the straight line, the curve arrives at 2
    const float y = o >= 2.0f ? top : k + (top - k) * (o - 0.25f * o * o);
    return x < 0.0f ? -y : y;
}

}  // namespace gcd
#endif
