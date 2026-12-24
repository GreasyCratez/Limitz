"""panel_paint.py - Limitz's print (3x screen pixels) and the list of parts for tools/dyn_plates.py.

    python tools/panel_paint.py          writes build/chassis/print.png, vu.png, key pictures and scene.json

A black anodised face with white silkscreen, after the best known studio peak limiter: two big silver-capped knobs, a small
pair for the times, a column of push buttons and a cream VU meter. Our own names, our own scales, the Greasy.wtf mark
(tools/gc_mark.py), no maker or product name.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gc_mark  # noqa: E402
import panel_geom as G  # noqa: E402

S = 3
FACE = (19, 19, 21)
WHITE = (236, 235, 230)
SOFT = (170, 170, 172)
AMBER = (255, 176, 66)
CREAM = (250, 236, 200)
OUT = os.path.join(os.path.dirname(HERE), "build", "chassis")
FONTS = {"semi": "BarlowSemiCondensed-SemiBold.ttf", "medium": "BarlowSemiCondensed-Medium.ttf", "bold": "TitilliumWeb-Bold.ttf",
         "black": "TitilliumWeb-Black.ttf"}


def font(size, kind="semi"):
    return ImageFont.truetype(os.path.join(HERE, "fonts", FONTS[kind]), int(round(size * S)))


def text(d, x, y, s, size, fill=WHITE, anchor="mm", track=0.6, kind="semi"):
    f = font(size, kind)
    w = sum(f.getlength(c) for c in s) / S + track * (len(s) - 1)
    cx = x - w / 2.0 if anchor[0] == "m" else x - w if anchor[0] == "r" else x
    for c in s:
        d.text((cx * S, y * S), c, font=f, fill=fill, anchor="l" + anchor[1])
        cx += f.getlength(c) / S + track
    return w


def polar(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def big_scale(d, x, y, marks, minor):
    """dots all the way round, numbers at the marks: the classic dial"""
    n = (len(marks) - 1) * minor
    for i in range(n + 1):
        a = -G.SWEEP / 2 + G.SWEEP * i / n
        r = 2.1 if i % minor == 0 else 1.2
        px, py = polar(x, y, G.BIG_R + 7, a)
        d.ellipse([(px - r) * S, (py - r) * S, (px + r) * S, (py + r) * S], fill=WHITE)
    for i, m in enumerate(marks):
        a = -G.SWEEP / 2 + G.SWEEP * i / (len(marks) - 1)
        px, py = polar(x, y, G.BIG_R + 19, a)
        text(d, px, py, m, 17, WHITE, track=0)


def small_scale(d, x, y, bipolar=False, steps=0, r0=None):
    r0 = r0 or G.SMALL_R
    n = steps or 11
    for i in range(n):
        a = -G.SWEEP / 2 + G.SWEEP * i / (n - 1)
        major = steps or i in (0, 5, 10)
        p, q = polar(x, y, r0 + 4, a), polar(x, y, r0 + (10 if major else 8), a)
        d.line([p[0] * S, p[1] * S, q[0] * S, q[1] * S], fill=WHITE if major else SOFT, width=int((2.2 if major else 1.4) * S))


def face():
    """black anodising: a hair of brushed grain across the unit, slightly worn round the edges of the ears"""
    rng = np.random.default_rng(11)
    h, w = G.H * S, G.W * S
    n = Image.fromarray((rng.random((h, w // 24)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.8))
    v = (np.asarray(n, np.float32) - 127) * 0.035
    fine = np.asarray(Image.fromarray((rng.random((h // 2, w // 2)) * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), np.float32)
    v += (fine - 127) * 0.022
    im = np.array(FACE, np.float32)[None, None] + v[..., None]
    return Image.fromarray(np.clip(im, 0, 255).astype(np.uint8))


def vu_face():
    """cream card, black scale, red over zero; the amber edge is the lamp behind it"""
    x0, y0, x1, y1 = G.VU
    w, h = (x1 - x0) * S, (y1 - y0) * S
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((xx - w / 2) / (w * 0.62), (yy - h * 0.62) / (h * 0.95))
    k = np.clip(1.08 - 0.34 * r ** 2.2, 0.55, 1.05)[..., None]
    warm = np.clip(r - 0.45, 0, 1)[..., None]
    a = np.array(CREAM, np.float32) * k * (1 - warm * np.array([0.0, 0.16, 0.42], np.float32))
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    cx, cy = G.VU_PIVOT[0] - x0, G.VU_PIVOT[1] - y0
    ink, red = (34, 26, 22), (196, 38, 30)

    def ang(vu):
        return -G.VU_SPAN + 2 * G.VU_SPAN * min(1.0, 0.708 * 10 ** (vu / 20.0))
    R = G.VU_R[0]

    def arc(rr, a0, a1, col, wd):
        pts = [polar(cx, cy, rr, a0 + (a1 - a0) * i / 60) for i in range(61)]
        d.line([(p[0] * S, p[1] * S) for p in pts], fill=col, width=int(wd * S), joint="curve")
    arc(R, ang(-20), ang(0), ink, 1.6)
    arc(R + 1.5, ang(0), ang(3), red, 5.0)
    for vu, lab in ((-20, "20"), (-10, "10"), (-7, "7"), (-5, "5"), (-3, "3"), (-2, None), (-1, "1"), (0, "0"), (1, None), (2, None), (3, "3")):
        a = ang(vu)
        c = red if vu > 0 else ink
        p, q = polar(cx, cy, R, a), polar(cx, cy, R + (10 if lab else 7), a)
        d.line([p[0] * S, p[1] * S, q[0] * S, q[1] * S], fill=c, width=int(1.7 * S))
        if lab:
            p = polar(cx, cy, R + 19, a)
            text(d, p[0], p[1], lab, 15, c, track=0)
    p = polar(cx, cy, R + 18, -G.VU_SPAN - 1)
    text(d, 16, 15, "\u2013", 18, ink)
    text(d, (x1 - x0) - 16, 15, "+", 18, red)
    text(d, cx, 92, "VU", 24, ink, kind="bold")
    return im


def key_face(size, lit, label=None):
    """the push button: a moulded cap with a lamp slit; the wide ones carry their word"""
    w, h = int(size[0] * S), int(size[1] * S)
    g = np.linspace(1.16, 0.88, h, dtype=np.float32)[:, None, None]
    base = np.array((74, 73, 77) if not lit else (40, 39, 42), np.float32)
    im = Image.fromarray(np.clip(np.broadcast_to(base * g, (h, w, 3)), 0, 255).astype(np.uint8)).convert("RGB")
    d = ImageDraw.Draw(im)
    if label:
        text(d, size[0] / 2, size[1] / 2 - 5, label, 22, (255, 206, 128) if lit else WHITE, kind="bold", track=0.8)
    sw = min(size[0] - 16, 56)
    y = size[1] - 11 if label else size[1] / 2
    d.rounded_rectangle([(size[0] / 2 - sw / 2) * S, (y - 2.6) * S, (size[0] / 2 + sw / 2) * S, (y + 2.6) * S], radius=2.6 * S,
                        fill=AMBER if lit else (30, 26, 22))
    return im


SCALES = {"Input": (["12", "6", "0", "6", "12", "18", "24"], 4), "Ceiling": (["12", "10", "8", "6", "4", "2", "0"], 4)}
NAMES = {"Bass Safe": "BASS SAFE", "Auto Release": "AUTO RELEASE", "Hear Cut": "HEAR CUT", "Zero": "MEASURE AGAIN"}
KEY_WORDS = {"Match": "MATCH", "Hear Cut": "LISTEN", "Auto Release": "AUTO", "Zero": "ZERO"}
CAPTIONS = {"Match": "SAME LOUDNESS", "Hear Cut": "WHAT IT TAKES", "Auto Release": "RELEASE", "Zero": "START THE COUNT"}


def paint():
    im = face()
    d = ImageDraw.Draw(im)
    for k, (x, y) in G.BIG.items():
        marks, minor = SCALES[k]
        big_scale(d, x, y, marks, minor)
        c = G.BIG_CELL[k]
        text(d, c[0] + 8, 23, k.upper(), 23, anchor="lm", track=1.0)
    for k, q in G.CELLS.items():
        p = G.parts(q)
        small_scale(d, *p["knob"], steps=6 if k == "Target" else 0)
        text(d, p["name"][0], p["name"][1], k.upper(), 22, anchor="lm", track=0.4)
    p = G.parts(G.MOST_CUT)
    text(d, (G.MOST_CUT[0] + G.MOST_CUT[2]) / 2, p["name"][1], "MOST CUT", 22, track=0.6)
    for k, q in G.SWITCHES.items():
        text(d, (q[0] + q[2]) / 2, q[1] + 28, CAPTIONS[k], 22, track=0.4)
    # the limiter's right half
    text(d, 706, 22, "STYLE", 23, track=1.0)
    for i, n in enumerate(("CLEAN", "GLUE", "PUNCH", "WALL")):
        x0, y0, x1, y1 = G.style_key(i)
        text(d, x1 + 12, (y0 + y1) / 2, n, 22, anchor="lm", track=0.4)
    d.line([776 * S, 62 * S, 782 * S, 62 * S, 782 * S, 214 * S, 776 * S, 214 * S], fill=WHITE, width=int(1.8 * S))
    text(d, 823, 98, "ALL IN", 22, track=0.2)
    text(d, 1166, 22, "METER", 23, track=1.0)
    for i, n in enumerate(("CUT", "LOUD", "PEAK", "IN")):
        x0, y0, x1, y1 = G.meter_key(i)
        text(d, x1 + 12, (y0 + y1) / 2, n, 22, anchor="lm", track=0.2)
    # under the meter: the name, the mark
    m = gc_mark.mask(104 * S)
    im.paste(Image.new("RGB", m.size, WHITE), (int(868 * S), int(200 * S)), m)
    text(d, 1100, 208, "LIMITZ", 33, anchor="rm", track=2.4, kind="black")
    text(d, 1100, 238, "MASTER LIMITER", 17, SOFT, anchor="rm", track=0.5)
    # the meter unit: a short line by the ZERO key
    text(d, 1140, G.LOW_ROW[2] + 44, "0 VU IS THE", 20, SOFT, track=0.4)
    text(d, 1140, G.LOW_ROW[2] + 68, "TARGET ON LOUD", 20, SOFT, track=0.4)
    im.save(os.path.join(OUT, "print.png"))


def scene():
    parts = []
    side = [17, 17, 19]
    for q in (G.UNIT1, G.UNIT2):
        parts.append(dict(kind="print", picture="print.png", q=q, side=side, bevel=0.035, mat=dict(rough=0.50, spec=0.30)))
    for x, y in G.EARS:
        parts.append(dict(kind="hole", q=(x - 15, y - 8, x + 15, y + 8)))
        parts.append(dict(kind="screw", x=x, y=y, r=11))
    for k, (x, y) in G.BIG.items():
        parts.append(dict(kind="knob", style="studio", x=x, y=y, r=G.BIG_R))
        parts.append(dict(kind="window", q=G.BIG_WIN[k]))
    for q in G.CELLS.values():
        p = G.parts(q)
        parts.append(dict(kind="knob", style="studio", x=p["knob"][0], y=p["knob"][1], r=G.SMALL_R))
        parts.append(dict(kind="window", q=p["window"]))
    x0, y0, x1, _ = G.MOST_CUT
    parts.append(dict(kind="window", q=(x0 + 34, y0 + 47, x1 - 34, y0 + 87)))
    parts.append(dict(kind="glass", q=G.VU, picture="vu.png", emit=0.30))
    parts.append(dict(kind="glass", q=G.GLASS))
    for i in range(4):
        for q in (G.style_key(i), G.meter_key(i)):
            parts.append(dict(kind="key", q=q, picture="key_small.png", lit="key_small_lit.png"))
    parts.append(dict(kind="key", q=G.ALL_KEY, picture="key_small.png", lit="key_small_lit.png"))
    for k, q in G.SWITCHES.items():
        n = KEY_WORDS[k].lower()
        parts.append(dict(kind="key", q=G.key_rect(q), picture="key_%s.png" % n, lit="key_%s_lit.png" % n))
    look = dict(sky=(0.17, 0.18, 0.20), sky_power=0.6, exposure=0.30, lights=[
        [(-8, 6, 15), 900, (1.0, 0.97, 0.92), 9, 6], [(2, -12, 9), 380, (1.0, 0.98, 0.96), 14, 4],
        [(12, 2, 7), 300, (0.90, 0.95, 1.0), 4, 8], [(0, 10, 7), 320, (1.0, 0.95, 0.88), 13, 1.2]])
    return dict(look=look, pages=[dict(name="limit", parts=parts)])


def main():
    os.makedirs(OUT, exist_ok=True)
    paint()
    vu_face().save(os.path.join(OUT, "vu.png"))
    for lit in (False, True):
        suf = "_lit" if lit else ""
        key_face((50, 36), lit).save(os.path.join(OUT, "key_small%s.png" % suf))
        for k, q in G.SWITCHES.items():
            r = G.key_rect(q)
            key_face((r[2] - r[0], r[3] - r[1]), lit, KEY_WORDS[k]).save(os.path.join(OUT, "key_%s%s.png" % (KEY_WORDS[k].lower(), suf)))
    with open(os.path.join(OUT, "scene.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(scene(), f, indent=1)
    print("panel_paint: print, meter, keys and scene.json in build/chassis")


if __name__ == "__main__":
    main()
