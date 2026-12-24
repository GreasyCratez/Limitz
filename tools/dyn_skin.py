"""dyn_skin.py - the parts of a skin that Limitz and Otterz share: a page that writes its own TUI entries and its own preview.

THE SAME FILE IN BOTH (the master is Limitz/tools). Every widget is added once, through a Page method; the method writes the
TUI.json entry and remembers how to draw it, so the pictures in docs/skin-preview show what the MPC shows.
A film-strip Image is stretched to its box by the MPC, so bars, zones and lines are stored a few pixels tall.
"""
import json
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(PROJ, "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, hit_button, knob_overlay_data, overlay_component, HIT_IMAGE)
from knob_indent_line import indent_line_strip  # noqa: E402

W, H = 1280, 628
LIVE_FONT = "Titillium Web"
TTF = {"SemiBold": "TitilliumWeb-Bold.ttf", "Bold": "TitilliumWeb-Bold.ttf", "Black": "TitilliumWeb-Black.ttf"}


def argb(c, a=255):
    return "%02x%02x%02x%02x" % (a, c[0], c[1], c[2])


def B(q):
    x0, y0, x1, y1 = q
    return "%d %d %d %d" % (round(x0), round(y0), round(x1 - x0), round(y1 - y0))


def grow(q, n):
    return (q[0] - n, q[1] - n, q[2] + n, q[3] + n)


def strip_of(frames):
    w, h = frames[0].size
    im = Image.new("RGBA", (w, h * len(frames)), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        im.paste(f, (0, i * h))
    return im


class Skin:
    def __init__(self, name, params_json, out, demo):
        with open(params_json, encoding="utf-8") as f:
            ps = json.load(f)["params"]
        self.name, self.out, self.demo = name, out, demo
        self.P = {p["name"]: p["index"] for p in ps}
        self.info = {p["name"]: p for p in ps}
        self.A, self.frames, self.defs, self.pages = {}, {}, {}, []
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        self.asset(HIT_IMAGE, Image.new("RGBA", (64, 48), (0, 0, 0, 0)))

    def H(self, p):
        return "Parameter %d" % self.P[p]

    def asset(self, name, im, n=1):
        if name in self.A:
            return name
        if im.height % n or im.height > 16383:
            sys.exit("skin: %s is %d px tall in %d frames" % (name, im.height, n))
        self.A[name], self.frames[name] = im, n
        im.save(os.path.join(self.out, name), optimize=True)
        return name

    def value(self, p):
        """0..1 of a parameter in the preview"""
        return self.demo[p][0] if p in self.demo else float(self.info[p]["default"])

    def words(self, p):
        if p in self.demo and self.demo[p][1] is not None:
            return self.demo[p][1]
        i = self.info[p]
        if i["kind"] in ("choice", "bool") and i["choices"]:
            return str(i["choices"][int(round(self.value(p) * (len(i["choices"]) - 1)))])
        return i["display"]

    def define(self, name, make):
        if name not in self.defs:
            self.defs[name] = make()
        return name

    def page(self, tab, fkey, bg):
        p = Page(self, tab, fkey, bg)
        self.pages.append(p)
        return p

    def write(self, preview_dir, columns_first):
        """TUI.json, Q-Links.json, the previews; columns_first = Q-Link columns of the first page"""
        for ov, bi in (("knob overlay", False), ("knob overlay bi", True)):
            self.defs[ov] = overlay_component("KnobOverlay", knob_overlay_data(bi), "ff141416")
        repl = [obj(("key", self.H(p)), ("value", [str(c) for c in i["choices"]])) for p, i in self.info.items() if i["kind"] in ("choice", "bool") and i["choices"]]
        tabs = [obj(("version", 1), ("tabName", p.tab), ("fnKeyIndex", p.fkey), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], p.ch, "ff141416", bg_image=p.bg)), ("qlinkBoundsData", p.rects)) for p in self.pages]
        page = obj(("version", 1),
                   ("componentDefinitions", obj(("version", 2), ("importFiles", []), ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in self.defs.items()]))),
                   ("replacementStrings", repl), ("info", obj(("version", 1), ("type", "CompleteDescription"))), ("tabs", tabs))

        def qmap(cols):
            m = {13 + c - 4 * r: self.P[p] for c, ps in enumerate(cols) for r, p in enumerate(ps)}
            return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))
        maps = [obj(("Tab", k + 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(p.cols))) for k, p in enumerate(self.pages)]
        ql = obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))), ("Screen Mode Q-Links", obj(("version", 4), ("map", maps))),
                 ("Program Mode Q-Links", qmap(columns_first)))
        for n, j in (("TUI.json", obj(("pageData", page))), ("Q-Links.json", ql)):
            with open(os.path.join(self.out, n), "w", encoding="utf-8", newline="\n") as f:
                f.write(dump_json(j) + "\n")
        os.makedirs(preview_dir, exist_ok=True)
        for f in os.listdir(preview_dir):
            if f.endswith(".png"):
                os.remove(os.path.join(preview_dir, f))
        for p in self.pages:
            im = p.render()
            im.convert("RGB").save(os.path.join(preview_dir, "%s - %s.png" % (self.name, p.tab)))
            d = ImageDraw.Draw(im)
            for q in p.rects:
                x, y, w, h = map(int, q.split())
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, outline=(232, 60, 60, 255), width=3)
            im.convert("RGB").save(os.path.join(preview_dir, "%s - %s (Q-Links).png" % (self.name, p.tab)))
        px = sum(im.width * im.height * 4 for im in self.A.values()) / 1e6
        disk = sum(os.path.getsize(os.path.join(self.out, n)) for n in os.listdir(self.out)) / 1e6
        on = {q for p in self.pages for c in p.cols for q in c}
        left = [q for q in self.P if q not in on and self.info[q].get("automatable", True) and q not in self.display]
        if left:
            sys.exit("skin: on no Q-Link: %s" % left)
        print("make_skin: %d tabs, %d files, %.1f MB on disk, %.1f MB unpacked" % (len(self.pages), len(os.listdir(self.out)), disk, px))

    display = ()


class Page:
    def __init__(self, sk, tab, fkey, bg):
        self.s, self.tab, self.fkey, self.bg = sk, tab, fkey, bg
        self.ch, self.draw, self.rects, self.cols = [], [], [], []

    def column(self, params, q):
        self.cols.append(params)
        self.rects.append(B(q))

    # ---- pictures
    def strip(self, name, p, image, q, cond=None):
        """a film strip on parameter p, stretched to the box q; cond = (value, count, parameter): only shown at that choice"""
        n = self.s.frames[image]
        self.ch.append(entry(name, "Image", obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", image), ("numFrames", n), ("handleName", "Data")),
                             B(q), "No", "Hide", "Always", remap=[("Data", self.s.H(p))],
                             invalidating=["IndexedEnabling/%d/%d/%s" % (cond[0], cond[1], self.s.H(cond[2]))] if cond else None))

        def go(im):
            if cond and round(self.s.value(cond[2]) * (cond[1] - 1)) != cond[0]:
                return
            a = self.s.A[image]
            h = a.height // n
            k = int(self.s.value(p) * (n - 1) + 0.5)
            f = a.crop((0, k * h, a.width, (k + 1) * h)).resize((int(q[2] - q[0]), int(q[3] - q[1])), Image.BILINEAR)
            im.alpha_composite(f, (int(q[0]), int(q[1])))
        self.draw.append(go)

    def label(self, name, p, q, height, colour, just="horizontallyCentred", style="SemiBold"):
        data = Obj([("version", 1), ("textStyle", obj(("version", 1), ("font", obj(("version", 1), ("name", LIVE_FONT), ("style", style), ("height", float(height)))),
                                                      ("colour", argb(colour)), ("justification", just + " verticallyCentred"), ("case", "Original"))),
                    ("type", "Value"), ("handleName", "Data")])
        self.ch.append(entry(name, "Label", data, B(q), "No", "Show", "Always", remap=[("Data", self.s.H(p))]))
        self.draw.append(lambda im: self._text(im, p, q, height, colour, just))

    def _text(self, im, p, q, height, colour, just):
        f = ImageFont.truetype(os.path.join(HERE, "fonts", TTF["Bold"]), round(height * 0.76))
        t = self.s.words(p)
        w = f.getlength(t)
        i = self.s.info[p]
        for s in ([str(c) for c in i["choices"]] if i["kind"] == "choice" else [t]):
            if f.getlength(s) > q[2] - q[0]:
                print('skin: WARNING: "%s" is too wide for the read-out of %s' % (s, p))
        x = (q[0] + q[2] - w) / 2 if just.startswith("horiz") else q[2] - w if just == "right" else q[0]
        ImageDraw.Draw(im).text((x, (q[1] + q[3]) / 2), t, font=f, fill=colour, anchor="lm")

    # ---- controls
    def knob(self, p, cell, centre, size, image, window, height, colour, focus, bipolar=False, sub=None):
        """a rendered knob: the whole cell takes the touch, the pointer strip turns on top, the value stands in its window"""
        n, (cx, cy) = self.s.frames[image], centre
        rel = lambda q: (q[0] - cell[0], q[1] - cell[1], q[2] - cell[0], q[3] - cell[1])
        ov = "knob overlay bi" if bipolar else "knob overlay"
        kb = (cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2)
        dn = "cell %s %d %d %d %d%s" % (image[:-4], cell[2] - cell[0], cell[3] - cell[1], cx - cell[0], cy - cell[1], " bi" if bipolar else "")

        def make():
            acts = [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", ov), action("Enter Pressed", "Show Overlay", "Data", ov)]
            text = Obj([("version", 1), ("textStyle", obj(("version", 1), ("font", obj(("version", 1), ("name", LIVE_FONT), ("style", "SemiBold"), ("height", float(height)))),
                                                          ("colour", argb(colour)), ("justification", "horizontallyCentred verticallyCentred"), ("case", "Original"))),
                        ("type", "Value"), ("handleName", "Data")])
            return component_definition(acts, [
                entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "10ffffff"), ("outlineColour", argb(focus)), ("backgroundInset", 1.0), ("outlineThickness", 2.0)),
                      "0 0 %d %d" % (cell[2] - cell[0], cell[3] - cell[1]), "No", "Show", "WhenFocussed"),
                entry("knob", "Knob", knob_filmstrip_data(image, n, drag="Vertical"), B(rel(kb)), "No", "Show", "Always"),
                entry("value", "Label", text, B(rel(window)), "No", "Show", "Always")], "00000000")
        self.s.define(dn, make)
        self.ch.append(entry(sub or p, dn, obj(("version", 1), ("handleName", "Data")), B(cell), "Yes", "Show", "Always", remap=[("Data", self.s.H(p))]))

        def go(im):
            a = self.s.A[image]
            h = a.height // n
            k = int(self.s.value(p) * (n - 1) + 0.5)
            im.alpha_composite(a.crop((0, k * h, a.width, (k + 1) * h)), (int(round(kb[0])), int(round(kb[1]))))
        self.draw.append(go)
        self.draw.append(lambda im: self._text(im, p, window, height, colour, "horizontallyCentred"))

    def switch(self, p, q, on, off):
        """one key with its two pictures, exactly the size of q"""
        acts = [action("Mouse Down", "Q-Link", "Data", "")]
        dn = "switch " + on[:-4]
        self.s.define(dn, lambda: component_definition(acts, [entry("key", "Button", button_data(on, off, 1, 1), "0 0 %d %d" % (q[2] - q[0], q[3] - q[1]), "No", "Show", "Always")], "00000000"))
        self.ch.append(entry(p, dn, obj(("version", 1), ("handleName", "Data")), B(q), "Yes", "Show", "Always", remap=[("Data", self.s.H(p))]))
        self.draw.append(lambda im: im.alpha_composite(self.s.A[on if self.s.value(p) >= 0.5 else off].convert("RGBA"), (int(q[0]), int(q[1]))))

    def pick(self, name, p, i, n, q):
        """an invisible key that sets a list to choice i"""
        self.ch.append(hit_button(name, i, n, B(q), remap=[("Data", self.s.H(p))]))

    def drag(self, p, q, way="Horizontal"):
        """an invisible knob over a picture: drag to turn p"""
        self.s.asset("touch.png", Image.new("RGBA", (8, 16), (0, 0, 0, 0)), 2)
        dn = "drag %d %d %s" % (q[2] - q[0], q[3] - q[1], way)
        acts = [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", "knob overlay"), action("Enter Pressed", "Show Overlay", "Data", "knob overlay")]
        self.s.define(dn, lambda: component_definition(acts, [entry("touch", "Knob", knob_filmstrip_data("touch.png", 2, drag=way), "0 0 %d %d" % (q[2] - q[0], q[3] - q[1]), "No", "Show", "Always")], "00000000"))
        self.ch.append(entry(p + " drag", dn, obj(("version", 1), ("handleName", "Data")), B(q), "No", "Show", "Always", remap=[("Data", self.s.H(p))]))

    def render(self):
        im = self.s.A[self.bg].convert("RGBA").copy()
        for go in self.draw:
            go(im)
        return im


def pointer(ptr, size, frames, sweep, cuts):
    """the turning line of a rendered knob; cuts = [(from, to, width, colour)] in knob radii, laid over each other"""
    c = size / 2.0
    out = None
    for a, b, w, col in cuts:
        s = indent_line_strip(size, frames, (c, c + ptr["dy"]), (ptr["rx"], 0), (0, -ptr["ry"]), sweep=sweep, rho=(a, b), width=w, depth=1.0, paint=col)
        out = s if out is None else Image.alpha_composite(out, s)
    return out
