"""panel_geom.py - where everything sits on Limitz's page, in final screen pixels (1280 x 628). The painter, the Blender bake
and the skin all read this one file. Two rack units, one page:

    ear | INPUT    | CEILING | ATTACK  | STYLE: 4 buttons + ALL | VU meter    | METER: 4 buttons | ear      (the limiter)
        |          |         | RELEASE |                        | name        |                  |
    ----+----------+---------+---------+---------------------------------------------------------+----
    ear | Clip     | Output  | Link    |  loudness glass: numbers, 16 s of history                | ear      (the meter unit)
        | Heat     | Match   | Auto    |                                                          |
        | Bass Safe| Hear Cut| (cut)   |  Target      ZERO                                        |
    Q-Link   1          2         3                              4            (columns, top to bottom, across both units)
"""
W, H = 1280, 628
SWEEP = 270.0
UNIT1, UNIT2 = (4, 4, 1276, 262), (4, 268, 1276, 624)
EARS = [(28, 36), (28, 230), (1252, 36), (1252, 230), (28, 302), (28, 590), (1252, 302), (1252, 590)]
COLS = [(56, 244), (248, 436), (440, 612), (616, 1228)]          # x range of the four Q-Link columns
BIG_R, SMALL_R = 66, 29
BIG = {"Input": (150, 126), "Ceiling": (342, 126)}
BIG_WIN = {k: (x - 52, 214, x + 52, 248) for k, (x, _y) in BIG.items()}
BIG_CELL = {"Input": (58, 8, 242, 254), "Ceiling": (250, 8, 434, 254)}

TOP_ROW = (10, 134)                                               # Attack, Release
LOW_ROW = (276, 390, 504)
CELL_H = 112


def cell(c, y):
    return (COLS[c][0], y, COLS[c][1], y + CELL_H)


CELLS = {                                                         # knob left, name and glass right
    "Attack": cell(2, TOP_ROW[0]), "Release": cell(2, TOP_ROW[1]),
    "Clip": cell(0, LOW_ROW[0]), "Heat": cell(0, LOW_ROW[1]), "Bass Safe": cell(0, LOW_ROW[2]),
    "Output": cell(1, LOW_ROW[0]), "Link": cell(2, LOW_ROW[0]),
    "Target": (622, LOW_ROW[2], 860, LOW_ROW[2] + CELL_H),
}
SWITCHES = {                                                      # one wide key: caption above, the key below
    "Match": cell(1, LOW_ROW[1]), "Hear Cut": cell(1, LOW_ROW[2]), "Auto Release": cell(2, LOW_ROW[1]),
    "Zero": (872, LOW_ROW[2], 1052, LOW_ROW[2] + CELL_H),
}
MOST_CUT = cell(2, LOW_ROW[2])


def parts(q):
    x0, y0, x1, _ = q
    return dict(knob=(x0 + 44, y0 + 60), name=(x0 + 85, y0 + 30), window=(x0 + 86, y0 + 47, x1 - 8, y0 + 87))


def key_rect(q):
    x0, y0, x1, _ = q
    return (x0 + 16, y0 + 44, x1 - 16, y0 + 94)


ROW4 = [36, 87, 138, 189]                                         # the two button stacks
PITCH4 = 51


def style_key(i):
    return (640, ROW4[i] + 7, 690, ROW4[i] + 43)


def style_touch(i):
    return (630, ROW4[i], 774, ROW4[i] + PITCH4)


ALL_KEY = (799, 118, 847, 160)
ALL_TOUCH = (786, 82, 860, 178)


def meter_key(i):
    return (1118, ROW4[i] + 7, 1160, ROW4[i] + 43)


def meter_touch(i):
    return (1110, ROW4[i], 1228, ROW4[i] + PITCH4)


VU = (868, 20, 1098, 168)                                         # the cream face
VU_PIVOT = (983, 214)
VU_R = (150, 158)                                                 # scale arc radius; the needle is a little shorter
VU_SPAN = 46.0                                                    # degrees either side of upright

GLASS = (632, 284, 1216, 496)
NUM_X = (644, 812)                                                # the numbers' column
HIST = (846, 298, 1206, 484)                                      # 40 columns of 9 px: loudness stands, the cut hangs


def qrect(c):
    x0, x1 = COLS[c]
    return (x0 - 2, 6, x1 + 2, 622)
