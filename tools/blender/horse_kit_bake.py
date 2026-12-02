"""
Standing horses - atlas (colour x baked AO) + assets/models/extras-horse.glb.
PLAN.md "Street traffic, round 2", T3 stage A. Geometry, rig and clips: horse_kit.py.

Run in Blender after tools/blender/horse_kit.py (same session, or open
assets/models/source/horse_kit.blend as that script left it):
    exec(open(r"<project>/tools/blender/horse_kit_bake.py").read())

Same kit conventions as the people (extras_kit_bake.py), so js/people.js can load it:
  * assets/textures/horse-atlas.jpg, 1024 x 1024, JPEG q88, colour x baked AO, layout (u, v up):
        body (coat, without the head)   u 0.00-0.70, v 0.38-1.00
        head (about 3x the texel density, eyes and nostrils painted)   u 0.70-1.00, v 0.62-1.00
        ears, hooves, mane, forelock, tail   u 0.70-1.00, v 0.42-0.62
        nine flat swatches (one per tack material, for the far meshes' tack)   u 0.70-1.00, v 0.38-0.42
        tack of `buggy` | `wagon` | `saddle`   three columns, v 0.00-0.38
    The coat is painted as a BAY (#6E4026, black points: legs below knees and hocks, muzzle, ear
    tips; black mane and tail). No downloads: every colour is a procedural node recipe.
  * one skinned mesh per outfit, named after it (`buggy`, `wagon`, `saddle`) + far mesh
    `<outfit>_lo` (body: Decimate collapse; tack: the far tack horse_kit.py builds from the same
    paths, flat-coloured from the swatches), ONE material `horse` (no embedded texture), UV "UVMap".
  * point FLOAT attribute `_TINT`: 1 on the body coat (fading to 0 into the black points of the
    legs and on the muzzle), 0 on mane, tail, hooves and all tack.
  * rig `Horse_Rig`: the 32 deform joints only (the 4 IK targets are not exported; the sampled
    clips carry what they did). Clips Idle (8.0 s) and Nosebag (6.0 s), 24 fps.
Prints MESH / CLIP / COAT_LUMA lines and checks the exported file.
"""
import bpy, bmesh, os, math, json, struct
import numpy as np
from mathutils import Vector

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
HORSE_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\horse_kit.py"), encoding="utf-8").read())
HORSE_LIB_ONLY = False

OUT_DIR = globals().get("HORSE_OUT_DIR")              # None = the live paths


def out_path(rel):
    return os.path.join(OUT_DIR, os.path.basename(rel)) if OUT_DIR else os.path.join(ROOT, rel)


ATLAS_PATH = out_path(r"assets\textures\horse-atlas.jpg")
GLB_PATH = out_path(r"assets\models\extras-horse.glb")
SIZE = 1024
BAKE = 2048                                           # baked at 2x, box-filtered down
LO_BODY_MIN = 600                                     # far mesh: the body gets what the far tack leaves of 1,200
NEAR_MAX, LO_MAX = 5000, 1200
RECTS = {"body": (0.0, 0.38, 0.70, 1.0), "head": (0.70, 0.62, 1.0, 1.0), "parts": (0.70, 0.42, 1.0, 0.62),
         "buggy": (0.0, 0.0, 1 / 3, 0.38), "wagon": (1 / 3, 0.0, 2 / 3, 0.38), "saddle": (2 / 3, 0.0, 1.0, 0.38)}
BODY_PARTS = ("coat", "hooves", "ears", "mane", "tail")
COAT_HEX = "6E4026"
TACK_HEX = {"SRC_HARNESS": "17130F", "SRC_SADDLE": "5A3520", "SRC_NICKEL": "A9A9A4", "SRC_BRASS": "B08D3C",
            "SRC_CANVAS": "B7A98A", "SRC_IRON": "2E2D2B", "SRC_ROPE": "BBA070", "SRC_FELT": "7A6A55",
            "SRC_FLAP": "764A2C"}


def swatch_rect(m):
    """(u0, v0, u1, v1) of a tack material's flat swatch."""
    i = MATS.index(m)
    w = 0.30 / len(MATS)
    return 0.70 + i * w, 0.38, 0.70 + (i + 1) * w, 0.42


def srgb_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hexlin(h):
    return tuple(srgb_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (1.0,)


def select_only(objs, active):
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    deselect_all()
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = active


def tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


# ----------------------------------------------------------------------------------------------
# 1. source materials (object space = rest pose, metres)
# ----------------------------------------------------------------------------------------------
class G:
    """Small node-graph helper."""

    def __init__(self, mat):
        self.mat = mat
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.out = self.nt.nodes.new("ShaderNodeOutputMaterial")
        self.bsdf = self.nt.nodes.new("ShaderNodeBsdfPrincipled")
        self.bsdf.inputs["Roughness"].default_value = 0.8
        self.nt.links.new(self.bsdf.outputs[0], self.out.inputs[0])
        self._geo = None

    def link(self, a, b):
        self.nt.links.new(a, b)

    def _in(self, sock, v):
        if hasattr(v, "is_linked") or hasattr(v, "links"):
            self.link(v, sock)
        else:
            sock.default_value = v

    def pos(self):
        if self._geo is None:
            self._geo = self.nt.nodes.new("ShaderNodeNewGeometry")
        return self._geo.outputs["Position"]

    def nrm(self):
        self.pos()
        return self._geo.outputs["Normal"]

    def xyz(self, v=None):
        s = self.nt.nodes.new("ShaderNodeSeparateXYZ")
        self.link(v or self.pos(), s.inputs[0])
        return s.outputs[0], s.outputs[1], s.outputs[2]

    def m(self, op, a, b=0.0, c=0.0):
        n = self.nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for sock, v in zip(n.inputs, (a, b, c)):
            self._in(sock, v)
        return n.outputs[0]

    def maprange(self, v, a, b, c=0.0, d=1.0, smooth=True):
        n = self.nt.nodes.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        n.clamp = True
        self._in(n.inputs["Value"], v)
        if smooth and a > b:                   # SMOOTHSTEP needs from-min < from-max
            a, b, c, d = b, a, d, c
        for k, x in (("From Min", a), ("From Max", b), ("To Min", c), ("To Max", d)):
            n.inputs[k].default_value = x
        return n.outputs["Result"]

    def dist(self, p, scale=(1, 1, 1)):
        """Distance of the shading point to p (optionally in a squashed space)."""
        v = self.pos()
        if scale != (1, 1, 1):
            n = self.nt.nodes.new("ShaderNodeVectorMath"); n.operation = "MULTIPLY"
            self.link(v, n.inputs[0]); n.inputs[1].default_value = scale
            v = n.outputs[0]
            p = tuple(a * b for a, b in zip(p, scale))
        n = self.nt.nodes.new("ShaderNodeVectorMath"); n.operation = "DISTANCE"
        self.link(v, n.inputs[0]); n.inputs[1].default_value = tuple(p)
        return n.outputs["Value"]

    def along(self, origin, direction):
        """Signed distance along a direction from an origin."""
        n = self.nt.nodes.new("ShaderNodeVectorMath"); n.operation = "SUBTRACT"
        self.link(self.pos(), n.inputs[0]); n.inputs[1].default_value = tuple(origin)
        d = self.nt.nodes.new("ShaderNodeVectorMath"); d.operation = "DOT_PRODUCT"
        self.link(n.outputs[0], d.inputs[0]); d.inputs[1].default_value = tuple(direction)
        return d.outputs["Value"]

    def noise(self, scale=(10, 10, 10), detail=2.0, rough=0.5):
        mp = self.nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = scale
        self.link(self.pos(), mp.inputs["Vector"])
        n = self.nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 1.0
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        self.link(mp.outputs[0], n.inputs["Vector"])
        return n.outputs["Fac"] if "Fac" in n.outputs else n.outputs[0]

    def rgb(self, col):
        n = self.nt.nodes.new("ShaderNodeRGB")
        n.outputs[0].default_value = col
        return n.outputs[0]

    def mix(self, fac, a, b, mode="MIX"):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = mode
        n.clamp_factor = True
        self._in(n.inputs[0], fac)
        self._in(n.inputs[6], a)
        self._in(n.inputs[7], b)
        return n.outputs[2]

    def base(self, col):
        self._in(self.bsdf.inputs["Base Color"], col)


def mat(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def flat(name, hx, amount=0.12, scale=(60, 60, 60), other=None):
    g = G(mat(name))
    n = g.maprange(g.noise(scale, 3.0), 0.3, 0.7, 0.0, amount)
    c = hexlin(hx)
    dark = other and hexlin(other) or tuple(x * 0.55 for x in c[:3]) + (1.0,)
    g.base(g.mix(n, g.rgb(c), g.rgb(dark)))
    return g


def build_source_materials():
    sc = bpy.context.scene
    d, up, L = head_frame()
    # --- coat: bay with black points -------------------------------------------------------
    g = G(mat("SRC_COAT"))
    x, y, z = g.xyz()
    nx, ny, nz = g.xyz(g.nrm())
    base = g.rgb(hexlin(COAT_HEX))
    mott = g.maprange(g.noise((6, 6, 6), 3.0), 0.3, 0.7, 0.0, 1.0)
    c = g.mix(g.m("MULTIPLY", mott, 0.38), base, g.rgb(hexlin("4E2A1B")))
    fine = g.maprange(g.noise((90, 90, 30), 2.0), 0.35, 0.65, 0.0, 0.10)
    c = g.mix(fine, c, g.rgb(hexlin("8A5636")))
    # a little lighter under the belly and inside the flanks, darker along the top line
    under = g.m("MULTIPLY", g.maprange(nz, -0.2, -0.9, 0.0, 1.0), g.maprange(z, 0.75, 1.0, 0.0, 1.0))
    c = g.mix(g.m("MULTIPLY", under, 0.30), c, g.rgb(hexlin("8C5C3A")))
    # the shoulder, the flank and the quarters a shade deeper (reads as muscle at a distance)
    for cen, rad in (((0.0, -0.52, 1.12), 0.26), ((0.0, 0.62, 1.12), 0.30), ((0.0, 0.34, 1.02), 0.16)):
        dm = g.dist(cen, (0.0, 1.0, 1.0))
        c = g.mix(g.maprange(dm, rad * 0.55, rad, 0.0, 0.16), c, g.rgb(hexlin("8A5636")))
    top = g.m("MULTIPLY", g.maprange(nz, 0.75, 1.0, 0.0, 1.0), g.maprange(z, 1.35, 1.5, 0.0, 1.0))
    c = g.mix(g.m("MULTIPLY", top, 0.35), c, g.rgb(hexlin("4A2A1A")))
    # black points: legs from above the knees and hocks down (ragged upper edge)
    edge = g.m("ADD", z, g.m("MULTIPLY", g.m("SUBTRACT", g.noise((14, 14, 5), 2.0), 0.5), 0.10))
    legs = g.maprange(edge, 0.44, 0.66, 1.0, 0.0)
    c = g.mix(legs, c, g.rgb(hexlin("17110E")))
    # muzzle, around the eyes
    t = g.along(HEAD_A, d)
    muz = g.maprange(t, 0.66 * L, 0.90 * L, 0.0, 0.85)
    c = g.mix(muz, c, g.rgb(hexlin("1E1512")))
    for key in ("horse_eye_L", "horse_eye_R"):
        e = tuple(sc[key])
        de = g.dist(e)
        c = g.mix(g.maprange(de, 0.030, 0.060, 0.55, 0.0), c, g.rgb(hexlin("2A1A12")))
        c = g.mix(g.maprange(de, 0.019, 0.024, 1.0, 0.0), c, g.rgb(hexlin("070504")))
        s = 1 if e[0] > 0 else -1
        hl = tuple(Vector(e) + up * 0.007 + d * (-0.004) + Vector((s * 0.004, 0, 0)))
        c = g.mix(g.maprange(g.dist(hl), 0.0035, 0.0065, 0.8, 0.0), c, g.rgb(hexlin("C8C8C0")))
    for key in ("horse_nostril_L", "horse_nostril_R"):
        e = tuple(sc[key])
        c = g.mix(g.maprange(g.dist(e), 0.012, 0.022, 0.95, 0.0), c, g.rgb(hexlin("060404")))
    g.base(c)
    # --- ears: coat colour, dark tips and rims -------------------------------------------------
    g = G(mat("SRC_EAR"))
    x, y, z = g.xyz()
    b0, ax = ear_base(1)
    tip = g.maprange(z, b0.z + 0.07, b0.z + 0.15, 0.0, 0.9)
    g.base(g.mix(tip, g.rgb(hexlin("5E3622")), g.rgb(hexlin("17110E"))))
    # --- mane, forelock and tail: black with a few brown strands -----------------------------
    g = G(mat("SRC_HAIR"))
    st = g.maprange(g.noise((260, 120, 6), 3.0), 0.40, 0.62, 0.0, 1.0)
    c = g.mix(g.m("MULTIPLY", st, 0.55), g.rgb(hexlin("120E0C")), g.rgb(hexlin("33241A")))
    st2 = g.maprange(g.noise((700, 300, 10), 2.0), 0.55, 0.68, 0.0, 0.5)
    g.base(g.mix(st2, c, g.rgb(hexlin("4A382A"))))
    # --- hooves ----------------------------------------------------------------------------------
    g = G(mat("SRC_HOOF"))
    x, y, z = g.xyz()
    st = g.maprange(g.noise((120, 120, 6), 3.0), 0.35, 0.65, 0.0, 0.5)
    c = g.mix(st, g.rgb(hexlin("2E2823")), g.rgb(hexlin("4A4037")))
    c = g.mix(g.maprange(z, 0.070, 0.086, 0.0, 0.8), c, g.rgb(hexlin("17110E")))       # coronet hair
    c = g.mix(g.maprange(z, 0.004, 0.030, 0.55, 0.0), c, g.rgb(hexlin("6A6052")))       # road dust
    g.base(c)
    # --- tack --------------------------------------------------------------------------------------
    g = flat("SRC_HARNESS", TACK_HEX["SRC_HARNESS"], 0.35, (45, 45, 45), "2B2420")
    g = flat("SRC_NICKEL", TACK_HEX["SRC_NICKEL"], 0.30, (200, 200, 200), "6E6E6A")
    g = flat("SRC_BRASS", TACK_HEX["SRC_BRASS"], 0.30, (200, 200, 200), "6E5520")
    g = flat("SRC_IRON", TACK_HEX["SRC_IRON"], 0.45, (70, 70, 70), "4A3A30")
    g = flat("SRC_FELT", TACK_HEX["SRC_FELT"], 0.30, (150, 150, 150), "5A4C3C")
    g = flat("SRC_FLAP", TACK_HEX["SRC_FLAP"], 0.35, (30, 30, 30), "5C381F")
    # saddle leather: worn darker and polished on the seat, lighter on the flaps
    g = G(mat("SRC_SADDLE"))
    nx, ny, nz = g.xyz(g.nrm())
    wear = g.maprange(g.noise((30, 30, 30), 3.0), 0.3, 0.7, 0.0, 0.40)
    c = g.mix(wear, g.rgb(hexlin(TACK_HEX["SRC_SADDLE"])), g.rgb(hexlin("3B2114")))
    g.base(g.mix(g.maprange(nz, 0.55, 0.9, 0.0, 0.6), c, g.rgb(hexlin("2E190F"))))
    g = G(mat("SRC_CANVAS"))
    weave = g.maprange(g.noise((600, 600, 600), 1.0), 0.4, 0.6, 0.0, 0.18)
    stain = g.maprange(g.noise((18, 18, 18), 3.0), 0.45, 0.75, 0.0, 0.40)
    c = g.mix(weave, g.rgb(hexlin("B7A98A")), g.rgb(hexlin("8E8068")))
    g.base(g.mix(stain, c, g.rgb(hexlin("7A6A52"))))
    g = G(mat("SRC_ROPE"))
    tw = g.maprange(g.noise((300, 300, 300), 1.0), 0.4, 0.6, 0.0, 0.45)
    g.base(g.mix(tw, g.rgb(hexlin("BBA070")), g.rgb(hexlin("8A7248"))))


def assign_body_materials():
    table = {"coat": "SRC_COAT", "hooves": "SRC_HOOF", "ears": "SRC_EAR", "mane": "SRC_HAIR", "tail": "SRC_HAIR"}
    for part, m in table.items():
        ob = bpy.data.objects["PART_body_" + part]
        ob.data.materials.clear()
        ob.data.materials.append(bpy.data.materials[m])


# ----------------------------------------------------------------------------------------------
# 2. atlas UVs
# ----------------------------------------------------------------------------------------------
def head_faces(ob):
    """Face indices of the coat that belong to the head (their own, denser block)."""
    d, up, L = head_frame()
    out = set()
    for p in ob.data.polygons:
        c = p.center
        t = (c - HEAD_A).dot(d) / L
        r = (c - (HEAD_A + d * (t * L))).length
        if -0.03 < t < 1.1 and r < 0.21 and (c - HEAD_A).dot(up) > -0.19:
            out.add(p.index)
    return out


def unwrap_group(ob, faces, angle=62.0, margin=0.012):
    """Smart-project + pack the given faces of ob (None = all) into 0..1."""
    if faces is not None:
        # a subset: unwrap a temporary mesh made of just those faces (selecting part of a mesh
        # for smart_project leaves the rest overlapping it), then copy the UVs back loop by loop
        order = sorted(faces)
        me = bpy.data.meshes.new("TMP_unwrap")
        me.from_pydata([v.co[:] for v in ob.data.vertices], [], [tuple(ob.data.polygons[i].vertices) for i in order])
        me.uv_layers.new(name="UVMap")
        tmp = bpy.data.objects.new("TMP_unwrap", me)
        coll(C_BODY).objects.link(tmp)
        unwrap_group(tmp, None, angle, margin)
        src = tmp.data.uv_layers["UVMap"].data
        dst = ob.data.uv_layers["UVMap"].data
        for k, i in enumerate(order):
            for la, lb in zip(tmp.data.polygons[k].loop_indices, ob.data.polygons[i].loop_indices):
                dst[lb].uv = src[la].uv
        bpy.data.objects.remove(tmp)
        bpy.data.meshes.remove(me)
        return
    select_only([ob], ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.reveal()
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def fit_rect(entries, rect, pad=6):
    """entries: [(object, face set or None, relative texel scale)] -> packed together into rect.
    Each entry is already unwrapped into 0..1 at a common texel density per entry; here the
    entries are laid out in shelves by area."""
    u0, v0, u1, v1 = rect
    W, H = (u1 - u0) * SIZE - 2 * pad, (v1 - v0) * SIZE - 2 * pad
    boxes = []
    for ob, faces, scale in entries:
        uv = ob.data.uv_layers["UVMap"].data
        loops = [li for p in ob.data.polygons if faces is None or p.index in faces for li in p.loop_indices]
        co = np.array([uv[li].uv[:] for li in loops])
        mn, mx = co.min(0), co.max(0)
        # world area of the faces / uv area -> metres per uv unit
        area3 = sum(p.area for p in ob.data.polygons if faces is None or p.index in faces)
        area_uv = 0.0
        for p in ob.data.polygons:
            if faces is None or p.index in faces:
                pts = [Vector(uv[li].uv) for li in p.loop_indices]
                for k in range(1, len(pts) - 1):
                    area_uv += abs((pts[k] - pts[0]).cross(pts[k + 1] - pts[0])) / 2
        m_per_uv = math.sqrt(area3 / max(area_uv, 1e-9))
        size = (mx - mn) * m_per_uv * scale                   # box size in "metres x scale"
        boxes.append(dict(ob=ob, loops=loops, co=co, mn=mn, size=size, k=m_per_uv * scale))
    # shelf packing in box units, then one scale for the whole rect (binary search on the scale)
    order = sorted(range(len(boxes)), key=lambda i: -boxes[i]["size"][1])

    def layout(s):
        x = y = rowh = 0.0
        pos = {}
        for i in order:
            w, h = boxes[i]["size"] * s + pad
            if w > W:
                return None
            if x + w > W:
                x, y, rowh = 0.0, y + rowh, 0.0
            pos[i] = (x, y)
            x += w
            rowh = max(rowh, h)
        return pos if y + rowh <= H else None
    lo, hi = 1.0, 1e5
    for _ in range(50):
        mid = (lo + hi) / 2
        if layout(mid):
            lo = mid
        else:
            hi = mid
    pos = layout(lo)
    for i, b in enumerate(boxes):
        uv = b["ob"].data.uv_layers["UVMap"].data
        px = (b["co"] - b["mn"]) * b["k"] * lo
        px[:, 0] += pos[i][0] + pad + u0 * SIZE
        px[:, 1] += pos[i][1] + pad + v0 * SIZE
        for li, q in zip(b["loops"], px):
            uv[li].uv = (q[0] / SIZE, q[1] / SIZE)
    return lo                                                 # pixels per (metre x scale)


def make_atlas_uvs():
    obs = {p: bpy.data.objects["PART_body_" + p] for p in BODY_PARTS}
    tack = {o: bpy.data.objects["PART_%s_tack" % o] for o in OUTFITS}
    for ob in list(obs.values()) + list(tack.values()):
        while ob.data.uv_layers:
            ob.data.uv_layers.remove(ob.data.uv_layers[0])
        ob.data.uv_layers.new(name="UVMap")
    coat = obs["coat"]
    hf = head_faces(coat)
    rest = {p.index for p in coat.data.polygons} - hf
    unwrap_group(coat, rest)
    unwrap_group(coat, hf)
    for p in ("hooves", "ears", "mane", "tail"):
        unwrap_group(obs[p], None)
    for o in OUTFITS:
        unwrap_group(tack[o], None, angle=50.0, margin=0.02)
    d = {}
    d["body"] = fit_rect([(coat, rest, 1.0)], RECTS["body"])
    d["head"] = fit_rect([(coat, hf, 1.0)], RECTS["head"])
    d["parts"] = fit_rect([(obs["hooves"], None, 1.2), (obs["ears"], None, 1.6), (obs["mane"], None, 1.0),
                           (obs["tail"], None, 1.0)], RECTS["parts"])
    for o in OUTFITS:
        d[o] = fit_rect([(tack[o], None, 1.0)], RECTS[o])
    print("ATLAS texel density px/m", {k: round(v) for k, v in d.items()})


# ----------------------------------------------------------------------------------------------
# 3. bakes (rest pose)
# ----------------------------------------------------------------------------------------------
def new_image(name, col, noncolor=False):
    im = bpy.data.images.get(name)
    if im:
        bpy.data.images.remove(im)
    im = bpy.data.images.new(name, BAKE, BAKE, alpha=False, float_buffer=True)
    im.generated_color = col
    if noncolor:
        im.colorspace_settings.name = "Non-Color"
    return im


def set_target(mats, img):
    for m in mats:
        nt = m.node_tree
        n = nt.nodes.get("BAKE_TARGET") or nt.nodes.new("ShaderNodeTexImage")
        n.name = "BAKE_TARGET"
        n.image = img
        for x in nt.nodes:
            x.select = False
        n.select = True
        nt.nodes.active = n


def drop_targets(mats):
    for m in mats:
        n = m.node_tree.nodes.get("BAKE_TARGET")
        if n:
            m.node_tree.nodes.remove(n)


def bake_all():
    sc = bpy.context.scene
    try:
        sc.render.engine = "CYCLES"
    except TypeError as e:
        print("engine", e)
    sc.cycles.device = "GPU"
    sc.cycles.samples = 32
    arm = bpy.data.objects[RIG]
    arm.data.pose_position = "REST"
    body = [bpy.data.objects["PART_body_" + p] for p in BODY_PARTS]
    tack = {o: bpy.data.objects["PART_%s_tack" % o] for o in OUTFITS}
    allp = body + list(tack.values())
    for c in bpy.data.collections:
        c.hide_render = not (c.name == C_BODY or c.name in ["Horse_" + o for o in OUTFITS])
        if not c.hide_render:
            c.hide_viewport = False
    for o in bpy.data.objects:
        o.hide_render = o not in allp
    mats = sorted({m for ob in allp for m in ob.data.materials if m}, key=lambda m: m.name)
    col = new_image("HORSE_colour", (0, 0, 0, 1))
    set_target(mats, col)
    sc.render.bake.target = "IMAGE_TEXTURES"
    sc.render.bake.margin = 0
    select_only(allp, allp[0])
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=False, use_clear=True, margin=0)
    # AO: the body alone, then each tack with the body under it
    ao = new_image("HORSE_ao", (0, 0, 0, 1), noncolor=True)
    set_target(mats, ao)
    if sc.world is None:
        sc.world = bpy.data.worlds.new("World")
    sc.world.light_settings.distance = 0.6
    sc.cycles.samples = 96
    for t in tack.values():
        t.hide_render = True
    select_only(body, body[0])
    bpy.ops.object.bake(type="AO", use_selected_to_active=False, use_clear=True, margin=0)
    for o, t in tack.items():
        for t2 in tack.values():
            t2.hide_render = t2 is not t
        select_only([t], t)
        bpy.ops.object.bake(type="AO", use_selected_to_active=False, use_clear=False, margin=0)
    for o in allp:
        o.hide_render = False
    drop_targets(mats)
    arm.data.pose_position = "POSE"
    return col, ao


def coverage_mask():
    """Texels covered by a UV triangle of any part (rasterised with numpy at bake resolution)."""
    mask = np.zeros((BAKE, BAKE), bool)
    obs = [bpy.data.objects["PART_body_" + p] for p in BODY_PARTS] + [bpy.data.objects["PART_%s_tack" % o] for o in OUTFITS]
    for ob in obs:
        uv = ob.data.uv_layers["UVMap"].data
        for p in ob.data.polygons:
            pts = np.array([uv[li].uv[:] for li in p.loop_indices]) * BAKE
            for k in range(1, len(pts) - 1):
                a, b, c = pts[0], pts[k], pts[k + 1]
                x0, x1 = int(max(0, math.floor(min(a[0], b[0], c[0])))), int(min(BAKE - 1, math.ceil(max(a[0], b[0], c[0]))))
                y0, y1 = int(max(0, math.floor(min(a[1], b[1], c[1])))), int(min(BAKE - 1, math.ceil(max(a[1], b[1], c[1]))))
                if x1 < x0 or y1 < y0:
                    continue
                xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(den) < 1e-12:
                    continue
                w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
                w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
                w2 = 1 - w0 - w1
                e = -0.6 / max(1.0, math.sqrt(abs(den)))
                mask[y0:y1 + 1, x0:x1 + 1] |= (w0 >= e) & (w1 >= e) & (w2 >= e)
    return mask


def compose(col, ao):
    c = np.empty(BAKE * BAKE * 4, np.float32); col.pixels.foreach_get(c); c = c.reshape(BAKE, BAKE, 4)[..., :3]
    a = np.empty(BAKE * BAKE * 4, np.float32); ao.pixels.foreach_get(a); a = a.reshape(BAKE, BAKE, 4)[..., 0]
    valid = coverage_mask() & (c.max(-1) > 1e-5)
    shade = 0.24 + 0.76 * np.clip(a, 0, 1) ** 1.1
    img = c * shade[..., None]
    # 2x2 box filter of the valid texels
    f = BAKE // SIZE
    v4 = valid.reshape(SIZE, f, SIZE, f).astype(np.float32)
    s4 = (img * valid[..., None]).reshape(SIZE, f, SIZE, f, 3)
    cnt = v4.sum((1, 3))
    small = s4.sum((1, 3)) / np.maximum(cnt, 1)[..., None]
    filled = cnt > 0
    for _ in range(64):                                   # grow the islands into the gaps
        if filled.all():
            break
        acc = np.zeros_like(small); n = np.zeros(filled.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            fm = np.roll(filled, (dy, dx), axis=(0, 1))
            acc += np.roll(small, (dy, dx), axis=(0, 1)) * fm[..., None]
            n += fm
        grow = (~filled) & (n > 0)
        small[grow] = acc[grow] / n[grow][:, None]
        filled |= grow
    small[~filled] = small[filled].mean(0)
    for m in MATS:                                        # flat swatches for the far tack
        u0, v0, u1, v1 = swatch_rect(m)
        small[int(v0 * SIZE):int(v1 * SIZE), int(u0 * SIZE):int(u1 * SIZE)] = np.array(hexlin(TACK_HEX[m])[:3]) * 0.8
    # coat luminance (linear) inside the body block, for the scene's tint gains
    u0, v0, u1, v1 = RECTS["body"]
    blk = small[int(v0 * SIZE):int(v1 * SIZE), int(u0 * SIZE):int(u1 * SIZE)]
    bm = (cnt > 0)[int(v0 * SIZE):int(v1 * SIZE), int(u0 * SIZE):int(u1 * SIZE)]
    lum = (blk[bm] @ np.array([0.2126, 0.7152, 0.0722]))
    print("COAT_LUMA linear: median %.4f, 90th percentile %.4f (flat #%s = %.4f)"
          % (np.median(lum), np.percentile(lum, 90), COAT_HEX,
             float(np.dot(hexlin(COAT_HEX)[:3], [0.2126, 0.7152, 0.0722]))))
    rgba = np.ones((SIZE, SIZE, 4), np.float32)
    lin = np.clip(small, 0, 1)                            # the file is sRGB-encoded
    rgba[..., :3] = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    for nm in ("HORSE_atlas_tmp", "horse-atlas"):
        im = bpy.data.images.get(nm)
        if im:
            bpy.data.images.remove(im)
    im = bpy.data.images.new("HORSE_atlas_tmp", SIZE, SIZE, alpha=False)
    im.pixels.foreach_set(rgba.ravel())
    im.filepath_raw = ATLAS_PATH
    im.file_format = "JPEG"
    try:
        im.save(filepath=ATLAS_PATH, quality=88)
    except TypeError:
        bpy.context.scene.render.image_settings.quality = 88
        im.save()
    bpy.data.images.remove(im)
    im2 = bpy.data.images.load(ATLAS_PATH, check_existing=False)
    im2.name = "horse-atlas"
    for nm in ("HORSE_colour", "HORSE_ao"):
        bpy.data.images.remove(bpy.data.images[nm])
    print("ATLAS", ATLAS_PATH, os.path.getsize(ATLAS_PATH), "bytes", tuple(im2.size))
    return im2


# ----------------------------------------------------------------------------------------------
# 4. one mesh per outfit, far meshes, export
# ----------------------------------------------------------------------------------------------
def final_material(atlas):
    m = mat("horse")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = atlas
    u = nt.nodes.new("ShaderNodeUVMap"); u.uv_map = "UVMap"
    nt.links.new(u.outputs[0], t.inputs["Vector"])
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Roughness"].default_value = 0.7
    b.inputs["Metallic"].default_value = 0.0
    m.use_backface_culling = False            # straps, mane and saddle skirts are open shells
    return m


def tint_values(part, ob):
    """T3: 1 on the body coat only; 0 on points, mane, tail, hooves and tack."""
    n = len(ob.data.vertices)
    if part == "ears":
        b0, ax = ear_base(1)
        return np.array([1.0 if v.co.z < b0.z + 0.09 else 0.0 for v in ob.data.vertices], np.float32)
    if part != "coat":
        return np.zeros(n, np.float32)
    d, up, L = head_frame()
    out = np.empty(n, np.float32)
    for i, v in enumerate(ob.data.vertices):
        # 0 only where the paint is fully black (below the ragged edge of the leg points): a
        # tinted horse then has no band of bay between its coat and its black legs. The dark
        # muzzle stays in the mask (it is dark in the atlas, so it stays dark in any coat).
        out[i] = min(1.0, max(0.0, (v.co.z - 0.33) / 0.07))
    return out


def copy_part(src, name, cname):
    old = bpy.data.objects.get(name)
    if old:
        me0 = old.data
        bpy.data.objects.remove(old)
        if me0.users == 0:
            bpy.data.meshes.remove(me0)
    ob = src.copy()
    ob.data = src.data.copy()
    ob.name = ob.data.name = name
    coll(cname).objects.link(ob)
    for c in list(ob.users_collection):
        if c.name != cname:
            c.objects.unlink(ob)
    return ob


def sharpen(ob, deg):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0) < math.radians(deg)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(ob.data); bm.free()


def decimate_to(ob, max_tris):
    n0 = tris(ob)
    target = max_tris
    for _ in range(8):
        work = ob.data.copy()
        m = ob.modifiers.new("LO", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = min(1.0, target / n0)
        m.use_collapse_triangulate = True
        select_only([ob], ob)
        while ob.modifiers[0] != m:
            bpy.ops.object.modifier_move_up(modifier=m.name)
        bpy.ops.object.modifier_apply(modifier=m.name)
        if tris(ob) <= max_tris:
            bpy.data.meshes.remove(work)
            break
        old = ob.data
        ob.data = work
        bpy.data.meshes.remove(old)
        target -= 10
    ob.data.validate()
    return ob


def join_parts(parts, name):
    select_only(parts, parts[0])
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    return ob


def finish_mesh(ob, material):
    ob.data.materials.clear()
    ob.data.materials.append(material)
    for p in ob.data.polygons:
        p.material_index = 0
    select_only([ob], ob)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    a = ob.data.attributes.get("_TINT")
    v = np.empty(len(ob.data.vertices), np.float32); a.data.foreach_get("value", v)
    a.data.foreach_set("value", np.clip(v, 0, 1))
    arm = bpy.data.objects[RIG]
    ob.parent = arm
    m = ob.modifiers.get("Armature") or ob.modifiers.new("Armature", "ARMATURE")
    m.object = arm
    ob["outfit"] = ob.name
    return ob


def build_outfits(atlas):
    material = final_material(atlas)
    arm = bpy.data.objects[RIG]
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    # tint attribute on every source part
    for part in BODY_PARTS:
        ob = bpy.data.objects["PART_body_" + part]
        a = ob.data.attributes.get("_TINT") or ob.data.attributes.new("_TINT", "FLOAT", "POINT")
        a.data.foreach_set("value", tint_values(part, ob))
    for o in OUTFITS:
        ob = bpy.data.objects["PART_%s_tack" % o]
        a = ob.data.attributes.get("_TINT") or ob.data.attributes.new("_TINT", "FLOAT", "POINT")
        a.data.foreach_set("value", np.zeros(len(ob.data.vertices), np.float32))
    out = []
    for o in OUTFITS:
        out += build_outfit(o, material)
    drive_uvs()
    out += build_outfit("drive", material)
    arm.data.pose_position = "POSE"
    report_outfits(out)
    # the source parts stay in the file (hidden) so the bake can be re-run
    for o in bpy.data.objects:
        if o.name.startswith("PART_"):
            o.hide_render = True
            o.hide_set(True)
    return out


def drive_uvs():
    """Outfit `drive` (stage C) has no atlas column of its own: its tack is the buggy's without
    the tie weight and with longer reins, face for face in the same order (horse_kit.outfit_buggy),
    so it takes the buggy tack's atlas UVs loop by loop."""
    src, dst = bpy.data.objects["PART_buggy_tack"], bpy.data.objects["PART_drive_tack"]
    while dst.data.uv_layers:
        dst.data.uv_layers.remove(dst.data.uv_layers[0])
    uvd = dst.data.uv_layers.new(name="UVMap").data
    uvs = src.data.uv_layers["UVMap"].data
    n = len(dst.data.polygons)
    same = n <= len(src.data.polygons) and all(
        dst.data.polygons[i].loop_total == src.data.polygons[i].loop_total
        and dst.data.polygons[i].material_index == src.data.polygons[i].material_index for i in range(n))
    if same:
        nl = sum(p.loop_total for p in dst.data.polygons)
        buf = np.empty(len(uvs) * 2, np.float32); uvs.foreach_get("uv", buf)
        uvd.foreach_set("uv", buf[:nl * 2])
    else:                                   # should not happen: fall back to the flat swatches
        for p in dst.data.polygons:
            u0, v0, u1, v1 = swatch_rect(dst.data.materials[p.material_index].name)
            for li in p.loop_indices:
                uvd[li].uv = ((u0 + u1) / 2, (v0 + v1) / 2)
    a = dst.data.attributes.get("_TINT") or dst.data.attributes.new("_TINT", "FLOAT", "POINT")
    a.data.foreach_set("value", np.zeros(len(dst.data.vertices), np.float32))
    print("DRIVE tack UVs:", "copied from the buggy tack (%d faces)" % n if same else "FACES DIFFER, flat swatches used")


def build_outfit(o, material):
    """Near and far mesh of one outfit from its source parts. Returns [near, lo]."""
    out = []
    if True:
        cname = "Horse_" + o
        for nm in (o, o + "_lo"):
            old = bpy.data.objects.get(nm)
            if old:
                bpy.data.objects.remove(old)
            for me in [m for m in bpy.data.meshes if m.name.split(".")[0] == nm and m.users == 0]:
                bpy.data.meshes.remove(me)
        # near mesh
        bp = [copy_part(bpy.data.objects["PART_body_" + p], "TMP_%s_%s" % (o, p), cname) for p in BODY_PARTS]
        tk = copy_part(bpy.data.objects["PART_%s_tack" % o], "TMP_%s_tack" % o, cname)
        for b in bp:
            sharpen(b, 75 if b.name.endswith("hooves") else 180)
        sharpen(tk, 42)
        near = finish_mesh(join_parts(bp + [tk], o), material)
        # far mesh: body and tack collapsed separately (the thin straps would eat the whole budget)
        bp = [copy_part(bpy.data.objects["PART_body_" + p], "TMP_%s_%s" % (o, p), cname) for p in BODY_PARTS]
        lt = copy_part(bpy.data.objects["PART_%s_tacklo" % o], "TMP_%s_tacklo" % o, cname)
        while lt.data.uv_layers:
            lt.data.uv_layers.remove(lt.data.uv_layers[0])
        uvl = lt.data.uv_layers.new(name="UVMap").data
        for p in lt.data.polygons:
            u0, v0, u1, v1 = swatch_rect(lt.data.materials[p.material_index].name)
            for li in p.loop_indices:
                uvl[li].uv = ((u0 + u1) / 2, (v0 + v1) / 2)
        a = lt.data.attributes.get("_TINT") or lt.data.attributes.new("_TINT", "FLOAT", "POINT")
        a.data.foreach_set("value", np.zeros(len(lt.data.vertices), np.float32))
        lb = decimate_to(join_parts(bp, "TMP_lo_body"), max(LO_BODY_MIN, LO_MAX - 4 - tris(lt)))
        sharpen(lb, 180); sharpen(lt, 50)
        lo = finish_mesh(join_parts([lb, lt], o + "_lo"), material)
        a = lo.data.attributes["_TINT"]
        v = np.empty(len(lo.data.vertices), np.float32); a.data.foreach_get("value", v)
        a.data.foreach_set("value", (v > 0.5).astype(np.float32))
        out += [near, lo]
    return out


def report_outfits(out):
    for ob in out:
        a = ob.data.attributes["_TINT"]
        v = np.empty(len(ob.data.vertices), np.float32); a.data.foreach_get("value", v)
        lim = LO_MAX if ob.name.endswith("_lo") else NEAR_MAX
        print("MESH", ob.name, "tris", tris(ob), "(limit %d)" % lim, "verts", len(ob.data.vertices), "tint verts", int((v > 0.5).sum()),
              "OVER BUDGET" if tris(ob) > lim else "")


def export(arm, meshes):
    ad = arm.animation_data
    ad.action = None
    for tr in ad.nla_tracks:
        tr.mute = False
    reset_pose(arm)
    arm.hide_set(False)
    select_only([arm] + meshes, arm)
    fmt = [i.identifier for i in bpy.ops.export_scene.gltf.get_rna_type().properties["export_image_format"].enum_items]
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_texcoords=True, export_normals=True, export_tangents=False, export_attributes=True,
        export_vertex_color="NONE", export_materials="EXPORT",
        export_image_format="NONE" if "NONE" in fmt else "JPEG",
        export_skins=True, export_influence_nb=4, export_def_bones=True, export_leaf_bone=False,
        export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
        export_frame_step=1, export_optimize_animation_size=True, export_anim_slide_to_zero=True,
        export_morph=False, export_rest_position_armature=True)
    for tr in ad.nla_tracks:
        tr.mute = True
    arm.hide_set(True)
    print("GLB", GLB_PATH, os.path.getsize(GLB_PATH), "bytes; image format", "NONE" if "NONE" in fmt else "JPEG(!)")


def check_glb(path=None):
    """Parse the exported file: nodes, meshes, clips, attributes, size."""
    path = path or GLB_PATH
    with open(path, "rb") as f:
        data = f.read()
    jl = struct.unpack_from("<I", data, 12)[0]
    j = json.loads(data[20:20 + jl])
    acc = j["accessors"]
    print("GLB CHECK", os.path.basename(path), len(data), "bytes;", "images", len(j.get("images", [])), "materials",
          [m["name"] for m in j.get("materials", [])])
    for n in j["nodes"]:
        if "mesh" in n:
            me = j["meshes"][n["mesh"]]
            t = sum(acc[p["indices"]]["count"] // 3 for p in me["primitives"])
            attrs = sorted(me["primitives"][0]["attributes"])
            print("  mesh node %-10s tris %5d prims %d skin %s attrs %s" % (n["name"], t, len(me["primitives"]), "skin" in n, attrs))
    for s in j.get("skins", []):
        print("  skin joints", len(s["joints"]), [j["nodes"][i]["name"] for i in s["joints"]])
    for a in j.get("animations", []):
        tmax = max(acc[s["input"]]["max"][0] for s in a["samplers"])
        tmin = min(acc[s["input"]]["min"][0] for s in a["samplers"])
        print("  clip %-8s %.3f .. %.3f s, channels %d" % (a["name"], tmin, tmax, len(a["channels"])))
    return j


def run():
    for c in bpy.data.collections:
        c.hide_viewport = False
    for o in bpy.data.objects:
        if o.name.startswith("PART_"):
            o.hide_set(False)
    build_source_materials()
    assign_body_materials()
    make_atlas_uvs()
    col, ao = bake_all()
    atlas = compose(col, ao)
    meshes = build_outfits(atlas)
    arm = bpy.data.objects[RIG]
    export(arm, meshes)
    check_glb()
    coll(C_WORK).hide_viewport = True
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


def stage_c():
    """Stage C without a re-bake: builds only `drive` / `drive_lo` from the parts horse_kit.stage_c()
    made (atlas, material and the six stage-A meshes are not touched) and exports all eight meshes
    with the clips Idle, Nosebag, Trot."""
    arm = bpy.data.objects[RIG]
    for c in bpy.data.collections:
        c.hide_viewport = c.name == C_WORK
    for o in bpy.data.objects:
        if o.name.startswith("PART_"):
            o.hide_set(False)
    ad = arm.animation_data
    ad.action = None
    reset_pose(arm)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    drive_uvs()
    out = build_outfit("drive", bpy.data.materials["horse"])
    arm.data.pose_position = "POSE"
    report_outfits(out)
    for o in bpy.data.objects:
        if o.name.startswith("PART_"):
            o.hide_render = True
            o.hide_set(True)
    meshes = [bpy.data.objects[n] for o in OUTFITS + ("drive",) for n in (o, o + "_lo")]
    for ob in meshes:
        ob.hide_set(False)
    export(arm, meshes)
    check_glb()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("HORSE_BAKE_LIB_ONLY"):
    with win_ctx():
        run()
