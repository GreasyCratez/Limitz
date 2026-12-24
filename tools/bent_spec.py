"""bent_spec.py - Limitz's BENT page: the limiter's amplifier card after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Limitz's board).

A FET peak limiter as we imagine it: the input transformer (T1), the FET that turns the signal down (Q1), the preamp (U1),
the detector (U2) with its time constants (C9, R7), the output pair (Q5, Q6) and the meter driver (U3). The bends:
  STAIRS  the control voltage through a coarse ladder       -> the gain moves in steps
  PUMP    a fat cap across the timing                       -> the whole mix breathes
  HOWL    the output wired back to the input                -> it rings on its own when it lets go
  RUST    an old contact in the signal                      -> crackle that rides on the limiting
  WANDER  a loose ground on the ceiling's reference         -> the ceiling drifts
  HUM     the mains side of the transformer                 -> hum that gets louder as the limiter works
  FET     three transistors to choose from: Q1 / HOT / BLOWN
  BEND    the toggle that switches all of it in (down = the stock limiter)
Cinnamon solder mask, a ceiling fan in the copper (it is a ceiling), REV GC-117.

Q-Links in COLUMNS: left Stairs, Pump, Howl, Rust; right Wander, Hum, FET, BEND. The two-column layout, the mask and the
fan are registered here at import, so bent_board.py stays byte-identical to the family's master.
"""

import math

import bent_board as bb

# ---- Limitz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("cinnamon", dict(sub=(44, 32, 18), pour=(88, 66, 38), hi=(104, 80, 48), hi2=(130, 104, 66),
                                   hatch=(122, 96, 60), panel=(29, 21, 12), line=(244, 234, 214), dim=(226, 212, 186),
                                   edge=(24, 17, 9), bevel=(122, 96, 60)))

_mascot_mask = bb.mascot_mask


def _fan_mask(kind, x, y, s=1.0):
    """A ceiling fan: rod, motor, five blades, a lamp and its pull chain."""
    if kind != "ceiling fan":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        (ax, ay) = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    # the rod and its ceiling rose
    poly([(84, 0), (156, 0), (142, 18), (98, 18)])
    poly([(114, 14), (126, 14), (126, 92), (114, 92)])
    # the motor
    ell(120, 112, 44, 26)
    ell(120, 128, 30, 18)
    ell(120, 112, 30, 5, 0)
    # five blades seen from below, on their irons
    for k in range(5):
        a = math.radians(-90 + 72 * k + 14)
        ca, sa = math.cos(a), math.sin(a) * 0.42
        px, py = -math.sin(a), math.cos(a) * 0.42
        cx, cy = 120, 120
        r0, r1, w0, w1 = 50, 156, 11, 21
        poly([(cx + ca * 34 + px * 4, cy + sa * 34 + py * 4), (cx + ca * r0 + px * 4, cy + sa * r0 + py * 4),
              (cx + ca * r0 - px * 4, cy + sa * r0 - py * 4), (cx + ca * 34 - px * 4, cy + sa * 34 - py * 4)])
        poly([(cx + ca * r0 + px * w0, cy + sa * r0 + py * w0), (cx + ca * r1 + px * w1, cy + sa * r1 + py * w1),
              (cx + ca * (r1 + 9), cy + sa * (r1 + 9)),
              (cx + ca * r1 - px * w1, cy + sa * r1 - py * w1), (cx + ca * r0 - px * w0, cy + sa * r0 - py * w0)])
    # the lamp and its pull chain
    ell(120, 150, 24, 17)
    ell(120, 146, 24, 3, 0)
    for k in range(7):
        ell(134, 172 + k * 9, 2.4, 2.4)
    ell(134, 240, 6, 9)
    # the draught
    for q in (((-40, 176), (-20, 190), (6, 196), (30, 194)), ((214, 196), (240, 196), (264, 188), (282, 174)), ((40, 226), (62, 236), (84, 238), (104, 234))):
        extras.append((bb.bezier(*[T(*p) for p in q], 30), 2.0))
    return m, extras, dots


bb.mascot_mask = _fan_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
T1 = (440, 108)          # input transformer (HUM)
Q1 = (596, 104)          # the FET (its three choices)
U1 = (760, 104)          # preamp
JQ = (846, 300)          # FET selector pads
U2 = (520, 300)          # the detector (STAIRS)
C9 = (420, 440)          # timing cap (PUMP)
U3 = (640, 452)          # output stage (HOWL)
M1 = (840, 452)          # meter header
REF = (850, 196)         # the ceiling's reference (WANDER)


def parts(d, lyr):
    _ = lyr
    bb.silk_rect(d, (T1[0] - 52, T1[1] - 36, T1[0] + 52, T1[1] + 36), r=5)
    bb.film_box(d, T1[0] - 34, T1[1] - 24, 68, 48, "IN 600R")
    bb.silk_text(d, (T1[0] - 50, T1[1] + 42), "T1  LINE IN", 12)
    bb.dip(d, Q1[0], Q1[1], 8, 70, 46, ["FET"], print_size=14)
    bb.silk_text(d, (Q1[0] - 36, Q1[1] - 62), "Q1", 14)
    bb.dip(d, U1[0], U1[1], 14, 140, 54, ["PREAMP"], print_size=14)
    bb.silk_text(d, (U1[0] - 70, U1[1] - 64), "U1", 14)
    bb.trimpot(d, REF[0], REF[1], 26, 150)
    bb.silk_text(d, (REF[0] - 16, REF[1] + 20), "VR1  CEILING", 12)
    bb.led(d, 384, 226, 9, (240, 160, 40))
    bb.silk_text(d, (362, 242), "D1  CUT", 12)
    bb.dip(d, U2[0], U2[1], 16, 150, 56, ["PEAK DET", "2 WAVE"], print_size=14)
    bb.silk_text(d, (U2[0] - 76, U2[1] - 66), "U2", 14)
    for k in range(3):                                      # the FET pads
        bb.silk_rect(d, (JQ[0] - 34 + k * 34 - 12, JQ[1] - 10, JQ[0] - 34 + k * 34 + 12, JQ[1] + 10), r=3)
    bb.silk_text(d, (JQ[0] - 54, JQ[1] + 16), "JP1  Q1 PICK", 12)
    bb.dip(d, U3[0], U3[1], 14, 140, 54, ["OUT", "CLASS A"], print_size=14)
    bb.silk_text(d, (U3[0] - 70, U3[1] - 64), "U3", 14)
    bb.silk_rect(d, (M1[0] - 30, M1[1] - 22, M1[0] + 30, M1[1] + 22), r=6)
    for k in (-16, 0, 16):
        bb.solder_joint(d, M1[0] + k, M1[1], 5.0)
    bb.silk_text(d, (M1[0] - 34, M1[1] + 28), "J3  VU METER", 12)
    bb.electrolytic(d, C9[0], C9[1], 17, "C9 22u")
    bb.film_box(d, 660, 40, 34, 18, "1u0")
    bb.resistor(d, 360, 430, 548)
    bb.silk_text(d, (388, 520), "R7", 13)


def _left(name, k, to):
    return dict(kind="knob", param=name, name=name, pad_dx=LPAD, to=to, path=bb.route_hv(lpad(k), to))


def _right(name, k, to):
    return dict(kind="knob", param=name, name=name, pad_dx=RPAD, to=to, path=bb.route_hv(rpad(k), to))


SPEC = dict(
    mask="cinnamon",
    title="LIMITZ",
    rev="REV GC-117",
    mascot=("ceiling fan", 592, 178, 0.92),
    seed=117,
    top=[_left("Stairs", 0, (U2[0] - 60, U2[1] - 26)), _left("Pump", 1, (C9[0] + 4, C9[1] - 18)),
         _left("Howl", 2, (U3[0] - 60, U3[1] - 26)), _left("Rust", 3, (450, 548))],
    bottom=[_right("Wander", 0, (REF[0] + 12, REF[1] - 8)), dict(kind="knob", param="Hum", name="Hum", pad_dx=RPAD, to=(T1[0] + 52, 134),
                 path=[rpad(1), (800, rpad(1)[1]), (784, rpad(1)[1] - 16), (784, 150), (768, 134), (T1[0] + 52, 134)]),
            dict(kind="seg", param="FET", name="FET", options=["Q1", "Hot", "Blown"]),
            dict(kind="toggle", param="Bend", name="BEND")],
    traces=[
        [(T1[0] + 34, T1[1]), (Q1[0] - 36, Q1[1])],                                   # line in -> the FET
        [(Q1[0] + 36, Q1[1]), (U1[0] - 70, U1[1])],                                   # FET -> preamp
        [(U1[0], U1[1] + 28), (U2[0] + 60, U2[1] - 28)],                              # side chain
        [(U2[0] - 20, U2[1] - 28), (Q1[0] - 20, Q1[1] + 24)],                         # control voltage back to the gate
        [(U2[0] + 76, U2[1]), (JQ[0] - 50, JQ[1])],
        [(U2[0], U2[1] + 28), (U3[0] - 40, U3[1] - 28)],
        [(U3[0] + 70, U3[1]), (M1[0] - 30, M1[1])],                                   # meter
    ],
    parts=parts,
    tape=[(372, 484, 70, 20, -8, 117)],
    wires=[
        ((U3[0] + 60, U3[1] + 28), (780, 540), (800, 220), (U1[0] + 60, U1[1] + 28), (226, 60, 60)),               # HOWL
        ((C9[0] - 8, C9[1] - 14), (372, 380), (400, 330), (U2[0] - 60, U2[1] + 28), (240, 200, 40)),               # PUMP
        ((REF[0] - 12, REF[1] - 6), (780, 200), (740, 240), (U2[0] + 70, U2[1] - 28), (60, 160, 236)),             # WANDER
    ],
    leads=[((U2[0] - 40, U2[1] + 28), (U2[0] + 50, U2[1] + 28), 20, 160, (220, 40, 40), 50)],                      # STAIRS
    glue=[(C9[0], C9[1], 34, 20)],
    kapton=[(U3[0] + 40, U3[1] + 38, 60, 14, -6, 21)],
    sticker=(880, 360),
    notes=[
        (372, 184, "mains side = HUM", 18, -3),
        (372, 378, "coarse ladder = STAIRS", 18, 2),
        (640, 150, "3 of them. pick one", 18, -3),
        (690, 508, "out into in = HOWL", 17, 2),
        (500, 540, "bigger cap = PUMP", 18, 2),
        (850, 40, "not my fan", 20, 3),
        (850, 574, "over it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(356, 296)],
    tag=(860, 410),
    legend=(522, 572),
)

PRODUCT = "Limitz"
TABS = ["LIMIT", "BENT"]
ACTIVE = 1
DEMO = {"Stairs": (0.4, "40 %"), "Pump": (0.6, "60 %"), "Howl": (0.0, "Off"), "Rust": (0.2, "20 %"),
        "Wander": (0.35, "35 %"), "Hum": (0.0, "Off"), "FET": (1, ""), "Bend": (1, "")}
