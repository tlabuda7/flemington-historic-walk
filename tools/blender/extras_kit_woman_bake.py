"""
Background extras - WOMAN kit: atlas blocks (colour x baked AO) + assets/models/extras-woman.glb.

Run in Blender after tools/blender/extras_kit_woman.py (same session, or open
assets/models/source/extras-kit-woman.blend before this script has been run on it):
    exec(open(r"<project>/tools/blender/extras_kit_woman_bake.py").read())

The man kit's bake (extras_kit_bake.py) is loaded as a library and only what differs is
overridden. Shared atlas assets/textures/extras-atlas.jpg (2048², 512 px blocks, see
extras_kit_bake.py); this kit rewrites ONLY:
    skin_woman (col 1, row 0)   head + neck + hands (MakeHuman CC0 young light female skin, painted
                                eyes, eyebrow004, lash line) - shared by both outfits
    basket     (col 1, row 2)   X6 clothes, hair, hat
    shirtwaist (col 2, row 2)   X7 clothes, hair, cloche, handbag
    props      (col 3, row 0)   ONLY the right-hand strip x 1860..2048 px (the market basket);
                                the broom's islands (x < 1856) are left untouched.
NOTE: re-running extras_kit_bake.py (the man kit) rewrites the whole props block; run this
bake again after it so the basket's texels come back.

Each outfit = ONE skinned mesh named after the outfit (`basket`, `shirtwaist`), ONE material
`extras` (no embedded texture), UV "UVMap" into the atlas. Rig + meshes scaled uniformly so the
top of her head is FINAL_H; pelvis keys levelled so the soles stand at 0. Clips Idle, Talk,
IdleBasket, Walk, and (street traffic round 2, stage B, 2026-12-02) Sit.

`Sit` (build_sit_w) is made like the man's (extras_kit.build_sit): the UAL Sitting_Idle_Loop
(kept in the kit file by extras_kit_woman.py) played twice, slowed x1.2 = 96 frames = 4.0 s, the
last frame = frame 0; then SIT_POSE turns it into a lady's seat (knees and feet together, hands
in her lap). It is built LAST, after the older clips have been scaled and levelled, so they are
not touched; it gets its own levelling (lowest point of the body on the ground). It is used only
inside the Dodge (PLAN.md T4), so it is checked only above the door line: the skirt is not made
for sitting.
To rebuild only `Sit` on the baked file (no re-bake, the meshes and the atlas stay as they are):
    EXTRAS_WOMAN_SIT_ONLY = True; exec(open(r"<project>/tools/blender/extras_kit_woman_bake.py").read())
"""
import bpy, bmesh, os, math
import numpy as np
from mathutils import Vector, Matrix

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit_bake.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False

GLB_PATH = out_path(r"assets\models\extras-woman.glb")
KIT = "woman"                      # round 2: Walk, `navy` (basket without the basket), `_lo`, `_TINT`
VARIANTS = {"navy": ("basket", ("basket",))}
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit-woman.blend")
COLL = "Extras_Woman"
WORK = "Extras_Woman_Work"
RIG = "ExtrasWoman_Rig"
FINAL_H = 1.62                     # top of her head (hats rise above it)
OUTFITS = ("basket", "shirtwaist")
OWN_BLOCKS = ("skin_woman", "basket", "shirtwaist", "props")
MAIN_PART = {"basket": "blouse", "shirtwaist": "blouse"}
PROPS_X0 = 1860                    # px: the basket's strip of the props block (broom: x < 1856)
SRC_SLOTS = ("SKIN", "HAIR", "EYE", "BLOUSE", "SKIRT", "SASH", "STOCKING", "SHOE", "STRAW", "RIBBON",
             "WICKER", "CLOTH", "BUTTON",
             "NAVY", "NAVY_SASH", "BTN_DARK", "STOCK_BLACK", "SHOE_BLACK", "STRAW_DARK", "RIBBON_BLACK",
             "HAIR_GREY", "SKIRT_TAN", "SASH_BROWN", "STOCK_TAN", "STRAW_LIGHT", "RIBBON_BROWN",
             "HAIR_DARK", "BAG", "BAG_FRAME")
PART_WEIGHT = {
    "head": 0.72, "hands": 0.28,
    "blouse": 0.22, "collar": 0.03, "sleeves": 0.15, "capfill": 0.01, "skirt": 0.22, "sash": 0.05,
    "shoes": 0.05, "legs": 0.04, "hair": 0.04, "hairvol": 0.04, "bun": 0.015, "hat": 0.09, "bag": 0.03,
    "basket": 1.0,
}
_LAYOUT_RECT = block_rect_px


def block_rect_px(name):
    if name == "props":
        return PROPS_X0, 0, 4 * BLOCK, BLOCK
    return _LAYOUT_RECT(name)


# ----------------------------------------------------------------------------------------------
# 1. source materials (the shopper's recipes + the new colours)
# ----------------------------------------------------------------------------------------------
def lash_attribute():
    """'lash' on HI_head: a soft band round the (painted) eyes, strongest on the upper lid."""
    from mathutils.bvhtree import BVHTree
    hi = bpy.data.objects["HI_head"]; eyes = bpy.data.objects["HI_eyes"]
    bt = BVHTree.FromObject(eyes, bpy.context.evaluated_depsgraph_get())
    ez = float(np.mean([v.co.z for v in eyes.data.vertices]))
    vals = []
    for v in hi.data.vertices:
        loc, n, i, d = bt.find_nearest(v.co)
        if loc is None or v.co.y > -0.09:
            vals.append(0.0); continue
        band = max(0.0, 1.0 - max(0.0, d - 0.0012) / 0.0032)
        vals.append(band * (1.0 if v.co.z > ez - 0.001 else 0.35))
    at = hi.data.attributes.get("lash") or hi.data.attributes.new("lash", "FLOAT", "POINT")
    at.data.foreach_set("value", vals)


def skin_material_w(name, with_face):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G(mat)
    skin, _ = g.img(os.path.join(MH, r"skins\young_caucasian_female\young_lightskinned_female_diffuse.png"), uv="UVMap")
    col = g.mix(1.0, skin, (1.03, 0.96, 0.92, 1.0), "MULTIPLY")
    if with_face:
        x, y, z = g.xyz()
        hz = g.nt.nodes.new("ShaderNodeAttribute"); hz.attribute_name = "hairzone"
        col = g.mix(g.m("MULTIPLY", hz.outputs["Fac"], 0.85), col, g.rgb(hexlin("4A3C32")))
        fits = brow_fits()
        brow = None
        for side in (1, -1):
            (a1, a2, a3, a4), (b1, b2, b3, b4), (u0, u1, v0, v1) = fits[side]
            u = g.m("ADD", g.m("MULTIPLY_ADD", x, a1, g.m("MULTIPLY_ADD", y, a2, g.m("MULTIPLY", z, a3))), a4)
            v = g.m("ADD", g.m("MULTIPLY_ADD", x, b1, g.m("MULTIPLY_ADD", y, b2, g.m("MULTIPLY", z, b3))), b4)
            cv = g.nt.nodes.new("ShaderNodeCombineXYZ"); g.link(u, cv.inputs[0]); g.link(v, cv.inputs[1])
            _, ba = g.img(os.path.join(MH, r"eyebrows\eyebrow004\eyebrow004.png"), vec=cv.outputs[0], extension="CLIP")
            sidemask = g.maprange(x, -0.004 * side, 0.004 * side, 0, 1)
            sidemask = g.m("MULTIPLY", sidemask, g.band(v, v0 - 0.02, v0 + 0.01, v1 - 0.01, v1 + 0.02))
            sidemask = g.m("MULTIPLY", sidemask, g.band(u, u0 - 0.02, u0 + 0.01, u1 - 0.01, u1 + 0.02))
            ba = g.m("MULTIPLY", ba, sidemask)
            brow = ba if brow is None else g.m("MAXIMUM", brow, ba)
        brow = g.m("MULTIPLY", brow, g.maprange(y, -0.06, -0.085, 0, 1))
        col = g.mix(g.m("MINIMUM", g.m("MULTIPLY", brow, 1.25), 0.88), col, g.rgb(hexlin("3A2C22")))
        la = g.nt.nodes.new("ShaderNodeAttribute"); la.attribute_name = "lash"
        col = g.mix(g.m("MULTIPLY", la.outputs["Fac"], 0.45), col, g.rgb(hexlin("3A2A20")))
        ax = g.m("ABSOLUTE", x)
        cheek = g.m("MULTIPLY", g.band(ax, 0.022, 0.034, 0.050, 0.060), g.band(z, 1.455, 1.47, 1.49, 1.50))
        cheek = g.m("MULTIPLY", cheek, g.maprange(y, -0.08, -0.11, 0, 1))
        col = g.mix(g.m("MULTIPLY", cheek, 0.10), col, g.rgb(hexlin("C4706A")))
    g.base(col)
    return mat


def straw_mat(name, light, dark, hi):
    mat = bpy.data.materials.get(name); g = G(mat)
    x, y, z = g.xyz()
    r = g.m("SQRT", g.m("ADD", g.m("MULTIPLY", x, x), g.m("MULTIPLY", g.m("ADD", y, 0.048), g.m("ADD", y, 0.048))))
    ringc = g.m("ADD", r, z)
    rings = g.maprange(g.m("SINE", g.m("MULTIPLY", ringc, 2 * math.pi / 0.0065)), -0.6, 0.9, 0, 1)
    ang = g.m("ARCTAN2", x, g.m("ADD", y, 0.048))
    plait = g.maprange(g.m("SINE", g.m("ADD", g.m("MULTIPLY", ang, 95.0), g.m("MULTIPLY", ringc, 2 * math.pi / 0.013))), -1, 1, 0, 1)
    fib = g.maprange(g.noise((600.0, 600.0, 600.0), detail=2), 0.35, 0.7, 0, 1)
    c = g.mix(g.m("MULTIPLY", rings, 0.55), g.rgb(hexlin(dark)), g.rgb(hexlin(light)))
    c = g.mix(g.m("MULTIPLY", plait, 0.25), c, g.rgb(hexlin(hi)))
    g.base(g.mix(g.m("MULTIPLY", fib, 0.2), c, g.rgb(hexlin(dark))))


def ribbon_mat(name, a, b):
    mat = bpy.data.materials.get(name); g = G(mat)
    x, y, z = g.xyz()
    rib = g.maprange(g.m("SINE", g.m("MULTIPLY", z, 2 * math.pi / 0.0016)), -1, 1, 0, 1)
    g.base(g.mix(g.m("MULTIPLY", rib, 0.4), g.rgb(hexlin(a)), g.rgb(hexlin(b))))


def stocking_mat(name, a, b, c_):
    mat = bpy.data.materials.get(name); g = G(mat)
    sep = g.nt.nodes.new("ShaderNodeSeparateXYZ"); g.link(g.geo().outputs["Normal"], sep.inputs[0])
    front = g.maprange(g.m("MULTIPLY", sep.outputs[1], -1.0), 0.3, 0.9, 0, 1)
    knit = g.maprange(g.noise((900.0, 900.0, 300.0), detail=1), 0.4, 0.6, 0, 1)
    c = g.mix(g.m("MULTIPLY", front, 0.45), g.rgb(hexlin(a)), g.rgb(hexlin(b)))
    g.base(g.mix(g.m("MULTIPLY", knit, 0.15), c, g.rgb(hexlin(c_))))


def build_source_materials():
    skin_material_w("SRC_SKIN", False)
    skin_material_w("SRC_SKIN_HI_HEAD", True)
    skin_material_w("SRC_SKIN_HI_HANDS", False)
    POP = os.path.join(TEX, "shirt_white_poplin.jpg")
    WOOL = os.path.join(TEX, "poly_wool_herringbone.jpg")
    LEA = os.path.join(TEX, "brown_leather.jpg")
    CALF = os.path.join(TEX, "shoe_black_calf.jpg")

    def tint(f):
        return lambda g, c: g.mix(1.0, c, tuple(f) + (1.0,), "MULTIPLY")

    def hem_dust(g, c, z0=0.34, z1=0.27, k=0.22):
        x, y, z = g.xyz()
        d = g.m("MULTIPLY", g.maprange(z, z0, z1, 0, 1), g.maprange(g.noise((50.0, 50.0, 50.0)), 0.3, 0.7, 0.4, 1.0))
        return g.mix(g.m("MULTIPLY", d, k), c, g.rgb(hexlin("5E574C")))
    cloth("SRC_BLOUSE", POP, 0.29, tint((1.03, 1.03, 1.03)))
    cloth("SRC_NAVY", WOOL, 0.27, lambda g, c: hem_dust(g, g.mix(1.0, c, (0.12, 0.165, 0.38, 1.0), "MULTIPLY")))
    cloth("SRC_SKIRT", WOOL, 0.27, lambda g, c: g.mix(1.0, c, (0.12, 0.165, 0.38, 1.0), "MULTIPLY"))
    cloth("SRC_NAVY_SASH", WOOL, 0.20, tint((0.09, 0.12, 0.28)))
    cloth("SRC_SKIRT_TAN", WOOL, 0.27, lambda g, c: hem_dust(g, g.mix(1.0, c, (1.15, 0.92, 0.62, 1.0), "MULTIPLY")))
    for nm, a_, b_ in (("SRC_SASH", "5E2232", "8E4255"), ("SRC_SASH_BROWN", "4A3022", "6E4C36")):
        mat = bpy.data.materials.get(nm); g = G(mat)
        sh = g.maprange(g.noise((30.0, 30.0, 220.0), detail=2), 0.35, 0.75, 0, 1)
        g.base(g.mix(g.m("MULTIPLY", sh, 0.55), g.rgb(hexlin(a_)), g.rgb(hexlin(b_))))
    stocking_mat("SRC_STOCKING", "231D1A", "4A3E37", "15110F")
    stocking_mat("SRC_STOCK_BLACK", "1A1716", "3A3431", "100E0D")
    stocking_mat("SRC_STOCK_TAN", "9A7E64", "C2A486", "8A705A")

    def shoe(g, c, base):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, base + (1.0,), "MULTIPLY")
        heel = g.maprange(z, 0.024, 0.020, 0, 1)
        c = g.mix(g.m("MULTIPLY", heel, 0.7), c, g.rgb((0.02, 0.014, 0.01, 1)))
        dust = g.m("MULTIPLY", g.maprange(z, 0.03, 0.05, 0, 1), g.maprange(g.noise((60.0, 60.0, 60.0)), 0.35, 0.7, 0, 1))
        return g.mix(g.m("MULTIPLY", dust, 0.15), c, g.rgb(hexlin("6A5E50")))
    cloth("SRC_SHOE", LEA, 0.40, lambda g, c: shoe(g, c, (0.55, 0.50, 0.46)))
    cloth("SRC_SHOE_BLACK", CALF, 0.40, lambda g, c: shoe(g, c, (1.0, 1.0, 1.0)))
    straw_mat("SRC_STRAW", "DCC48A", "B39250", "E6D39C")
    straw_mat("SRC_STRAW_LIGHT", "E2CF9C", "C2A468", "EEE0B4")
    straw_mat("SRC_STRAW_DARK", "4A3E30", "2C241C", "5C4E3C")
    ribbon_mat("SRC_RIBBON", "1C2133", "323A55")
    ribbon_mat("SRC_RIBBON_BLACK", "121212", "262626")
    ribbon_mat("SRC_RIBBON_BROWN", "3A2618", "56392A")
    mat = bpy.data.materials.get("SRC_WICKER"); g = G(mat)
    x, y, z = g.xyz()
    weav = g.m("SINE", g.m("MULTIPLY", z, 2 * math.pi / 0.011))
    stake = g.m("SINE", g.m("MULTIPLY", g.m("ADD", x, y), 2 * math.pi / 0.022))
    wv = g.maprange(g.m("MULTIPLY", weav, stake), -0.6, 0.6, 0, 1)
    rows = g.maprange(g.m("ABSOLUTE", g.m("SINE", g.m("MULTIPLY", z, 2 * math.pi / 0.022))), 0.0, 0.25, 0, 1)
    c = g.mix(wv, g.rgb(hexlin("6E4A26")), g.rgb(hexlin("B08A55")))
    c = g.mix(g.m("MULTIPLY", g.m("SUBTRACT", 1.0, rows), 0.5), c, g.rgb(hexlin("4A3018")))
    g.base(c)
    mat = bpy.data.materials.get("SRC_CLOTH"); g = G(mat)        # white cloth with a blue check
    x, y, z = g.xyz()
    a = g.maprange(g.m("SINE", g.m("MULTIPLY", g.m("ADD", x, z), 2 * math.pi / 0.024)), -0.05, 0.05, 0, 1)
    b = g.maprange(g.m("SINE", g.m("MULTIPLY", g.m("SUBTRACT", y, z), 2 * math.pi / 0.024)), -0.05, 0.05, 0, 1)
    both = g.m("MULTIPLY", a, b)
    one = g.m("SUBTRACT", g.m("ADD", a, b), g.m("MULTIPLY", both, 2.0))
    c = g.mix(g.m("MULTIPLY", one, 0.5), g.rgb(hexlin("EFE8DC")), g.rgb(hexlin("4A64A0")))
    g.base(g.mix(both, c, g.rgb(hexlin("34508C"))))
    mat = bpy.data.materials.get("SRC_HAIR"); g = G(mat); g.base(hair_colour_x(g, hexlin("5A3F2C")))
    mat = bpy.data.materials.get("SRC_HAIR_GREY"); g = G(mat); g.base(hair_colour_x(g, hexlin("8C847C")))
    mat = bpy.data.materials.get("SRC_HAIR_DARK"); g = G(mat); g.base(hair_colour_x(g, hexlin("2C2018")))
    mat = bpy.data.materials.get("SRC_EYE"); g = G(mat)
    c, _ = g.img(os.path.join(MH, r"eyes\materials\brownlight_eye.png"), uv="UVMap")
    g.base(g.mix(1.0, c, (1.0, 0.97, 0.94, 1.0), "MULTIPLY"))
    flat("SRC_BUTTON", "E6E0D4")
    flat("SRC_BTN_DARK", "16161C")
    cloth("SRC_BAG", LEA, 0.15, tint((0.30, 0.24, 0.22)))
    flat("SRC_BAG_FRAME", "2A211C", 0.1)


# ----------------------------------------------------------------------------------------------
# 2. bakes (rest pose): colour, then AO one outfit at a time (+ the shared head and hands)
# ----------------------------------------------------------------------------------------------
REBAKE = {
    o: (("blouse", ("collar", "sash", "sleeves")), ("skirt", ("sash",)), ("legs", ("skirt", "shoes")),
        ("hair", ("hat", "bun")), ("sleeves", ("hands", "blouse", "capfill", "collar", prop)),
        ("hairvol", ("hat", "bun", "hair", "head")))
    for o, prop in (("basket", "basket"), ("shirtwaist", "bag"))
}


def bake_all():
    sc = bpy.context.scene
    try:
        sc.render.engine = "CYCLES"
    except TypeError as e:
        print("engine", e)
    sc.cycles.device = "GPU"
    sc.cycles.samples = 64
    arm = bpy.data.objects[RIG]
    arm.data.pose_position = "REST"
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.name.startswith("PART_"):
            o.hide_render = True
    P = kit_parts()
    for ob in P:
        ob.hide_render = False
        ob.hide_set(False)
        ob.data.uv_layers.active = ob.data.uv_layers["Atlas"]
    head = bpy.data.objects["PART_basket_head"]; hands = bpy.data.objects["PART_basket_hands"]
    hi_head, hi_hands, hi_eyes = (bpy.data.objects[n] for n in ("HI_head", "HI_hands", "HI_eyes"))
    for hi, mname in ((hi_head, "SRC_SKIN_HI_HEAD"), (hi_hands, "SRC_SKIN_HI_HANDS"), (hi_eyes, "SRC_EYE")):
        hi.data.materials.clear(); hi.data.materials.append(bpy.data.materials[mname])
        hi.data.uv_layers.active = hi.data.uv_layers["UVMap"]
    col = new_image("EXW_atlas_colour", (0.5, 0.5, 0.5, 1))
    src_mats = [bpy.data.materials["SRC_" + k] for k in SRC_SLOTS]
    set_target(src_mats, col)
    sc.render.bake.target = "IMAGE_TEXTURES"
    others = [o for o in P if o not in (head, hands)]
    select_only(others, others[0])
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=False, use_clear=True, margin=6)
    work = bpy.data.collections[WORK]
    work.hide_render = False
    for lo, his in ((head, (hi_head, hi_eyes)), (hands, (hi_hands,))):
        for hi in his:
            hi.hide_render = False; hi.hide_set(False)
        select_only(list(his) + [lo], lo)
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                            cage_extrusion=0.008, max_ray_distance=0.03, use_clear=False, margin=6)
        for hi in his:
            hi.hide_render = True; hi.hide_set(True)
    work.hide_render = True
    ao = new_image("EXW_atlas_ao", (1, 1, 1, 1), noncolor=True)
    set_target(src_mats, ao)
    if sc.world is None:
        sc.world = bpy.data.worlds.new("World")
    sc.world.light_settings.distance = 0.12
    sc.cycles.samples = 128
    shared = (head, hands)

    def obj(outfit, part):
        return bpy.data.objects.get(f"PART_{outfit}_{part}") or (head if part == "head" else None)
    for i, outfit in enumerate(OUTFITS):
        mine = [o for o in P if o.get("outfit") == outfit and o not in shared]
        for o in P:
            o.hide_render = not (o in mine or o in shared)
        sel = mine + (list(shared) if i == 0 else [])
        select_only(sel, sel[0])
        bpy.ops.object.bake(type="AO", use_selected_to_active=False, use_clear=(i == 0), margin=6)
        for tgt, hide in REBAKE[outfit]:
            t = obj(outfit, tgt)
            hs = [h for h in (obj(outfit, n) for n in hide) if h is not None]
            for h in hs:
                h.hide_render = True
            select_only([t], t)
            bpy.ops.object.bake(type="AO", use_selected_to_active=False, use_clear=False, margin=3)
            for h in hs:
                h.hide_render = False
    for o in P:
        o.hide_render = False
    # capfill: no crease shading (cloth colour where it shows behind the shoulder)
    wm = bpy.data.materials.get("EXW_BAKE_WHITE") or bpy.data.materials.new("EXW_BAKE_WHITE")
    gw = G(wm)
    em = gw.nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (1, 1, 1, 1)
    gw.link(em.outputs[0], gw.out.inputs[0])
    set_target([wm], ao)
    for outfit in OUTFITS:
        ob_w = bpy.data.objects.get(f"PART_{outfit}_capfill")
        if ob_w is None:
            continue
        saved = [s.material for s in ob_w.material_slots]
        for s in ob_w.material_slots:
            s.material = wm
        select_only([ob_w], ob_w)
        bpy.ops.object.bake(type="EMIT", use_selected_to_active=False, use_clear=False, margin=4)
        for s, m in zip(ob_w.material_slots, saved):
            s.material = m
    bpy.data.materials.remove(wm)
    for o in P:
        o.hide_render = False
    arm.data.pose_position = "POSE"
    return col, ao


def compose(col, ao):
    """As extras_kit_bake.compose (colour x AO into the owned blocks of the existing atlas), but
    in the props block only the columns x >= PROPS_X0 are written (the broom keeps its texels)."""
    c = np.empty(SIZE * SIZE * 4, np.float32); col.pixels.foreach_get(c); c = c.reshape(SIZE, SIZE, 4)
    a = np.empty(SIZE * SIZE * 4, np.float32); ao.pixels.foreach_get(a); a = a.reshape(SIZE, SIZE, 4)[..., 0]
    shade = 0.32 + 0.68 * np.clip(a, 0, 1) ** 0.8
    new = c.copy()
    new[..., :3] = c[..., :3] * shade[..., None]
    base = np.full((SIZE, SIZE, 4), 0.5, np.float32); base[..., 3] = 1.0
    if os.path.exists(ATLAS_PATH):
        old = bpy.data.images.load(ATLAS_PATH, check_existing=False)
        if tuple(old.size) == (SIZE, SIZE):
            old.pixels.foreach_get(base.ravel())
        bpy.data.images.remove(old)
    for b in OWN_BLOCKS:
        x0, y0, x1, y1 = _LAYOUT_RECT(b)
        r0, r1 = SIZE - y1, SIZE - y0
        blk = new[r0:r1, x0:x1, :3]
        valid = c[r0:r1, x0:x1, :3].max(-1) > 1e-4
        filled = push_pull(blk, valid)
        xs = max(x0, PROPS_X0) if b == "props" else x0
        base[r0:r1, xs:x1, :3] = filled[:, xs - x0:, :]
    im = bpy.data.images.get("EX_atlas")
    if im:
        bpy.data.images.remove(im)
    im = bpy.data.images.new("EX_atlas", SIZE, SIZE, alpha=False)
    im.pixels.foreach_set(base.ravel())
    im.filepath_raw = ATLAS_PATH
    im.file_format = "JPEG"
    try:
        im.save(filepath=ATLAS_PATH, quality=85)
    except TypeError:
        im.save()
    bpy.data.images.remove(im)
    im2 = bpy.data.images.get("extras-atlas")
    if im2:
        bpy.data.images.remove(im2)
    im2 = bpy.data.images.load(ATLAS_PATH, check_existing=False)
    im2.name = "extras-atlas"
    print("ATLAS", ATLAS_PATH, os.path.getsize(ATLAS_PATH), "bytes; blocks written", OWN_BLOCKS,
          "(props: x >=", PROPS_X0, "px only)")
    return im2


# ----------------------------------------------------------------------------------------------
# 3. join, scale, level, export
# ----------------------------------------------------------------------------------------------
def skin_copies():
    """`shirtwaist` gets its own copy of the shared head + hands (same Atlas UVs in skin_woman)."""
    for part in ("head", "hands"):
        src = bpy.data.objects[f"PART_basket_{part}"]
        nm = f"PART_shirtwaist_{part}"
        old = bpy.data.objects.get(nm)
        if old:
            bpy.data.objects.remove(old)
        ob = src.copy(); ob.data = src.data.copy()
        ob.name = ob.data.name = nm
        ob["outfit"] = "shirtwaist"
        for c in src.users_collection:
            c.objects.link(ob)


def rescale_w(arm, bodies):
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    top = max(v.co.z for v in bpy.data.objects["SRC_Body"].data.vertices)
    arm.data.pose_position = "POSE"
    k = FINAL_H / top
    if abs(k - 1.0) > 1e-4:
        arm.scale = (k, k, k)
        bpy.context.view_layer.update()
        select_only([arm] + bodies, arm)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        for act in bpy.data.actions:
            for fc in iter_fcurves(act):
                if fc.data_path.endswith(".location"):
                    for kp in fc.keyframe_points:
                        kp.co.y *= k; kp.handle_left.y *= k; kp.handle_right.y *= k
    for b in bodies:
        print("HEIGHT", b.name, [round(v, 4) for v in rest_height(arm, [b])])
    print("RESCALE", round(k, 5), "head top", round(top, 4), "->", round(top * k, 4))
    return k


def _assign(arm, act):
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def _low(body):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg); me = ev.to_mesh()
    z = min(v.co.z for v in me.vertices)
    ev.to_mesh_clear()
    return z


def level_soles(body, clips=("Idle", "Talk", "IdleBasket", "Walk")):
    arm = bpy.data.objects[RIG]
    for act in clips:
        a = bpy.data.actions[act]
        _assign(arm, a)
        lows = []
        for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, 6):
            bpy.context.scene.frame_set(f)
            lows.append(_low(body))
        dz = -float(np.mean(lows))
        d_local = arm.data.bones["pelvis"].matrix_local.to_3x3().inverted() @ Vector((0, 0, dz))
        for fc in iter_fcurves(a):
            if fc.data_path == 'pose.bones["pelvis"].location':
                for kp in fc.keyframe_points:
                    for attr in ("co", "handle_left", "handle_right"):
                        vv = getattr(kp, attr); vv.y += d_local[fc.array_index]
        lows2 = []
        for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, 6):
            bpy.context.scene.frame_set(f)
            lows2.append(_low(body))
        print("LEVEL", act, "pelvis", round(dz * 1000, 1), "mm; soles now", round(min(lows2), 4), round(max(lows2), 4))
    _assign(arm, None)


SIT_SRC = "Sitting_Idle_Loop"
# lady's seat, in degrees about the armature axes (x = her left, y = back, z = up), applied to the
# UAL pose on every frame: thighs turned in (knees together), feet brought under the knees; the
# UAL arms already rest the hands on the thighs, so the arm and spine terms stay 0
SIT_POSE = dict(thigh_in=6.0, calf_in=2.0, upperarm=(0.0, 0.0, 0.0), lowerarm=(0.0, 0.0, 0.0), spine=0.0)


def _rot_world(arm, pb, axis, deg):
    """Turn a pose bone about an armature-space axis through its head (children follow)."""
    if abs(deg) < 1e-6:
        return
    M = pb.matrix.copy()
    R = Matrix.Rotation(math.radians(deg), 4, Vector(axis))
    h = M.translation.copy()
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ M
    bpy.context.view_layer.update()


def build_sit_w(arm, slow=1.2, cycles=2):
    src = bpy.data.actions.get(SIT_SRC)
    if src is None:
        print("SIT: no", SIT_SRC, "(run extras_kit_woman.py of 2026-12-02 or later first)")
        return None
    ad = arm.animation_data
    for tr in list(ad.nla_tracks):
        if tr.name == "Sit":
            ad.nla_tracks.remove(tr)
    old = bpy.data.actions.get("Sit")
    if old:
        bpy.data.actions.remove(old)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    f0 = src.frame_range[0]
    L = src.frame_range[1] - f0
    total = int(round(cycles * L * slow))
    curves = [(fc.data_path.split('"')[1], fc.data_path.rsplit(".", 1)[1], fc.array_index, fc)
              for fc in iter_fcurves(src) if fc.data_path.startswith('pose.bones["')]
    sit = bpy.data.actions.new("Sit")
    sit.use_fake_user = True
    ad.action = sit
    P = arm.pose.bones
    S = SIT_POSE
    edited = ("thigh_l", "thigh_r", "calf_l", "calf_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r",
              "spine_01", "spine_02")
    for f in range(total + 1):
        t = f0 + ((f / slow) % L if f < total else 0.0)
        touched = {}
        for bone, prop, idx, fc in curves:
            pb = P.get(bone)
            if pb is None:
                continue
            getattr(pb, prop)[idx] = fc.evaluate(t)
            touched[(bone, prop)] = pb
        bpy.context.view_layer.update()
        for sd, sg in (("l", 1.0), ("r", -1.0)):
            _rot_world(arm, P["thigh_" + sd], (0, 0, 1), -sg * S["thigh_in"])
            _rot_world(arm, P["calf_" + sd], (0, 1, 0), sg * S["calf_in"])
            ua, la = S["upperarm"], S["lowerarm"]
            _rot_world(arm, P["upperarm_" + sd], (1, 0, 0), ua[0])
            _rot_world(arm, P["upperarm_" + sd], (0, 1, 0), sg * ua[1])
            _rot_world(arm, P["upperarm_" + sd], (0, 0, 1), sg * ua[2])
            _rot_world(arm, P["lowerarm_" + sd], (1, 0, 0), la[0])
            _rot_world(arm, P["lowerarm_" + sd], (0, 1, 0), sg * la[1])
            _rot_world(arm, P["lowerarm_" + sd], (0, 0, 1), sg * la[2])
        _rot_world(arm, P["spine_01"], (1, 0, 0), S["spine"])
        for b in edited:
            touched[(b, "rotation_quaternion")] = P[b]
        for (bone, prop), pb in touched.items():
            pb.keyframe_insert(prop, frame=f, group=bone)
    # no quaternion sign flips between frames (the exporter samples; a flip would spin a limb)
    groups = {}
    for fc in iter_fcurves(sit):
        if fc.data_path.endswith("rotation_quaternion"):
            groups.setdefault(fc.data_path, {})[fc.array_index] = fc
    for fcs in groups.values():
        if len(fcs) < 4:
            continue
        prev = None
        for i in range(len(fcs[0].keyframe_points)):
            q = [fcs[k].keyframe_points[i].co.y for k in range(4)]
            if prev is not None and sum(a * b for a, b in zip(q, prev)) < 0:
                q = [-v for v in q]
                for k in range(4):
                    fcs[k].keyframe_points[i].co.y = q[k]
            prev = q
    # exact loop seam: the last key = the first
    for fc in iter_fcurves(sit):
        kps = fc.keyframe_points
        kps[-1].co.y = kps[0].co.y
        for kp in kps:
            kp.interpolation = "LINEAR"
    sit.use_frame_range = True
    sit.frame_start, sit.frame_end = 0, total
    ad.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    tr = ad.nla_tracks.new()
    tr.name = "Sit"
    st = tr.strips.new("Sit", 0, sit)
    st.name = "Sit"
    tr.mute = True
    print("SIT clip", total, "frames; pose", SIT_POSE)
    return sit


def sit_report(arm, body):
    """Numbers the vehicles' seat points need (tools/blender/vehicles.py KIT_SIT)."""
    a = bpy.data.actions["Sit"]
    _assign(arm, a)
    rows = []
    for f in range(0, int(a.frame_range[1]) + 1, 8):
        bpy.context.scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg); me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
        ev.to_mesh_clear()
        co = co.reshape(-1, 3)
        pel = (arm.matrix_world @ arm.pose.bones["pelvis"].matrix).translation
        butt = co[(co[:, 1] > pel.y - 0.05) & (co[:, 2] < pel.z + 0.05)]
        rows.append((float(butt[:, 2].min()), float(co[co[:, 2] < pel.z + 0.25][:, 1].max()), float(co[:, 2].max()),
                     float(co[:, 2].min())))
    _assign(arm, None)
    r = np.array(rows)
    print("SIT_REPORT woman (%s): seat %.3f back %.3f top %.3f lowest %.4f .. %.4f"
          % (body.name, r[:, 0].min(), r[:, 1].max(), r[:, 2].max(), r[:, 3].min(), r[:, 3].max()))


def sit_stage(arm, bodies):
    if build_sit_w(arm) is None:
        return
    level_soles(bodies[0], clips=("Sit",))
    sit_report(arm, bodies[0])
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.scene.frame_set(0)


def sit_only():
    """Rebuild `Sit` on the baked file and export again; meshes, older clips and atlas untouched."""
    with win_ctx():
        arm = bpy.data.objects[RIG]
        names = list(arm.get("export_meshes", []))
        bodies = [bpy.data.objects[n] for n in names]
        sit_stage(arm, bodies)
        export(arm, bodies)
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)


def run():
    with win_ctx():
        for o in bpy.data.collections[COLL].objects:
            o.hide_set(False)
        lash_attribute()
        build_source_materials()
        make_atlas_uvs()
        col, ao = bake_all()
        atlas = compose(col, ao)
        arm, bodies = join_outfits(atlas)
        bodies = round2_meshes(arm, bodies)
        rescale_w(arm, bodies)
        level_soles(bodies[0])
        walk_speed(arm)
        arm["export_meshes"] = [b.name for b in bodies]
        sit_stage(arm, bodies)                 # last: nothing above depends on it
        export(arm, bodies)
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if globals().get("EXTRAS_WOMAN_SIT_ONLY"):
    sit_only()
elif not globals().get("EXTRAS_WOMAN_LIB_ONLY"):
    run()
