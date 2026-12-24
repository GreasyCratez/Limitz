#!/usr/bin/env python3
"""Limitz skin: writes skins/ (TUI.json, Q-Links.json, every PNG) from the baked panel, plus page previews.

THE RACK (tab LIMIT) is one page with two rack units, rendered in Blender (tools/dyn_plates.py): on top the limiter, after
the best known studio peak limiter (two big knobs, a small pair, push buttons, a VU meter); below it a meter unit with the
loudness glass. Four Q-Link columns run down through both units. This file adds what moves: pointers, needle, keys, numbers,
history. BENT is the family's circuit board (tools/bent_board.py + bent_spec.py).

Usage:  make_skin.py [<build/params.json> [<out skins dir>]] [--preview <dir>]
After a change to panel_geom.py or panel_paint.py:  python tools/panel_paint.py, then blender -b -P tools/dyn_plates.py
"""
import argparse
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import dyn_skin as D  # noqa: E402
import panel_geom as G  # noqa: E402
import panel_paint as PP  # noqa: E402
import bent_board  # noqa: E402
import bent_spec  # noqa: E402

CHASSIS = os.path.join(HERE, "chassis")
WARM = (250, 240, 220)
AMBER, RED, GREEN = (240, 170, 66), (226, 66, 52), (120, 196, 120)
DIM = (150, 146, 138)
FOCUS = (240, 170, 66)
COLS = [["Input", "Clip", "Heat", "Bass Safe"], ["Ceiling", "Output", "Match", "Hear Cut"], ["Attack", "Release", "Link", "Auto Release"], ["Style", "Meter", "Target", "Zero"]]
NEEDLE_N, LOUD_N, CUT_N, COLUMNS = 61, 25, 13, 40
LOUD_LO, LOUD_HI = -36.0, -4.0
TARGETS = [-6, -8, -9, -11, -14, -16]


def demo():
    """a loud moment in a mix: what the previews show"""
    d = {"Input": ((6 + 12) / 36, "+6.0 dB"), "Needle": (0.708 * 10 ** (-3.2 / 20), None), "Integrated": (0.5, "-13.6"), "Short Term": (0.5, "-12.1"),
         "True Peak": (0.5, "-1.0"), "Most Cut": (0.3, "5.4")}
    for i in range(COLUMNS):
        lv = -15.5 + 3.2 * math.sin(i * 0.41) + 2.2 * math.sin(i * 1.7 + 1) + (2.5 if i > 22 else -3.0 if i < 8 else 0)
        d["History %d" % (i + 1)] = (round(max(0, min(1, (lv - LOUD_LO) / (LOUD_HI - LOUD_LO))) * (LOUD_N - 1)) / (LOUD_N - 1), None)
        d["Cut %d" % (i + 1)] = (round(max(0.0, (lv + 15.0) * 0.8 + 1.2 * math.sin(i * 2.3))) / (CUT_N - 1), None)
    return d


def needle_strip():
    """the needle and its shadow, seen through the meter's window; it turns about a point under the glass"""
    x0, y0, x1, y1 = G.VU
    w, h, K = x1 - x0, y1 - y0, 3
    cx, cy = (G.VU_PIVOT[0] - x0) * K, (G.VU_PIVOT[1] - y0) * K
    out = []
    for f in range(NEEDLE_N):
        a = math.radians(-G.VU_SPAN + 2 * G.VU_SPAN * f / (NEEDLE_N - 1))
        im = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0))
        tip = (cx + math.sin(a) * G.VU_R[1] * K, cy - math.cos(a) * G.VU_R[1] * K)
        sh = Image.new("L", im.size, 0)
        ImageDraw.Draw(sh).line([cx + 5 * K, cy + 4 * K, tip[0] + 5 * K, tip[1] + 4 * K], fill=110, width=2 * K)
        im.putalpha(sh.filter(ImageFilter.GaussianBlur(1.6 * K)))
        nx, ny = math.cos(a), math.sin(a)
        r0, r1 = 1.5 * K, 0.7 * K
        ImageDraw.Draw(im).polygon([(cx - nx * r0, cy - ny * r0), (tip[0] - nx * r1, tip[1] - ny * r1), (tip[0] + nx * r1, tip[1] + ny * r1), (cx + nx * r0, cy + ny * r0)], fill=(26, 20, 18, 255))
        out.append(im.resize((w, h), Image.LANCZOS))
    return D.strip_of(out)


def key_stack(off, lit, rects, box, combos):
    """a column of push buttons as one picture per choice: which of them are pressed in"""
    fr = []
    for pressed in combos:
        im = off.crop(box)
        for i, q in enumerate(rects):
            if i in pressed:
                p = D.grow(q, 6)
                im.paste(lit.crop(p), (p[0] - box[0], p[1] - box[1]))
        fr.append(im.convert("RGBA"))
    return D.strip_of(fr)


def hist_strips():
    """one column of the history: loudness stands on the floor, the cut hangs from the ceiling"""
    w, h = 9, G.HIST[3] - G.HIST[1]
    lh, ch = h - 52, 48
    loud, cut = [], []
    for f in range(LOUD_N):
        im = Image.new("RGBA", (w, lh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for r in range(f):
            y = lh - (r + 1) * lh / (LOUD_N - 1)
            t = r / (LOUD_N - 1)
            c = tuple(int(a + (b - a) * t) for a, b in zip((150, 104, 46), (255, 190, 84)))
            d.rectangle([1, int(y) + 1, w - 2, int(y + lh / (LOUD_N - 1)) - 1], fill=c + (255,))
        loud.append(im)
    for f in range(CUT_N):
        im = Image.new("RGBA", (w, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for r in range(f):
            d.rectangle([1, r * 4, w - 2, r * 4 + 2], fill=RED + (255,))
        cut.append(im)
    return D.strip_of(loud), D.strip_of(cut)


def loud_y(db):
    """page y of a loudness on the history"""
    top, bot = G.HIST[1] + 52, G.HIST[3]
    return bot - (db - LOUD_LO) / (LOUD_HI - LOUD_LO) * (bot - top)


def target_strip():
    """the target line over the history, one frame per target"""
    w, h = G.HIST[2] - G.HIST[0], G.HIST[3] - G.HIST[1]
    fr = []
    for t in TARGETS:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        y = round(loud_y(t) - G.HIST[1])
        for x in range(0, w, 12):
            d.rectangle([x, y - 1, x + 7, y], fill=(238, 238, 232, 230))
        fr.append(im)
    return D.strip_of(fr)


def glass_print(im):
    """what is printed behind the loudness glass"""
    S = 2
    big = Image.new("RGBA", (im.width * S, im.height * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    save, PP.S = PP.S, S
    x0, x1 = G.NUM_X
    PP.text(d, x0, 300, "INTEGRATED", 22, DIM, anchor="lm", track=0.4)
    PP.text(d, x1, 334, "LUFS", 22, DIM, anchor="rm", track=0.4)
    for y, n in ((386, "SHORT"), (426, "PEAK"), (466, "CUT NOW")):
        if n != "CUT NOW":
            PP.text(d, x0, y, n, 22, DIM, anchor="lm", track=0.4)
    PP.text(d, x0, 466, "16 SECONDS  >", 22, DIM, anchor="lm", track=0.4)
    PP.S = save
    hx0, hy0, hx1, hy1 = G.HIST
    for k in range(COLUMNS // 10 + 1):
        x = hx0 + k * 90
        d.line([x * S, hy0 * S, x * S, hy1 * S], fill=(255, 255, 255, 16), width=S)
    d.line([hx0 * S, (hy0 + 50) * S, hx1 * S, (hy0 + 50) * S], fill=(255, 255, 255, 26), width=S)
    d.line([hx0 * S, (hy1 + 1) * S, hx1 * S, (hy1 + 1) * S], fill=(255, 255, 255, 40), width=S)
    return Image.alpha_composite(im, big.resize(im.size, Image.LANCZOS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params", nargs="?", default=os.path.join(PROJ, "build", "params.json"))
    ap.add_argument("out", nargs="?", default=os.path.join(PROJ, "skins"))
    ap.add_argument("--preview", default=os.path.join(PROJ, "docs", "skin-preview"))
    a = ap.parse_args()
    with open(os.path.join(CHASSIS, "scene.json"), encoding="utf-8") as f:
        if json.load(f) != json.loads(json.dumps(PP.scene())):
            sys.exit("make_skin: tools/chassis is out of date: run tools/panel_paint.py, then tools/dyn_plates.py in Blender")
    with open(os.path.join(CHASSIS, "pointer.json"), encoding="utf-8") as f:
        ptr = json.load(f)
    sk = D.Skin("Limitz", a.params, a.out, demo())
    sk.display = [p for p in sk.P if sk.P[p] >= sk.P["Needle"]]
    off = Image.open(os.path.join(CHASSIS, "limit.png")).convert("RGB")
    lit = Image.open(os.path.join(CHASSIS, "limit_lit.png")).convert("RGB")
    sk.asset("bg_limit.png", glass_print(off.convert("RGBA")).convert("RGB"))
    white, dark = (246, 244, 238), (22, 22, 24)
    big = 2 * (G.BIG_R + 8)
    sk.asset("pointer_big.png", D.pointer(ptr["studio_%d" % G.BIG_R], big, 73, G.SWEEP, [(0.13, 0.55, 0.045, dark), (0.665, 0.80, 0.07, white)]), 73)
    sk.asset("pointer_small.png", D.pointer(ptr["studio_%d" % G.SMALL_R], 72, 101, G.SWEEP, [(0.10, 0.50, 0.10, dark), (0.66, 0.84, 0.14, white)]), 101)
    pg = sk.page("LIMIT", 0, "bg_limit.png")

    for k, (x, y) in G.BIG.items():
        w = G.BIG_WIN[k]
        pg.knob(k, G.BIG_CELL[k], (x, y), big, "pointer_big.png", w, 27, WARM, FOCUS, bipolar=False)
    for k, q in G.CELLS.items():
        p = G.parts(q)
        pg.knob(k, q, p["knob"], 72, "pointer_small.png", p["window"], 25, WARM, FOCUS)
    for k, q in G.SWITCHES.items():
        n = PP.KEY_WORDS[k].lower()
        sk.asset("key_%s_off.png" % n, off.crop(q))
        sk.asset("key_%s_on.png" % n, lit.crop(q))
        pg.switch(k, q, "key_%s_on.png" % n, "key_%s_off.png" % n)

    # the two button stacks: one picture for all the caps, clear touch areas on top
    st = [G.style_key(i) for i in range(4)] + [G.ALL_KEY]
    box = (min(q[0] for q in st) - 7, st[0][1] - 7, st[4][2] + 7, st[3][3] + 7)
    col = (box[0], box[1], st[0][2] + 7, box[3])
    al = D.grow(G.ALL_KEY, 7)
    sk.asset("style_keys.png", key_stack(off, lit, st[:4], col, [[0], [1], [2], [3], [0, 1, 2, 3]]), 5)
    sk.asset("style_all.png", key_stack(off, lit, st[4:], al, [[], [], [], [], [0]]), 5)
    pg.strip("style keys", "Style", "style_keys.png", col)
    pg.strip("style all", "Style", "style_all.png", al)
    for i in range(4):
        pg.pick("style %d" % i, "Style", i, 5, G.style_touch(i))
    pg.pick("style 4", "Style", 4, 5, G.ALL_TOUCH)
    mt = [G.meter_key(i) for i in range(4)]
    box = (mt[0][0] - 7, mt[0][1] - 7, mt[0][2] + 7, mt[3][3] + 7)
    sk.asset("meter_keys.png", key_stack(off, lit, mt, box, [[0], [1], [2], [3]]), 4)
    pg.strip("meter keys", "Meter", "meter_keys.png", box)
    for i in range(4):
        pg.pick("meter %d" % i, "Meter", i, 4, G.meter_touch(i))

    sk.asset("needle.png", needle_strip(), NEEDLE_N)
    pg.strip("needle", "Needle", "needle.png", G.VU)
    x0, x1 = G.NUM_X
    pg.label("integrated", "Integrated", (x0, 312, x1 - 52, 366), 62, WARM, "left")
    pg.label("short", "Short Term", (x0 + 76, 370, x1, 402), 33, WARM, "right")
    pg.label("peak", "True Peak", (x0 + 76, 410, x1, 442), 33, WARM, "right")
    q = G.MOST_CUT
    pg.label("most cut", "Most Cut", (q[0] + 36, q[1] + 47, q[2] - 36, q[1] + 87), 28, (255, 150, 132))
    loud, cut = hist_strips()
    sk.asset("hist_loud.png", loud, LOUD_N)
    sk.asset("hist_cut.png", cut, CUT_N)
    for i in range(COLUMNS):
        x = G.HIST[0] + i * 9
        pg.strip("loud %d" % i, "History %d" % (i + 1), "hist_loud.png", (x, G.HIST[1] + 52, x + 9, G.HIST[3]))
        pg.strip("cut %d" % i, "Cut %d" % (i + 1), "hist_cut.png", (x, G.HIST[1], x + 9, G.HIST[1] + 48))
    sk.asset("target_line.png", target_strip(), len(TARGETS))
    pg.strip("target line", "Target", "target_line.png", G.HIST)
    for c in range(4):
        pg.column(COLS[c], G.qrect(c))

    if hasattr(bent_spec, "SPEC"):
        add_bent(sk)
    sk.write(a.preview, COLS)


def add_bent(sk):
    board = bent_board.render_page(bent_spec.SPEC).convert("RGB")
    sk.asset("bg_bent.png", board)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        sk.asset(n, im, 127 if n == "knob_bend.png" else 1)
    defs, ch, rects = bent_board.tui_page(bent_spec.SPEC, sk.H)
    sk.defs.update(defs)
    pg = sk.page("BENT", 1, "bg_bent.png")
    pg.ch, pg.rects, pg.cols = list(ch), list(rects), bent_spec.qlink_columns(bent_spec.SPEC)
    pg.render = lambda: bent_board.page_with_widgets(board.convert("RGBA"), bent_spec.SPEC, sk.A, bent_spec.DEMO).convert("RGBA")


if __name__ == "__main__":
    main()
