# Limitz: design notes

## What it is modelled on

The **working order and the look** of the best known FET studio peak limiter (two big knobs, a small pair, ratio buttons, a VU
meter; all buttons at once is a setting of its own). The sound is our own: a modern master limiter behind that panel. No
circuit was modelled, no recording compared, no name used.

## Sound

Signal flow and the style table are at the top of `src/lim_engine.h`. Loudness: ITU-R BS.1770 K-weighting, 400 ms and 3 s
windows, gated integrated value. True peak: 16-tap, 7-phase interpolation with a 0.2 dB margin.

| Measured (`tests/dsp_test.cpp`, 107 checks) | |
|---|---|
| Samples over the ceiling, any style, clip, bend | none |
| True peak over the ceiling | +0.7 dB on music at +18 dB, +0.9 dB on clipped white noise |
| Static curves against the table | within 0.03 dB |
| -23 dBFS stereo sine | -23.00 LUFS |
| Delay | 1.69 ms, not reported (house rule: the MPC does not compensate) |
| Heat 0 / 20 / 100, -6 dBFS tone | 0.00 / 0.23 / 5.1 % distortion |

Auto release remembers at most 10 dB and 0.35 s, or a loud drop would hold a quiet verse down.

## Screen

`tools/panel_geom.py` (positions) > `tools/panel_paint.py` (print + parts list) > `tools/dyn_plates.py` (Blender Cycles, orthographic
camera tilted 15 degrees) > `tools/make_skin.py` (TUI, Q-Links, previews). `src/gc_dyn.h`, `tools/dyn_plates.py` and `tools/dyn_skin.py`
are the same files in Limitz and Otterz: change them in Limitz and copy. `make_skin.py` stops if the baked plate is older than the scene.

- One page. The needle is a 61-frame strip cropped to the meter's window; the history is 40 loudness and 40 cut columns.
- A film-strip *Image* is stretched to its box, so the button stacks are one strip per stack with clear touch keys on top.
- Displays are parameters 24 and up. Announcements: 41 a second playing a loop (at most about 230), 2 in silence.
- About 29 MB unpacked. BENT: cinnamon mask, ceiling fan, `REV GC-117`. The three FET keys are 40 px high, the shared board's size.
