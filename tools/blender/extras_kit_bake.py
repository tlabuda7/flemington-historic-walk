"""
Background extras - shared atlas (colour x baked AO) + kit GLB export (man kit: `sweeper`, `derby`, `cap`,
`motorist`; batch-2 outfits get copies of the sweeper's head + hands, AO baked one outfit at a time).

Run in Blender after tools/blender/extras_kit.py (same session, or open
assets/models/source/extras-kit.blend):
    exec(open(r"<project>/tools/blender/extras_kit_bake.py").read())

ONE shared atlas for every extra: assets/textures/extras-atlas.jpg, 2048 x 2048, JPEG q85,
colour x baked AO. Fixed layout of 512 px blocks (column, row; row 0 = TOP of the image):

    row 0:  skin_man   | skin_woman | skin_boy   | props
    row 1:  sweeper    | derby      | cap        | delivery
    row 2:  knickers   | basket     | shirtwaist | shoeshine
    row 3:  motorist   | boater     | (spare)    | (spare)

skin_* = head + neck + hands (+ forearms) of that base body, shared by all its outfits;
<outfit> = clothes, shoes, hair, hat of that outfit; props = broom, crates, basket, box, rag.
Every kit bake only rewrites the blocks it owns (OWN_BLOCKS) and keeps the rest of the existing
atlas file, so re-running all kit bakes rebuilds the whole atlas.

1. Source materials per slot (SRC_*): Poly Haven CC0 cloth maps box-projected in metres (the
   Pickell set in assets/textures/npc-pickell/), MakeHuman CC0 young male skin + brown eyes
   (painted onto the face: no eyeball mesh), painted brows, procedural hair / straw / wood.
2. "Atlas" UVs packed per block (MakeHuman UVs kept for head / hands, smart project elsewhere).
3. Cycles bakes (rest pose): albedo of every part (head + hands selected-to-active from the
   full-resolution MakeHuman meshes + the eye proxy), AO crease shading; colour x AO written into
   the owned blocks of the shared atlas.
4. Per outfit: all its parts joined into ONE skinned mesh named after the outfit (`sweeper`),
   ONE material `extras` (metallic 0, roughness 0.8; double-sided because the apron, rolled
   sleeves and trouser hems are open shells seen from inside), UV "UVMap" into the atlas.
   Rig + mesh scaled uniformly to 1.74 m; exports assets/models/extras-man.glb with NO embedded
   texture and the clips Idle / Sweep / Talk / IdleHandsBack / Sit / Shift / Drive (batch 5 adds
   the outfit `delivery`, his crates in his own block, and the bone prop_R).

ROUND 2 (street crowd, 2026-12-01; see the ROUND 2 section; shared by the woman and boy bakes):
  * outfit `boater` in its reserved block (col 1, row 3); clip `Walk` exported, WALK_SPEED printed;
  * prop-less variants made from the joined outfits by dropping parts (VARIANTS; man: `clerk` =
    sweeper without broom and apron, his trousers' hip step and open crotch closed as the cap's:
    clerk_fix), same UVs, no new texels;
  * far meshes `<outfit>_lo` (Decimate collapse to <= LO_TRIS) of every outfit and variant;
  * the tint mask: point FLOAT attribute `_TINT` (1 = main cloth, by source material slot
    TINT_SLOTS; 0 = skin, hair, hats, shoes, white linen, props), exported (export_attributes).
  * EXTRAS_OUT_DIR (optional global set before running): write the atlas and the GLB into that
    folder instead of the live assets/ paths (the atlas there must already exist: copy the live
    one in first), so a live scene never sees a half-written kit.
"""
import bpy, bmesh, os, math
import numpy as np
from mathutils import Vector

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
PICKELL_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\npc_pickell_bake.py"), encoding="utf-8").read())
PICKELL_LIB_ONLY = False

OUT_DIR = globals().get("EXTRAS_OUT_DIR")          # None = the live paths


def out_path(live_rel):
    """The live path under the project root, or the same file name in EXTRAS_OUT_DIR."""
    return os.path.join(OUT_DIR, os.path.basename(live_rel)) if OUT_DIR else os.path.join(ROOT, live_rel)


ATLAS_PATH = out_path(r"assets\textures\extras-atlas.jpg")
GLB_PATH = out_path(r"assets\models\extras-man.glb")
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit.blend")
COLL = "Extras_Man"
WORK = "Extras_Man_Work"
RIG = "ExtrasMan_Rig"
SIZE = 2048
BLOCK = 512
INSET = 10                       # px kept free inside each block edge (bake margin + mip bleed)
FINAL_H = 1.74
OUTFITS = ("sweeper", "derby", "cap", "motorist", "delivery", "boater")
OWN_BLOCKS = ("skin_man", "sweeper", "props", "derby", "cap", "motorist", "delivery", "boater")
MAIN_PART = {"sweeper": "vest", "derby": "jacket", "cap": "vest", "motorist": "duster", "delivery": "duster",
             "boater": "jacket"}
HAND_CUT = {"derby": 0.62, "motorist": 0.62, "delivery": 0.62, "boater": 0.62}      # |x| kept of the shared hands copy (inside the sleeve)
# ---- round 2
KIT = "man"
CLIPS_NEW = ("Walk",)              # levelled (soles on the ground) and measured after the rescale
LO_TRIS = 1400
VARIANTS = {"clerk": ("sweeper", ("broom", "apron"))}        # name: (source outfit, parts dropped)
TINT_SLOTS = ("VEST", "TROUSERS", "SUIT_BROWN", "CHAMBRAY", "WC_DARK", "DUSTER", "SUIT_GREY", "WORKCOAT",
              "SUIT_LGREY",
              # woman kit
              "NAVY", "NAVY_SASH", "SKIRT_TAN", "SASH_BROWN", "SKIRT", "SASH",
              # boy kit
              "KNICKERS", "SHIRT_GREY")
LAYOUT = {"skin_man": (0, 0), "skin_woman": (1, 0), "skin_boy": (2, 0), "props": (3, 0),
          "sweeper": (0, 1), "derby": (1, 1), "cap": (2, 1), "delivery": (3, 1),
          "knickers": (0, 2), "basket": (1, 2), "shirtwaist": (2, 2), "shoeshine": (3, 2),
          "motorist": (0, 3), "boater": (1, 3)}
SRC_SLOTS = ("SKIN", "HAIR", "EYE", "VEST", "SHIRT", "TROUSERS", "APRON", "SHOE", "GARTER",
             "STRAW", "HANDLE", "WIRE",
             "SUIT_BROWN", "BOWTIE", "FELT", "HATBAND", "HAIR_GREY", "MOUST", "BUTTON",
             "CHAMBRAY", "WC_DARK", "BRACES", "TWEED", "BOOT_BROWN",
             "DUSTER", "SUIT_GREY", "TIE", "CHECK", "OXFORD", "GLASS", "BRASS", "LEATHER", "HAIR_DARK",
             "WORKCOAT", "MOUST_DARK", "CRATE", "CRATE_END", "PRODUCE",
             "SUIT_LGREY", "BOATER_STRAW")
PART_WEIGHT = {   # share inside its own block
    "head": 0.70, "hands": 0.30,
    "hair": 0.07, "vest": 0.24, "front": 0.05, "sleeves": 0.15, "trousers": 0.24, "apron": 0.15,
    "shoes": 0.08,
    "broom": 1.0,
    "jacket": 0.30, "duster": 0.34, "collar": 0.03, "cuffs": 0.015, "hat": 0.07, "moust": 0.006,
    "crate": 0.05, "crates": 0.10, "moustache": 0.025,
}


def block_rect_px(name):
    """(x0, y0_from_top, x1, y1_from_top) pixel rect of a block, without the inset."""
    c, r = LAYOUT[name]
    return c * BLOCK, r * BLOCK, (c + 1) * BLOCK, (r + 1) * BLOCK


def block_uv(name):
    """UV box (u0, v0, u1, v1) of a block's usable area (Blender UV: v up from the bottom)."""
    x0, y0, x1, y1 = block_rect_px(name)
    return ((x0 + INSET) / SIZE, 1.0 - (y1 - INSET) / SIZE, (x1 - INSET) / SIZE, 1.0 - (y0 + INSET) / SIZE)


def kit_parts():
    return [o for o in bpy.data.collections[COLL].objects if o.type == "MESH" and o.name.startswith("PART_")]


def pname(ob):
    return ob.name.split("_", 2)[2]


# ----------------------------------------------------------------------------------------------
# 1. source materials
# ----------------------------------------------------------------------------------------------
HAIR_BROWN = hexlin("4A3423")


def hair_colour_x(g, base=None):
    x, y, z = g.xyz()
    s1 = g.noise((60.0, 700.0, 60.0), detail=3)
    s2 = g.noise((700.0, 60.0, 60.0), detail=3)
    sep = g.nt.nodes.new("ShaderNodeSeparateXYZ"); g.link(g.geo().outputs["Normal"], sep.inputs[0])
    ny = g.m("ABSOLUTE", sep.outputs[1])
    st = g.mix(g.maprange(ny, 0.4, 0.8, 0, 1), s1, s2)
    v = g.maprange(g.m("ADD", st, 0.0), 0.35, 0.75, 0.78, 1.30)
    return g.mix(1.0, g.rgb(base or HAIR_BROWN), v, "MULTIPLY")


def skin_material_x(name, with_face):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G(mat)
    skin, _ = g.img(os.path.join(MH, r"skins\young_caucasian_male\young_lightskinned_male_diffuse.png"), uv="UVMap")
    col = g.mix(1.0, skin, (1.05, 0.93, 0.85, 1.0), "MULTIPLY")          # outdoor work: a little tan
    if with_face:
        x, y, z = g.xyz()
        hz = g.nt.nodes.new("ShaderNodeAttribute"); hz.attribute_name = "hairzone"
        col = g.mix(g.m("MULTIPLY", hz.outputs["Fac"], 0.92), col, g.rgb(HAIR_BROWN))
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
        brow = g.m("MULTIPLY", brow, g.maprange(y, -0.06, -0.085, 0, 1))
        brow = g.m("POWER", brow, 0.6)
        col = g.mix(g.m("MINIMUM", g.m("MULTIPLY", brow, 1.6), 0.95), col, g.rgb(hexlin("3A2A1E")))
    g.base(col)
    return mat


def wood_or_straw(name, base_a, base_b, streak, stretch=900.0):
    """Streaks along the broom axis (broom-local UV 'Local': u across, v along the axis)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G(mat)
    u = g.nt.nodes.new("ShaderNodeUVMap"); u.uv_map = "Local"
    mp = g.nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (stretch, stretch / 25.0, 1.0)
    g.link(u.outputs[0], mp.inputs["Vector"])
    n = g.nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.0; n.inputs["Detail"].default_value = 3.0
    g.link(mp.outputs["Vector"], n.inputs["Vector"])
    f = g.maprange(n.outputs["Fac"], 0.5 - streak, 0.5 + streak, 0, 1)
    g.base(g.mix(f, g.rgb(hexlin(base_a)), g.rgb(hexlin(base_b))))
    return mat


def build_source_materials():
    skin_material_x("SRC_SKIN", False)
    skin_material_x("SRC_SKIN_HI_HEAD", True)
    skin_material_x("SRC_SKIN_HI_HANDS", False)

    mat = bpy.data.materials.get("SRC_HAIR"); g = G(mat); g.base(hair_colour_x(g))
    mat = bpy.data.materials.get("SRC_EYE"); g = G(mat)
    c, _ = g.img(os.path.join(MH, r"eyes\materials\brownlight_eye.png"), uv="UVMap")
    g.base(g.mix(1.0, c, (0.80, 0.75, 0.72, 1.0), "MULTIPLY"))

    def vest_tweak(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (1.30, 1.30, 1.32, 1.0), "MULTIPLY")              # dark grey, not black
        # six horn buttons down the front edge + two welt pockets
        ax = g.m("ABSOLUTE", x)
        col_m = g.maprange(ax, 0.0075, 0.0045, 0, 1)
        rowp = g.m("FRACT", g.m("DIVIDE", g.m("SUBTRACT", z, 0.968), 0.0455))
        rowm = g.m("MULTIPLY", g.maprange(rowp, 0.20, 0.13, 0, 1), 1.0)
        rowm = g.m("MAXIMUM", rowm, g.maprange(rowp, 0.80, 0.87, 0, 1))
        btn = g.m("MULTIPLY", g.m("MULTIPLY", col_m, rowm), g.band(z, 0.955, 0.965, 1.235, 1.245))
        btn = g.m("MULTIPLY", btn, g.maprange(y, -0.06, -0.08, 0, 1))
        c = g.mix(btn, c, g.rgb(hexlin("1A1612")))
        welt = g.m("MULTIPLY", g.band(ax, 0.045, 0.05, 0.10, 0.105), g.band(z, 1.028, 1.031, 1.036, 1.039))
        welt = g.m("MULTIPLY", welt, g.maprange(y, -0.05, -0.08, 0, 1))
        c = g.mix(g.m("MULTIPLY", welt, 0.7), c, g.rgb((0.012, 0.012, 0.013, 1)))
        return c
    cloth("SRC_VEST", os.path.join(TEX, "suit_charcoal_herringbone.jpg"), 0.27, vest_tweak)

    def shirt_tweak(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (1.0, 0.975, 0.93, 1.0), "MULTIPLY")
        dust = g.maprange(g.noise((25.0, 25.0, 25.0)), 0.45, 0.75, 0.0, 0.10)
        c = g.mix(dust, c, g.rgb(hexlin("B8AE9C")))
        # placket buttons visible in the waistcoat V
        btn = g.m("MULTIPLY", g.maprange(g.m("ABSOLUTE", x), 0.0045, 0.0025, 0, 1),
                  g.maprange(g.m("FRACT", g.m("DIVIDE", g.m("SUBTRACT", z, 1.27), 0.07)), 0.12, 0.05, 0, 1))
        btn = g.m("MULTIPLY", btn, g.m("MULTIPLY", g.band(z, 1.26, 1.27, 1.40, 1.41), g.maprange(y, -0.07, -0.09, 0, 1)))
        return g.mix(g.m("MULTIPLY", btn, 0.6), c, g.rgb(hexlin("CFC7B8")))
    cloth("SRC_SHIRT", os.path.join(TEX, "shirt_white_poplin.jpg"), 0.29, shirt_tweak)

    def garter_tweak(g, c):
        return g.mix(0.94, c, g.rgb(hexlin("0C0C0C")))
    cloth("SRC_GARTER", os.path.join(TEX, "shirt_white_poplin.jpg"), 0.05, garter_tweak)

    def trouser_tweak(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (0.80, 0.80, 0.84, 1.0), "MULTIPLY")
        dust = g.m("MULTIPLY", g.maprange(z, 0.20, 0.06, 0, 1), g.maprange(g.noise((50.0, 50.0, 50.0)), 0.3, 0.7, 0.4, 1.0))
        return g.mix(g.m("MULTIPLY", dust, 0.35), c, g.rgb(hexlin("5E574C")))
    cloth("SRC_TROUSERS", os.path.join(TEX, "suit_charcoal_herringbone.jpg"), 0.27, trouser_tweak)

    def apron_tweak(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, g.mix(0.65, c, g.rgb((0.5, 0.5, 0.5, 1))), g.rgb(hexlin("D2BE96")), "MULTIPLY")
        c = g.mix(1.0, c, (1.75, 1.75, 1.75, 1.0), "MULTIPLY")
        # handled and soiled: blotches, darker toward the hem, a grey wipe band at the hips
        blot = g.maprange(g.noise((9.0, 9.0, 9.0), detail=4), 0.50, 0.70, 0.0, 0.30)
        hem = g.maprange(z, 0.62, 0.52, 0.0, 0.30)
        wipe = g.m("MULTIPLY", g.band(g.m("ABSOLUTE", x), 0.06, 0.10, 0.16, 0.20), g.band(z, 0.78, 0.83, 0.90, 0.94))
        k = g.m("MINIMUM", g.m("ADD", g.m("ADD", blot, hem), g.m("MULTIPLY", wipe, 0.25)), 0.6)
        return g.mix(k, c, g.rgb(hexlin("6E6252")))
    cloth("SRC_APRON", os.path.join(TEX, "shirt_white_poplin.jpg"), 0.20, apron_tweak)

    def shoe_tweak(g, c):
        x, y, z = g.xyz()
        dust = g.m("MULTIPLY", g.maprange(z, 0.07, 0.02, 0, 1), g.maprange(g.noise((70.0, 70.0, 70.0)), 0.3, 0.7, 0.5, 1.0))
        return g.mix(g.m("MULTIPLY", dust, 0.35), c, g.rgb(hexlin("4A443C")))
    cloth("SRC_SHOE", os.path.join(TEX, "shoe_black_calf.jpg"), 0.40, shoe_tweak)

    wood_or_straw("SRC_STRAW", "B08E48", "D8BC74", 0.18, stretch=700.0)
    wood_or_straw("SRC_HANDLE", "A7835A", "C9A77C", 0.10, stretch=220.0)
    mat = bpy.data.materials.get("SRC_WIRE"); g = G(mat); g.base(hexlin("6B2A22"))   # red stitching
    build_source_materials_b2()


def flat(name, hexcol, noise_amt=0.0, scale=80.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G(mat)
    c = g.rgb(hexlin(hexcol))
    if noise_amt:
        v = g.maprange(g.noise((scale, scale, scale), detail=3), 0.3, 0.7, 1.0 - noise_amt, 1.0 + noise_amt)
        c = g.mix(1.0, c, v, "MULTIPLY")
    g.base(c)
    return mat


def build_source_materials_b2():
    """Batch 2 slots: X2 derby (brown suit), X3 cap (chambray, tweed), X9 motorist (duster)."""
    def tint(f):
        return lambda g, c: g.mix(1.0, c, tuple(f) + (1.0,), "MULTIPLY")

    def hem_dust(g, c, z0=0.20, z1=0.06, k=0.35, col="5E574C"):
        x, y, z = g.xyz()
        d = g.m("MULTIPLY", g.maprange(z, z0, z1, 0, 1), g.maprange(g.noise((50.0, 50.0, 50.0)), 0.3, 0.7, 0.4, 1.0))
        return g.mix(g.m("MULTIPLY", d, k), c, g.rgb(hexlin(col)))
    HERR = os.path.join(TEX, "suit_charcoal_herringbone.jpg")
    WOOL = os.path.join(TEX, "poly_wool_herringbone.jpg")
    POP = os.path.join(TEX, "shirt_white_poplin.jpg")
    LEA = os.path.join(TEX, "brown_leather.jpg")
    # dark brown three-piece suit (X2)
    cloth("SRC_SUIT_BROWN", HERR, 0.27,
          lambda g, c: hem_dust(g, g.mix(1.0, c, (1.75, 1.00, 0.58, 1.0), "MULTIPLY"), k=0.22))
    flat("SRC_BOWTIE", "151414", 0.15)
    flat("SRC_FELT", "1E1C1B", 0.12, 40.0)
    flat("SRC_HATBAND", "0D0D0D")
    mat = bpy.data.materials.get("SRC_HAIR_GREY"); g = G(mat); g.base(hair_colour_x(g, hexlin("948C85")))
    mat = bpy.data.materials.get("SRC_HAIR_DARK"); g = G(mat); g.base(hair_colour_x(g, hexlin("33251A")))
    flat("SRC_MOUST", "807870", 0.25, 400.0)
    flat("SRC_BUTTON", "2A2420")

    # faded blue chambray work shirt (X3): white poplin tinted, slub noise, a little dust
    def chambray(g, c):
        c = g.mix(1.0, c, (0.24, 0.34, 0.50, 1.0), "MULTIPLY")
        v = g.maprange(g.noise((400.0, 400.0, 30.0), detail=2), 0.3, 0.7, 0.85, 1.15)
        c = g.mix(1.0, c, v, "MULTIPLY")
        dust = g.maprange(g.noise((25.0, 25.0, 25.0)), 0.45, 0.75, 0.0, 0.12)
        return g.mix(dust, c, g.rgb(hexlin("9C9484")))
    cloth("SRC_CHAMBRAY", POP, 0.29, chambray)
    cloth("SRC_WC_DARK", HERR, 0.27, tint((1.25, 1.15, 1.02)))
    flat("SRC_BRACES", "3A2E26", 0.1)
    cloth("SRC_TWEED", WOOL, 0.12, tint((0.80, 0.78, 0.74)))
    cloth("SRC_BOOT_BROWN", LEA, 0.30,
          lambda g, c: hem_dust(g, g.mix(1.0, c, (0.85, 0.85, 0.85, 1.0), "MULTIPLY"), 0.07, 0.02, 0.45, "7A6E5E"))

    # light tan linen duster (X9), a little soiled toward the hem
    def duster(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (0.72, 0.58, 0.36, 1.0), "MULTIPLY")
        blot = g.maprange(g.noise((8.0, 8.0, 8.0), detail=4), 0.52, 0.72, 0.0, 0.18)
        hem = g.maprange(z, 0.70, 0.50, 0.0, 0.22)
        return g.mix(g.m("MINIMUM", g.m("ADD", blot, hem), 0.4), c, g.rgb(hexlin("7A6A52")))
    cloth("SRC_DUSTER", POP, 0.22, duster)
    cloth("SRC_SUIT_GREY", WOOL, 0.25, tint((0.70, 0.70, 0.72)))
    flat("SRC_TIE", "2E1C1E", 0.1)

    # light check driving cap: wool tinted light, darker check lines in object space
    def check(g, c):
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (1.55, 1.40, 1.12, 1.0), "MULTIPLY")
        lx = g.maprange(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", x, 0.016)), 0.5)), 0.38, 0.47, 0, 1)
        ly = g.maprange(g.m("ABSOLUTE", g.m("SUBTRACT", g.m("FRACT", g.m("DIVIDE", g.m("ADD", y, z), 0.016)), 0.5)),
                        0.38, 0.47, 0, 1)
        k = g.m("MULTIPLY", g.m("MAXIMUM", lx, ly), 0.45)
        return g.mix(k, c, g.rgb(hexlin("6E6252")))
    cloth("SRC_CHECK", WOOL, 0.12, check)
    cloth("SRC_OXFORD", LEA, 0.30, tint((1.10, 1.05, 1.0)))
    flat("SRC_GLASS", "8FA4AE")
    flat("SRC_BRASS", "A8854E")
    cloth("SRC_LEATHER", LEA, 0.20, tint((0.7, 0.7, 0.7)))
    build_source_materials_b5()


def build_source_materials_b5():
    """Batch 5: X4 delivery man's work coat, dark moustache, the produce crates."""
    POP = os.path.join(TEX, "shirt_white_poplin.jpg")

    def workcoat(g, c):            # tan cotton drill, handled and dusty, darker toward the hem
        x, y, z = g.xyz()
        c = g.mix(1.0, c, (0.50, 0.39, 0.23, 1.0), "MULTIPLY")          # darker than X9's linen duster
        blot = g.maprange(g.noise((7.0, 7.0, 7.0), detail=4), 0.50, 0.72, 0.0, 0.22)
        hem = g.maprange(z, 0.78, 0.56, 0.0, 0.25)
        return g.mix(g.m("MINIMUM", g.m("ADD", blot, hem), 0.45), c, g.rgb(hexlin("6A5A44")))
    cloth("SRC_WORKCOAT", POP, 0.22, workcoat)
    flat("SRC_MOUST_DARK", "46342A", 0.30, 400.0)
    PLANKS = os.path.join(ROOT, "assets", "textures", "street-props", "old_planks_02.jpg")

    def crate_wood(name, ends):
        """Boards from the crate-local UV 'Local' (u along, v up; lids u along, v across): a
        different plank strip per board, dark gaps, weathered grey (as the street-props crates)."""
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        g = G(mat)
        uvn = g.nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "Local"
        sep = g.nt.nodes.new("ShaderNodeSeparateXYZ"); g.link(uvn.outputs[0], sep.inputs[0])
        U, V = sep.outputs[0], sep.outputs[1]
        q = g.m("DIVIDE", V, 0.0933)                  # three boards up a 0.28 m crate
        fr = g.m("FRACT", q); fl = g.m("FLOOR", q)
        vx = g.m("ADD", g.m("ADD", 0.315, g.m("MULTIPLY", fr, 0.09)), g.m("MULTIPLY", fl, 0.1426))
        cv = g.nt.nodes.new("ShaderNodeCombineXYZ"); g.link(vx, cv.inputs[0]); g.link(g.m("DIVIDE", U, 1.5), cv.inputs[1])
        c, _ = g.img(PLANKS, vec=cv.outputs[0])
        c = g.mix(0.30, c, g.rgb(hexlin("A09480")))
        c = g.mix(1.0, c, (1.15, 1.10, 1.02, 1.0), "MULTIPLY")
        gap = g.m("MAXIMUM", g.maprange(fr, 0.11, 0.06, 0, 1), g.maprange(fr, 0.94, 0.985, 0, 1))
        c = g.mix(g.m("MULTIPLY", gap, 0.85), c, g.rgb(hexlin("17120D")))
        if ends:                                    # hand hole in the end cleat, near the top
            hu = g.band(U, 3.945, 3.955, 4.045, 4.055)
            hv = g.band(V, 0.192, 0.198, 0.218, 0.224)
            c = g.mix(g.m("MULTIPLY", g.m("MULTIPLY", hu, hv), 0.92), c, g.rgb(hexlin("120E0A")))
        g.base(c)
    crate_wood("SRC_CRATE", False)
    crate_wood("SRC_CRATE_END", True)

    # produce: apples, red and russet-green, dark gaps between them
    mat = bpy.data.materials.get("SRC_PRODUCE") or bpy.data.materials.new("SRC_PRODUCE")
    g = G(mat)
    vo = g.nt.nodes.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 16.0
    g.link(g.tc().outputs["Object"], vo.inputs["Vector"])
    vd = g.nt.nodes.new("ShaderNodeTexVoronoi"); vd.feature = "DISTANCE_TO_EDGE"; vd.inputs["Scale"].default_value = 16.0
    g.link(g.tc().outputs["Object"], vd.inputs["Vector"])
    sepc = g.nt.nodes.new("ShaderNodeSeparateColor"); g.link(vo.outputs["Color"], sepc.inputs[0])
    kind = g.maprange(sepc.outputs[0], 0.55, 0.62, 0, 1)
    apple = g.mix(kind, g.rgb(hexlin("A8200F")), g.rgb(hexlin("8C9A2C")))
    spot = g.maprange(g.noise((90.0, 90.0, 90.0)), 0.4, 0.7, 0.0, 0.35)
    apple = g.mix(spot, apple, g.rgb(hexlin("C8A040")))           # russet / yellow flecks
    shade = g.maprange(vd.outputs["Distance"], 0.02, 0.22, 0.0, 1.0)
    apple = g.mix(shade, g.rgb(hexlin("1C120C")), apple)
    g.base(apple)
    build_source_materials_r2()


def build_source_materials_r2():
    """Round 2: the boater's light grey summer suit (about #9C988E) and his straw hat."""
    WOOL = os.path.join(TEX, "poly_wool_herringbone.jpg")

    def lgrey(g, c):
        x, y, z = g.xyz()
        c = g.mix(0.72, c, g.rgb(hexlin("AAA69B")))                      # the weave stays, the colour is set
        d = g.m("MULTIPLY", g.maprange(z, 0.20, 0.06, 0, 1), g.maprange(g.noise((50.0, 50.0, 50.0)), 0.3, 0.7, 0.4, 1.0))
        return g.mix(g.m("MULTIPLY", d, 0.25), c, g.rgb(hexlin("6E675A")))
    cloth("SRC_SUIT_LGREY", WOOL, 0.25, lgrey)

    # sennit straw: pale gold, fine plait rings round the crown / brim (object z and radius)
    mat = bpy.data.materials.get("SRC_BOATER_STRAW") or bpy.data.materials.new("SRC_BOATER_STRAW")
    g = G(mat)
    x, y, z = g.xyz()
    r = g.m("SQRT", g.m("ADD", g.m("MULTIPLY", x, x), g.m("MULTIPLY", g.m("ADD", y, 0.016), g.m("ADD", y, 0.016))))
    ring = g.m("FRACT", g.m("DIVIDE", g.m("ADD", r, z), 0.007))
    line = g.maprange(g.m("ABSOLUTE", g.m("SUBTRACT", ring, 0.5)), 0.30, 0.48, 0.0, 1.0)
    c = g.mix(g.m("MULTIPLY", line, 0.30), g.rgb(hexlin("DCC98F")), g.rgb(hexlin("A8915A")))
    v = g.maprange(g.noise((120.0, 120.0, 120.0), detail=3), 0.3, 0.7, 0.90, 1.10)
    g.base(g.mix(1.0, c, v, "MULTIPLY"))


# ----------------------------------------------------------------------------------------------
# 2. atlas UVs, packed per block
# ----------------------------------------------------------------------------------------------
def make_atlas_uvs():
    P = kit_parts()
    for ob in P:
        me = ob.data
        if "Atlas" in me.uv_layers:
            me.uv_layers.remove(me.uv_layers["Atlas"])
        keep_mh = pname(ob) in ("head", "hands") and "UVMap" in me.uv_layers
        grid = "Grid" in me.uv_layers
        if keep_mh or grid:
            me.uv_layers.active = me.uv_layers["UVMap" if keep_mh else "Grid"]
        lay = me.uv_layers.new(name="Atlas", do_init=keep_mh or grid)
        me.uv_layers.active = lay
        if keep_mh:
            continue
        if grid:          # lofted grids keep their one-island unwrap; only fans / caps get projected
            ng = me.attributes.get("nogrid")
            sel = [bool(ng.data[k].value) for k in range(len(me.polygons))] if ng else [False] * len(me.polygons)
            if not any(sel):
                continue
            select_only([ob], ob)
            for k, p in enumerate(me.polygons):
                p.select = sel[k]
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.context.tool_settings.mesh_select_mode = (False, False, True)
        else:
            select_only([ob], ob)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(78), island_margin=0.003, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    blocks = {}
    for ob in P:
        blocks.setdefault(ob["block"], []).append(ob)
    for bname, obs in blocks.items():
        # bring every island into the 0..1 tile first (the packer keeps islands in their own UDIM tile)
        top = 1e-6
        for ob in obs:
            uv = ob.data.uv_layers["Atlas"].data
            co = np.empty(len(uv) * 2, np.float32); uv.foreach_get("uv", co)
            co = co.reshape(-1, 2)
            co -= co.min(0)
            uv.foreach_set("uv", co.ravel())
            top = max(top, float(co.max()))
        for ob in obs:
            uv = ob.data.uv_layers["Atlas"].data
            co = np.empty(len(uv) * 2, np.float32); uv.foreach_get("uv", co)
            uv.foreach_set("uv", co * (0.98 / top))
        select_only(obs, obs[0])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")
        tot_w = sum(PART_WEIGHT.get(pname(o), 0.05) for o in obs)
        for ob in obs:
            a = uv_area(ob, "Atlas")
            f = math.sqrt((PART_WEIGHT.get(pname(ob), 0.05) / tot_w) / max(a, 1e-9))
            uv = ob.data.uv_layers["Atlas"].data
            co = np.empty(len(uv) * 2, np.float32); uv.foreach_get("uv", co)
            uv.foreach_set("uv", co * f)
        select_only(obs, obs[0])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        for _pass in range(2):      # 2nd pass starts from a non-overlapping layout (cleaner result)
            try:
                bpy.ops.uv.pack_islands(udim_source="ACTIVE_UDIM", rotate=True, rotate_method="CARDINAL", scale=True,
                                        merge_overlap=False, margin_method="FRACTION",
                                        shape_method="CONCAVE" if bname.startswith("skin_") else "AABB",
                                        margin=0.012)
            except TypeError:
                bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=0.012)
        bpy.ops.object.mode_set(mode="OBJECT")
        # 0..1 -> the block's rect
        u0, v0, u1, v1 = block_uv(bname)
        for ob in obs:
            uv = ob.data.uv_layers["Atlas"].data
            co = np.empty(len(uv) * 2, np.float32); uv.foreach_get("uv", co)
            co = co.reshape(-1, 2)
            co[:, 0] = u0 + np.clip(co[:, 0], 0, 1) * (u1 - u0)
            co[:, 1] = v0 + np.clip(co[:, 1], 0, 1) * (v1 - v0)
            uv.foreach_set("uv", co.ravel())
        # overlap check (all parts of the block together)
        select_only(obs, obs[0])
        bpy.ops.object.mode_set(mode="EDIT")
        ts = bpy.context.tool_settings
        sync = ts.use_uv_select_sync
        ts.use_uv_select_sync = True
        bpy.ops.mesh.select_all(action="DESELECT")
        n_ov = -1
        try:
            bpy.ops.uv.select_overlap(extend=False)
            bpy.ops.object.mode_set(mode="OBJECT")
            n_ov = sum(sum(1 for p in o.data.polygons if p.select) for o in obs)
        except Exception as e:
            print("overlap check failed", e)
            bpy.ops.object.mode_set(mode="OBJECT")
        ts.use_uv_select_sync = sync
        print("ATLAS block", bname, "overlapping faces", n_ov)
        print("ATLAS block", bname, {pname(o): round(uv_area(o, "Atlas") / ((u1 - u0) * (v1 - v0)), 3) for o in obs})


# ----------------------------------------------------------------------------------------------
# 3. bakes
# ----------------------------------------------------------------------------------------------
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
        ob.data.uv_layers.active = ob.data.uv_layers["Atlas"]
    head = bpy.data.objects["PART_sweeper_head"]; hands = bpy.data.objects["PART_sweeper_hands"]
    hi_head, hi_hands, hi_eyes = (bpy.data.objects[n] for n in ("HI_head", "HI_hands", "HI_eyes"))
    for hi, mname in ((hi_head, "SRC_SKIN_HI_HEAD"), (hi_hands, "SRC_SKIN_HI_HANDS"), (hi_eyes, "SRC_EYE")):
        hi.data.materials.clear(); hi.data.materials.append(bpy.data.materials[mname])
        hi.data.uv_layers.active = hi.data.uv_layers["UVMap"]
    col = new_image("EX_atlas_colour", (0.5, 0.5, 0.5, 1))
    src_mats = [bpy.data.materials["SRC_" + k] for k in SRC_SLOTS]
    set_target(src_mats, col)
    bk = sc.render.bake
    bk.target = "IMAGE_TEXTURES"
    others = [o for o in P if o not in (head, hands)]
    select_only(others, others[0])
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=False, use_clear=True, margin=6)
    work = bpy.data.collections.get(WORK)
    work.hide_render = False
    for lo, his in ((head, (hi_head, hi_eyes)), (hands, (hi_hands,))):
        for hi in his:
            hi.hide_render = False
            hi.hide_set(False)
        select_only(list(his) + [lo], lo)
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                            cage_extrusion=0.008, max_ray_distance=0.03, use_clear=False, margin=6)
        for hi in his:
            hi.hide_render = True
            hi.hide_set(True)
    work.hide_render = True
    # crease shading (AO) of the whole figure in its rest pose
    ao = new_image("EX_atlas_ao", (1, 1, 1, 1), noncolor=True)
    set_target(src_mats, ao)
    if sc.world is None:
        sc.world = bpy.data.worlds.new("World")
    sc.world.light_settings.distance = 0.12
    sc.cycles.samples = 128

    def rebake(target, hide):
        obs = [bpy.data.objects[h] for h in hide]
        for o in obs:
            o.hide_render = True
        t = bpy.data.objects[target]
        select_only([t], t)
        bpy.ops.object.bake(type="AO", use_selected_to_active=False, use_clear=False, margin=4)
        for o in obs:
            o.hide_render = False
    # every outfit stands in the same spot: bake each with only its own parts (+ the shared head
    # and hands) renderable, so no outfit darkens another
    shared = (head, hands)
    for i, outfit in enumerate(OUTFITS):
        mine = [o for o in P if o.get("outfit") == outfit and o not in shared]
        for o in P:
            o.hide_render = not (o in mine or o in shared)
        sel = mine + (list(shared) if outfit == "sweeper" else [])
        select_only(sel, sel[0])
        bpy.ops.object.bake(type="AO", use_selected_to_active=False, use_clear=(i == 0), margin=6)
        # parts that show from under other parts in motion are re-baked without them
        for tgt, hide in REBAKE.get(outfit, ()):
            rebake(f"PART_{outfit}_{tgt}", [f"PART_{outfit}_{h}" for h in hide])
    for o in P:
        o.hide_render = False
    arm.data.pose_position = "POSE"
    return col, ao


REBAKE = {
    "sweeper": (("trousers", ("apron", "vest")), ("vest", ("apron", "sleeves")), ("hands", ("sleeves", "broom")),
                ("sleeves", ("vest", "hands")), ("broom", ("hands",))),
    "derby": (("trousers", ("jacket",)), ("front", ("jacket", "collar")), ("sleeves", ("jacket", "cuffs"))),
    "cap": (("trousers", ("vest",)), ("front", ("vest",)), ("sleeves", ("vest",))),
    "motorist": (("trousers", ("duster",)), ("front", ("duster", "collar")), ("sleeves", ("duster", "cuffs"))),
    "delivery": (("trousers", ("duster",)), ("front", ("duster", "collar")), ("sleeves", ("duster", "cuffs")),
                 ("crates", ("crate",))),
    "boater": (("trousers", ("jacket",)), ("front", ("jacket", "collar")), ("sleeves", ("jacket", "cuffs"))),
}


def push_pull(img, valid):
    """Fill invalid texels with the mip-pyramid average of the valid ones (no black bleeding into
    the islands at a distance)."""
    levels = [(img.copy(), valid.astype(np.float32))]
    while levels[-1][0].shape[0] > 1:
        c, w = levels[-1]
        h2 = c.shape[0] // 2
        cw = (c * w[..., None]).reshape(h2, 2, h2, 2, 3).sum((1, 3))
        ws = w.reshape(h2, 2, h2, 2).sum((1, 3))
        cn = np.where(ws[..., None] > 0, cw / np.maximum(ws[..., None], 1e-6), 0.0)
        levels.append((cn, (ws > 0).astype(np.float32)))
    fill = levels[-1][0]
    for c, w in reversed(levels[:-1]):
        up = np.repeat(np.repeat(fill, 2, 0), 2, 1)
        fill = np.where(w[..., None] > 0, c, up)
    return fill


def compose(col, ao):
    c = np.empty(SIZE * SIZE * 4, np.float32); col.pixels.foreach_get(c); c = c.reshape(SIZE, SIZE, 4)
    a = np.empty(SIZE * SIZE * 4, np.float32); ao.pixels.foreach_get(a); a = a.reshape(SIZE, SIZE, 4)[..., 0]
    shade = 0.32 + 0.68 * np.clip(a, 0, 1) ** 0.8
    new = c.copy()
    new[..., :3] = c[..., :3] * shade[..., None]
    new[..., 3] = 1.0
    # existing shared atlas (other kits' blocks are kept)
    base = np.full((SIZE, SIZE, 4), 0.5, np.float32); base[..., 3] = 1.0
    if os.path.exists(ATLAS_PATH):
        old = bpy.data.images.load(ATLAS_PATH, check_existing=False)
        if tuple(old.size) == (SIZE, SIZE):
            old.pixels.foreach_get(base.ravel())
        bpy.data.images.remove(old)
    for b in OWN_BLOCKS:
        x0, y0, x1, y1 = block_rect_px(b)
        r0, r1 = SIZE - y1, SIZE - y0                     # pixel rows count from the bottom
        blk = new[r0:r1, x0:x1, :3]
        valid = c[r0:r1, x0:x1, :3].max(-1) > 1e-4         # baked texels (islands + bake margin)
        base[r0:r1, x0:x1, :3] = push_pull(blk, valid)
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
    print("ATLAS", ATLAS_PATH, os.path.getsize(ATLAS_PATH), "bytes; blocks written", OWN_BLOCKS)
    return im2


# ----------------------------------------------------------------------------------------------
# 4. one mesh per outfit, one material, export
# ----------------------------------------------------------------------------------------------
def final_material(atlas):
    m = bpy.data.materials.get("extras") or bpy.data.materials.new("extras")
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = atlas
    u = nt.nodes.new("ShaderNodeUVMap"); u.uv_map = "UVMap"
    nt.links.new(u.outputs[0], t.inputs["Vector"])
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)    # exported factor (texture not embedded)
    b.inputs["Roughness"].default_value = 0.8
    b.inputs["Metallic"].default_value = 0.0
    m.use_backface_culling = False
    return m


def rest_height(arm, obs):
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    zs = []
    for ob in obs:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        zs += [(ob.matrix_world @ v.co).z for v in me.vertices if abs((ob.matrix_world @ v.co).x) < 0.3]
        ev.to_mesh_clear()
    arm.data.pose_position = "POSE"
    return min(zs), max(zs)


def rescale(arm, bodies):
    z0, z1 = rest_height(arm, [b for b in bodies if b.name == "sweeper"])     # bareheaded: crown height
    k = FINAL_H / z1
    if abs(k - 1.0) < 1e-4:
        return 1.0
    arm.scale = (k, k, k)
    bpy.context.view_layer.update()
    select_only([arm] + bodies, arm)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for act in bpy.data.actions:
        for fc in iter_fcurves(act):
            if fc.data_path.endswith(".location"):
                for kp in fc.keyframe_points:
                    kp.co.y *= k; kp.handle_left.y *= k; kp.handle_right.y *= k
    z0n, z1n = rest_height(arm, [b for b in bodies if b.name == "sweeper"])
    for b in bodies:
        print("HEIGHT", b.name, [round(v, 4) for v in rest_height(arm, [b])])
    print("RESCALE", round(k, 5), "height", round(z1, 4), "->", round(z1n, 4), "soles", round(z0n, 4))
    return k


def iter_fcurves(act):
    if hasattr(act, "layers") and len(act.layers):
        for lay in act.layers:
            for st in lay.strips:
                for cb in st.channelbags:
                    for fc in cb.fcurves:
                        yield fc
    else:
        for fc in act.fcurves:
            yield fc


def skin_copies():
    """Every batch-2 outfit gets its own copy of the sweeper's head + hands (same Atlas UVs in the
    shared skin_man block, same weights); in coat sleeves the forearms are cut off at HAND_CUT."""
    head = bpy.data.objects["PART_sweeper_head"]; hands = bpy.data.objects["PART_sweeper_hands"]
    for outfit in OUTFITS[1:]:
        for src in (head, hands):
            nm = f"PART_{outfit}_{pname(src)}"
            old = bpy.data.objects.get(nm)
            if old:
                bpy.data.objects.remove(old)
            ob = src.copy(); ob.data = src.data.copy()
            ob.name = ob.data.name = nm
            ob["outfit"] = outfit
            for c in src.users_collection:
                c.objects.link(ob)
            if src is hands and outfit in HAND_CUT:
                bm_ = bmesh.new(); bm_.from_mesh(ob.data)
                kill = [f for f in bm_.faces if all(abs(v.co.x) < HAND_CUT[outfit] for v in f.verts)]
                bmesh.ops.delete(bm_, geom=kill, context="FACES")
                bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
                bm_.to_mesh(ob.data); bm_.free()
            print("SKIN COPY", nm, sum(len(p.vertices) - 2 for p in ob.data.polygons), "tris")


def join_outfits(atlas):
    clear_targets()
    skin_copies()
    arm = bpy.data.objects[RIG]
    mat = final_material(atlas)
    bones = {b.name for b in arm.data.bones}
    bodies = []
    for outfit in OUTFITS:
        P = [o for o in kit_parts() if o.get("outfit") == outfit]
        mark_parts(P)
        for ob in P:
            me = ob.data
            for lay in [l for l in me.uv_layers if l.name != "Atlas"]:
                me.uv_layers.remove(lay)
            for vg in [g for g in ob.vertex_groups if g.name not in bones]:
                ob.vertex_groups.remove(vg)
        main = next(o for o in P if pname(o) == MAIN_PART[outfit])
        select_only(P, main)
        bpy.ops.object.join()
        body = bpy.context.view_layer.objects.active
        body.name = body.data.name = outfit
        body.data.materials.clear()
        body.data.materials.append(mat)
        for p in body.data.polygons:
            p.material_index = 0
        body.data.uv_layers["Atlas"].name = "UVMap"
        for m in [m for m in body.modifiers if m.type != "ARMATURE"]:
            body.modifiers.remove(m)
        for m in [m for m in body.modifiers if m.type == "ARMATURE"][1:]:
            body.modifiers.remove(m)
        for a in [a for a in body.data.attributes if a.name in ("hairzone", "hairdist")]:
            body.data.attributes.remove(a)
        for ca in list(body.data.color_attributes):
            body.data.color_attributes.remove(ca)
        # merge the duplicate seam vertices left by the part joins? no: parts stay separate shells
        bodies.append(body)
        print("OUTFIT", outfit, "tris", sum(len(p.vertices) - 2 for p in body.data.polygons),
              "verts", len(body.data.vertices))
    return arm, bodies


# ----------------------------------------------------------------------------------------------
# ROUND 2: tint mask, prop-less variants, far meshes, walk clip (shared by the three kit bakes)
# ----------------------------------------------------------------------------------------------
R2_PARTS = []                      # part names; the index is stored per face in "r2part"


def mark_parts(P):
    """Before the join: `_TINT` (point FLOAT: 1 where every face at the vertex is main cloth, by
    its source material slot) and "r2part" (face INT: which part the face came from, so variants
    can drop whole parts from the joined mesh). Geometry, UVs and weights are not touched."""
    for ob in P:
        me = ob.data
        names = [(m.name[4:] if m and m.name.startswith("SRC_") else "") for m in me.materials]
        vt = np.ones(len(me.vertices), np.float32)
        for poly in me.polygons:
            if names[poly.material_index] not in TINT_SLOTS:
                for vi in poly.vertices:
                    vt[vi] = 0.0
        if pname(ob) in ("head", "hands"):
            vt[:] = 0.0
        for nm in ("_TINT", "r2part"):
            if nm in me.attributes:
                me.attributes.remove(me.attributes[nm])
        me.attributes.new("_TINT", "FLOAT", "POINT").data.foreach_set("value", vt)
        if pname(ob) not in R2_PARTS:
            R2_PARTS.append(pname(ob))
        me.attributes.new("r2part", "INT", "FACE").data.foreach_set(
            "value", np.full(len(me.polygons), R2_PARTS.index(pname(ob)), np.int32))


def _dup(body, name):
    ob = body.copy(); ob.data = body.data.copy()
    ob.name = ob.data.name = name
    for c in body.users_collection:
        c.objects.link(ob)
    return ob


def _tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def make_variant(body, name, drop):
    """Copy of a joined outfit without the parts in `drop` (same UVs, weights, texels)."""
    ob = _dup(body, name)
    ids = {R2_PARTS.index(d) for d in drop if d in R2_PARTS}
    bm_ = bmesh.new(); bm_.from_mesh(ob.data)
    lay = bm_.faces.layers.int["r2part"]
    bmesh.ops.delete(bm_, geom=[f for f in bm_.faces if f[lay] in ids], context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    bm_.to_mesh(ob.data); bm_.free()
    print("VARIANT", name, "=", body.name, "without", drop, "tris", _tris(ob))
    return ob


def _part_verts(me, part):
    """Vertex indices (sorted) of the faces that came from `part` (a contiguous block after the join)."""
    pid = R2_PARTS.index(part)
    a = me.attributes["r2part"].data
    return sorted({v for p in me.polygons if a[p.index].value == pid for v in p.vertices})


def clerk_fix(ob, by):
    """The sweeper's trousers are made to be worn under his apron: a step where the hip tube meets
    the leg tubes and an open crotch. The clerk has no apron, so his trousers get what the `cap`
    outfit's have (extras_kit.seat_flare + close_crotch on the same build_legs mesh): the two
    lowest hip rings (2 x 20 vertices, first in the part) take the cap's flared positions and the
    crotch is closed with the cap's cone. No new texels: every cone face sits on one existing
    trouser texel (the UV of its ring vertex); the new centre vertex takes the ring's mean weights."""
    cap = by.get("cap")
    if cap is None:
        return
    ts, tc = _part_verts(ob.data, "trousers"), _part_verts(cap.data, "trousers")
    if len(tc) != len(ts) + 1 or ts[-1] - ts[0] != len(ts) - 1 or tc[-1] - tc[0] != len(tc) - 1:
        print("CLERK FIX skipped: trousers do not match the cap's", len(ts), len(tc))
        return
    pid = R2_PARTS.index("trousers")
    bm_ = bmesh.new(); bm_.from_mesh(ob.data)
    bm_.verts.ensure_lookup_table()
    for j in range(40):
        bm_.verts[ts[j]].co = cap.data.vertices[tc[j]].co
    rv = [bm_.verts[ts[j]] for j in range(20)]
    cv = bm_.verts.new(cap.data.vertices[tc[-1]].co)
    dl = bm_.verts.layers.deform.active
    acc = {}
    for v in rv:
        for g, w in v[dl].items():
            acc[g] = acc.get(g, 0.0) + w / 20.0
    top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
    tot = sum(w for _g, w in top)
    for g, w in top:
        cv[dl][g] = w / tot
    tl = bm_.verts.layers.float.get("_TINT")
    if tl is not None:
        cv[tl] = 1.0
    uvl = bm_.loops.layers.uv["UVMap"]
    pl = bm_.faces.layers.int["r2part"]
    ruv = []
    for v in rv:
        lp = next(l for l in v.link_loops if l.face[pl] == pid)
        ruv.append(lp[uvl].uv.copy())
    new = []
    for j in range(20):
        f = bm_.faces.new((rv[(j + 1) % 20], rv[j], cv))
        f[pl] = pid; f.smooth = True; f.material_index = 0
        for l in f.loops:
            l[uvl].uv = ruv[j]
        new.append(f)
    bm_.normal_update()
    if sum(f.normal.z for f in new) > 0:                 # the cone faces down / out
        bmesh.ops.reverse_faces(bm_, faces=new)
    bm_.to_mesh(ob.data); bm_.free()
    ob.data.update()
    print("CLERK FIX: hip rings flared + crotch closed as the cap's (+20 tris, no new texels); tris", _tris(ob))


# kit fix 2026-12-01: extras_kit.build_legs now makes every pair of trousers one connected surface
# (fork at the crotch, no hip step), so the clerk needs no patch any more (clerk_fix is kept for reference).
VARIANT_FIX = {}


def make_lo(body, max_tris=None):
    """Far mesh: Decimate (collapse, triangulated) applied BEFORE the armature modifier; UVs and
    vertex groups are interpolated by the modifier, then weights are limited to 4 and normalised;
    the tint mask is snapped back to 0 / 1."""
    max_tris = max_tris or LO_TRIS
    ob = _dup(body, body.name + "_lo")
    n0 = _tris(ob)
    select_only([ob], ob)
    target = max_tris - 6
    for _try in range(6):
        work = ob.data.copy()
        m = ob.modifiers.new("LO", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = min(1.0, target / n0)
        m.use_collapse_triangulate = True
        while ob.modifiers[0] != m:
            bpy.ops.object.modifier_move_up(modifier=m.name)
        bpy.ops.object.modifier_apply(modifier=m.name)
        if _tris(ob) <= max_tris:
            bpy.data.meshes.remove(work)
            break
        old = ob.data
        ob.data = work
        bpy.data.meshes.remove(old)
        target -= 12
    ob.data.name = ob.name
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    a = ob.data.attributes.get("_TINT")
    if a is not None:
        v = np.empty(len(ob.data.vertices), np.float32); a.data.foreach_get("value", v)
        a.data.foreach_set("value", (v > 0.5).astype(np.float32))
    for p in ob.data.polygons:
        p.use_smooth = True
    print("LO", ob.name, n0, "->", _tris(ob), "tris,", len(ob.data.vertices), "verts")
    return ob


def round2_meshes(arm, bodies):
    """bodies (the joined outfits) + the prop-less variants + a far mesh of each."""
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    by = {b.name: b for b in bodies}
    out = list(bodies)
    for name, (src, drop) in VARIANTS.items():
        if src in by:
            out.append(make_variant(by[src], name, drop))
            if name in VARIANT_FIX:
                VARIANT_FIX[name](out[-1], by)
    out += [make_lo(b) for b in list(out)]
    arm.data.pose_position = "POSE"
    bpy.context.view_layer.update()
    for b in out:
        t = b.data.attributes.get("_TINT")
        v = np.empty(len(b.data.vertices), np.float32); t.data.foreach_get("value", v)
        print("MESH", b.name, "tris", _tris(b), "verts", len(b.data.vertices), "tint verts", int(v.sum()))
    return out


def assign_act(arm, act):
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def _eval_low(bodies):
    dg = bpy.context.evaluated_depsgraph_get()
    z = 1e9
    for b in bodies:
        ev = b.evaluated_get(dg); me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
        z = min(z, float(co.reshape(-1, 3)[:, 2].min()))
        ev.to_mesh_clear()
    return z


def level_new_clips(arm, body, clips=None):
    """Shift the pelvis keys of the NEW clips only, so the lowest point of `body` over the loop is
    on the ground on average (older clips are never touched)."""
    for name in (CLIPS_NEW if clips is None else clips):
        a = bpy.data.actions.get(name)
        if a is None:
            continue
        assign_act(arm, a)
        fr = range(int(a.frame_range[0]), int(a.frame_range[1]) + 1)
        lows = []
        for f in fr:
            bpy.context.scene.frame_set(f)
            lows.append(_eval_low([body]))
        dz = -float(np.mean(lows))
        d_local = arm.data.bones["pelvis"].matrix_local.to_3x3().inverted() @ Vector((0, 0, dz))
        for fc in iter_fcurves(a):
            if fc.data_path == 'pose.bones["pelvis"].location':
                for kp in fc.keyframe_points:
                    for attr in ("co", "handle_left", "handle_right"):
                        vv = getattr(kp, attr); vv.y += d_local[fc.array_index]
        lows2 = []
        for f in fr:
            bpy.context.scene.frame_set(f)
            lows2.append(_eval_low([body]))
        print("LEVEL", name, "pelvis", round(dz * 1000, 1), "mm; lowest point now", round(min(lows2), 4),
              round(max(lows2), 4))
    assign_act(arm, None)


def walk_speed(arm, clip="Walk"):
    """WALK_SPEED: backward speed (m/s, final scale) of the planted foot's ball bone over the
    frames where it is within 1 cm of its lowest height. Front = -Y, so backward = +Y.
    The printed WALK_SPEED is the MEDIAN of those per-frame speeds = the flat-stance plateau (the
    UAL walks hold it to a few mm/s); the plain mean is printed too ("mean"), but it is dragged
    down by the 3-4 toe-off frames in which the ball bone is still low while the foot rolls off,
    and a scene moving at the mean would slide the planted foot ~8 %."""
    a = bpy.data.actions.get(clip)
    if a is None:
        print("WALK_SPEED", KIT, "none (no clip)")
        return None
    assign_act(arm, a)
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    fps = bpy.context.scene.render.fps
    tr = {"l": [], "r": []}
    seam = 0.0
    m0 = None
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f)
        bpy.context.view_layer.update()
        for s_ in tr:
            tr[s_].append(tuple((arm.matrix_world @ arm.pose.bones["ball_" + s_].matrix).translation))
        if f == f0:
            m0 = [pb.matrix.copy() for pb in arm.pose.bones]
        if f == f1:
            seam = max((x.translation - y.translation).length for x, y in zip(m0, [pb.matrix for pb in arm.pose.bones]))
    sp = []
    info = {}
    for s_, pts in tr.items():
        pts = np.array(pts)
        zmin = pts[:, 2].min()
        planted = pts[:, 2] <= zmin + 0.01
        v = [(pts[i + 1, 1] - pts[i, 1]) * fps for i in range(len(pts) - 1) if planted[i] and planted[i + 1]]
        sp += v
        info[s_] = (int(planted.sum()), round(float(np.mean(v)), 4), round(float(np.std(v)), 4),
                    round(float(pts[:, 0].mean()), 4))
    assign_act(arm, None)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    spd = float(np.median(sp))
    print("WALK_SPEED", KIT, round(spd, 4), "m/s (median of planted frames; mean", round(float(np.mean(sp)), 4), ");", clip, f1 - f0, "frames =", round((f1 - f0) / fps, 4),
          "s; stride per cycle", round(spd * (f1 - f0) / fps, 4), "m; seam mm", round(seam * 1000, 4),
          "; per foot (planted frames, mean, sd, mean x):", info)
    return spd


def export(arm, bodies):
    ad = arm.animation_data
    ad.action = None
    for tr in ad.nla_tracks:
        tr.mute = False
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    select_only([arm] + bodies, arm)
    fmt = [i.identifier for i in bpy.ops.export_scene.gltf.get_rna_type().properties["export_image_format"].enum_items]
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_texcoords=True, export_normals=True, export_tangents=False, export_attributes=True,
        export_vertex_color="NONE", export_materials="EXPORT",
        export_image_format="NONE" if "NONE" in fmt else "JPEG",
        export_skins=True, export_influence_nb=4, export_def_bones=False, export_leaf_bone=False,
        export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
        export_frame_step=1, export_optimize_animation_size=True, export_anim_slide_to_zero=True,
        export_morph=False, export_rest_position_armature=True)
    for tr in ad.nla_tracks:
        tr.mute = True
    print("GLB", GLB_PATH, os.path.getsize(GLB_PATH), "bytes; bones", len(arm.data.bones),
          "image format", "NONE" if "NONE" in fmt else "JPEG(!)", "; meshes", [b.name for b in bodies])



def build_reins_clip(arm):
    """Stage C: the buggy driver's clip `Reins`, built on the final-scale kit by
    tools/blender/extras_kit_reins.py (which can also add it to the saved kit on its own)."""
    ns = dict(globals())
    ns["EXTRAS_REINS_LIB_ONLY"] = True
    exec(open(os.path.join(ROOT, "tools", "blender", "extras_kit_reins.py"), encoding="utf-8").read(), ns)
    return ns["build_reins"](arm)


def run():
    with win_ctx():
        build_source_materials()
        make_atlas_uvs()
        col, ao = bake_all()
        atlas = compose(col, ao)
        arm, bodies = join_outfits(atlas)
        bodies = round2_meshes(arm, bodies)
        rescale(arm, bodies)
        level_new_clips(arm, bodies[0])
        walk_speed(arm)
        build_reins_clip(arm)
        export(arm, bodies)
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("EXTRAS_LIB_ONLY"):
    run()
