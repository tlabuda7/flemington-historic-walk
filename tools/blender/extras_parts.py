"""
People, round 3, stage B (PLAN.md "People, round 3", P4 V3/V4): PARTS KITS - geometry.

Run inside Blender (MPFB 2.0.18 enabled, MakeHuman CC0 system assets loaded), one kit at a time,
in the order man, woman, boy (woman and boy share one faces block of the atlas):
    1st execute:  PARTS_KIT = "man"      # or "woman", "boy"
                  exec(open(r"<project>/tools/blender/extras_parts.py").read()); open_kit()
    2nd execute:  PARTS_KIT = "man"
                  exec(open(r"<project>/tools/blender/extras_parts.py").read()); run()
                  exec(open(r"<project>/tools/blender/extras_parts_bake.py").read()); run_bake()
    (two executes: Blender's context is stale right after a file load)
then OUTSIDE Blender `python tools/blender/extras_parts_merge.py <kit>` (adds the parts to the kit
GLB of before stage B without touching its meshes, skeleton or clips; writes the two atlases into
assets/models/source/extras-parts-work/), check, then `... extras_parts_merge.py --install <kit>`.
Previews: tools/blender/extras_parts_preview.py (same session, after the merge): preview_all().

It opens the finished kit file (assets/models/source/extras-kit[-woman|-boy].blend, the state
after the kit's own bake script) and never saves it: everything is saved to
assets/models/source/extras-parts-<kit>.blend. Order of a full rebuild: the three kit scripts
(man, woman, boy), then this script + bake + merge per kit (man, woman, boy).

What it makes (collection Parts_<kit>; every part is a skinned mesh on the kit's own rig):
  * `head_<H>` : H1 / W1 / B1 = today's head cut out of the joined outfit (same vertices, UVs,
    weights). The other heads are the SAME topology moved by MakeHuman macro + detail targets
    (a second MakeHuman body is made with other sliders; the difference between the two bodies
    is carried over to the decimated head through its closest points on the base body). The
    skull above the hat line, the scalp under the hair and the neck inside the collar do not
    move, so every hat, every hair part and every collar of the kit fits every head.
  * `hair_*`  : re-cut from today's outfits (bare and under-hat trims) + new balding / bun parts;
    UVs re-projected into the neutral hair swatch (slot 4 tints it).
  * `hat_*`   : re-cut from today's outfits (same vertices and UVs) + the new hats.
  * `moust_*` : moustache decals (today's, and the old man's walrus).
  * `<part>_lo` for every part (cut out of today's far meshes, or decimated).
  * the bodies (`body_<outfit>`, collar down, props included) are NOT new geometry: the merge
    script adds them to the GLB as a second index list over the outfit's own vertex buffers.
    This script only writes which triangles they are (extras-parts-work/<kit>-partmap.npz).
  * `_SLOT` (float per vertex): 0 none, 1 top, 2 bottom, 3 hat, 4 hair, 5 skin, 6 accent.
    `_TINT` stays (1 where slot is 1 or 2) so today's shader keeps working on the parts.

Blender: Z up, metres, front faces -Y, origin on the ground between the feet.
"""
import bpy, bmesh, os, math, json
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
SRC = os.path.join(ROOT, "assets", "models", "source")
PWORK = os.path.join(SRC, "extras-parts-work")
KIT = globals().get("PARTS_KIT", "man")

RACE_C = {"asian": 0.0, "caucasian": 1.0, "african": 0.0}
RACE_A = {"asian": 0.0, "caucasian": 0.0, "african": 1.0}

# r2part ids of the joined outfits (extras_kit_bake.mark_parts: order of first appearance), found
# by reading the saved kit files (bounding box, atlas block and colour of every part id).
KITS = {
    "man": dict(
        blend="extras-kit.blend", coll="Extras_Man", rig="ExtrasMan_Rig", lib="extras_kit.py", k=1.006,
        parts={0: "vest", 1: "shirt", 2: "sleeves", 3: "trousers", 4: "shoes", 5: "apron", 6: "hair",
               7: "head", 8: "hands", 9: "broom", 10: "jacket", 11: "collar", 12: "cuffs", 13: "hat",
               14: "moustache", 15: "duster", 16: "moustache", 17: "crate", 18: "crates"},
        outfits=("sweeper", "clerk", "derby", "cap", "motorist", "delivery", "boater"),
        # part -> (slot where today's _TINT is 1, slot where it is 0)
        slots={"vest": ("top", "none"), "jacket": ("top", "none"), "duster": ("top", "none"), "collar": ("top", "none"),
               "sleeves": ("top", "none"), "shirt": ("top", "none"), "trousers": ("bottom", "none")},
        zones=dict(neck=(-0.158, -0.115), hat=(-0.008, 0.028), hair=(0.004, 0.022)), axis_y=-0.0161,
        # the lid opening of today's head, mm from the eyeball centre (x outward): corners, top, bottom, iris centre
        today_eye=dict(eye_tex="brownlight_eye.png", iris=(0.055, 0.030, 0.017)),
        eye_open=dict(x0=-12.6, z0=-4.0, x1=14.0, z1=-2.8, top=1.9, bot=-6.3, ix=0.6, iz=-1.9),
        eye_win=(0.0188, -0.0158, 0.0092),                 # lower than EYE_WIN: the thin lid faces with today's dark ticks
        eye_lo_margin=0.0035,                              # the far head's few big eye faces reach a little past the patch
        skin_block=(0, 0), dark_block=(2, 0), faces_block=(1, 0), hats_block=(0, 2),
        head_from="sweeper", h1="H1", hair_bare_from="sweeper", hair_names=("hair",),
        # name: (macro, race, detail targets, cell in the faces block or None = own skin block)
        heads={
            "H2": (dict(gender=1.0, age=0.62, muscle=0.45, weight=0.28, proportions=0.6, height=0.45), RACE_C,
                   (("head/head-rectangular", 0.7), ("head/head-scale-horiz-decr", 0.5), ("cheek/l-cheek-volume-decr", 0.8),
                    ("cheek/r-cheek-volume-decr", 0.8), ("cheek/l-cheek-bones-incr", 0.7), ("cheek/r-cheek-bones-incr", 0.7),
                    ("nose/nose-hump-incr", 0.8), ("nose/nose-scale-vert-incr", 0.6), ("nose/nose-scale-depth-incr", 0.5),
                    ("nose/nose-point-down", 0.4), ("chin/chin-height-incr", 0.6), ("chin/chin-width-decr", 0.4),
                    ("mouth/mouth-scale-horiz-decr", 0.3), ("eyebrows/eyebrows-angle-down", 0.4)), (0, 0)),
            "H3": (dict(gender=1.0, age=0.73, muscle=0.4, weight=1.0, proportions=0.5, height=0.45), RACE_C,
                   (("head/head-round", 1.0), ("head/head-fat-incr", 1.0), ("neck/neck-double-incr", 1.0),
                    ("cheek/l-cheek-volume-incr", 1.0), ("cheek/r-cheek-volume-incr", 1.0),
                    ("cheek/l-cheek-trans-down", 0.6), ("cheek/r-cheek-trans-down", 0.6),
                    ("nose/nose-volume-incr", 0.7), ("nose/nose-width2-incr", 0.6), ("nose/nose-scale-vert-decr", 0.4),
                    ("nose/nose-point-up", 0.3), ("chin/chin-width-incr", 0.8), ("chin/chin-height-decr", 0.3),
                    ("mouth/mouth-scale-horiz-incr", 0.3)), (1, 0)),
            "H4": (dict(gender=1.0, age=0.87, muscle=0.3, weight=0.3, proportions=0.5, height=0.45), RACE_C,
                   (("head/head-age-incr", 1.0), ("head/head-oval", 0.4), ("cheek/l-cheek-volume-decr", 1.0),
                    ("cheek/r-cheek-volume-decr", 1.0), ("cheek/l-cheek-inner-decr", 0.8), ("cheek/r-cheek-inner-decr", 0.8),
                    ("cheek/l-cheek-bones-incr", 0.5), ("cheek/r-cheek-bones-incr", 0.5),
                    ("nose/nose-point-down", 0.8), ("nose/nose-scale-depth-incr", 0.6), ("nose/nose-scale-vert-incr", 0.4),
                    ("nose/nose-curve-convex", 0.5), ("eyes/l-eye-bag-incr", 0.8), ("eyes/r-eye-bag-incr", 0.8),
                    ("chin/chin-prominent-incr", 0.5), ("chin/chin-bones-incr", 0.4), ("mouth/mouth-angles-down", 0.5),
                    ("ears/l-ear-scale-incr", 0.5), ("ears/r-ear-scale-incr", 0.5)), (0, 1)),
            "H5": (dict(gender=1.0, age=0.60, muscle=0.6, weight=0.5, proportions=0.6, height=0.45), RACE_A,
                   (("head/head-oval", 0.3), ("chin/chin-width-incr", 0.3)), None),
        },
    ),
    "woman": dict(
        blend="extras-kit-woman.blend", coll="Extras_Woman", rig="ExtrasWoman_Rig", lib="extras_kit_woman.py",
        lib_globals={"EXTRAS_WOMAN_LIB_ONLY": True}, base_face_targets=True, k=1.00354,
        parts={0: "blouse", 1: "sleeves", 2: "capfill", 3: "skirt", 4: "sash", 5: "shoes", 6: "collar", 7: "hair",
               8: "head", 9: "hands", 10: "legs", 11: "bun", 12: "hairvol", 13: "hat", 14: "basket", 15: "handbag"},
        outfits=("basket", "navy", "shirtwaist"),
        slots={"blouse": ("top", "top"), "sleeves": ("top", "top"), "capfill": ("top", "top"), "collar": ("top", "none"),
               "skirt": ("bottom", "bottom"), "sash": ("accent", "accent"), "legs": ("legs", "legs")},
        accent_test=lambda nm, tr, zs, xs, tint: False,
        zones=dict(neck=(-0.148, -0.108), hat=(-0.014, 0.016), hair=(0.004, 0.022)), axis_y=-0.048, band_fn="hat_band_z", dome_swatch=True,
        # the lid opening of today's head, mm from the eyeball centre (x outward): corners, top, bottom, iris centre
        today_eye=dict(eye_tex="brownlight_eye.png", iris=(0.042, 0.025, 0.013)),
        eye_open=dict(x0=-13.2, z0=-3.0, x1=12.2, z1=-0.8, top=2.9, bot=-5.2, ix=-0.4, iz=-0.8),
        skin_block=(1, 0), dark_block=(1, 1), faces_block=(0, 0), hats_block=(0, 1),
        head_from="basket", h1="W1", hair_bare_from="basket", hair_names=("hair", "bun", "hairvol"),
        shared=dict(from_kit="boy", cells=((0, 1),)),
        heads={
            "W2": (dict(gender=0.0, age=0.46, muscle=0.40, weight=0.36, proportions=0.62, height=0.52), RACE_C,
                   (("head/head-oval", 0.8), ("head/head-scale-horiz-decr", 0.6), ("cheek/l-cheek-volume-decr", 0.5),
                    ("cheek/r-cheek-volume-decr", 0.5), ("cheek/l-cheek-bones-incr", 0.4), ("cheek/r-cheek-bones-incr", 0.4),
                    ("chin/chin-width-decr", 0.7), ("chin/chin-height-incr", 0.3), ("nose/nose-point-up", 0.5),
                    ("nose/nose-scale-horiz-decr", 0.5), ("nose/nose-scale-vert-decr", 0.2), ("mouth/mouth-scale-horiz-decr", 0.3),
                    ("mouth/mouth-lowerlip-volume-incr", 0.4), ("mouth/mouth-angles-up", 0.3)), (0, 0)),
            "W3": (dict(gender=0.0, age=0.84, muscle=0.35, weight=0.60, proportions=0.5, height=0.52), RACE_C,
                   (("head/head-age-incr", 0.8), ("head/head-oval", 1.0), ("head/head-invertedtriangular", 0.35), ("head/head-scale-horiz-decr", 0.45),
                    ("cheek/l-cheek-volume-incr", 0.45), ("cheek/r-cheek-volume-incr", 0.45), ("cheek/l-cheek-trans-down", 0.3),
                    ("cheek/r-cheek-trans-down", 0.3), ("eyes/l-eye-bag-incr", 0.6), ("eyes/r-eye-bag-incr", 0.6),
                    ("forehead/forehead-nubian-decr", 0.4), ("eyebrows/eyebrows-trans-backward", 0.7), ("eyebrows/eyebrows-angle-up", 0.3),
                    ("mouth/mouth-angles-up", 0.45), ("mouth/mouth-lowerlip-volume-incr", 0.3), ("mouth/mouth-scale-horiz-decr", 0.15),
                    ("nose/nose-scale-horiz-decr", 0.5), ("nose/nose-scale-depth-decr", 0.2), ("nose/nose-volume-decr", 0.3),
                    ("neck/neck-double-incr", 0.4), ("chin/chin-width-decr", 1.0), ("chin/chin-bones-decr", 0.8),
                    ("chin/chin-jaw-drop-decr", 0.3)), (1, 0)),
            "W4": (dict(gender=0.0, age=0.52, muscle=0.45, weight=0.50, proportions=0.62, height=0.52), RACE_A,
                   (("head/head-oval", 0.3),), None),
        },
    ),
    "boy": dict(
        blend="extras-kit-boy.blend", coll="Extras_Boy", rig="ExtrasBoy_Rig", lib="extras_kit_boy.py",
        lib_globals={"EXTRAS_BOY_LIB_ONLY": True}, base_face_targets=True, k=1.0,
        parts={0: "head", 1: "hands", 2: "shirt", 3: "sleeves", 4: "trousers", 5: "shoes", 6: "hat", 7: "hair", 8: "vest",
               9: "shirtfront", 10: "box", 11: "rag", 12: "brush"},
        outfits=("knickers", "shirtboy", "shoeshine"),
        slots={"shirt": ("top", "none"), "sleeves": ("top", "none"), "vest": ("top", "none"), "shirtfront": ("top", "none"),
               "trousers": ("bottom", "none")},
        accent_test=lambda nm, tr, zs, xs, tint: False,
        # the caps come down to just above the eyes: nothing moves from the brows up
        zones=dict(neck=(-0.145, -0.106), hat=(-0.014, 0.010), hair=(0.004, 0.020)), axis_y=-0.014, dome_swatch=True,
        today_eye=dict(eye_tex="brownlight_eye.png", iris=(0.045, 0.027, 0.013)),
        eye_open=dict(x0=-11.8, z0=-3.4, x1=13.6, z1=-2.0, top=2.1, bot=-5.9, ix=0.6, iz=-1.5),
        skin_block=(2, 0), dark_block=None, faces_block=(0, 0), hats_block=None,
        head_from="knickers", h1="B1", hair_bare_from="knickers", hair_names=("hair",),
        shared=dict(from_kit="woman", cells=((0, 0), (1, 0), (1, 1))),
        heads={
            "B2": (dict(gender=1.0, age=0.38, muscle=0.40, weight=0.30, proportions=0.6, height=0.627), RACE_C,
                   (("head/head-oval", 0.7), ("head/head-scale-horiz-decr", 0.7), ("cheek/l-cheek-volume-decr", 0.5),
                    ("cheek/r-cheek-volume-decr", 0.5), ("chin/chin-height-incr", 0.5), ("chin/chin-width-decr", 0.5),
                    ("nose/nose-scale-vert-incr", 0.5), ("nose/nose-point-down", 0.2), ("nose/nose-scale-horiz-decr", 0.3),
                    ("ears/l-ear-wing-incr", 0.9), ("ears/r-ear-wing-incr", 0.9), ("ears/l-ear-scale-incr", 0.4),
                    ("ears/r-ear-scale-incr", 0.4), ("mouth/mouth-scale-horiz-incr", 0.3)), (0, 1)),
        },
    ),
}
CFG = KITS[KIT]
K = CFG["k"]                          # kit = K x MakeHuman source + T (first guess here; fit_src() measures it)
T = np.zeros(3)


def to_src(p):
    """Kit metres -> the unscaled MakeHuman source frame (numpy array or Vector)."""
    if isinstance(p, Vector):
        return (p - Vector(T)) / K
    return (np.asarray(p, float) - T) / K


def from_src(q):
    if isinstance(q, Vector):
        return q * K + Vector(T)
    return np.asarray(q, float) * K + T
PCOLL = "Parts_" + KIT
SLOT = dict(none=0, top=1, bottom=2, hat=3, hair=4, skin=5, accent=6, legs=7)   # 7 = the woman's stockings (review round 1)
KIND = dict(body=0, head=1, hair=2, hat=3, moust=4)
KIND_OF = {"head": "head", "hair": "hair", "bun": "hair", "hairvol": "hair", "hat": "hat", "moustache": "moust"}

# head zones: CFG["zones"], metres relative to the eye height (rest pose). Above the hat zone nothing
# moves (the hat bands sit there); inside the collar (below the neck zone) nothing moves; within
# hair[0] of today's hair nothing moves.


def smooth01(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def tris_of(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def parts_coll():
    c = bpy.data.collections.get(PCOLL)
    if c is None:
        c = bpy.data.collections.new(PCOLL)
        bpy.context.scene.collection.children.link(c)
    return c


def remove_ob(name):
    ob = bpy.data.objects.get(name)
    if ob is not None:
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if me and me.users == 0:
            bpy.data.meshes.remove(me)


def face_parts(me):
    rp = np.empty(len(me.polygons), np.int32)
    me.attributes["r2part"].data.foreach_get("value", rp)
    return rp


def sub_object(src, keep_ids, name):
    """Copy of the joined outfit `src` with only the faces whose r2part id is in keep_ids
    (vertices, UVs, weights, _TINT untouched; vertex order kept)."""
    remove_ob(name)
    ob = src.copy()
    ob.data = src.data.copy()
    ob.name = ob.data.name = name
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    parts_coll().objects.link(ob)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    lay = bm.faces.layers.int["r2part"]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[lay] not in keep_ids], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    for k in ("block", "outfit"):
        if k in ob:
            del ob[k]
    return ob


def dup(src, name):
    """Copy of a part (own mesh), in the parts collection, still on the rig."""
    remove_ob(name)
    ob = src.copy()
    ob.data = src.data.copy()
    ob.name = ob.data.name = name
    parts_coll().objects.link(ob)
    return ob


def ids_of(*names):
    return {i for i, n in CFG["parts"].items() if n in names}


def set_point_attr(me, name, values):
    if name in me.attributes:
        me.attributes.remove(me.attributes[name])
    a = me.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", np.asarray(values, np.float32))


def get_point_attr(me, name):
    v = np.zeros(len(me.vertices), np.float32)
    a = me.attributes.get(name)
    if a is not None:
        a.data.foreach_get("value", v)
    return v


def set_slot(ob, slot, tint=None):
    """_SLOT on every vertex (a number or an array) and _TINT = 1 where the slot is top / bottom."""
    n = len(ob.data.vertices)
    s = np.full(n, float(slot), np.float32) if np.isscalar(slot) else np.asarray(slot, np.float32)
    set_point_attr(ob.data, "_SLOT", s)
    set_point_attr(ob.data, "_TINT", ((s == 1) | (s == 2)).astype(np.float32) if tint is None else tint)


def coords(me):
    co = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def loop_uvs(me, layer=0):
    uv = np.empty(len(me.loops) * 2, np.float64)
    me.uv_layers[layer].data.foreach_get("uv", uv)
    return uv.reshape(-1, 2)


def set_loop_uvs(me, uv, layer=0):
    me.uv_layers[layer].data.foreach_set("uv", np.asarray(uv, np.float64).ravel())


# ---------------------------------------------------------------------------------------------
# atlas blocks (512 px of the 2048 px atlas; col, row with row 0 = TOP) and cells (256 px)
# ---------------------------------------------------------------------------------------------
def block_origin_uv(block):
    """Blender UV (v up) of a block's lower-left corner."""
    return np.array([block[0] * 0.25, 1.0 - (block[1] + 1) * 0.25])


def cell_rect_uv(block, cell, inset_px=3):
    """Blender UV rect (u0, v0, u1, v1) of a 256 px cell (cx, cy; cy 0 = top) inside a block."""
    o = block_origin_uv(block)
    e = inset_px / 2048.0
    u0 = o[0] + cell[0] * 0.125 + e
    v1 = o[1] + 0.25 - cell[1] * 0.125 - e
    return (u0, v1 - 0.125 + 2 * e, u0 + 0.125 - 2 * e, v1)


# ---------------------------------------------------------------------------------------------
# 1. open the kit, cut today's heads / hair / hats out of the joined outfits, write the part map
# ---------------------------------------------------------------------------------------------
def open_kit():
    path = os.path.join(SRC, CFG["blend"])
    bpy.ops.wm.open_mainfile(filepath=path)
    os.makedirs(PWORK, exist_ok=True)
    print("PARTS: opened", path)


def body_slots(ob):
    """Per-vertex slot of a joined outfit (near or far): by part id and today's _TINT; neckties and
    bow ties (small dark islands of the shirt part at the collar) are the accent."""
    me = ob.data
    rp = face_parts(me)
    tint = get_point_attr(me, "_TINT")
    names = CFG["parts"]
    slot = np.zeros(len(me.vertices), np.float32)
    kind = np.zeros(len(me.polygons), np.int8)
    table = CFG["slots"]
    for p in me.polygons:
        nm = names[int(rp[p.index])]
        kd = KIND_OF.get(nm, "body")
        kind[p.index] = KIND[kd]
        for vi in p.vertices:
            if nm in ("head", "hands", "legs_skin"):
                s = SLOT["skin"]
            elif kd in ("hair", "moust"):
                s = SLOT["hair"]
            elif kd == "hat":
                s = SLOT["hat"]
            elif nm in table:
                s = SLOT[table[nm][0 if tint[vi] > 0.5 else 1]]
            else:
                s = SLOT["top"] if tint[vi] > 0.5 else SLOT["none"]
            slot[vi] = s
    for vs in accent_islands(ob, rp):
        slot[vs] = SLOT["accent"]
    return slot, kind


def accent_islands(ob, rp):
    """Vertex index lists of tie-like islands: in the accent parts, <= 12 tris, untinted, near the
    centre line at the collar (ties, bow ties) - or whatever the kit's `accent` test says."""
    me = ob.data
    test = CFG.get("accent_test", lambda nm, tr, zs, xs, tint: nm == "shirt" and tr <= 12 and tint < 0.5
                   and max(xs) < 0.05 and min(zs) > 1.05)
    tint = get_point_attr(me, "_TINT")
    bm = bmesh.new()
    bm.from_mesh(me)
    out = []
    seen = set()
    for f0 in bm.faces:
        if f0 in seen:
            continue
        stack, comp = [f0], []
        seen.add(f0)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in seen:
                        seen.add(g)
                        stack.append(g)
        vs = sorted({v.index for f in comp for v in f.verts})
        nm = CFG["parts"][int(rp[comp[0].index])]
        tr = sum(len(f.verts) - 2 for f in comp)
        zs = [bm.verts[i].co.z for i in vs] if False else [v.co.z for f in comp for v in f.verts]
        xs = [abs(v.co.x) for f in comp for v in f.verts]
        if test(nm, tr, zs, xs, float(np.mean(tint[vs]))):
            out.append(vs)
    bm.free()
    return out


def write_partmap():
    """For the merge script: per loop of every joined outfit (near + far) its position, UV, kind
    (body / head / hair / hat / moustache) and slot. The merge matches GLB vertices to loops."""
    out = {}
    rep = []
    for o in CFG["outfits"]:
        for nm in (o, o + "_lo"):
            ob = bpy.data.objects[nm]
            me = ob.data
            slot, kind = body_slots(ob)
            co = coords(me)
            lv = np.empty(len(me.loops), np.int32)
            me.loops.foreach_get("vertex_index", lv)
            lk = np.empty(len(me.loops), np.int8)
            for p in me.polygons:
                lk[p.loop_start:p.loop_start + p.loop_total] = kind[p.index]
            out[nm + ".pos"] = co[lv].astype(np.float32)
            out[nm + ".uv"] = loop_uvs(me).astype(np.float32)
            out[nm + ".kind"] = lk
            out[nm + ".slot"] = slot[lv].astype(np.int8)
            ks = {k: int(sum(len(p.vertices) - 2 for p in me.polygons if kind[p.index] == v)) for k, v in KIND.items()}
            rep.append((nm, ks, {k: int((slot == v).sum()) for k, v in SLOT.items() if (slot == v).any()}))
    np.savez_compressed(os.path.join(PWORK, KIT + "-partmap.npz"), **out)
    for r in rep:
        print("PARTMAP", r[0], "tris by kind", r[1], "| verts by slot", r[2])


def cut(outfit, part_names, name, slot):
    ob = sub_object(bpy.data.objects[outfit], ids_of(*part_names), name)
    set_slot(ob, slot)
    return ob


def cut_pair(outfit, part_names, name, slot):
    a = cut(outfit, part_names, name, slot)
    b = cut(outfit + "_lo", part_names, name + "_lo", slot)
    return a, b


# ---------------------------------------------------------------------------------------------
# 2. heads: MakeHuman bodies with other sliders -> the same decimated head, moved
# ---------------------------------------------------------------------------------------------
_LIB = {}


def kit_lib():
    """The kit's own build script as a library (its MakeHuman -> UAL rest pose helpers)."""
    if not _LIB:
        ns = {"__name__": "extras_parts_lib", "EXTRAS_LIB_ONLY": True}
        for k, v in CFG.get("lib_globals", {}).items():
            ns[k] = v
        exec(open(os.path.join(ROOT, "tools", "blender", CFG["lib"]), encoding="utf-8").read(), ns)
        _LIB.update(ns)
    return _LIB


def make_src(name, macro, race, targets=()):
    """A MakeHuman body (same vertex order as the kit's SRC_Body) with these sliders, moved into
    the UAL rest pose exactly as the kit's own stage_human does. Unscaled (kit = x K)."""
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    import bl_ext.user_default.mpfb as mpfb
    L = kit_lib()
    tdir = os.path.join(os.path.dirname(mpfb.__file__), "data", "targets")
    work = bpy.data.collections[L["WORK"]]
    md = TargetService.get_default_macro_info_dict()
    md.update(macro)
    md["race"] = dict(race)
    bm_obj = HumanService.create_human(macro_detail_dict=md)
    for tn, w in targets:
        rel = tn if tn.endswith(".gz") else tn.replace("/", os.sep) + ".target.gz"
        TargetService.load_target(bm_obj, os.path.join(tdir, rel), weight=w)
    bpy.context.view_layer.update()
    L["activate"](bm_obj)
    mrig = HumanService.add_builtin_rig(bm_obj, "game_engine")
    bpy.context.view_layer.update()
    # NOT the kit builders' fit_rig(): it moves the kit rig's bones to the new body. The rig stays
    # as it is; the new body is brought to it (as every kit's first body was, after its fit).
    D = L["retarget_deltas"](mrig, rig())
    rig_ = mrig
    co = L["evaluated_coords"](bm_obj)
    remove_ob(name)
    out = L["bake_copy"](bm_obj, L["lbs"](bm_obj, co, D), name, work, keep_group="body")
    for ob in (bm_obj, rig_):
        bpy.data.objects.remove(ob, do_unlink=True)
    out.parent = None
    out.matrix_world = Matrix.Identity(4)
    return out


class HeadBinder:
    """Closest points of head-like meshes on the base MakeHuman body, to carry the difference
    between two MakeHuman bodies (same topology) over to them."""

    def __init__(self, base):
        """base: the kit's own SRC_Body (what today's head was cut from)."""
        self.base = base
        me = base.data
        me.calc_loop_triangles()
        self.tri = np.array([t.vertices[:] for t in me.loop_triangles], np.int64)
        self.co = coords(me)
        self.bvh = BVHTree.FromPolygons([tuple(c) for c in self.co], [tuple(t) for t in self.tri])

    def bind(self, pts):
        """pts (n, 3) in MakeHuman metres -> (vertex ids (n, 3), barycentric weights (n, 3))."""
        ids = np.zeros((len(pts), 3), np.int64)
        w = np.zeros((len(pts), 3))
        for k, p in enumerate(pts):
            loc, _n, fi, _d = self.bvh.find_nearest(Vector(p))
            a, b, c = self.tri[fi]
            A, B, C = self.co[a], self.co[b], self.co[c]
            v0, v1, v2 = B - A, C - A, np.array(loc) - A
            d00, d01, d11 = v0 @ v0, v0 @ v1, v1 @ v1
            d20, d21 = v2 @ v0, v2 @ v1
            den = d00 * d11 - d01 * d01
            if abs(den) < 1e-18:
                bw = (1.0, 0.0, 0.0)
            else:
                v = (d11 * d20 - d01 * d21) / den
                u = (d00 * d21 - d01 * d20) / den
                bw = (1.0 - u - v, v, u)
            ids[k] = (a, b, c)
            w[k] = np.clip(bw, 0.0, 1.0)
            w[k] /= w[k].sum()
        return ids, w


def head_weights(pts, hair_bvh):
    """How much of the MakeHuman difference a head point takes (kit metres): 0 inside the collar,
    0 above the hat line, 0 under the hair, 1 on the face."""
    z = CFG["zones"]
    ez = CFG["eye_z"]
    w = np.zeros(len(pts))
    for k, p in enumerate(pts):
        a = smooth01((p[2] - ez - z["neck"][0]) / (z["neck"][1] - z["neck"][0]))
        b = 1.0 - smooth01((p[2] - ez - z["hat"][0]) / (z["hat"][1] - z["hat"][0]))
        c = 1.0
        if hair_bvh is not None:
            hit = hair_bvh.find_nearest(Vector(p))
            if hit[0] is not None:
                c = smooth01((hit[3] - z["hair"][0]) / (z["hair"][1] - z["hair"][0]))
        w[k] = min(a, b, c)
    return w


def fit_src(head, src):
    """Measure kit = K x source + T on today's head (uniform scale + shift, closest points, 5 rounds)."""
    global K, T
    bvh = bvh_of(src)
    p = coords(head.data)
    p = p[p[:, 2] > np.percentile(p[:, 2], 35)]
    for _ in range(5):
        q = np.array([bvh.find_nearest(Vector(x))[0] for x in to_src(p)])
        pc, qc = p.mean(0), q.mean(0)
        K = float(((p - pc) * (q - qc)).sum() / ((q - qc) ** 2).sum())
        T = pc - K * qc
    d = np.array([bvh.find_nearest(Vector(x))[3] for x in to_src(p)])
    eyes = bpy.data.objects.get(CFG.get("hi_eyes", "HI_eyes"))
    CFG["eye_z"] = float(np.mean([v.co.z for v in eyes.data.vertices]) * K + T[2])
    print("FIT %s: kit = %.5f x source + %s mm; head to source mean %.2f mm; eye height %.4f"
          % (KIT, K, np.round(T * 1000, 1), d.mean() * 1000, CFG["eye_z"]))


def bvh_of(ob):
    me = ob.data
    me.calc_loop_triangles()
    return BVHTree.FromPolygons([tuple(v.co) for v in me.vertices], [tuple(t.vertices) for t in me.loop_triangles])


def remap_uv_to_rect(me, src_rect, dst_rect):
    """Affine move of every UV from src_rect to dst_rect (u0, v0, u1, v1)."""
    uv = loop_uvs(me)
    s = np.array([(dst_rect[2] - dst_rect[0]) / (src_rect[2] - src_rect[0]),
                  (dst_rect[3] - dst_rect[1]) / (src_rect[3] - src_rect[1])])
    uv = (uv - np.array(src_rect[:2])) * s + np.array(dst_rect[:2])
    set_loop_uvs(me, uv)


def head_uv_rect():
    """Bounding box of today's head UVs (near and far) in the skin block, snapped out to pixels."""
    r = None
    for nm in ("head_" + CFG["h1"], "head_" + CFG["h1"] + "_lo"):
        uv = loop_uvs(bpy.data.objects[nm].data)
        lo, hi = uv.min(0), uv.max(0)
        r = (lo, hi) if r is None else (np.minimum(r[0], lo), np.maximum(r[1], hi))
    e = 2.0 / 2048.0
    return (float(r[0][0] - e), float(r[0][1] - e), float(r[1][0] + e), float(r[1][1] + e))


FIELDS = {}                           # "binder", and per head (difference of the two MakeHuman bodies, skull shift)


def carry(pts, hname):
    """Points on / near the H1 face (kit metres) moved as head `hname` moves there."""
    if hname == CFG["h1"]:
        return np.array(pts, float)
    d, shift = FIELDS[hname]
    ids, bw = FIELDS["binder"].bind(to_src(pts))
    return np.asarray(pts) + ((d[ids] * bw[:, :, None]).sum(1) - shift) * K


EYE_PX = 1500.0                       # texels per metre of the eye patches (256 px cells)
EYE_PX_TRY = {256: (1500.0, 1350.0, 1200.0, 1100.0, 1000.0), 512: (2600.0, 2300.0, 2000.0, 1750.0, 1500.0)}   # the densest that finds room
EYE_WIN = (0.0188, -0.0128, 0.0092)   # what a patch shows, from the eyeball centre: |x| and z from .. to (metres)


def eye_centres():
    """Centre and radius of the two fitted MakeHuman eyeballs (source frame): +x eye, -x eye."""
    eyes = coords(bpy.data.objects[CFG.get("hi_eyes", "HI_eyes")].data)
    cen = []
    for side in (eyes[eyes[:, 0] > 0], eyes[eyes[:, 0] < 0]):
        A = np.concatenate([2 * side, np.ones((len(side), 1))], 1)
        sol = np.linalg.lstsq(A, (side ** 2).sum(1), rcond=None)[0]
        cen.append((sol[:3], math.sqrt(sol[3] + (sol[:3] ** 2).sum())))
    return cen


def hand_texels(occ, X0, Y0):
    """The dark skin block also holds the kit's hands (body vertices shifted there): mark them."""
    o = block_origin_uv(CFG["dark_block"]) - block_origin_uv(CFG["skin_block"])
    ids = set(ids_of("hands"))
    for nm in [n + sfx for n in CFG["outfits"] for sfx in ("", "_lo")]:
        me = bpy.data.objects[nm].data
        rp, uv = face_parts(me), loop_uvs(me) + o
        for pl in me.polygons:
            if int(rp[pl.index]) in ids:
                li = list(pl.loop_indices)
                x, y = uv[li, 0] * 2048.0 - X0, (1.0 - uv[li, 1]) * 2048.0 - Y0
                occ[max(0, int(y.min()) - 2):max(0, int(y.max()) + 3), max(0, int(x.min()) - 2):max(0, int(x.max()) + 3)] = True


def outfit_texels(X0, Y0):
    """Every texel of a block that today's joined outfits use, grown to whole 16 px JPEG blocks + 4 px:
    a patch pasted outside them leaves the outfits' texels exactly as they are."""
    o = np.zeros((512, 512), bool)
    for nm in [n + sfx for n in CFG["outfits"] for sfx in ("", "_lo")]:
        me = bpy.data.objects[nm].data
        uv = loop_uvs(me)
        x, y = uv[:, 0] * 2048.0 - X0, (1.0 - uv[:, 1]) * 2048.0 - Y0
        for pl in me.polygons:
            li = list(pl.loop_indices)
            a, b, c, d = int(y[li].min()) - 1, int(y[li].max()) + 2, int(x[li].min()) - 1, int(x[li].max()) + 2
            if b > 0 and d > 0 and a < 512 and c < 512:
                o[max(0, a):b, max(0, c):d] = True
    m = o.reshape(32, 16, 32, 16).any(axis=(1, 3))
    o = np.repeat(np.repeat(m, 16, 0), 16, 1)
    g = o.copy()
    for k in range(1, 5):
        g[k:] |= o[:-k]; g[:-k] |= o[k:]
    h = g.copy()
    for k in range(1, 5):
        h[:, k:] |= g[:, :-k]; h[:, :-k] |= g[:, k:]
    return h


def today_eyes():
    """head_H1 / W1 / B1 (+ _lo), the PARTS only: the same eye fix; their new eye patches lie in unused room of
    today's skin block. Runs after everything that is fitted to today's head; TMP_canon keeps the head as cut."""
    ob = bpy.data.objects["head_" + CFG["h1"]]
    lo = bpy.data.objects[ob.name + "_lo"]
    dup(ob, "TMP_canon")
    eye_uv_fix(ob, coords(ob.data), "today")
    eye_uv_fix(lo, coords(lo.data), "today", list(ob["eye_patches"]))
    if tris_of(lo.data) > 260:
        thin_head(lo, 260)


def hat_pokes(head, hat, n=10):
    """Points of a far head that are visible outside the crown of a far hat: [(depth, face, barycentric)]."""
    me, b = bpy.data.objects[head].data, bvh_of(bpy.data.objects[hat])
    c, z0 = coords(me), coords(bpy.data.objects[hat].data)[:, 2].min()
    out = []
    for pl in me.polygons:
        t = c[list(pl.vertices)]
        if t[:, 2].max() < z0:
            continue
        for i in range(n + 1):
            for j in range(n + 1 - i):
                w = np.array((i, j, n - i - j)) / n
                q = w @ t
                r = np.array((q[0], q[1] - head_axis_y(), 0.0))
                L = np.linalg.norm(r)
                if q[2] < z0 or L < 0.03:
                    continue
                r /= L
                if any(b.ray_cast(Vector(q), Vector((r[0] * math.cos(e), r[1] * math.cos(e), math.sin(e))), 0.3)[0] is not None for e in (0.0, 0.45, 0.9)):
                    continue
                h = b.ray_cast(Vector(q), Vector(-r), 0.03)
                if h[0] is not None:
                    out.append((h[3], pl.index, w))
    return out


def hats_clear_lo():
    """Far heads: pull the vertices that come through a far hat inward (towards the head axis) until it is clear."""
    hats = sorted(o.name for o in part_objects() if o.name.startswith("hat_") and o.name.endswith("_lo"))
    for ob in [o for o in part_objects() if o.name.startswith("head_") and o.name.endswith("_lo")]:
        me = ob.data
        start, first = coords(me), {}
        for hat in hats:
            bad = hat_pokes(ob.name, hat)
            first[hat] = max([b[0] for b in bad], default=0.0)
            for _ in range(25):
                bad = [b for b in bad if b[0] > 0.0002]
                if not bad or np.linalg.norm(coords(me) - start, axis=1).max() > 0.003:      # never a dent
                    break
                pull = {}
                for dep, f, w in bad:
                    for vi, wi in zip(me.polygons[f].vertices, w):
                        if me.vertices[vi].co.z > CFG["eye_z"] + 0.020:     # never the brows or the face
                            pull[vi] = max(pull.get(vi, 0.0), wi * (dep + 0.0008))
                if not pull:
                    break
                for vi, d in pull.items():
                    v = me.vertices[vi].co
                    r = Vector((v.x, v.y - head_axis_y(), 0.0))
                    me.vertices[vi].co = v - r.normalized() * d
                me.update()
                bad = hat_pokes(ob.name, hat)
            left = max([b[0] for b in bad], default=0.0)
            if first[hat] > 0.0002:
                print("HAT POKE %s / %s: %.1f mm before, %.1f mm after" % (ob.name, hat, first[hat] * 1000, left * 1000))
        mv = np.linalg.norm(coords(me) - start, axis=1)
        print("HAT CHECK %s under %d hats: %d vertices moved, at most %.1f mm" % (ob.name, len(hats), int((mv > 1e-6).sum()), mv.max() * 1000))


def eye_uv_fix(ob, canon, cell, patches=None):
    """The new heads (eye rounds of 2026-12-16). Two faults of the decimated head:
    1. GEOMETRY (woman and boy kits; the man kit's eyeball fronts are closed): the front of each decimated eyeball is not closed. Three of its vertices sit at the
       BACK of the ball (14-16 mm behind the centre), so behind the lids there is a 30 mm deep funnel
       instead of an eye. They are brought forward onto the plane of the ring round them.
    2. UVs: every face of the eye opening (ball, lid edges, folds) gets a flat projection seen from
       the front into one free patch of the cell per eye, so eye, lash line and lid skin are one
       continuous picture (painted by extras_parts_bake.paint_eyes_tex).
    Topology and weights are untouched. The far head (patches = the near head's) shows the same patches."""
    cen = eye_centres()
    me = ob.data
    if cell == "today":                                 # head_H1 / W1 / B1: spare room of today's skin block
        size, X0, Y0 = 512, CFG["skin_block"][0] * 512, CFG["skin_block"][1] * 512
    elif cell is None:
        size, X0, Y0 = 512, CFG["dark_block"][0] * 512, CFG["dark_block"][1] * 512
    else:
        size, X0, Y0 = 256, CFG["faces_block"][0] * 512 + cell[0] * 256, CFG["faces_block"][1] * 512 + cell[1] * 256
    uv = loop_uvs(me)
    px = np.stack([uv[:, 0] * 2048.0 - X0, (1.0 - uv[:, 1]) * 2048.0 - Y0], 1)
    q = to_src(canon)
    own = to_src(coords(me))
    nb = {}
    for e in me.edges:
        nb.setdefault(e.vertices[0], set()).add(e.vertices[1])
        nb.setdefault(e.vertices[1], set()).add(e.vertices[0])
    for k in (0, 1):
        d = q - cen[k][0]
        deep = [int(i) for i in np.nonzero((d[:, 1] > 0.012) & (np.linalg.norm(d, axis=1) < 0.020) & (np.abs(d[:, 0]) < 0.009) & (np.abs(d[:, 2]) < 0.0095))[0]]
        ring = sorted({n for i in deep for n in nb[i]} - set(deep))
        if not deep:
            print("EYE VERT %s eye %d: the front is closed, no vertex moved" % (ob.name, k))
            continue
        if patches is None:
            assert len(ring) >= 4 and (d[ring, 1] < -0.006).all(), (ob.name, k, deep, ring)
        else:
            ring = [i for i in ring if d[i, 1] < -0.006]
            if len(ring) < 3:
                deep = []
                continue
        M = np.stack([own[ring, 0], own[ring, 2], np.ones(len(ring))], 1)
        pl = np.linalg.lstsq(M, own[ring, 1], rcond=None)[0]
        for i in deep:
            y = pl[0] * own[i, 0] + pl[1] * own[i, 2] + pl[2] - 0.0008
            print("EYE VERT %s eye %d: vertex %d moved forward %.1f mm" % (ob.name, k, i, (own[i, 1] - y) * 1000))
            me.vertices[i].co = Vector(from_src(np.array((own[i, 0], y, own[i, 2]))))
    me.update()
    occ = np.zeros((size, size), bool)
    if cell is None:
        hand_texels(occ, X0, Y0)
    pick = {0: [], 1: []}
    wx, z0, z1 = CFG.get("eye_win", EYE_WIN)
    mg = CFG.get("eye_lo_margin", 0.0) if patches else 0.0
    for pl in me.polygons:
        li, vi = list(pl.loop_indices), list(pl.vertices)
        cc = q[vi].mean(0)
        k = int(np.argmin([np.linalg.norm(cc - c[0]) for c in cen]))
        d = q[vi] - cen[k][0]
        fits = (np.abs(d[:, 0]) < wx).all() and (d[:, 2] > z0 - mg).all() and (d[:, 2] < z1).all()
        fold = (np.abs(d[:, 0]) < 0.0195).all() and (np.abs(d[:, 2]) < 0.0175).all() and pl.normal.y > -0.35
        if (d[:, 1] < 0.018).all() and (d[:, 1] > -0.0180).all() and (fits or fold):
            pick[k].append(pl.index)
        else:
            x, y = px[li, 0], px[li, 1]
            occ[max(0, int(y.min()) - 2):max(0, min(size, int(y.max()) + 3)), max(0, int(x.min()) - 2):max(0, min(size, int(x.max()) + 3))] = True
    given = patches
    if cell == "today" and not given:
        occ = outfit_texels(X0, Y0)
    if given:
        dens = float(bpy.data.objects[ob.name[:-3]]["eye_px"])
    else:
        dens, given = None, None
        for tr in EYE_PX_TRY[size]:
            PW, PH = int(math.ceil(2 * wx * tr)) + 2, int(math.ceil((z1 - z0) * tr)) + 2
            oc, spots = occ.copy(), []
            for k in (0, 1):
                I = np.pad(np.cumsum(np.cumsum(oc.astype(np.int32), 0), 1), ((1, 0), (1, 0)))
                full = I[PH:, PW:] - I[:-PH, PW:] - I[PH:, :-PW] + I[:-PH, :-PW]
                free = np.argwhere(full[2:size - 2 - PH, 2:size - 2 - PW] == 0)      # row by row, as read
                if not len(free):
                    break
                yy, xx = (int(v) + 2 for v in free[0])
                spots += [xx, yy, PW, PH]
                oc[max(0, yy - 2):yy + PH + 2, max(0, xx - 2):xx + PW + 2] = True
            if len(spots) == 8:
                dens, given = tr, spots
                break
        assert dens, "no free patch for the eye faces in the cell of " + ob.name
    patches = [int(v) for v in given]
    for k in (0, 1):
        x0, y0, PW, PH = patches[k * 4:k * 4 + 4]
        for pi in pick[k]:
            pl = me.polygons[pi]
            for li, vi in zip(pl.loop_indices, pl.vertices):
                d = q[vi] - cen[k][0]
                ex, ez = max(-wx, min(wx, d[0])), max(z0, min(z1, d[2]))
                uv[li] = ((X0 + x0 + 1 + (ex + wx) * dens) / 2048.0, 1.0 - (Y0 + y0 + 1 + (z1 - ez) * dens) / 2048.0)
        print("EYE UV %s eye %d: %d faces -> %d x %d patch at cell px (%d, %d), %.2f px per mm; texels of other faces inside: %d"
              % (ob.name, k, len(pick[k]), PW, PH, x0, y0, dens / 1000, int(occ[y0:y0 + PH, x0:x0 + PW].sum())))
    set_loop_uvs(me, uv)
    ob["eye_block"] = (X0, Y0)
    ob["eye_patches"] = patches              # cell px (x, y, w, h) per eye
    ob["eye_px"] = dens


def thin_head(ob, limit):
    """Far head with too many triangles: take out flat interior vertices (not on a UV seam, an edge or
    the face) and close each hole again; every one saves two triangles."""
    cen = eye_centres()
    me = ob.data
    bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv[0]
    gone = 0
    while len(bm.faces) > limit:
        best = None
        for v in bm.verts:
            if v.is_boundary or not v.link_faces or not v.is_manifold:
                continue
            uvs = [l[uvl].uv for l in v.link_loops]
            if max((u - uvs[0]).length for u in uvs) > 1e-5 or any(not f.smooth and False for f in v.link_faces):
                continue
            q = to_src(np.array(v.co))
            if q[1] < cen[0][0][1] + 0.030:                   # keep the face
                continue
            ring = [e.other_vert(v) for e in v.link_edges]
            if any(max((l[uvl].uv - [m for m in r.link_loops if m.face in v.link_faces][0][uvl].uv).length
                       for l in r.link_loops if l.face in v.link_faces) > 1e-5 for r in ring):
                continue
            err = abs((v.co - sum((r.co for r in ring), Vector()) / len(ring)).dot(v.normal))
            if best is None or err < best[0]:
                best = (err, v)
        assert best, "no vertex left to take out of " + ob.name
        fs = bmesh.ops.dissolve_verts(bm, verts=[best[1]])
        big = [f for f in bm.faces if len(f.verts) > 3]
        bmesh.ops.triangulate(bm, faces=big, quad_method="BEAUTY", ngon_method="BEAUTY")
        bm.normal_update()
        gone += 1
        worst = max(best[0], locals().get("worst", 0.0))
    bm.to_mesh(me); bm.free()
    me.update()
    print("THIN %s: %d vertices out, largest move %.1f mm, now %d triangles" % (ob.name, gone, worst * 1000, len(me.polygons)))


def build_heads():
    """head_<H1> (+_lo) cut from today's outfit; every other head of CFG['heads'] from it."""
    h1 = CFG["h1"]
    src_outfit = CFG["head_from"]
    cut_pair(src_outfit, ("head",), "head_" + h1, SLOT["skin"])
    L = kit_lib()
    src_body = bpy.data.objects["SRC_Body"]
    fit_src(bpy.data.objects["head_" + h1], src_body)
    base_t = tuple((rel.replace("\\", os.sep), w) for rel, w in L.get("FACE_TARGETS", ())) if CFG.get("base_face_targets") else ()
    base = make_src("SRCP_base", L["MACRO"], RACE_C, base_t)
    base_co = coords(base.data)
    assert len(base_co) == len(src_body.data.vertices)
    print("BASE re-made: differs from the kit's SRC_Body by max %.1f mm (cancels: only differences between re-made bodies are used)"
          % (np.abs(base_co - coords(src_body.data)).max() * 1000))
    remove_ob("SRCP_base")
    binder = HeadBinder(src_body)
    hair_bare = sub_object(bpy.data.objects[CFG["hair_bare_from"]], ids_of(*CFG["hair_names"]), "TMP_hair_bare")
    hbvh = bvh_of(hair_bare)
    rect = head_uv_rect()
    CFG["head_rect"] = rect
    info = {"rect": rect, "heads": {}}
    FIELDS.clear()
    FIELDS["binder"] = binder
    binds = {}
    for suffix in ("", "_lo"):
        ob = bpy.data.objects["head_" + h1 + suffix]
        p = coords(ob.data)
        ids, bw = binder.bind(to_src(p))
        binds[suffix] = (p, ids, bw, head_weights(p, hbvh))
    # the alignment: vertices of the base body that the frozen skull is bound to
    p, ids, bw, w = binds[""]
    # the re-made bodies are not in the kit's own frame where the kit warps its body (the boy: smaller
    # head, tilted spine): similarity (scale + rotation) from the re-made base head to the kit's SRC head
    hv = np.unique(ids)
    A, Bv = base_co[hv] - base_co[hv].mean(0), binder.co[hv] - binder.co[hv].mean(0)
    U, Sg, Vt = np.linalg.svd(A.T @ Bv)
    dsg = np.sign(np.linalg.det(U @ Vt))
    Rm = (U @ np.diag([1.0, 1.0, dsg]) @ Vt).T
    sc = float((Sg * np.array([1.0, 1.0, dsg])).sum() / (A ** 2).sum())
    print("BASE -> kit head: scale %.4f, rotation %.2f deg" % (sc, math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(Rm) - 1) / 2))))))
    frozen = (w < 0.05) & (p[:, 2] > CFG["eye_z"] + CFG["zones"]["hat"][0])
    for hname, (macro, race, targets, cell) in CFG["heads"].items():
        var = make_src("SRCP_" + hname, macro, race, targets)
        d = ((coords(var.data) - base_co) @ Rm.T) * sc
        dv = (d[ids] * bw[:, :, None]).sum(1)
        shift = dv[frozen].mean(0)                      # keep the skull where it is
        for suffix in ("", "_lo"):
            p, ids2, bw2, w2 = binds[suffix]
            src = bpy.data.objects["head_" + h1 + suffix]
            name = "head_" + hname + suffix
            ob = dup(src, name)
            delta = ((d[ids2] * bw2[:, :, None]).sum(1) - shift) * K
            new = p + delta * w2[:, None]
            ob.data.vertices.foreach_set("co", new.ravel())
            ob.data.update()
            if cell is None:
                o0, o1 = block_origin_uv(CFG["skin_block"]), block_origin_uv(CFG["dark_block"])
                set_loop_uvs(ob.data, loop_uvs(ob.data) + (o1 - o0))
            else:
                remap_uv_to_rect(ob.data, rect, cell_rect_uv(CFG["faces_block"], cell))
            eye_uv_fix(ob, p, cell, None if suffix == "" else list(bpy.data.objects["head_" + hname]["eye_patches"]))
            if suffix and len(ob.data.polygons) > 260:
                thin_head(ob, 260)
            if suffix == "":
                mv = np.linalg.norm(delta * w2[:, None], axis=1)
                print("HEAD %s: moved mean %.1f mm, max %.1f mm; skull shift taken out %s mm; tris %d"
                      % (hname, mv.mean() * 1000, mv.max() * 1000, np.round(shift * 1000, 1), tris_of(ob.data)))
        info["heads"][hname] = {"cell": cell}
        FIELDS[hname] = (d, shift)
        remove_ob("SRCP_" + hname)
    remove_ob("TMP_hair_bare")
    return info


# ---------------------------------------------------------------------------------------------
# 3. hair: today's trims re-projected into the neutral swatch; balding; (woman: buns)
# ---------------------------------------------------------------------------------------------
def swatch_rects():
    """Blender UV rects inside the 4th cell of the faces block: hair strands (top half), scalp skin
    (bottom left), spare (bottom right)."""
    u0, v0, u1, v1 = cell_rect_uv(CFG["faces_block"], CFG.get("hair_cell", (1, 1)), inset_px=4)
    vm = (v0 + v1) / 2
    um = (u0 + u1) / 2
    e = 3.0 / 2048
    return dict(hair=(u0, vm + e, u1, v1), scalp=(u0, v0, um - e, vm - e), spare=(um + e, v0, u1, vm - e),
                dome=(u0, v0, u1, vm - e))      # woman / boy: the whole lower half = the painted bare-head hair


def head_axis_y():
    return CFG["axis_y"]


def project_hair_uv(ob, rect=None, zr=None):
    """Hair UVs: u = angle from the front (0 .. 1 = front .. back, mirrored), v = height. Strands
    in the swatch run top to bottom."""
    me = ob.data
    r = rect or swatch_rects()["hair"]
    co = coords(me)
    z0, z1 = zr or (co[:, 2].min(), co[:, 2].max())
    ay = head_axis_y()
    az = np.abs(np.arctan2(co[:, 0], -(co[:, 1] - ay))) / math.pi
    hv = np.clip((co[:, 2] - z0) / max(1e-6, z1 - z0), 0, 1)
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    uv = np.stack([r[0] + (r[2] - r[0]) * (0.02 + 0.96 * az[lv]), r[1] + (r[3] - r[1]) * (0.03 + 0.94 * hv[lv])], 1)
    set_loop_uvs(me, uv)


def hair_part(outfit, name, zr=None, names=None):
    out = []
    for sfx in ("", "_lo"):
        ob = cut(outfit + sfx, names or CFG["hair_names"], name + sfx, SLOT["hair"])
        project_hair_uv(ob, zr=zr)
        out.append(ob)
    return out


# ---------------------------------------------------------------------------------------------
# 4. hats
# ---------------------------------------------------------------------------------------------
def rig():
    return bpy.data.objects[CFG["rig"]]


def new_rigid(name, verts, faces, uvs, slots, bone="Head"):
    """A new part rigid on one bone. verts [(x, y, z)], faces [(i, j, k[, l])], uvs per face corner
    [[(u, v), ...]], slots per vertex."""
    remove_ob(name)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    lay = me.uv_layers.new(name="UVMap")
    flat = [c for f in uvs for c in f]
    lay.data.foreach_set("uv", np.array(flat, np.float64).ravel())
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    parts_coll().objects.link(ob)
    vg = ob.vertex_groups.new(name=bone)
    vg.add(list(range(len(verts))), 1.0, "REPLACE")
    ob.parent = rig()
    m = ob.modifiers.new("Armature", "ARMATURE")
    m.object = rig()
    mat = bpy.data.materials.get("extras")
    if mat:
        me.materials.append(mat)
    set_slot(ob, slots)
    return ob


def band_z(phi, z_band=1.650, tip=0.008):
    """Hat band height by azimuth (kit metres): the man kit's derby band, or the kit's own (CFG band_fn)."""
    if CFG.get("band_fn"):
        return kit_lib()[CFG["band_fn"]](phi) * K + T[2]
    return (z_band + tip * (0.5 - 0.5 * math.cos(phi))) * K


def fit_radii(objs, S, ease=0.0045, band=band_z):
    """Outermost hair / skin round the head axis at and just above the hat band, per segment."""
    trees = [bvh_of(o) for o in objs]
    ay = head_axis_y()
    phis = np.linspace(0, 2 * math.pi, S, endpoint=False)
    rr = []
    for p in phis:
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        best = 0.0
        for dz, k_ in ((-0.004, 1.0), (0.0, 1.0), (0.012, 1.0), (0.025, 0.99), (0.045, 0.97)):
            o = Vector((0.0, ay, band(p) + dz))
            for t in trees:
                h = t.ray_cast(o + d * 0.25, -d, 0.25)
                if h[0] is not None:
                    best = max(best, (h[0] - o).length * k_)
        rr.append(best + ease)
    rr = np.array(rr)
    for _ in range(2):
        rr = np.maximum(rr, 0.25 * np.roll(rr, 1) + 0.5 * rr + 0.25 * np.roll(rr, -1))
    return phis, rr


class Rings:
    """Small helper: closed rings of points -> quads, with UVs given per ring."""

    def __init__(self):
        self.v, self.f, self.uv, self.slot = [], [], [], []

    def ring(self, pts, uvs, slot):
        i0 = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.slot += [slot] * len(pts)
        return (i0, list(uvs))

    def strip(self, a, b, wrap_uv=True):
        """Quads between two rings of the same length (a below / inside b). With wrap_uv the UV
        rings have one more entry than points (the strip is unrolled: seam at the last segment)."""
        (ia, ua), (ib, ub) = a, b
        n = len(ua) - 1 if wrap_uv else len(ua)
        for k in range(n):
            k2 = (k + 1) % n
            self.f.append((ia + k, ia + k2, ib + k2, ib + k))
            ka = (k + 1) if wrap_uv else k2
            self.uv.append([ua[k], ua[ka], ub[ka], ub[k]])

    def fan(self, a, centre, uv_c, slot, wrap_uv=False):
        ia, ua = a
        n = len(ua) - 1 if wrap_uv else len(ua)
        ic = len(self.v)
        self.v.append(tuple(centre))
        self.slot.append(slot)
        for k in range(n):
            k2 = (k + 1) % n
            self.f.append((ia + k, ia + k2, ic))
            self.uv.append([ua[k], ua[(k + 1) if wrap_uv else k2], uv_c])


def px_uv(block, x, y):
    """Pixel (x right, y down) inside a 512 px block -> Blender UV."""
    o = block_origin_uv(block)
    return (o[0] + x / 2048.0, o[1] + 0.25 - y / 2048.0)


SOFTFELT = dict(brim=0.060, crown=0.098, band=0.024)


def build_softfelt(name, objs, S=16, rows=None, angles=None, clear=None):
    """New soft felt hat (fedora shape of about 1920): crown with a lengthwise crease and a front
    pinch, 6 cm snap brim (front a little down, back a little up), ribbon band (slot accent).
    UVs in the kit's hats block: band strip, crown strip, crown top disc, brim ring."""
    phis, rr = fit_radii(objs, S)
    if angles:                                         # far hat: the corners where the forehead needs them
        rr = np.array([fit_radii(objs, 72)[1][int(round((a % 360) / 5.0)) % 72] for a in angles])
        phis = [math.radians(a) for a in angles]
        need = fit_radii(clear, 72, ease=0.0015)[1]    # every straight side stays outside the far heads and far hair
        for _ in range(40):
            for i in range(72):
                for k in range(S):
                    span = (phis[(k + 1) % S] - phis[k]) % (2 * math.pi)
                    t = (math.radians(i * 5.0) - phis[k]) % (2 * math.pi)
                    if t < span:
                        j = (k + 1) % S
                        chord = rr[k] * rr[j] * math.sin(span) / (rr[k] * math.sin(t) + rr[j] * math.sin(span - t))
                        if chord < need[i]:
                            g = need[i] / chord
                            rr[k] *= 1 + (g - 1) * (1 - t / span)
                            rr[j] *= 1 + (g - 1) * t / span
    ay = head_axis_y()
    B = CFG["hats_block"]
    R = Rings()

    def P(k, dr, dz):
        p = phis[k]
        return Vector((0.0, ay, band_z(p) + dz)) + Vector((math.sin(p), -math.cos(p), 0.0)) * (rr[k] + dr)

    def pinch(p, t):
        a = math.atan2(math.sin(p), math.cos(p))
        return 0.016 * t * math.exp(-((abs(a) - 0.50) / 0.30) ** 2)

    def strip_uv(y, x0=14, x1=498):
        return [px_uv(B, x0 + (x1 - x0) * k / S, y) for k in range(S + 1)]

    bh = SOFTFELT["band"]
    ch = SOFTFELT["crown"]
    # ribbon band (own vertices: slot accent)
    b0 = R.ring([P(k, 0.0, -0.001) for k in range(S)], strip_uv(206), SLOT["accent"])
    b1 = R.ring([P(k, 0.0012, bh) for k in range(S)], strip_uv(176), SLOT["accent"])
    R.strip(b0, b1)
    # crown side
    prof = rows or [(0.0004, bh - 0.004, 0.0, 160), (-0.001, 0.056, 0.4, 110), (-0.010, 0.084, 0.85, 62), (-0.024, ch, 1.0, 22)]
    prev = None
    for dr, dz, t, y in prof:
        ring = R.ring([P(k, dr - pinch(phis[k], max(0.0, t - 0.5) * 2.0), dz - 0.006 * t * max(0.0, -math.cos(phis[k])))
                       for k in range(S)], strip_uv(y), SLOT["hat"])
        if prev is not None:
            R.strip(prev, ring)
        prev = ring
    # top: an inner ring lower than the rim (the crease), then the centre
    cx, cy, rad = 392, 372, 104

    def disc_uv(k, f):
        p = phis[k % S]
        return px_uv(B, cx + rad * f * math.sin(p), cy + rad * f * math.cos(p))
    i_top, _u = prev
    dr_top = prof[-1][0]
    inner = R.ring([P(k, dr_top - 0.020 - pinch(phis[k], 1.0) * 0.6 - 0.012 * abs(math.sin(phis[k])), ch - 0.004)
                    for k in range(S)], [disc_uv(k, 0.55) for k in range(S)], SLOT["hat"])
    # the top needs its own rim vertices (other UVs than the side strip)
    rim2 = R.ring([R.v[i_top + k] for k in range(S)], [disc_uv(k, 1.0) for k in range(S)], SLOT["hat"])
    R.strip(rim2, inner, wrap_uv=False)
    R.fan(inner, Vector((0.0, ay - 0.004, band_z(math.pi / 2) + ch - 0.016)), px_uv(B, cx, cy), SLOT["hat"])
    # brim
    bx, by, brad = 136, 372, 122
    W = SOFTFELT["brim"]

    def snap(p):
        c = math.cos(p)
        return -0.012 * max(c, 0.0) ** 2 + 0.007 * max(-c, 0.0) ** 2 + 0.004 * math.sin(p) ** 2

    def brim_uv(k, f):
        p = phis[k % S]
        return px_uv(B, bx + brad * f * math.sin(p), by + brad * f * math.cos(p))
    f_in = 0.56
    r0 = R.ring([P(k, 0.0, 0.0) for k in range(S)], [brim_uv(k, f_in) for k in range(S)], SLOT["hat"])
    r1 = R.ring([P(k, W * 0.55, snap(phis[k]) * 0.45 - 0.003) for k in range(S)],
                [brim_uv(k, f_in + (1 - f_in) * 0.55) for k in range(S)], SLOT["hat"])
    r2 = R.ring([P(k, W, snap(phis[k])) for k in range(S)], [brim_uv(k, 1.0) for k in range(S)], SLOT["hat"])
    R.strip(r0, r1, wrap_uv=False)
    R.strip(r1, r2, wrap_uv=False)
    ob = new_rigid(name, R.v, R.f, R.uv, R.slot)
    fix_normals_out(ob, Vector((0.0, ay, band_z(0) + 0.05)))
    print("SOFT FELT", name, "tris", tris_of(ob.data), "band radius %.3f..%.3f" % (rr.min(), rr.max()))
    return ob


def fix_normals_out(ob, centre):
    """Faces point away from `centre` (flat brim-like faces below it: up)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    flip = []
    for f in bm.faces:
        c = f.calc_center_median()
        d = c - centre
        if abs(f.normal.z) > 0.8 and c.z < centre.z:
            if f.normal.z < 0:
                flip.append(f)
        elif f.normal.dot(d) < 0:
            flip.append(f)
    if flip:
        bmesh.ops.reverse_faces(bm, faces=flip)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


# ---------------------------------------------------------------------------------------------
# 5. moustaches (decals over the upper lip; slot hair, so they take the hair colour)
# ---------------------------------------------------------------------------------------------
def moustache(hname, name, style="clipped", src_outfit="derby", reuv=True):
    for sfx in ("", "_lo"):
        ob = cut(src_outfit + sfx, ("moustache",), name + sfx, SLOT["hair"])
        me = ob.data
        p0 = coords(me)
        p = carry(p0, hname)
        if hname != CFG["h1"] or style != "clipped":
            top = p[:, 2].max()
            hw = np.abs(p[:, 0]).max()
            ax = np.abs(p[:, 0]) / hw
            thick = 0.0024
            if style == "walrus":
                # wider, hanging over the upper lip to the corners of the mouth
                p[:, 0] *= 1.18
                p[:, 2] = top - (top - p[:, 2]) * 1.55 - 0.009 * ax ** 2
                thick = 0.0032                     # close to the lip (review round 1)
            # lie on this head's own face
            tree = bvh_of(bpy.data.objects["head_" + hname])
            for k in range(len(p)):
                h = tree.ray_cast(Vector((p[k, 0], p[k, 1] - 0.2, p[k, 2])), Vector((0, 1, 0)), 0.4)
                if h[0] is not None:
                    n = (h[1] + Vector((0, -0.8, 0))).normalized()
                    q = h[0] + n * (0.0010 + thick * (1 - 0.7 * ax[k] ** 2))
                    p[k] = (q.x, q.y, q.z)
        me.vertices.foreach_set("co", p.ravel())
        me.update()
        if reuv:
            r = swatch_rects()["spare"]            # the painted moustache patch
            lv = np.empty(len(me.loops), np.int32)
            me.loops.foreach_get("vertex_index", lv)
            hw = np.abs(p0[:, 0]).max()
            u = 0.06 + 0.88 * (p0[lv, 0] / hw * 0.5 + 0.5)
            v = (p0[lv, 2] - p0[:, 2].min()) / (p0[:, 2].max() - p0[:, 2].min())
            set_loop_uvs(me, np.stack([r[0] + (r[2] - r[0]) * u, r[1] + (r[3] - r[1]) * (0.08 + 0.84 * v)], 1))


# ---------------------------------------------------------------------------------------------
# 3b. balding: a clean fringe round the back and sides + the bare crown (new geometry on the skull)
# ---------------------------------------------------------------------------------------------
def _dir(az, el):
    """Unit vector: az 0 = front (-Y), 90 = his left (+X), 180 = back; el up from the horizon (radians)."""
    return Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))


def skull_point(C, az, el, off):
    """Point of the MakeHuman skull (kit metres) seen from the head centre C in direction (az, el), + off outward."""
    d = _dir(az, el)
    bvh = FIELDS["binder"].bvh
    h = bvh.ray_cast(to_src(C + d * 0.30), -d, 0.40)
    p = from_src(h[0]) if h[0] is not None else C + d * 0.09
    return p + d * off


def _el_profile(ob, C, bins, pick, smooth=1):
    """Per azimuth bin (|az| mirrored, 0..pi) the lowest / highest elevation of a mesh's vertices seen from C."""
    co = coords(ob.data) - np.array(C)
    az = np.abs(np.arctan2(co[:, 0], -co[:, 1]))
    el = np.arctan2(co[:, 2], np.hypot(co[:, 0], co[:, 1]))
    out = np.full(bins, np.nan)
    k = np.clip((az / math.pi * bins).astype(int), 0, bins - 1)
    for b in range(bins):
        m = k == b
        if m.any():
            out[b] = pick(el[m])
    idx = np.arange(bins)
    ok = ~np.isnan(out)
    out = np.interp(idx, idx[ok], out[ok])
    for _ in range(smooth):
        out = np.convolve(np.pad(out, 1, mode="edge"), (0.25, 0.5, 0.25), mode="valid")
    return out


def build_balding(name, hair_ref, head_ref, S=14, cap=True, rows=4, seg=16, band_cut=None, fat=1.0):
    """Balding man: hair only as a fringe from temple to temple round the back (lower edge = the
    short hair's own lower edge), the crown bare skin (cap=True; under a hat no cap is needed).
    band_cut: (z_band function) -> the fringe ends 1 cm above the hat band (under-hat trim)."""
    ay = head_axis_y()
    C = Vector((0.0, ay, CFG["eye_z"] + 0.005))
    B = 24
    # the hair's lower edge, evened out. NOT higher than today's hair: the head mesh is open under the hair.
    lo_el = _el_profile(hair_ref, C, B, np.min, smooth=4) - math.radians(1.5)
    top_head = _el_profile(head_ref, C, B, np.max)        # the open top edge of the head mesh (the hairline)
    f = lambda arr, az: float(np.interp(abs(math.atan2(math.sin(az), math.cos(az))) / math.pi * B - 0.5, np.arange(B), arr))
    A0 = math.radians(CFG.get("fringe_from", 78))         # the fringe starts above the ears

    def el_fr_top(az):
        a = abs(math.atan2(math.sin(az), math.cos(az)))
        t = smooth01((a - A0) / math.radians(28))
        lo = f(lo_el, az)
        return lo + (math.radians(36) - lo) * (0.30 + 0.70 * t)
    R = Rings()
    sw = swatch_rects()
    hr, sr = sw["hair"], sw["scalp"]
    azs = [A0 + (2 * math.pi - 2 * A0) * k / (S - 1) for k in range(S)]
    grid = []
    for r in range(rows):
        t = r / (rows - 1)
        off = (0.0012 + 0.0040 * fat * math.sin(math.pi * min(1.0, t * 1.1))) if r < rows - 1 else 0.0010
        if r == 0:
            off = 0.0009                   # the lower edge lies on the neck (no slab at the nape)
        pts, uvs = [], []
        for k, az in enumerate(azs):
            lo, hi = f(lo_el, az), el_fr_top(az)
            el = lo + (hi - lo) * t
            p = skull_point(C, az, el, 0.0008 if k in (0, S - 1) else off)
            if band_cut is not None:
                p.z = min(p.z, band_cut(az) + 0.010)
            pts.append(p)
            a = abs(math.atan2(math.sin(az), math.cos(az))) / math.pi
            uvs.append((hr[0] + (hr[2] - hr[0]) * (0.03 + 0.94 * a), hr[1] + (hr[3] - hr[1]) * (0.05 + 0.90 * t)))
        grid.append(R.ring(pts, uvs, SLOT["hair"]))
    for r in range(rows - 1):
        (ia, ua), (ib, ub) = grid[r], grid[r + 1]
        for k in range(S - 1):
            R.f.append((ia + k, ia + k + 1, ib + k + 1, ib + k))
            R.uv.append([ua[k], ua[k + 1], ub[k + 1], ub[k]])
    if cap:
        def cap_uv(p):
            return (sr[0] + (sr[2] - sr[0]) * (0.5 + 0.46 * p.x / 0.10), sr[1] + (sr[3] - sr[1]) * (0.5 + 0.46 * (p.y - ay) / 0.12))
        caz = [2 * math.pi * k / seg for k in range(seg)]
        rings = []
        for lvl in range(4):                              # lvl 0 = the lower edge, 3 = near the pole
            pts = []
            for az in caz:
                a = abs(math.atan2(math.sin(az), math.cos(az)))
                front = 1.0 - smooth01((a - math.radians(50)) / math.radians(30))
                low = front * (f(top_head, az) - math.radians(7)) + (1 - front) * (el_fr_top(az) - math.radians(7))
                low = min(low, max(f(top_head, az) - math.radians(5), f(lo_el, az) + math.radians(3)))   # the head's open edge is always covered
                el = low + (math.radians(78) - low) * (lvl / 3.0) ** 0.9
                pts.append(skull_point(C, az, el, 0.0007 if lvl else 0.0002))
            rings.append(R.ring(pts, [cap_uv(p) for p in pts], SLOT["skin"]))
        for lvl in range(3):
            R.strip(rings[lvl], rings[lvl + 1], wrap_uv=False)
        pole = skull_point(C, 0.0, math.radians(90), 0.0007)
        R.fan(rings[3], pole, cap_uv(pole), SLOT["skin"])
    ob = new_rigid(name, R.v, R.f, R.uv, R.slot)
    fix_normals_out(ob, C)
    print("BALDING", name, "tris", tris_of(ob.data))
    return ob


# ---------------------------------------------------------------------------------------------
# 3c. bare-headed hair as a dome on the skull (+ a bun): woman's high / low bun, the boy's bare hair
# ---------------------------------------------------------------------------------------------
def hair_dome(R, C, head_ref, S=16, levels=5, thick=(0.004, 0.013, 0.015), puff=0.006, drop=(6.0, 6.0), back=0.0):
    """Rings of a hair shell from the hairline (6 deg below the open edge of the head mesh) to the
    crown; puff = extra volume over the forehead."""
    B = 24
    top_head = _el_profile(head_ref, C, B, np.max)
    f = lambda az: float(np.interp(abs(math.atan2(math.sin(az), math.cos(az))) / math.pi * B - 0.5, np.arange(B), top_head))
    hr = swatch_rects()["dome" if CFG.get("dome_swatch") else "hair"]     # painted parting + hairline (extras_parts_bake)
    azs = [2 * math.pi * k / S for k in range(S)]
    f_front = float(np.mean([f(math.radians(a)) for a in range(-50, 51, 10)]))
    rings = []
    for lvl in range(levels):
        t = lvl / (levels - 1)
        pts, uvs = [], []
        for az in azs:
            aa = abs(math.atan2(math.sin(az), math.cos(az)))
            fr = 1.0 - smooth01((aa - math.radians(55)) / math.radians(35))
            # the front comes down over the painted hairline, as a level edge (never above the head's open edge)
            low = fr * (f_front - math.radians(drop[0])) + (1 - fr) * (f(az) - math.radians(drop[1]))
            low = min(low, f(az) - math.radians(4.0))
            el = low + (math.radians(80) - low) * t ** 0.9
            off = thick[0] + (thick[1] - thick[0]) * math.sin(0.5 * math.pi * min(1.0, t * 2.2))
            off += puff * fr * math.sin(math.pi * min(1.0, t * 1.4))
            off += back * max(-math.cos(az), 0.0) * math.sin(math.pi * min(1.0, 0.15 + t * 1.2))
            if lvl == 0:
                off = 0.0025
            pts.append(skull_point(C, az, el, off))
            a = abs(math.atan2(math.sin(az), math.cos(az))) / math.pi
            uvs.append((hr[0] + (hr[2] - hr[0]) * (0.03 + 0.94 * a), hr[1] + (hr[3] - hr[1]) * (0.95 - 0.86 * t)))
        rings.append(R.ring(pts, uvs, SLOT["hair"]))
    for lvl in range(levels - 1):
        R.strip(rings[lvl], rings[lvl + 1], wrap_uv=False)
    pole = skull_point(C, 0.0, math.radians(90), thick[2])
    R.fan(rings[-1], pole, (hr[0] + (hr[2] - hr[0]) * 0.5, hr[1] + (hr[3] - hr[1]) * 0.06), SLOT["hair"])


def add_mesh(R, ob, shift, slot):
    """Append a cut part (e.g. the bun) to the ring lists, moved by `shift`, UVs into the hair swatch."""
    me = ob.data
    hr = swatch_rects()["hair"]
    co = coords(me) + np.array(shift)
    base = len(R.v)
    R.v += [tuple(c) for c in co]
    R.slot += [slot] * len(co)
    lo, hi = co.min(0), co.max(0)
    for pl in me.polygons:
        R.f.append(tuple(base + v for v in pl.vertices))
        R.uv.append([(hr[0] + (hr[2] - hr[0]) * (0.55 + 0.40 * (co[v, 0] - lo[0]) / max(1e-6, hi[0] - lo[0])),
                      hr[1] + (hr[3] - hr[1]) * (0.15 + 0.70 * (co[v, 2] - lo[2]) / max(1e-6, hi[2] - lo[2]))) for v in pl.vertices])


def build_domehair(name, head_ref, bun_from=None, high=False, lo=False, **dome):
    C = Vector((0.0, head_axis_y(), CFG["eye_z"] + 0.005))
    R = Rings()
    if lo:
        dome = dict(dome, S=8, levels=3)
    hair_dome(R, C, head_ref, **dome)
    if bun_from:
        bun = sub_object(bpy.data.objects[bun_from + ("_lo" if lo else "")], ids_of("bun"), "TMP_bun")
        shift = (0.0, 0.0, 0.0)
        if high:
            c = coords(bun.data).mean(0)
            tgt = skull_point(C, math.pi, math.radians(58), 0.022)
            shift = tuple(np.array(tgt) - c)
        add_mesh(R, bun, shift, SLOT["hair"])
        remove_ob("TMP_bun")
    ob = new_rigid(name + ("_lo" if lo else ""), R.v, R.f, R.uv, R.slot)
    fix_normals_out(ob, C)
    print("HAIR", ob.name, "tris", tris_of(ob.data))
    return ob


# ---------------------------------------------------------------------------------------------
# 4b. the woman's new wide straw hat with flowers
# ---------------------------------------------------------------------------------------------
FLOWERHAT = dict(brim=0.105, crown=0.060, band=0.022, flower_r=0.019)
FLOWER_PATCH = [(46 + 62 * i, 42) for i in range(7)]       # flower patch centres (px in the hats block), radius 26


def build_flowerhat(name, objs, S=16, flowers=7, rim=5):
    """Wide-brimmed summer straw (about 1920): shallow round crown, 10 cm brim dipping a little at the
    front, ribbon band (slot accent), a spray of flowers and leaves on her left front (painted, slot none)."""
    phis, rr = fit_radii(objs, S, ease=0.004)
    ay = head_axis_y()
    B = CFG["hats_block"]
    R = Rings()
    bh, ch, W = FLOWERHAT["band"], FLOWERHAT["crown"], FLOWERHAT["brim"]

    def rad(p):
        return float(np.interp((p % (2 * math.pi)) / (2 * math.pi) * S, np.arange(S + 1), np.append(rr, rr[0])))

    def Q(p, dr, dz):
        return Vector((0.0, ay, band_z(p) + dz)) + Vector((math.sin(p), -math.cos(p), 0.0)) * (rad(p) + dr)

    def strip_uv(y, x0=14, x1=498):
        return [px_uv(B, x0 + (x1 - x0) * k / S, y) for k in range(S + 1)]
    b0 = R.ring([Q(p, 0.0, -0.001) for p in phis], strip_uv(214), SLOT["accent"])
    b1 = R.ring([Q(p, 0.0012, bh) for p in phis], strip_uv(190), SLOT["accent"])
    R.strip(b0, b1)
    prev = None
    for dr, dz, y in ((0.0004, bh - 0.004, 178), (-0.006, 0.046, 128), (-0.026, ch, 92)):
        ring = R.ring([Q(p, dr, dz) for p in phis], strip_uv(y), SLOT["hat"])
        if prev is not None:
            R.strip(prev, ring)
        prev = ring
    cx, cy, crad = 410, 372, 90
    rim2 = R.ring([R.v[prev[0] + k] for k in range(S)],
                  [px_uv(B, cx + crad * math.sin(p), cy + crad * math.cos(p)) for p in phis], SLOT["hat"])
    R.fan(rim2, Vector((0.0, ay, band_z(math.pi / 2) + ch + 0.010)), px_uv(B, cx, cy), SLOT["hat"])
    bx, by, brad = 152, 372, 138

    def droop(p):
        return -0.016 - 0.012 * max(math.cos(p), 0.0) ** 2 - 0.004 * math.cos(2 * p)
    f_in = 0.44

    def brim_uv(p, f):
        return px_uv(B, bx + brad * f * math.sin(p), by + brad * f * math.cos(p))
    r0 = R.ring([Q(p, 0.0, 0.0) for p in phis], [brim_uv(p, f_in) for p in phis], SLOT["hat"])
    r1 = R.ring([Q(p, W * 0.5, droop(p) * 0.35) for p in phis], [brim_uv(p, f_in + (1 - f_in) * 0.5) for p in phis], SLOT["hat"])
    r2 = R.ring([Q(p, W, droop(p)) for p in phis], [brim_uv(p, 1.0) for p in phis], SLOT["hat"])
    R.strip(r0, r1, wrap_uv=False)
    R.strip(r1, r2, wrap_uv=False)
    centres = []
    fr = FLOWERHAT["flower_r"]
    for i in range(flowers):
        p = math.radians(28 + 104 * i / max(1, flowers - 1))            # her left front
        dzc = bh * 0.5 + 0.012 + 0.008 * math.sin(i * 2.1)
        base = Q(p, 0.004, dzc)
        tan = Vector((math.cos(p), math.sin(p), 0.0))
        up = Vector((0.0, 0.0, 1.0))
        out = Vector((math.sin(p), -math.cos(p), 0.0))
        size = fr * (1.0 if i % 3 != 2 else 0.85)
        px0, py0 = FLOWER_PATCH[i % len(FLOWER_PATCH)]
        pts = [base + (tan * math.cos(2 * math.pi * j / rim) + up * math.sin(2 * math.pi * j / rim)) * size for j in range(rim)]
        ring = R.ring(pts, [px_uv(B, px0 + 25 * math.cos(2 * math.pi * j / rim), py0 - 25 * math.sin(2 * math.pi * j / rim)) for j in range(rim)], SLOT["none"])
        R.fan(ring, base + out * (0.016 if i % 3 != 2 else 0.006), px_uv(B, px0, py0), SLOT["none"])
        centres.append(tuple(base + out * 0.008))
    ob = new_rigid(name, R.v, R.f, R.uv, R.slot)
    fix_normals_out(ob, Vector((0.0, ay, band_z(0) + 0.03)))
    ob["flowers"] = [c for cc in centres for c in cc]
    print("FLOWER HAT", name, "tris", tris_of(ob.data), "band radius %.3f..%.3f" % (rr.min(), rr.max()))
    return ob


def p14():
    """Load extras_parts_p14.py into this session (it uses these globals)."""
    if "p14_build" not in globals():
        exec(open(os.path.join(ROOT, "tools", "blender", "extras_parts_p14.py"), encoding="utf-8").read(), globals())
    return globals()


def build_woman():
    info = build_heads()
    # under-hat trims re-cut from today's outfits; bare-headed hair is new
    hair_part("basket", "hair_lowbun_hat")                                   # under the wide hats (bun shows below the brim)
    hair_part("shirtwaist", "hair_lowbun_cloche")                            # under the close straw
    hair_part("basket", "hair_highbun_hat", names=("hair", "hairvol"))       # high bun: inside the crown, nothing shows
    p14()["p14_build"]()                  # bare hair with parting, waves and bun (extras_parts_p14.py; build_domehair: only the boy now)
    cut_pair("basket", ("hat",), "hat_widestraw", SLOT["hat"])
    cut_pair("shirtwaist", ("hat",), "hat_closestraw", SLOT["hat"])
    fit = [bpy.data.objects["head_" + h] for h in ("W1", "W2", "W3", "W4")] + [bpy.data.objects["hair_lowbun_hat"]]
    build_flowerhat("hat_flowerstraw", fit, S=16)
    build_flowerhat("hat_flowerstraw_lo", fit, S=8, flowers=4, rim=4)
    return info



# ---------------------------------------------------------------------------------------------
# kits
# ---------------------------------------------------------------------------------------------
def tuck_front(ob, half=math.radians(80)):
    """Far under-hat hair: the collapsed front edge hung below the brim as dark spikes. Front vertices
    below the hat band go up to the band and a little in (inside the hat)."""
    me = ob.data
    co = coords(me)
    ay = head_axis_y()
    n = 0
    for k in range(len(co)):
        az = math.atan2(co[k, 0], -(co[k, 1] - ay))
        zb = band_z(az) + 0.003
        if abs(az) < half and co[k, 2] < zb:
            r = math.hypot(co[k, 0], co[k, 1] - ay)
            f = (r - 0.003) / max(r, 1e-6)
            co[k] = (co[k, 0] * f, ay + (co[k, 1] - ay) * f, zb)
            n += 1
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    print("TUCK", ob.name, n, "front vertices raised into the hat")


def build_man():
    info = build_heads()
    # hair (the swatch is neutral brown; slot 4 gives the colour)
    hair_part("sweeper", "hair_short")
    hair_part("derby", "hair_short_hat")
    tuck_front(bpy.data.objects["hair_short_hat_lo"])
    hs, h1 = bpy.data.objects["hair_short"], bpy.data.objects["head_H1"]
    build_balding("hair_balding", hs, h1)
    build_balding("hair_balding_lo", hs, h1, S=8, rows=3, seg=8)
    build_balding("hair_balding_hat", hs, h1, cap=False, band_cut=band_z, fat=0.45)
    build_balding("hair_balding_hat_lo", hs, h1, S=8, rows=3, cap=False, band_cut=band_z, fat=0.45)
    # hats: today's four re-cut (same vertices, UVs, texels), and the new soft felt
    cut_pair("derby", ("hat",), "hat_derby", SLOT["hat"])
    cut_pair("cap", ("hat",), "hat_flatcap", SLOT["hat"])
    cut_pair("motorist", ("hat",), "hat_motorcap", SLOT["hat"])
    cut_pair("boater", ("hat",), "hat_boater", SLOT["hat"])
    fit = [bpy.data.objects["head_" + h] for h in ("H1", "H2", "H3", "H4", "H5")] + [bpy.data.objects["hair_short"]]
    build_softfelt("hat_softfelt", fit, S=16)
    # corners at 0 and 30 degrees, not 0 and 45: the straight side between them cut 10 mm into every forehead
    build_softfelt("hat_softfelt_lo", fit, S=8, angles=(0, 30, 80, 130, 180, 230, 280, 330),
                   clear=[bpy.data.objects["head_%s_lo" % h] for h in ("H1", "H2", "H3", "H4", "H5")] + [bpy.data.objects["hair_short_hat_lo"]],
                   rows=[(0.0004, SOFTFELT["band"] - 0.004, 0.0, 160), (-0.004, 0.070, 0.7, 80), (-0.024, SOFTFELT["crown"], 1.0, 22)])
    # moustaches: H3 = today's decal in the hair swatch; the others are new since P14
    moustache("H3", "moust_H3")
    p14()["p14_build"]()                  # moust_H1, H2, H4, H5 (extras_parts_p14.py)
    return info


def build_boy():
    info = build_heads()
    h1 = bpy.data.objects["head_B1"]
    hair_part("knickers", "hair_boy_hat")                 # today's hair under the cap
    for lo in (False, True):                              # bare-headed: new
        build_domehair("hair_boy", h1, lo=lo, thick=(0.003, 0.008, 0.009), puff=0.005, drop=(9.0, 13.0))
    cut_pair("knickers", ("hat",), "hat_cap_grey", SLOT["hat"])
    cut_pair("shirtboy", ("hat",), "hat_cap_dark", SLOT["hat"])
    return info


BUILD = {"man": build_man, "woman": build_woman, "boy": build_boy}


def part_objects():
    return sorted([o for o in bpy.data.collections[PCOLL].objects
                   if o.type == "MESH" and not o.name.startswith(("TMP_", "PV_"))], key=lambda o: o.name)


def finish(info):
    """Report + the facts the bake / merge / preview scripts need (extras-parts-work/<kit>-info.json)."""
    rep = {}
    for ob in part_objects():
        me = ob.data
        for nm in ("r2part", "nogrid", "sharp_face", "material_index"):
            a = me.attributes.get(nm)
            if a is not None:
                try:
                    me.attributes.remove(a)
                except Exception:
                    pass
        for p in me.polygons:
            p.use_smooth = True
        rep[ob.name] = tris_of(me)
    info = dict(info or {})
    info.update(kit=KIT, tris=rep, swatch=swatch_rects(), k=K, axis_y=head_axis_y(),
                eye_z=CFG["eye_z"], t=[float(x) for x in T],
                blocks={k: CFG.get(k) for k in ("skin_block", "dark_block", "faces_block", "hats_block")})
    json.dump(info, open(os.path.join(PWORK, KIT + "-info.json"), "w"), indent=1, default=lambda o: list(o))
    for n, t in rep.items():
        print("PART %-22s %5d tris" % (n, t))
    return info


def run():
    """Call open_kit() in an EARLIER execute (Blender's context is stale right after a file load)."""
    write_partmap()
    with kit_lib()["win_ctx"]():
        info = BUILD[KIT]()
        today_eyes()
        hats_clear_lo()
    info = finish(info)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SRC, "extras-parts-%s.blend" % KIT), copy=False)
    return info
