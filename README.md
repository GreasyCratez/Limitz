# Limitz

![Limitz](docs/screenshots/limitz.png)

A **peak limiter for the end of a mix**, for Akai MPC standalones, by GreasyCratez. Put it last on the master: it sets a
ceiling nothing gets past, makes the mix louder, and tells you how loud it really is. It looks like the black two-unit
limiter every studio has a picture of, with a meter unit racked underneath.

Independent work: not made, endorsed or checked by any hardware maker. The code, the artwork and the programs are ours.

## The page

Four Q-Link columns, read top to bottom through both rack units.

| Column | Controls |
|---|---|
| 1 | **Input** (drive it louder), **Clip** (rounds off the tops before the limiter has to duck them), **Heat** (warmth), **Bass Safe** (lows below this no longer push the mix down) |
| 2 | **Ceiling**, **Output**, **Match** (same loudness as the input, so you judge the sound and not the volume), **Hear Cut** (only what is being taken away) |
| 3 | **Attack**, **Release**, **Link** (both sides move together), **Auto Release** |
| 4 | **Style**, **Meter**, **Target**, **Zero** |

- **Style:** *Clean* only touches the tops. *Glue* pulls the mix together. *Punch* lets the hit through. *Wall* stops
  everything. *All In* is every button pressed at once: rude, for drums.
- **Meter:** what the needle shows: the cut, the loudness (0 VU is your target), the peak going out, or the input.
- **The glass:** loudness since the last Zero (LUFS), the last 3 seconds, the highest true peak, and 16 seconds of history.
  Amber stands up for loudness, red hangs down for the cut, the dashed line is the target.

**A quick start:** press Zero, play the loudest part, turn Input up until Integrated sits at your target. More than about
6 dB in Most Cut on a whole mix is a lot. For streaming, -14 LUFS with the ceiling at -1 dB is the usual advice.

**BENT** has eight circuit bends (Stairs, Pump, Howl, Rust, Wander, Hum, FET, BEND). They all sit in front of the ceiling, so
even bent nothing goes over it. BEND down = the stock limiter.

## Programs

20: Master Safe, Stream Ready, Club Master, Boom Bap Glue, Trap Knock, House Lift, Lo-Fi Lid, Soul Record, Just The Clip,
Wide Awake, Drum Bus Smack, Bass Leash, Four Buttons In, Loudness War, Fair Fight, Hear The Damage, and four "Bent:" ones.

## Install

Copy `GreasyCratez - VST - Limitz` into a folder named `VST2 Plugins` on a drive of the MPC. It needs **MPC OS 3.10.1 or
later** and Preferences > Enhancements (Beta) > **Enable Enhancements** and **External Plugin Support**.

**MPC Sample** (firmware 1.4.0 or later, Custom Plug-In Support on): runs as a Knob FX. Knobs: Input, Ceiling, Clip.
With SHIFT: Release, Style, Heat.

## State of this version (0.1.0)

- Tested on an MPC Key 61 (MPC OS 3.11). CPU: about 2 % of one core of a PC; not measured on an MPC.
- **The sound leaves 1.7 ms late** (the look-ahead). The plugin does not report it. On the master that does not matter; on
  one track beside its own dry copy it would.
- No sample ever passed the ceiling in the tests. **True peak** (between the samples) stayed within about 0.7 dB of it on
  music driven 18 dB hot, and within 0.9 dB on clipped noise. For a file that must keep to -1 dB true peak, set -1.7.
- The loudness meter follows ITU-R BS.1770 and reads test tones to 0.01 LU. It is not certified.
- It has the look and the working order of a FET studio limiter, not a part-by-part model of one.

## Build

`python tools/build_all.py` inside Akai's MPC Plugin SDK (`plugins/Limitz`).

## Changes

- **0.1.0** (2026-12-23): first release.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf) ·
[Reddit u/GreasyCratez](https://www.reddit.com/user/GreasyCratez/),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, Copyright (c) 2026 GreasyCratez. Fonts: SIL Open Font License (texts in `tools/fonts/`).
