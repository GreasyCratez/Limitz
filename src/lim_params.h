// lim_params.h - Limitz: the parameter list, every knob's range and text, and the programs.
//
// SPDX-License-Identifier: MIT
//
// The order is permanent once the plugin is released: append, never insert.
//   0       Output     trim after the ceiling, 0 dB or lower (the MPC nudges parameter 0 on every load: harmless)
//   1..15   the two rack units
//   16..23  BENT       eight circuit bends
//   24..    read-only display values (needle, loudness, history); nothing in the sound reads them
#ifndef LIM_PARAMS_H
#define LIM_PARAMS_H

#include <cmath>
#include <cstdio>
#include <string>

namespace lim {

enum : int
{
    kOutput = 0, kInput, kCeiling, kAttack, kRelease, kStyle, kClip, kHeat, kBassSafe, kLink, kAuto, kMatch, kHearCut, kMeter, kTarget, kZero,
    kStairs, kPump, kHowl, kRust, kWander, kHum, kFet, kBend,
    kNumUser,                                   // 24
    kNeedle = kNumUser, kIntegrated, kShort, kPeakMax, kCutMax,
    kHistLoud0,                                 // 40 columns: momentary loudness, the newest on the right
    kHistCut0 = kHistLoud0 + 40,                // 40 columns: how much was taken away
    kNumParams = kHistCut0 + 40
};
constexpr int kColumns = 40;
constexpr int kNumStyles = 5;                   // Clean, Glue, Punch, Wall, All In
constexpr float kTargets[6] = { -6.0f, -8.0f, -9.0f, -11.0f, -14.0f, -16.0f };

enum class Fmt { Db, Ms, Pct, Hz, Off };
struct Control { const char* id; const char* name; float lo, hi, def; float skew; int steps; Fmt fmt; };
constexpr Control kCtl[] = {
    { "output", "Output", -24, 0, 0, 1, 121, Fmt::Db },
    { "input", "Input", -12, 24, 0, 1, 181, Fmt::Db },
    { "ceiling", "Ceiling", -12, 0, -1, 1, 121, Fmt::Db },
    { "attack", "Attack", 0.1f, 50, 5, 0.35f, 201, Fmt::Ms },
    { "release", "Release", 20, 1500, 150, 0.33f, 201, Fmt::Ms },
    { "clip", "Clip", 0, 100, 20, 1, 101, Fmt::Off },
    { "heat", "Heat", 0, 100, 10, 1, 101, Fmt::Off },
    { "bass", "Bass Safe", 20, 300, 60, 0.5f, 101, Fmt::Hz },
    { "link", "Link", 0, 100, 100, 1, 101, Fmt::Pct },
    { "b_stairs", "Stairs", 0, 100, 0, 1, 101, Fmt::Off },
    { "b_pump", "Pump", 0, 100, 0, 1, 101, Fmt::Off },
    { "b_howl", "Howl", 0, 100, 0, 1, 101, Fmt::Off },
    { "b_rust", "Rust", 0, 100, 0, 1, 101, Fmt::Off },
    { "b_wander", "Wander", 0, 100, 0, 1, 101, Fmt::Off },
    { "b_hum", "Hum", 0, 100, 0, 1, 101, Fmt::Off },
};
inline int controlOf(int p)                     // row of kCtl, -1 for a switch or a list
{
    if (p <= kRelease) return p;
    if (p >= kClip && p <= kLink) return p - 1;
    if (p >= kStairs && p <= kHum) return p - kStairs + 9;
    return -1;
}
inline float valueAt(const Control& c, int step)
{
    const float t = (float)step / (float)(c.steps - 1);
    return c.lo + (c.hi - c.lo) * (c.skew == 1.0f ? t : std::pow(t, 1.0f / c.skew));
}
inline int stepOf(const Control& c, float v)
{
    float t = (v - c.lo) / (c.hi - c.lo);
    t = t > 0.0f ? (t < 1.0f ? t : 1.0f) : 0.0f;
    if (c.skew != 1.0f) t = std::pow(t, c.skew);
    return (int)std::lround(t * (float)(c.steps - 1));
}
inline std::string textOf(const Control& c, float v)
{
    char b[32];
    switch (c.fmt)
    {
        case Fmt::Db: if (std::fabs(v) < 0.05f) return "0.0 dB"; std::snprintf(b, sizeof b, "%+.1f dB", (double)v); return b;
        case Fmt::Ms:
            if (v < 0.995f) std::snprintf(b, sizeof b, "%.2f ms", (double)v);
            else if (v < 9.95f) std::snprintf(b, sizeof b, "%.1f ms", (double)v);
            else if (v < 999.5f) std::snprintf(b, sizeof b, "%.0f ms", (double)v);
            else std::snprintf(b, sizeof b, "%.2f s", (double)v * 0.001);
            return b;
        case Fmt::Hz: if (v <= 20.5f) return "Off"; std::snprintf(b, sizeof b, "%.0f Hz", (double)v); return b;
        case Fmt::Off: if (v < 0.5f) return "Off"; std::snprintf(b, sizeof b, "%.0f %%", (double)v); return b;
        case Fmt::Pct: std::snprintf(b, sizeof b, "%.0f %%", (double)v); return b;
    }
    return "";
}

// ---- what the display parameters mean -----------------------------------------------------------------------------
constexpr float kLoudLo = -60.0f, kLoudHi = 6.0f;           // Integrated, Short, Peak: the bottom reads "--"
constexpr int kNeedleFrames = 61, kLoudRows = 24, kCutRows = 12;
inline float needleOf(float vu)                             // a VU scale: 0 at 71 % of the swing, +3 at the end
{
    const float f = 0.708f * std::pow(10.0f, vu / 20.0f);
    return f > 1.0f ? 1.0f : f;
}
constexpr float kHistLo = -36.0f, kHistHi = -4.0f;          // the history's loudness scale

struct Prog { const char* name; float v[kNumUser]; };
#define LIM_NO_BENDS 0, 0, 0, 0, 0, 0, 0, 0
// Style: 0 Clean, 1 Glue, 2 Punch, 3 Wall, 4 All In.   Target: 0 -6, 1 -8, 2 -9, 3 -11, 4 -14, 5 -16 LUFS
// The programs set the character. INPUT is left low on purpose: how loud the mix gets is the player's to turn.
constexpr Prog kProgs[] = {
    //                    Out   In    Ceil  Att   Rel   Style Clip Heat Bass Link Auto Match Cut Meter Target Zero
    { "Master Safe",    { 0,    0,    -1,   5,    150,  0,    20,  10,  60,  100, 1,   0,    0,  0,    4,     0, LIM_NO_BENDS } },
    { "Stream Ready",   { 0,    1,    -1,   8,    220,  0,    15,  5,   60,  100, 1,   0,    0,  1,    4,     0, LIM_NO_BENDS } },
    { "Club Master",    { 0,    1.6f,    -0.3f, 3,   90,   3,    55,  15,  90,  100, 1,   0,    0,  0,    1,     0, LIM_NO_BENDS } },
    { "Boom Bap Glue",  { 0,    0,    -1,   20,   240,  1,    35,  35,  110, 100, 1,   0,    0,  0,    3,     0, LIM_NO_BENDS } },
    { "Trap Knock",     { 0,    1,    -0.5f, 12,  70,   2,    70,  20,  120, 90,  0,   0,    0,  0,    1,     0, LIM_NO_BENDS } },
    { "House Lift",     { 0,    1.5f,    -0.5f, 4,   110,  3,    40,  20,  100, 100, 0,   0,    0,  0,    2,     0, LIM_NO_BENDS } },
    { "Lo-Fi Lid",      { 0,    0,    -2,   15,   400,  1,    50,  70,  40,  100, 0,   0,    0,  0,    4,     0, LIM_NO_BENDS } },
    { "Soul Record",    { 0,    0,    -1,   30,   500,  1,    15,  45,  70,  100, 1,   0,    0,  0,    4,     0, LIM_NO_BENDS } },
    { "Just The Clip",  { 0,    1.5f,    -0.3f, 50,  60,   0,    100, 0,   20,  100, 0,   0,    0,  2,    2,     0, LIM_NO_BENDS } },
    { "Wide Awake",     { 0,    1,    -0.5f, 6,   130,  2,    30,  15,  90,  35,  1,   0,    0,  0,    3,     0, LIM_NO_BENDS } },
    { "Drum Bus Smack", { 0,    1,    -1,   25,   60,   2,    60,  40,  50,  100, 0,   0,    0,  0,    3,     0, LIM_NO_BENDS } },
    { "Bass Leash",     { 0,    1,    -1,   10,   180,  0,    30,  30,  20,  100, 0,   0,    0,  0,    4,     0, LIM_NO_BENDS } },
    { "Four Buttons In",{ 0,    -2.5f,    -1,   2,    60,   4,    50,  50,  40,  100, 0,   0,    0,  0,    2,     0, LIM_NO_BENDS } },
    { "Loudness War",   { 0,    12,   -0.1f, 0.5f, 40,  3,    80,  30,  120, 100, 1,   1,    0,  0,    0,     0, LIM_NO_BENDS } },
    { "Fair Fight",     { 0,    8,    -1,   3,    100,  3,    40,  15,  90,  100, 1,   1,    0,  0,    2,     0, LIM_NO_BENDS } },
    { "Hear The Damage",{ -6,    6,    -1,   3,    100,  3,    40,  15,  90,  100, 1,   0,    1,  0,    2,     0, LIM_NO_BENDS } },
    //                                                                                                               Strs Pump Howl Rust Wand Hum FET Bend
    { "Bent: Staircase",  { 0,  -1.5f,    -1,   3,    300,  4,    40,  40,  40,  100, 0,   0,    0,  0,    3,     0,     80,  0,   0,   0,   0,   0,  0,  1 } },
    { "Bent: On The One", { 0,  2,    -1,   3,    120,  3,    40,  20,  90,  100, 0,   0,    0,  0,    3,     0,     0,   70,  0,   0,   0,   0,  0,  1 } },
    { "Bent: Feedback Lid",{ 0, 1,    -1,   2,    80,   4,    50,  60,  40,  100, 0,   0,    0,  0,    3,     0,     0,   0,   55,  0,   20,  0,  1,  1 } },
    { "Bent: Bad Contact",{ 0,  1,    -1,   5,    120,  2,    40,  60,  60,  60,  0,   0,    0,  0,    3,     0,     0,   0,   0,   60,  45,  15, 2,  1 } },
};
#undef LIM_NO_BENDS
constexpr int kNumProgs = (int)(sizeof kProgs / sizeof kProgs[0]);

}  // namespace lim
#endif
