"""
Background extras - BOY kit: atlas blocks (colour x baked AO) + assets/models/extras-boy.glb.

Run in Blender after tools/blender/extras_kit_boy.py (same session, or open
assets/models/source/extras-kit-boy.blend before this script has been run on it):
    exec(open(r"<project>/tools/blender/extras_kit_boy_bake.py").read())

The man kit's bake (extras_kit_bake.py) is loaded as a library and only what differs is
overridden. Shared atlas assets/textures/extras-atlas.jpg (2048², 512 px blocks, see
extras_kit_bake.py); this kit rewrites ONLY:
    skin_boy   (col 2, row 0)   head + neck + hands (MakeHuman CC0 young light male skin, painted
                                eyes + brows) - shared by both outfits
    knickers   (col 0, row 2)   X5 clothes, hair, newsboy cap (braces + shirt buttons painted)
    shoeshine  (col 3, row 2)   X8 clothes, hair, flat cap
    boyprops   (col 2, row 3)   the first "spare" block: shoeshine box, brush, rag
Every other block of the existing atlas is kept as it is (only JPEG re-encode noise).

Each outfit = ONE skinned mesh named after the outfit (`knickers`, `shoeshine`), ONE material
`extras` (no embedded texture), UV "UVMap" into the atlas. No rescale here: extras_kit_boy.py
already warped the kit to its final size (head top 1.48 m) and levelled every clip.
Clips Idle, Kneel, Sit.
"""
import bpy, bmesh, os, math
import numpy as np
from mathutils import Vector

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit_bake.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False

GLB_PATH = out_path(r"assets\models\extras-boy.glb")
KIT = "boy"                        # round 2: Walk, Crouch, `shirtboy` (shoeshine without his kit), `_lo`, `_TINT`
VARIANTS = {"shirtboy": ("shoeshine", ("box", "brush", "rag"))}
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit-boy.blend")
COLL = "Extras_Boy"
WORK = "Extras_Boy_Work"
RIG = "ExtrasBoy_Rig"
OUTFITS = ("knickers", "shoeshine")
OWN_BLOCKS = ("skin_boy", "knickers", "shoeshine", "boyprops")
LAYOUT = dict(LAYOUT, boyprops=(2, 3))
MAIN_PART = {"knickers": "shirt", "shoeshine": "vest"}
PART_WEIGHT = dict(PART_WEIGHT, shirt=0.30, vest=0.24, front=0.06, sleeves=0.15, trousers=0.26, shoes=0.08,
                   hat=0.08, hair=0.07, box=0.55, brush=0.20, rag=0.25)
CLIPS = ("Idle", "Kneel", "Sit", "Walk", "Crouch")


def warp():
    w = bpy.context.scene.get("boy_warp")
    return tuple(w) if w else (0.853, 0.81, 0.81, 0.92, 1.475, 1.716)


# ----------------------------------------------------------------------------------------------
# 1. source materials (final, boy-sized object space)
# ----------------------------------------------------------------------------------------------
def skin_material_b(name, with_face):
    """extras_kit_bake.skin_material_x with a younger, less sunburnt tint."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G(mat)
    skin, _ = g.img(os.path.join(MH, r"skins\young_caucasian_male\young_lightskinned_male_diffuse.png"), uv="UVMap")
    col = g.mix(1.0, skin, (1.06, 0.96, 0.90, 1.0), "MULTIPLY")
    if with_face:
        x, y, z = g.xyz()
        hz = g.nt.nodes.new("ShaderNodeAttribute"); hz.attribute_name = "hairzone"
        col = g.mix(g.m("MULTIPLY", hz.outputs["Fac"], 0.92), col, g.rgb(hexlin("5A3F2A")))
        fits = brow_fits()
        brow = None
        for side in (1, -1):
            (a1, a2, a3, a4), (b1, b2, b3, b4), (u0, u1, v0, v1) = fits[side]
            u = g.m("ADD", g.m("MULTIPLY_ADD", x, a1, g.m("MULTIPLY_ADD", y, a2, g.m("MULTIPLY", z, a3))), a4)
            v = g.m("ADD", g.m("MULTIPLY_ADD", x, b1, g.m("MULTIPLY_ADD", y, b2, g.m("MULTIPLY", z, b3))), b4)
            cv = g.nt.nodes.new("ShaderNodeCombineXYZ"); g.link(u, cv.inputs[0]); g.link(v, cv.inputs[1])
            _, ba = g.img(os.path.join(MH, r"eyebrows\eyebrow001\eyebrow001.png"), vec=cv.outputs[0], extension="CLIP")
            sidemask = g.maprange(x, -0.004 * side, 0.004 * side, 0, 1)
            sidemask = g.m("MULTIPLY", sidemask, g.band(v, v0 - 0.02, v0 + 0.01, v1 - 0.01, v1 + 0.02))
            sidemask = g.m("MULTIPLY", sidemask, g.band(u, u0 - 0.02, u0 + 0.01, u1 - 0.01, u1 + 0.02))
            ba = g.m("MULTIPLY", ba, sidemask)
            brow = ba if brow is None else g.m("MAXIMUM", brow, ba)
        brow = g.m("MULTIPLY", brow, g.maprange(y, -0.05, -0.075, 0, 1))
        brow = g.m("POWER", brow, 0.7)
        col = g.mix(g.m("MINIMUM", g.m("MULTIPLY", brow, 1.3), 0.85), col, g.rgb(hexlin("5A4030")))
    g.base(col)
    return mat


def stocking_mat(name, a, b, c_):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G(mat)
    sep = g.nt.nodes.new("ShaderNodeSeparateXYZ"); g.link(g.geo().outputs["Normal"], sep.inputs[0])
    front = g.maprange(g.m("MULTIPLY", sep.outputs[1], -1.0), 0.3, 0.9, 0, 1)
    knit = g.maprange(g.noise((900.0, 900.0, 300.0), detail=1), 0.4, 0.6, 0, 1)
    c = g.mix(g.m("MULTIPLY", front, 0.45), g.rgb(hexlin(a)), g.rgb(hexlin(b)))
    x, y, z = g.xyz()
    dust = g.m("MULTIPLY", g.maprange(z, 0.16, 0.06, 0, 1), g.maprange(g.noise((50.0, 50.0, 50.0)), 0.3, 0.7, 0.4, 1.0))
    c = g.mix(g.m("MULTIPLY", dust, 0.30), c, g.rgb(hexlin("5E574C")))
    g.base(g.mix(g.m("MULTIPLY", knit, 0.15), c, g.rgb(hexlin(c_))))
    return mat


def build_source_materials_boy():
    build_source_materials()                 # the man kit's recipes (SHOE, WC_DARK, BRACES, HAIR, EYE ...)
    skin_material_b("SRC_SKIN", False)
    skin_material_b("SRC_SKIN_HI_HEAD", True)
    skin_material_b("SRC_SKIN_HI_HANDS", False)
    mat = bpy.data.materials.get("SRC_HAIR"); g = G(mat); g.base(hair_colour_x(g, hexlin("5A3F28")))
    s_b, sx, sy, hs, az, top = warp()
    HERR = os.path.join(TEX, "suit_charcoal_herringbone.jpg")
    WOOL = os.path.join(TEX, "poly_wool_herringbone.jpg")
    POP = os.path.join(TEX, "shirt_white_poplin.jpg")
    CALF = os.path.join(TEX, "shoe_black_calf.jpg")

    def shirt_boy(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (1.0, 0.98, 0.94, 1.0), "MULTIPLY")
        dust = g.maprange(g.noise((25.0, 25.0, 25.0)), 0.45, 0.75, 0.0, 0.12)
        c = g.mix(dust, c, g.rgb(hexlin("B0A694")))
        ax = g.m("ABSOLUTE", x)
        # placket buttons down the front
        btn = g.m("MULTIPLY", g.maprange(ax, 0.0040, 0.0022, 0, 1),
                  g.maprange(g.m("FRACT", g.m("DIVIDE", g.m("SUBTRACT", z, 0.90), 0.062)), 0.14, 0.06, 0, 1))
        btn = g.m("MULTIPLY", btn, g.m("MULTIPLY", g.band(z, 0.89, 0.90, 1.17, 1.18), g.maprange(y, -0.04, -0.06, 0, 1)))
        c = g.mix(g.m("MULTIPLY", btn, 0.6), c, g.rgb(hexlin("CFC7B8")))
        # braces (front and back, over the shoulders): 1.6 cm dark brown straps
        xc = g.m("ADD", 0.046, g.m("MULTIPLY", g.m("SUBTRACT", z, 0.88), 0.035))
        br = g.maprange(g.m("ABSOLUTE", g.m("SUBTRACT", ax, xc)), 0.0095, 0.0075, 0, 1)
        br = g.m("MULTIPLY", br, g.band(z, 0.86, 0.875, 1.195, 1.205))
        return g.mix(br, c, g.rgb(hexlin("3A2A1E")))
    cloth("SRC_SHIRT_BOY", POP, 0.29, shirt_boy)

    def shirt_grey(g, c):
        c = g.mix(1.0, c, (0.50, 0.51, 0.52, 1.0), "MULTIPLY")
        v = g.maprange(g.noise((300.0, 300.0, 40.0), detail=2), 0.3, 0.7, 0.88, 1.12)
        c = g.mix(1.0, c, v, "MULTIPLY")
        dust = g.maprange(g.noise((25.0, 25.0, 25.0)), 0.45, 0.75, 0.0, 0.15)
        return g.mix(dust, c, g.rgb(hexlin("8C8474")))
    cloth("SRC_SHIRT_GREY", POP, 0.29, shirt_grey)

    def knick(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (0.95, 0.90, 0.85, 1.0), "MULTIPLY")
        zb = 0.44 * s_b
        band = g.band(z, zb - 0.002, zb + 0.002, zb + 0.016, zb + 0.020)          # buttoned knee band
        c = g.mix(g.m("MULTIPLY", band, 0.55), c, g.rgb(hexlin("141414")))
        dust = g.m("MULTIPLY", g.maprange(z, zb + 0.12, zb, 0, 1), g.maprange(g.noise((40.0, 40.0, 40.0)), 0.3, 0.7, 0.3, 1.0))
        return g.mix(g.m("MULTIPLY", dust, 0.30), c, g.rgb(hexlin("5E574C")))
    cloth("SRC_KNICKERS", HERR, 0.27, knick)
    stocking_mat("SRC_STOCK_DARK", "1E1A18", "3C3430", "131010")

    def scuff(g, c):
        x, y, z = g.xyz()
        dust = g.m("MULTIPLY", g.maprange(z, 0.08, 0.02, 0.2, 1), g.maprange(g.noise((45.0, 45.0, 45.0)), 0.25, 0.7, 0.4, 1.0))
        c = g.mix(g.m("MULTIPLY", dust, 0.55), c, g.rgb(hexlin("6A6052")))
        sc_ = g.maprange(g.noise((140.0, 140.0, 140.0), detail=3), 0.62, 0.72, 0, 1)
        return g.mix(g.m("MULTIPLY", sc_, 0.5), c, g.rgb(hexlin("5A4A3A")))
    cloth("SRC_BOOT_SCUFF", CALF, 0.40, scuff)

    def tweed(f):
        return lambda g, c: g.mix(1.0, c, tuple(f) + (1.0,), "MULTIPLY")
    cloth("SRC_TWEED_GREY", WOOL, 0.12, tweed((0.95, 0.94, 0.90)))
    cloth("SRC_TWEED_DARK", WOOL, 0.12, tweed((0.50, 0.50, 0.50)))

    def rag(g, c):
        c = g.mix(1.0, c, (0.86, 0.80, 0.68, 1.0), "MULTIPLY")
        blot = g.maprange(g.noise((14.0, 14.0, 14.0), detail=4), 0.50, 0.72, 0.0, 0.35)
        return g.mix(blot, c, g.rgb(hexlin("4A3626")))           # shoe-black smudges
    cloth("SRC_RAG", POP, 0.15, rag)

    def wood(name, a, b, dark, plank=0.085):
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        g = G(mat)
        x, y, z = g.xyz()
        grain = g.maprange(g.noise((6.0, 6.0, 160.0), detail=3), 0.3, 0.7, 0, 1)
        c = g.mix(grain, g.rgb(hexlin(a)), g.rgb(hexlin(b)))
        seam = g.maprange(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", z, plank)), 0.5)), 0.47, 0.495, 0, 1)
        c = g.mix(g.m("MULTIPLY", seam, 0.8), c, g.rgb(hexlin(dark)))
        wear = g.maprange(g.noise((20.0, 20.0, 20.0), detail=3), 0.55, 0.75, 0, 0.35)
        g.base(g.mix(wear, c, g.rgb(hexlin("3A3026"))))
    wood("SRC_BOX_WOOD", "7A5A3A", "9A7650", "2A1C12")
    wood("SRC_BOX_DARK", "4A3222", "5E4230", "1E140C", plank=10.0)
    flat("SRC_BRUSH_WOOD", "9A7048", 0.15)
    flat("SRC_BRISTLE", "1C1814", 0.2, 400.0)
    # file images reused from an earlier load can come back with an empty pixel buffer (seen as black
    # cloth in the bake): reload every file image the recipes use
    for im in bpy.data.images:
        if im.source == "FILE" and im.filepath and os.path.exists(bpy.path.abspath(im.filepath)):
            im.reload()


# ----------------------------------------------------------------------------------------------
# 2. bakes (rest pose): colour, then AO one outfit at a time (+ the shared head and hands)
# ----------------------------------------------------------------------------------------------
REBAKE = {
    "knickers": (("trousers", ("shirt",)), ("sleeves", ("shirt", "hands")), ("hair", ("hat",))),
    "shoeshine": (("trousers", ("vest",)), ("front", ("vest", "rag")), ("sleeves", ("vest", "hands")),
                  ("vest", ("rag",)), ("hair", ("hat",)), ("brush", ("hands",)),
                  ("box", ("vest", "front", "sleeves", "trousers", "shoes", "hat", "hair", "rag", "brush", "head"))),
}


def used_slots(P):
    s = set()
    for ob in P:
        for p in ob.data.polygons:
            m = ob.data.materials[p.material_index]
            s.add(m.name[4:])
    return sorted(s)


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
    head = bpy.data.objects["PART_knickers_head"]; hands = bpy.data.objects["PART_knickers_hands"]
    hi_head, hi_hands, hi_eyes = (bpy.data.objects[n] for n in ("HI_head", "HI_hands", "HI_eyes"))
    for hi, mname in ((hi_head, "SRC_SKIN_HI_HEAD"), (hi_hands, "SRC_SKIN_HI_HANDS"), (hi_eyes, "SRC_EYE")):
        hi.data.materials.clear(); hi.data.materials.append(bpy.data.materials[mname])
        hi.data.uv_layers.active = hi.data.uv_layers["UVMap"]
    slots = used_slots(P)
    print("SLOTS used", slots)
    col = new_image("EXB_atlas_colour", (0.5, 0.5, 0.5, 1))
    # EVERY material in the parts' slot lists gets the bake target (also the unused man-kit slots):
    # otherwise Cycles bakes into the active node of those materials = their cloth photo
    src_mats = sorted({m for ob in P for m in ob.data.materials if m is not None}, key=lambda m: m.name)
    for m in src_mats:
        if m.node_tree is None:
            G(m).base(hexlin("808080"))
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
    ao = new_image("EXB_atlas_ao", (1, 1, 1, 1), noncolor=True)
    set_target(src_mats, ao)
    if sc.world is None:
        sc.world = bpy.data.worlds.new("World")
    sc.world.light_settings.distance = 0.12
    sc.cycles.samples = 128
    shared = (head, hands)

    def obj(outfit, part):
        if part in ("head", "hands"):
            return head if part == "head" else hands
        return bpy.data.objects.get(f"PART_{outfit}_{part}")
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
    arm.data.pose_position = "POSE"
    return col, ao


def skin_copies():
    """`shoeshine` gets its own copy of the shared head + hands (same Atlas UVs in skin_boy)."""
    for part in ("head", "hands"):
        src = bpy.data.objects[f"PART_knickers_{part}"]
        nm = f"PART_shoeshine_{part}"
        old = bpy.data.objects.get(nm)
        if old:
            bpy.data.objects.remove(old)
        ob = src.copy(); ob.data = src.data.copy()
        ob.name = ob.data.name = nm
        ob["outfit"] = "shoeshine"
        for c in src.users_collection:
            c.objects.link(ob)


def _assign(arm, act):
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def report(arm, bodies):
    for b in bodies:
        lo, hi = rest_height(arm, [b])
        print("HEIGHT", b.name, "soles", round(lo, 4), "top (incl. cap)", round(hi, 4))
    for act in CLIPS:
        a = bpy.data.actions.get(act)
        if a is None:
            continue
        _assign(arm, a)
        lows = []
        for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, 6):
            bpy.context.scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            ev = bodies[0].evaluated_get(dg); me = ev.to_mesh()
            lows.append(min(v.co.z for v in me.vertices)); ev.to_mesh_clear()
        print("CLIP", act, round((a.frame_range[1] - a.frame_range[0]) / 24.0, 3), "s; lowest point",
              round(min(lows), 4), round(max(lows), 4))
    _assign(arm, None)


def run():
    with win_ctx():
        for o in bpy.data.collections[COLL].objects:
            o.hide_set(False)
        build_source_materials_boy()
        make_atlas_uvs()
        col, ao = bake_all()
        atlas = compose(col, ao)
        arm, bodies = join_outfits(atlas)
        bodies = round2_meshes(arm, bodies)
        report(arm, bodies)
        walk_speed(arm)
        export(arm, bodies)
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("EXTRAS_BOY_LIB_ONLY"):
    run()
