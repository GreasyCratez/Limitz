"""dyn_plates.py - bakes the panel of Limitz or Otterz in Blender 5.x (Cycles) from build/chassis/scene.json.

    python tools/panel_paint.py                       the print and the list of parts
    blender -b -P tools/dyn_plates.py -- [--draft]    writes tools/chassis/<page>.png, <page>_lit.png, pointer.json, scene.json

THE SAME FILE IN LIMITZ AND Otterz (the master is Limitz/tools). It knows parts, not plugins: slabs, knobs, windows, keys,
screws, a meter, oil. Orthographic camera tilted 15 degrees (the route of Strataz and the Lab set): rectangles stay
rectangles, so painter, bake and skin share one set of screen coordinates.
"""
import json
import math
import shutil
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
PRINTS = TOOLS.parent / "build" / "chassis"
OUT = TOOLS / "chassis"
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
W, H, PPU = 1280, 628, 100.0
T = math.radians(15.0)
ST, CT = math.sin(T), math.cos(T)
Z = 0.42


def wx(px):
    return (px - W / 2.0) / PPU


def wy(py, z):
    return ((H / 2.0 - py) / PPU - z * ST) / CT


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c[:3])


def setup_scene(look):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 40 if DRAFT else 192
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            if any(dev.type == backend for dev in prefs.devices):
                for dev in prefs.devices:
                    dev.use = dev.type == backend
                scene.cycles.device = "GPU"
                break
        except (TypeError, RuntimeError):
            continue
    scene.render.resolution_x, scene.render.resolution_y = W, H
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = "RGB"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*look.get("sky", (0.18, 0.17, 0.19)), 1)
    bg.inputs[1].default_value = look.get("sky_power", 0.55)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = look.get("exposure", 0.42)
    return scene


class Stuff:
    """named materials, made when first used"""

    def __init__(self):
        self.m = {}

    def make(self, name, color, metal=0.0, rough=0.4, coat=0.0, spec=None, aniso=0.0, bump=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        p = nt.nodes["Principled BSDF"]
        p.inputs["Base Color"].default_value = (*color, 1)
        p.inputs["Metallic"].default_value = metal
        p.inputs["Roughness"].default_value = rough
        if coat:
            p.inputs["Coat Weight"].default_value = coat
            p.inputs["Coat Roughness"].default_value = 0.08
        if spec is not None:
            p.inputs["Specular IOR Level"].default_value = spec
        if aniso:                                                 # spun metal: the grain runs round the knob
            p.inputs["Anisotropic"].default_value = aniso
            t = nt.nodes.new("ShaderNodeTangent")
            t.direction_type, t.axis = "RADIAL", "Z"
            nt.links.new(t.outputs["Tangent"], p.inputs["Tangent"])
        if bump:
            noise = nt.nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = bump[0]
            b = nt.nodes.new("ShaderNodeBump")
            b.inputs["Strength"].default_value = bump[1]
            b.inputs["Distance"].default_value = 0.01
            nt.links.new(noise.outputs["Fac"], b.inputs["Height"])
            nt.links.new(b.outputs["Normal"], p.inputs["Normal"])
        return m

    LIB = dict(
        black=dict(color=(0.013, 0.012, 0.015), rough=0.36, coat=0.25),
        cap=dict(color=(0.012, 0.011, 0.014), rough=0.46, spec=0.35),
        spun=dict(color=(0.60, 0.60, 0.61), metal=0.35, rough=0.45, spec=0.3),
        satin=dict(color=(0.74, 0.75, 0.77), metal=0.0, rough=0.50, spec=0.25),
        ivory=dict(color=(0.80, 0.80, 0.80), rough=0.34, coat=0.3),
        collar=dict(color=(0.62, 0.60, 0.57), metal=1.0, rough=0.30),
        bezel=dict(color=(0.016, 0.015, 0.016), rough=0.42, coat=0.15),
        rim=dict(color=(0.007, 0.006, 0.008), rough=0.28, coat=0.4),
        slot=dict(color=(0.002, 0.002, 0.003), rough=0.8),
        glass=dict(color=(0.006, 0.006, 0.006), rough=0.45, spec=0.08),
        steel=dict(color=(0.60, 0.58, 0.54), metal=1.0, rough=0.34),
        base=dict(color=(0.010, 0.009, 0.012), rough=0.6),
        oil=dict(color=(0.006, 0.004, 0.003), rough=0.055, coat=1.0, spec=0.7),
        key=dict(color=(0.022, 0.021, 0.024), rough=0.40, coat=0.12),
        frame=dict(color=(0.050, 0.053, 0.060), rough=0.50, spec=0.25, bump=(260.0, 0.05)),
    )

    def __getitem__(self, name):
        if name not in self.m:
            self.m[name] = self.make(name, **self.LIB[name])
            if name in ("spun", "satin"):
                self.lathe_marks(self.m[name], 0.10 if name == "spun" else 0.30)
        return self.m[name]

    @staticmethod
    def lathe_marks(m, dark):
        """turned metal: light fans out from the middle in two pairs of wedges, over fine rings"""
        nt = m.node_tree
        co = nt.nodes.new("ShaderNodeTexCoord")
        g = nt.nodes.new("ShaderNodeTexGradient")
        g.gradient_type = "RADIAL"
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        e = ramp.color_ramp.elements
        e[0].position, e[0].color = 0.0, (dark, dark, dark * 1.02, 1)
        e[1].position, e[1].color = 1.0, (dark, dark, dark * 1.02, 1)
        for pos, v in ((0.04, 0.13), (0.16, 0.42), (0.26, 0.15), (0.38, dark), (0.54, 0.20), (0.66, 0.55), (0.77, 0.20), (0.90, dark)):
            q = ramp.color_ramp.elements.new(pos)
            v = max(v, dark)
            q.color = (v, v, v * 1.01, 1)
        rings = nt.nodes.new("ShaderNodeTexWave")
        rings.wave_type, rings.rings_direction = "RINGS", "Z"
        rings.inputs["Scale"].default_value = 26.0
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs["Factor"].default_value = 0.16
        nt.links.new(co.outputs["Object"], g.inputs["Vector"])
        nt.links.new(co.outputs["Object"], rings.inputs["Vector"])
        nt.links.new(g.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], mul.inputs["A"])
        nt.links.new(rings.outputs["Color"], mul.inputs["B"])
        nt.links.new(mul.outputs["Result"], nt.nodes["Principled BSDF"].inputs["Base Color"])

    def projected(self, picture, q, z, side=None, emit=0.0, **kw):
        """a picture laid flat on whatever carries it: q = its rectangle on the screen at height z"""
        x0, y0, x1, y1 = q
        w, h = x1 - x0, y1 - y0
        m = self.make("Print " + picture, **{**dict(color=(0.5, 0.5, 0.5), rough=0.6, spec=0.15), **kw})
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (PPU / w, PPU * CT / h, 1)
        mp.inputs["Location"].default_value = ((W / 2.0 - x0) / w, 1.0 - (H / 2.0 - y0) / h + z * ST * PPU / h, 0)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(PRINTS / picture))
        tex.extension, tex.interpolation = "EXTEND", "Cubic"
        nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
        out = tex.outputs["Color"]
        if side is not None:                                       # the picture on top, a plain colour down the sides
            sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            top = nt.nodes.new("ShaderNodeMapRange")
            top.inputs["From Min"].default_value, top.inputs["From Max"].default_value = 0.55, 0.90
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.inputs["A"].default_value = (*srgb(side), 1)
            nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
            nt.links.new(sep.outputs["Z"], top.inputs["Value"])
            nt.links.new(top.outputs["Result"], mix.inputs["Factor"])
            nt.links.new(out, mix.inputs["B"])
            out = mix.outputs["Result"]
        nt.links.new(out, bsdf.inputs["Base Color"])
        if emit:
            nt.links.new(out, bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = emit
        return m


def finish(o, name, mat, bevel=0.0, segments=4):
    o.name = name
    o.data.materials.append(mat)
    if bevel:
        mod = o.modifiers.new("Rolled edge", "BEVEL")
        mod.width, mod.segments = bevel, segments
        o.modifiers.new("Machined normals", "WEIGHTED_NORMAL").keep_sharp = True
    return o


def slab(name, q, z1, h, mat, bevel=0.03, segments=4):
    x0, y0, x1, y1 = q
    ya, yb = wy(y0, z1), wy(y1, z1)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(wx((x0 + x1) / 2.0), (ya + yb) / 2.0, z1 - h / 2.0))
    o = bpy.context.object
    o.dimensions = ((x1 - x0) / PPU, ya - yb, h)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def lathe(name, x, y, z0, profile, mat, flutes=0, depth=0.0, seg=200):
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            g = (0.5 - 0.5 * math.cos(flutes * a)) ** 1.6 if flutes else 0.0
            r = rf * (1.0 - depth * kw * g)
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    bm.faces.new(loops[-1])
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = len(f.vertices) == 4
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


# ---- knobs: each returns (height of the plane its pointer lies on, in units)
def knob_studio(M, x, y, R):
    """the big studio knob: a wide black skirt with deep flutes, a spun aluminium cap set into it"""
    h = 0.34 * R + 0.14
    lathe("Skirt", x, y, Z, [(0, 0.99 * R, 0), (0.03, R, 0), (0.10 * h, R, 0), (0.20 * h, 0.955 * R, 0), (0.26 * h, 0.93 * R, 0)], M["black"])
    lathe("Grip", x, y, Z, [(0.22 * h, 0.90 * R, 1), (0.30 * h, 0.90 * R, 1), (0.88 * h, 0.80 * R, 1), (0.96 * h, 0.775 * R, 0.6), (1.0 * h, 0.735 * R, 0)],
          M["black"], flutes=26, depth=0.075, seg=520)
    lathe("Cap rim", x, y, Z, [(0.99 * h, 0.66 * R, 0), (1.05 * h, 0.655 * R, 0), (1.075 * h, 0.63 * R, 0), (1.075 * h, 0.605 * R, 0), (0.90 * h, 0.60 * R, 0)], M["collar"])
    lathe("Cap", x, y, Z, [(1.05 * h, 0.61 * R, 0), (1.062 * h, 0.60 * R, 0), (1.055 * h, 0.30 * R, 0), (1.05 * h, 0.01 * R, 0)], M["spun"])
    return 1.0 * h


def knob_satin(M, x, y, R):
    """a pale satin knob: soft dome edge, shallow dish, black foot ring"""
    h = 0.52 * R + 0.10
    lathe("Foot", x, y, Z, [(0, 1.0 * R, 0), (0.05 * h, 1.0 * R, 0), (0.10 * h, 0.95 * R, 0)], M["bezel"])
    lathe("Body", x, y, Z, [(0.06 * h, 0.92 * R, 0), (0.12 * h, 0.93 * R, 0), (0.72 * h, 0.86 * R, 0), (0.86 * h, 0.835 * R, 0), (0.95 * h, 0.79 * R, 0), (1.0 * h, 0.72 * R, 0), (0.80 * h, 0.71 * R, 0)],
          M["ivory"], flutes=44, depth=0.018, seg=360)
    lathe("Dish", x, y, Z, [(0.995 * h, 0.725 * R, 0), (1.0 * h, 0.71 * R, 0), (0.975 * h, 0.50 * R, 0), (0.965 * h, 0.02 * R, 0)], M["satin"])
    return 1.0 * h


KNOBS = dict(studio=knob_studio, satin=knob_satin)


def screw(M, px, py, r):
    x, y = wx(px), wy(py, Z)
    lathe("Screw", x, y, Z, [(0, r, 0), (0.02, r, 0), (0.05, 0.86 * r, 0), (0.06, 0.6 * r, 0), (0.06, 0.01, 0)], M["steel"], seg=64)
    for a in (0.5, 0.5 + math.pi / 2):                             # a cross head, a little turned
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, Z + 0.062), rotation=(0, 0, a))
        o = bpy.context.object
        o.dimensions = (1.15 * r, 0.24 * r, 0.02)
        o.data.materials.append(M["slot"])


def oil(M, blobs, z, res=0.035):
    """thick black oil: metaballs along a list of (x, y, radius px[, height factor])"""
    mb = bpy.data.metaballs.new("Oil")
    mb.resolution = mb.render_resolution = res if not DRAFT else res * 1.6
    mb.threshold = 0.35
    ob = bpy.data.objects.new("Oil", mb)
    bpy.context.scene.collection.objects.link(ob)
    for b in blobs:
        e = mb.elements.new(type="ELLIPSOID")
        r = b[2] / PPU
        f = b[3] if len(b) > 3 else 0.55
        e.co = (wx(b[0]), wy(b[1], z), z)
        e.radius = 1.0
        e.size_x, e.size_y, e.size_z = r * 1.95, r * 1.95, r * f * 1.95
        e.stiffness = 2.0
    mb.materials.append(M["oil"])


def area(loc, power, color, size, height, aim=(0, 0, 0.3)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    o = bpy.context.object
    o.rotation_euler = (Vector(aim) - o.location).to_track_quat("-Z", "Y").to_euler()
    o.data.energy, o.data.color = power, color
    o.data.shape = "RECTANGLE"
    o.data.size, o.data.size_y = size, height


def build(page, look, lit, target):
    setup_scene(look)
    M, pointers = Stuff(), {}
    slab("Behind", (-120, -120, W + 120, H + 160), 0.05, 0.4, M["base"], 0)
    for p in page["parts"]:
        k, q = p["kind"], p.get("q")
        if k == "print":                                           # a plate with the page's print on it
            m = M.projected(p["picture"], (0, 0, W, H), p.get("z", Z), side=p["side"], bump=(260.0, 0.05), **p.get("mat", {}))
            slab("Plate", q, p.get("z", Z), p.get("h", 0.30), m, p.get("bevel", 0.03), 4)
        elif k == "slab":
            slab(p.get("name", "Slab"), q, p["z"], p["h"], M[p["mat"]], p.get("bevel", 0.03))
        elif k == "hole":                                          # a dark slot through the plate
            slab("Hole", q, Z + 0.004, 0.02, M["slot"], 0)
        elif k == "knob":
            R = p["r"] / PPU
            zp = KNOBS[p["style"]](M, wx(p["x"]), wy(p["y"], Z), R)
            pointers[p["style"] + "_%d" % p["r"]] = dict(dy=round(-zp * ST * PPU, 2), rx=round(R * PPU, 2), ry=round(R * CT * PPU, 2))
        elif k in ("window", "glass"):
            x0, y0, x1, y1 = q
            b = 4 if k == "window" else 7
            slab("Well", (x0 - 2, y0 - 2, x1 + 2, y1 + 2), Z + 0.004, 0.02, M["slot"], 0)
            if p.get("picture"):
                m = M.projected(p["picture"], q, Z + 0.012, emit=p.get("emit", 0.0), rough=0.55, spec=0.05)
            else:
                m = M["glass"]
            slab("Pane", q, Z + 0.012, 0.02, m, 0)
            for a in ((x0 - b, y0 - b, x1 + b, y0), (x0 - b, y1, x1 + b, y1 + b), (x0 - b, y0 - b, x0, y1 + b), (x1, y0 - b, x1 + b, y1 + b)):
                slab("Rim", a, Z + (0.045 if k == "window" else 0.075), 0.10, M["rim" if k == "window" else "bezel"], 0.014, 3)
        elif k == "key":                                           # lit = pressed in; its lamp slit glows
            x0, y0, x1, y1 = q
            slab("Key well", (x0 - 4, y0 - 4, x1 + 4, y1 + 4), Z + 0.006, 0.02, M["slot"], 0)
            zt = Z + (0.055 if lit else 0.17)
            side = p.get("side", (40, 39, 42))
            m = M.projected(p["lit" if lit else "picture"], q, zt, side=side, emit=0.5 if lit else 0.0, rough=0.42, spec=0.25, coat=0.10)
            slab("Key", q, zt, 0.16, m, p.get("bevel", 0.03), 5)
        elif k == "screw":
            screw(M, p["x"], p["y"], p["r"] / PPU)
        elif k == "oil":
            oil(M, p["blobs"], Z + p.get("up", 0.0))
    for a in look["lights"]:
        area(*a)
    bpy.ops.object.camera_add(location=(0, -ST * 40, CT * 40), rotation=(T, 0, 0))
    cam = bpy.context.object
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", W / PPU, 500
    bpy.context.scene.camera = cam
    bpy.context.scene.render.filepath = str(target)
    bpy.ops.render.render(write_still=True)
    return pointers


OUT.mkdir(parents=True, exist_ok=True)
spec = json.loads((PRINTS / "scene.json").read_text(encoding="utf-8"))
ptr = {}
only = [a[7:] for a in ARGS if a.startswith("--page=")]
for pg in spec["pages"]:
    if only and pg["name"] not in only:
        continue
    print("Rendering", pg["name"], flush=True)
    ptr.update(build(pg, spec["look"], False, OUT / (pg["name"] + ".png")))
    if any(q["kind"] == "key" for q in pg["parts"]):
        build(pg, spec["look"], True, OUT / (pg["name"] + "_lit.png"))
if not only:
    (OUT / "pointer.json").write_text(json.dumps(ptr, indent=1, sort_keys=True) + "\n")
    shutil.copyfile(PRINTS / "scene.json", OUT / "scene.json")
