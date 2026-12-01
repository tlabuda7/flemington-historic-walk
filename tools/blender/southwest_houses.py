"""
southwest_houses.py - the houses on the west side of Main St beyond the south walk limit
(111-123 Main; PLAN.md "South-west houses: 111-123 Main, west side beyond the south walk limit"),
as one cheap backdrop model. Seen from the walk limit at z = +60 looking south, 28 m and more away.

  SW1  111 Main, Dr. W. W. Hawke House: 2 1/2 storeys, coursed-rubble stone ground storey, dark
       shingled upper walls, steep front gable to the street with a balcony band and an oval
       window, cantilevered north bay on brackets under a cross gable, full-front porch on turned
       posts with a gabled entry hood, two tall chimneys            PHOTO-BASED (c.1910 card) + NRHP-1980 + MAP
  SW2  115 Main: frame Queen Anne, front gable + south gable + lower rear wing, 3-storey tower
       with a steep pyramid roof and finial, porch with a canted NE corner and an entrance gable;
       Venetian red, cream trim (owner's decision 3)                 MAP + NRHP-1980 + glimpses
  SW3  117-119 Main, Reading-Large House (1847): Greek Revival, raised basement, portico of six
       Ionic columns, bracketed entablature, low hipped roof with a square railed deck, cresting
       with a central acroterion, green shutters                     PHOTO-BASED (1908-11 cards, HABS 1963) + NRHP-1980 + MAP
  SW3a the 1-storey office behind 119 (flat roof, 2-bay porch)       MAP + NRHP-1980
  SW4  121-123 Main "Hardw' & Furniture": 3 storeys, 5 bays, low side gable with wide modillioned
       eaves, corner pilasters, full-length 5-bay porch, no sign     MAP + NRHP-1980 + glimpses
  SW5  "Gro.", south corner of Mine St: plain 3-storey brick block (owner's decision 1)   PLAIN-GUESS (MAP)
  O1-O3 storage barns and a shed behind the lots                     MAP
GROUND (y 0.162, on street-ends.glb's lawn `LawnW`; this model adds no lawn): concrete paths from
  the walk's back line x -7.76 to each porch, 123's concrete apron, the Mine St earth stub, two
  short lamp posts at the mouth of 119's centre path.
South and west walls are never seen: no openings. No signs, lettering or glass. Trees are the
scene's instanced backdrop-tree.glb (positions in southwest_houses_bake.py TREES).

Run inside Blender:
    exec(open(r"<project>/tools/blender/southwest_houses.py", encoding="utf8").read())
Every run deletes and rebuilds the "SouthwestHouses" collection. Helpers are taken with `ast`
from sidestreet_court.py, sidestreet_bloomfield.py, street_ends.py and north_approach.py.

Coordinates: SCENE AXES (the GLB is placed at "0 0 0", rotation "0 0 0"):
    Blender X = scene x (east), Blender Y = -scene z (north = +Y), Blender Z = scene y (up).
West-side fronts face +X. Lawn at y 0.15; walls skirt down to 0.0.
"""

import ast
import json
import math
import random
import re
import bpy
import bmesh
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
COURT = PROJECT + r"\tools\blender\sidestreet_court.py"
BLOOM = PROJECT + r"\tools\blender\sidestreet_bloomfield.py"
ENDS = PROJECT + r"\tools\blender\street_ends.py"
NORTH = PROJECT + r"\tools\blender\north_approach.py"
COLL = "SouthwestHouses"
G = 0.15                      # the lawn (street-ends LawnW)
GP = 0.162                    # paths, apron, Mine St (G + 0.012, as street-ends' own paths)
X_WALK = -7.76                # back line of the west walk (street-ends)
ATLAS = json.load(open(PROJECT + r"\assets\textures\shared\backdrop_windows.json"))["cells"]
TILE = {"clap": 1.0, "brick": 1.4, "slate": 1.5, "shingle": 0.9, "block": 2.0, "concrete": 3.0, "earth": 2.0}
rng = random.Random(1921)
BUCKETS = {}


def _take(path, names):
    tree = ast.parse(open(path, encoding="utf8").read())
    mod = ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names],
                     type_ignores=[])
    exec(compile(mod, path, "exec"), globals())
    missing = set(names) - {n.name for n in mod.body}
    assert not missing, missing


_take(COURT, {"P", "newell", "add", "face_out", "solid", "box", "sbox", "gable_walls", "slab", "gable_roof",
              "shed", "window", "win_row", "cream", "green", "clear_collection", "uv_for", "make_objects"})
_take(BLOOM, {"fp", "chimney"})
_take(ENDS, {"WP", "ring", "prism", "pyramid", "hip_roof", "poly_flat", "lintel", "wall_poly", "cell_uvs"})
_take(NORTH, {"frame", "pt", "wins", "bracket"})

# "shingle" = the slate map at tile 0.9 on walls (its own parts, so it can take its own Tint)
FINAL_MAT = {"clap": "clap", "brick": "brick", "slate": "slate", "shingle": "slate", "block": "block",
             "concrete": "concrete", "earth": "earth", "atlas": "atlas"}
TAN = lambda deg: math.tan(math.radians(deg))
UP = Vector((0, 0, 1))
NRM = {"-x": Vector((-1, 0, 0)), "+x": Vector((1, 0, 0)), "+y": Vector((0, 1, 0)), "-y": Vector((0, -1, 0))}
NSEW = ("n", "s", "e", "w")


# ===========================================================================
# helpers
# ===========================================================================
def strip(p, A, B, z0, h, nrm, cell=None, mat="sw:paint_white", tile=1.6):
    """upright quad between two XY points; cell = atlas cell tiled along it (pickets)"""
    A, B = Vector((A[0], A[1], z0)), Vector((B[0], B[1], z0))
    pts = [A, B, B + UP * h, A + UP * h]
    if cell:
        u0, v0, u1, v1 = ATLAS[cell]
        L = (B - A).length
        face_out(p, "atlas", pts, nrm, [(0, v0), (L / tile, v0), (L / tile, v1), (0, v1)])
    else:
        face_out(p, mat, pts, nrm)


def post(p, kind, c, z0, z1, pw, mat):
    """porch post at the XY point c: 'turn' 8-sided, 'sq' square, 'chamf' square foot + 8-sided shaft"""
    if kind == "turn":
        prism(p, mat, ring(c.x, c.y, pw / 2, 8, z0), ring(c.x, c.y, pw / 2, 8, z1))
    elif kind == "chamf":
        r = pw / 2 * 1.5
        prism(p, mat, ring(c.x, c.y, r, 4, z0, math.pi / 4), ring(c.x, c.y, r, 4, z0 + 0.9, math.pi / 4))
        prism(p, mat, ring(c.x, c.y, pw / 2 * 1.1, 6, z0 + 0.9), ring(c.x, c.y, pw / 2 * 1.1, 6, z1))
    else:
        r = pw / 2 * 1.414
        prism(p, mat, ring(c.x, c.y, r, 4, z0, math.pi / 4), ring(c.x, c.y, r, 4, z1, math.pi / 4))


def steps(p, Q, N, T, d0, a, w, n, z_top, tread, mat, sides=True):
    """n steps below a deck at z_top, running outward from d0, centred on a"""
    for k in range(1, n + 1):
        zz = G + (z_top - G) * (n + 1 - k) / (n + 1)
        zl = G + (z_top - G) * (n - k) / (n + 1) if k < n else 0.0
        da, db = d0 + (k - 1) * tread, d0 + k * tread
        face_out(p, mat, [Q(da, a - w / 2, zz), Q(db, a - w / 2, zz), Q(db, a + w / 2, zz), Q(da, a + w / 2, zz)], UP)
        face_out(p, mat, [Q(db, a - w / 2, zl), Q(db, a + w / 2, zl), Q(db, a + w / 2, zz), Q(db, a - w / 2, zz)], N)
        if sides:
            for s in (-1, 1):
                face_out(p, mat, [Q(da, a + s * w / 2, 0), Q(db, a + s * w / 2, 0), Q(db, a + s * w / 2, zz),
                                  Q(da, a + s * w / 2, zz)], T * s)


def porch(p, n, wall, D, a0, a1, deck, top, front_posts, kind="sq", pw=0.16, rail=True, step_a=None, nsteps=3,
          step_w=1.6, tread=0.3, rise=0.8, hip=(1, 1), cant=None, lattice=True, trim="sw:paint_white",
          roof="slate", hood=None, valance=0.0, ov=0.25, extra_posts=(), end_rail=(1, 1), steps_mat="sw:wood_grey"):
    """open porch on the wall facing n. Outline (d outward, a along): wall .. a0 end .. front ..
    (canted corner at the a1 end) .. a1 end .. wall. Roof: one slope to the wall, hipped ends,
    fascia and ceiling; optional gabled entry hood = (a, width, apex z)."""
    N, T, Q = frame(n, wall)
    out = [(0.0, a0), (D, a0)] + ([(D, a1 - cant), (D - cant, a1)] if cant else [(D, a1)]) + [(0.0, a1)]
    cen = Q(D / 2, (a0 + a1) / 2, 0)

    def outward(A, B):
        nrm = (B - A).cross(UP)
        return nrm if nrm.dot((A + B) / 2 - cen) > 0 else -nrm
    face_out(p, "sw:wood_grey", [Q(d, a, deck) for d, a in out], UP)
    for (d0, b0), (d1, b1) in zip(out, out[1:]):
        A, B = Q(d0, b0, 0), Q(d1, b1, 0)
        strip(p + "K" if lattice else p, A, B, 0.0, deck, outward(A, B), "pickets" if lattice else None,
              mat="sw:wood_grey", tile=1.1)                      # part ...K: the dark lattice skirt (own Tint)
    dp = D - pw / 2 - 0.06
    fps = sorted(front_posts)
    for a in fps:
        post(p, kind, Q(dp, a, 0), deck, top, pw, trim)
    for d, a in extra_posts:
        post(p, kind, Q(d, a, 0), deck, top, pw, trim)
    for al, ar in zip(fps, fps[1:]):
        if rail and not (step_a is not None and al < step_a < ar):
            strip(p, Q(dp, al, 0), Q(dp, ar, 0), deck, 0.75, N, "pickets")
        if valance:
            strip(p, Q(dp, al, 0), Q(dp, ar, 0), top - 0.2 - valance, valance, N, mat=trim)
    if rail:
        for e, a, s in ((0, a0, -1), (1, a1, 1)):
            if end_rail[e]:
                strip(p, Q(0.1, a - s * 0.08, 0), Q(dp - (cant or 0) * e, a - s * 0.08, 0), deck, 0.75, T * s, "pickets")
    # roof
    eo = [(d + (ov if d > 0.01 else 0.0), a + (-ov if abs(a - a0) < 1e-6 else ov if abs(a - a1) < 1e-6 else 0.0))
          for d, a in out]
    lo, hi = a0 + (D if hip[0] else 0.0), a1 - (D if hip[1] else 0.0)
    W = lambda a: Q(0, min(max(a, lo), hi), top + rise)
    for (d0, b0), (d1, b1) in zip(eo, eo[1:]):
        E0, E1, W0, W1 = Q(d0, b0, top), Q(d1, b1, top), W(b0), W(b1)
        nrm = outward(E0, E1).normalized() + UP
        face_out(p, roof, [E0, E1, W1], nrm)
        if (W0 - W1).length > 1e-4:
            face_out(p, roof, [E0, W1, W0], nrm)
        strip(p, E0, E1, top - 0.2, 0.2, outward(E0, E1), mat=trim)
    face_out(p, trim, [Q(d, a, top - 0.03) for d, a in eo], -UP)
    if hood:
        ha, hw, hz = hood
        df = D + ov + 0.12
        face_out(p, trim, [Q(df, ha - hw / 2, top - 0.05), Q(df, ha + hw / 2, top - 0.05), Q(df, ha, hz)], N)
        for s in (-1, 1):
            e = ha + s * (hw / 2 + 0.18)
            face_out(p, roof, [Q(df + 0.12, e, top - 0.2), Q(df + 0.12, ha, hz + 0.08), Q(0.0, ha, hz + 0.08),
                               Q(0.0, e, top - 0.2)], T * s + UP)
            face_out(p, trim, [Q(df + 0.12, e, top - 0.2), Q(df + 0.12, ha, hz + 0.08), Q(df + 0.12, ha, hz - 0.1),
                               Q(df + 0.12, e - s * 0.16, top - 0.2)], N)
    if step_a is not None:
        steps(p, Q, N, T, D, step_a, step_w, nsteps, deck, tread, steps_mat)


def xcyl(p, mat, xa, xb, yc, zc, r, n=6):
    """short cylinder along X (a volute), with its east cap"""
    ra = [Vector((xa, yc + r * math.cos(2 * math.pi * k / n), zc + r * math.sin(2 * math.pi * k / n))) for k in range(n)]
    rb = [Vector((xb, v.y, v.z)) for v in ra]
    c = Vector((0, yc, zc))
    for k in range(n):
        a, b = ra[k], ra[(k + 1) % n]
        face_out(p, mat, [a, b, rb[(k + 1) % n], rb[k]], ((a + b) / 2 - c) * Vector((0, 1, 1)))
    face_out(p, mat, rb, (1, 0, 0))


def skew_win(p, cell, A, B, t, z, w, h, off=0.03):
    """window on an upright wall running from XY point A to B (any direction), at fraction t"""
    A, B = Vector((A[0], A[1], 0)), Vector((B[0], B[1], 0))
    d = (B - A).normalized()
    nrm = d.cross(UP)
    c = A + (B - A) * t + nrm * off + UP * z
    u0, v0, u1, v1 = ATLAS[cell]
    face_out(p, "atlas", [c - d * w / 2, c + d * w / 2, c + d * w / 2 + UP * h, c - d * w / 2 + UP * h], nrm,
             [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


# ===========================================================================
# SW1  111 Main, Hawke House
# ===========================================================================
def build_sw1():
    p, U = "SW1", "SW1U"
    x0, x1, y0, y1 = fp(-32.56, -18.28, 93.3, 102.3)
    f1, eave, rise = G + 3.6, G + 6.6, 5.4                       # ridge E-W at 12.0 (50 deg)
    ym = (y0 + y1) / 2
    s = rise / ((y1 - y0) / 2)
    box(p, "block", x0, x1, y0, y1, 0.0, f1, sides=NSEW)                               # coursed rubble
    gable_walls(U, "shingle", x0, x1, y0, y1, eave, rise, "x", z0=f1)                   # shingled above
    box(U, "shingle", x0 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1, f1 - 0.05, f1 + 0.3, sides=("n", "s", "e", "b"))
    gable_roof(p, x0, x1, y0, y1, eave, rise, "x", oe=0.4, og=0.3, top="slate", under="sw:paint_cream")
    # north "2D ONLY" cantilever on three brackets, under a cross gable (ridge N-S at 10.5)
    cx0, cx1, yc = -27.19, -23.03, -92.2
    xc, gw, rc = (cx0 + cx1) / 2, 5.0, G + 10.5 - eave
    box(U, "shingle", cx0, cx1, y1, yc, f1, eave, sides=("n", "e", "w", "b"))
    face_out(U, "shingle", [(xc - gw / 2, yc, eave), (xc + gw / 2, yc, eave), (xc, yc, eave + rc)], (0, 1, 0))
    face_out(U, "sw:paint_cream", [(xc - gw / 2, yc, eave), (xc + gw / 2, yc, eave), (xc + gw / 2, y1, eave),
                                   (xc - gw / 2, y1, eave)], (0, 0, -1))
    sc = rc / (gw / 2)
    for sg in (-1, 1):
        ue, ze = sg * (gw / 2 + 0.35), eave - 0.35 * sc
        slab(p, "slate", "sw:paint_cream", [(xc + ue, yc + 0.3, ze), (xc, yc + 0.3, eave + rc),
                                            (xc, yc - 4.7, eave + rc), (xc + ue, yc - 4.7, ze)], 0.14)
    for a in (cx0 + 0.2, xc, cx1 - 0.2):
        bracket(p, "+y", y1, a, f1, depth=1.0, h=1.3, w=0.16, mat="sw:paint_cream")
    wins(p, "+y", yc, (xc - 1.25, xc, xc + 1.25), G + 4.0, 0.8, 2.1)
    wins(p, "+y", yc, (xc - 0.45, xc + 0.45), G + 7.2, 0.5, 1.2)
    wins(p, "+y", y1, (-20.7, -30.2), G + 1.5, 0.9, 1.7)
    wins(p, "+y", y1, (-20.7, -30.2), G + 4.3, 0.9, 1.7)
    window(p, "door_brown", "+y", (xc, y1, G + 0.75), 1.0, 2.3)
    # front gable (east): door + 2 windows behind the porch, a pair + a single window, pent roof,
    # balcony band of four small windows behind a railing, oval window
    window(p, "door_brown", "+x", (x1, -97.0, G + 0.75), 1.1, 2.35)
    wins(p, "+x", x1, (-94.9, -100.3), G + 1.5, 0.95, 1.8)
    wins(p, "+x", x1, (-94.75, -95.65, -100.2), G + 4.4, 0.85, 1.7)
    slab(p, "slate", "sw:paint_cream", [(x1, ym - 4.15, G + 7.4), (x1 + 0.6, ym - 4.15, G + 7.05),
                                        (x1 + 0.6, ym + 4.15, G + 7.05), (x1, ym + 4.15, G + 7.4)], 0.08)
    wins(p, "+x", x1, [ym + o for o in (-1.125, -0.375, 0.375, 1.125)], G + 7.65, 0.6, 1.0)
    strip(p, (x1 + 0.5, ym - 1.7), (x1 + 0.5, ym + 1.7), G + 7.2, 0.72, (1, 0, 0), "pickets", tile=1.3)
    slab(p, "slate", "sw:paint_cream", [(x1, ym - 2.3, G + 9.1), (x1 + 0.45, ym - 2.3, G + 8.85),
                                        (x1 + 0.45, ym + 2.3, G + 8.85), (x1, ym + 2.3, G + 9.1)], 0.07)
    zo = G + 10.2
    wall_poly(p, "sw:paint_cream", "+x", x1, [(ym + 0.58 * math.cos(2 * math.pi * k / 10),
                                               zo + 0.42 * math.sin(2 * math.pi * k / 10)) for k in range(10)], off=0.02)
    wall_poly(p, None, "+x", x1, [(ym + 0.45 * math.cos(2 * math.pi * k / 10),
                                   zo + 0.3 * math.sin(2 * math.pi * k / 10)) for k in range(10)], off=0.04,
              cell="attic_window")
    # two tall brick chimneys (positions guessed from the card)
    chimney(p, -25.1, -93.0, G + 9.6, G + 12.8, 0.6, 0.9)
    chimney(p, -29.5, ym, G + 11.3, G + 13.2, 0.9, 0.6)
    # south bay and the rear frame lean-to (plain)
    shed(p, "block", "slate", -30.3, -24.0, -103.4, y0, G + 3.3, G + 2.7, "s")
    shed("SW1B", "clap", "slate", -33.97, x0, -100.5, -94.4, G + 3.2, G + 2.6, "w")
    # porch across the whole front: turned posts, rail, hip roof, gabled hood, 4 steps to x -14.6
    porch("SW1P", "+x", x1, 2.55, y0, y1, G + 0.75, G + 3.4, [y0 + 0.16, -100.2, -98.2, -95.8, y1 - 0.16],
          kind="turn", pw=0.17, step_a=-97.0, nsteps=4, step_w=1.8, tread=0.2825, rise=0.8,
          hood=(-97.0, 2.4, G + 4.7), trim="sw:paint_cream")


# ===========================================================================
# SW2  115 Main
# ===========================================================================
def build_sw2():
    p, U = "SW2", "SW2U"
    x0, x1, y0, y1 = fp(-23.75, -18.34, 111.9, 119.6)
    eave, rise = G + 6.4, 4.3                                      # ridge E-W at 10.7 (48 deg)
    ym = (y0 + y1) / 2
    gable_walls(p, "clap", x0, x1, y0, y1, eave, rise, "x")
    gable_roof(p, x0, x1, y0, y1, eave, rise, "x", oe=0.4, og=0.35, top="slate", under="sw:paint_cream")
    # rear wing (ridge E-W at 8.4), its east gable buried in the front block
    rx0, rx1, ry0, ry1 = fp(-36.31, -23.25, 112.5, 118.1)
    gable_walls(p, "clap", rx0, rx1, ry0, ry1, G + 6.0, 2.4, "x")
    gable_roof(p, rx0, rx1, ry0, ry1, G + 6.0, 2.4, "x", oe=0.35, og=0.3, top="slate", under="sw:paint_cream")
    # south-west wing, gable to the south (ridge N-S at 9.2), run north into the front block's roof
    wx0, wx1, wy0, wy1 = fp(-26.41, -21.83, 116.6, 125.5)
    gable_walls(p, "clap", wx0, wx1, wy0, wy1, eave, 2.8, "y")
    gable_roof(p, wx0, wx1, wy0, wy1, eave, 2.8, "y", oe=0.35, og=0.3, top="slate", under="sw:paint_cream")
    # tower at the SE front corner: 3 storeys, shingled top storey, steep pyramid roof, finial
    tx0, tx1, ty0, ty1 = fp(-21.83, -17.55, 119.6, 124.0)
    tz = G + 9.4
    box(p, "clap", tx0, tx1, ty0, ty1, 0.0, eave, sides=NSEW)
    box(U, "shingle", tx0, tx1, ty0, ty1, eave, tz, sides=NSEW)
    box(p, "sw:paint_cream", tx0 - 0.07, tx1 + 0.07, ty0 - 0.07, ty1 + 0.07, eave - 0.12, eave + 0.12,
        sides=("n", "e", "s", "b"))
    box(p, "sw:paint_cream", tx0 - 0.08, tx1 + 0.08, ty0 - 0.08, ty1 + 0.08, tz - 0.3, tz, sides=NSEW)
    o = 0.3
    base = [Vector((tx0 - o, ty0 - o, tz)), Vector((tx1 + o, ty0 - o, tz)), Vector((tx1 + o, ty1 + o, tz)),
            Vector((tx0 - o, ty1 + o, tz))]
    apex = Vector(((tx0 + tx1) / 2, (ty0 + ty1) / 2, G + 13.6))
    pyramid(p, "slate", base, apex)
    face_out(p, "sw:paint_cream", base, (0, 0, -1))
    box(p, "sw:iron_dark", apex.x - 0.05, apex.x + 0.05, apex.y - 0.05, apex.y + 0.05, apex.z - 0.2, G + 14.3,
        sides=NSEW)
    tm = (ty0 + ty1) / 2
    wins(p, "+x", tx1, (tm,), G + 1.3, 0.85, 1.8)
    wins(p, "+x", tx1, (tm,), G + 3.9, 0.85, 1.7)
    wins(p, "+x", tx1, (tm,), G + 7.3, 0.75, 1.4)
    wins(p, "+y", ty1, (-19.7,), G + 7.6, 0.7, 1.2)
    # front block, east face: door + window, two windows, attic window
    window(p, "door_brown", "+x", (x1, -116.5, G + 0.6), 1.05, 2.3)
    wins(p, "+x", x1, (-113.9,), G + 1.3, 0.9, 1.8)
    wins(p, "+x", x1, (-113.9, -117.5), G + 3.95, 0.9, 1.7)
    wins(p, "+x", x1, (ym,), G + 7.2, 0.8, 1.3)
    # north faces: front block one window per floor, rear wing three per floor
    for z in (G + 1.3, G + 3.95):
        wins(p, "+y", y1, (-21.0,), z, 0.9, 1.7)
        wins(p, "+y", ry1, (-33.5, -30.0, -26.5), z - 0.1, 0.9, 1.65)
    window(p, "attic_window", "-x", (rx0, (ry0 + ry1) / 2, G + 6.5), 0.6, 0.7)
    chimney(p, -29.0, (ry0 + ry1) / 2, G + 7.9, G + 10.0, 0.6, 0.6)
    chimney(p, -22.5, ym, G + 10.2, G + 11.5, 0.6, 0.6)
    # porch: canted NE corner, chamfered posts, hip roof, gable over the entrance bay, 3 steps
    D, a0, a1, c = 3.29, -123.4, -110.7, 1.2
    dp = D - 0.14
    porch("SW2P", "+x", x1, D, a0, a1, G + 0.6, G + 3.3, [a0 + 0.16, -120.4, -117.6, -115.4, a1 - c],
          kind="chamf", pw=0.16, step_a=-116.5, nsteps=3, step_w=1.7, tread=0.2833, rise=0.5, cant=c,
          hood=(-116.5, 2.2, G + 4.45), trim="sw:paint_cream", extra_posts=[(dp - c, a1 - 0.16)])


# ===========================================================================
# SW3  117-119 Main, Reading-Large House, and the office behind it
# ===========================================================================
CREST = [(7.3, 0.0), (7.3, 0.95), (6.95, 1.05), (6.6, 0.72), (5.8, 0.66), (5.2, 0.95), (4.5, 0.78), (3.6, 0.84),
         (3.0, 1.15), (2.4, 1.0), (1.9, 1.32), (1.5, 1.2), (1.2, 1.62), (0.8, 1.55), (0.55, 1.9), (0.0, 2.05)]
CREST_SIDE = [(0.0, 0.0), (3.0, 0.0), (3.0, 0.42), (2.2, 0.6), (1.4, 0.68), (0.7, 0.72), (0.35, 1.0), (0.0, 0.95)]


def build_sw3():
    p, S = "SW3", "SW3S"
    x0, x1, y0, y1 = fp(-33.08, -22.35, 134.4, 148.2)
    xp = -20.16                                                    # portico front
    b, ent0, ent1 = G + 1.2, G + 8.2, G + 9.4
    ym = (y0 + y1) / 2
    W = "sw:paint_white"
    box(p, "clap", x0, x1, y0, y1, 0.0, ent0, sides=NSEW)
    box(p, W, x0 - 0.05, x1 + 0.05, y0 - 0.05, y1 + 0.05, b - 0.14, b, sides=("n", "s", "b"))     # water table
    # entablature on all sides (a beam over the portico), cornice 0.5 out, paired brackets
    box(p, W, x0 - 0.06, x1, y0 - 0.06, y1 + 0.06, ent0, ent1, sides=("n", "s", "w"))
    box(p, W, x1, xp, y0 - 0.06, y1 + 0.06, G + 7.8, ent1, sides=("n", "s", "e", "b"))
    box(p, W, x0 - 0.5, xp + 0.5, y0 - 0.5, y1 + 0.5, ent1 - 0.22, ent1, sides=("n", "s", "e", "w", "b"))
    cols = [-(134.85 + 2.58 * k) for k in range(6)]
    zb = ent1 - 0.22
    for a in cols:
        for da in (-0.2, 0.2):
            box(p, W, xp, xp + 0.4, a + da - 0.07, a + da + 0.07, zb - 0.55, zb, sides=("e", "n", "s"))
    for xa in (-31.9, -28.3, -24.7, -21.2):
        for dx in (-0.2, 0.2):
            box(p, W, xa + dx - 0.07, xa + dx + 0.07, y1 + 0.06, y1 + 0.46, zb - 0.55, zb, sides=("n", "e", "b"))
    # low hipped tin roof up to a square railed deck
    X0, X1, Y0, Y1 = x0 - 0.5, xp + 0.5, y0 - 0.5, y1 + 0.5
    cx, zd = (x0 + xp) / 2, G + 10.7
    dk = [(cx - 2, ym - 2), (cx + 2, ym - 2), (cx + 2, ym + 2), (cx - 2, ym + 2)]
    ev = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for i in range(4):
        j = (i + 1) % 4
        mid = Vector(((ev[i][0] + ev[j][0]) / 2 - cx, (ev[i][1] + ev[j][1]) / 2 - ym, 0)).normalized()
        face_out(p, "sw:tin_dark", [(*ev[i], ent1), (*ev[j], ent1), (*dk[j], zd), (*dk[i], zd)], mid * 0.3 + UP)
        strip(p, dk[i], dk[j], zd, 0.8, mid, "pickets", tile=1.6)
    box(p, W, cx - 2.1, cx + 2.1, ym - 2.1, ym + 2.1, zd + 0.78, zd + 0.92, sides=("t", "n", "s", "e", "w", "b"))
    # cresting: flat white silhouette on the front cornice, rising to a central acroterion; 3 m returns
    xf = xp + 0.4
    prof = [(-u, v) for u, v in CREST] + [(u, v) for u, v in reversed(CREST[:-1])]
    face_out(p, W, [(xf, ym + u, ent1 + v) for u, v in prof], (1, 0, 0))
    for yy, sg in ((Y1 - 0.1, 1), (Y0 + 0.1, -1)):
        face_out(p, W, [(xf - u, yy, ent1 + v) for u, v in CREST_SIDE], (0, sg, 0))
    # portico: floor, six Ionic columns, low balustrade (not in the centre bay)
    box(p, W, x1, xp, y0, y1, 0.0, b, sides=("t", "n", "s", "e"), top="sw:wood_grey")
    face_out(p, W, [(x1, y0, G + 7.8), (xp, y0, G + 7.8), (xp, y1, G + 7.8), (x1, y1, G + 7.8)], (0, 0, -1))
    xc = xp - 0.45
    for a in cols:
        box("SW3C", W, xc - 0.375, xc + 0.375, a - 0.375, a + 0.375, b, b + 0.3, sides=("t", "n", "s", "e"))
        prism("SW3C", W, ring(xc, a, 0.325, 10, b + 0.3), ring(xc, a, 0.275, 10, G + 7.5))
        box("SW3C", W, xc - 0.375, xc + 0.375, a - 0.375, a + 0.375, G + 7.52, G + 7.8, sides=("n", "s", "e", "b"))
        for sg in (-1, 1):
            xcyl("SW3C", W, xc - 0.3, xc + 0.41, a + sg * 0.4, G + 7.58, 0.16, n=6)
    for k, (al, ar) in enumerate(zip(cols, cols[1:])):
        if k != 2:
            strip(p, (xc, al - 0.33), (xc, ar + 0.33), b, 0.8, (1, 0, 0), "pickets")
    strip(p, (x1 + 0.05, y1 - 0.12), (xc, y1 - 0.12), b, 0.8, (0, 1, 0), "pickets")
    strip(p, (x1 + 0.05, y0 + 0.12), (xc, y0 + 0.12), b, 0.8, (0, -1, 0), "pickets")
    # seven steps on the centre line, low cheek walls with two urns
    N_, T_, Q = frame("+x", xp)
    steps(p, Q, N_, T_, 0.0, ym, 2.6, 7, b, 0.3, "concrete", sides=False)
    for sg in (-1, 1):
        ya, yb = sorted((ym + sg * 1.3, ym + sg * 1.65))
        solid(p, [[(xp, ya, 0), (xp + 2.1, ya, 0), (xp + 2.1, ya, G + 0.45), (xp, ya, b + 0.25)],
                  [(xp, yb, 0), (xp + 2.1, yb, 0), (xp + 2.1, yb, G + 0.45), (xp, yb, b + 0.25)],
                  [(xp, ya, b + 0.25), (xp + 2.1, ya, G + 0.45), (xp + 2.1, yb, G + 0.45), (xp, yb, b + 0.25)]], W)
        yc = (ya + yb) / 2
        box(p, W, xp + 2.1, xp + 2.6, yc - 0.25, yc + 0.25, 0.0, G + 0.7, sides=("t", "n", "s", "e", "w"))
        prism(p, W, ring(xp + 2.35, yc, 0.1, 6, G + 0.7), ring(xp + 2.35, yc, 0.24, 6, G + 1.02))
        prism(p, W, ring(xp + 2.35, yc, 0.24, 6, G + 1.02), ring(xp + 2.35, yc, 0.19, 6, G + 1.14), cap=True)
    # front wall: centre door with sidelights and transom, 4 tall windows, 5 above; green shutters
    bays = [-(136.14 + 2.58 * k) for k in range(5)]
    wall_poly(p, W, "+x", x1, [(ym - 1.4, b), (ym + 1.4, b), (ym + 1.4, b + 3.4), (ym - 1.4, b + 3.4)], off=0.02)
    window(p, "door_green", "+x", (x1, ym, b + 0.02), 1.2, 2.55, off=0.04)
    for sg in (-1, 1):
        window(p, "small_window", "+x", (x1, ym + sg * 0.95, b + 0.5), 0.42, 2.0, off=0.04)
    window(p, "small_window", "+x", (x1, ym, b + 2.68), 2.3, 0.55, off=0.04)
    tall = [bays[0], bays[1], bays[3], bays[4]]
    wins(p, "+x", x1, tall, b + 0.5, 1.1, 2.6, shut=True)
    wins(p, "+x", x1, bays, G + 5.95, 1.0, 2.0, shut=True)
    for a in tall:
        lintel(p, "+x", x1, a, b + 3.12, 1.1, mat=W, hh=0.16, proud=0.16)
    # north face: 3 bays, frieze windows with dark grilles, 2 basement windows
    nx = (-30.4, -27.7, -25.0)
    wins(p, "+y", y1, nx, b + 0.5, 1.1, 2.6, shut=True)
    wins(p, "+y", y1, nx, G + 5.95, 1.0, 2.0, shut=True)
    for a in nx:
        window(p, "iron_dark", "+y", (a, y1 + 0.06, ent0 + 0.3), 0.9, 0.5, off=0.02)
    for a in (-29.05, -26.35):
        window(p, "small_window", "+y", (a, y1, G + 0.3), 0.8, 0.6)
    # rear parts (plain)
    shed(p, "clap", "sw:tin_dark", -35.11, x0, -143.6, -135.3, G + 3.9, G + 3.3, "w")
    wx0, wx1, wy0, wy1 = fp(-40.95, x0, 143.6, 148.2)
    box(p, "clap", wx0, wx1, wy0, wy1, 0.0, G + 6.0, sides=NSEW)
    hip_roof(p, "sw:tin_dark", wx0, wx1, wy0, wy1, G + 6.0, 0.9, oe=0.35)
    for z in (G + 1.3, G + 3.9):
        wins(p, "+y", wy1, (-39.0, -36.9), z, 0.9, 1.7)
    # SW3a: the office (1 storey, flat roof with a plain cornice, 2-bay porch to the east)
    a_ = "SW3a"
    ox0, ox1, oy0, oy1 = fp(-47.15, -37.92, 131.3, 137.3)
    box(a_, "clap", ox0, ox1, oy0, oy1, 0.0, G + 3.5, sides=NSEW)
    box(a_, W, ox0 - 0.2, ox1 + 0.2, oy0 - 0.2, oy1 + 0.2, G + 3.4, G + 3.7, sides=("t", "n", "s", "e", "w", "b"),
        top="sw:tin_dark")
    window(a_, "door_brown", "+x", (ox1, -132.3, G + 0.2), 1.0, 2.25)
    wins(a_, "+x", ox1, (-134.0, -136.2), G + 1.0, 0.9, 1.7)
    wins(a_, "+y", oy1, (-44.6, -41.0), G + 1.0, 0.9, 1.7)
    D = 1.77
    porch("SW3aP", "+x", ox1, D, -134.9, -131.3, G + 0.2, G + 3.0, [-134.78, -133.1, -131.42], kind="chamf",
          pw=0.14, rail=False, rise=0.12, hip=(0, 0), lattice=False, roof="sw:tin_dark", ov=0.15)
    dp = ox1 + D - 0.13
    for a, sg in ((-134.78, 1), (-131.42, -1)):
        face_out("SW3aP", W, [(dp + 0.08, a, G + 2.8), (dp + 0.08, a + sg * 0.5, G + 2.8), (dp + 0.08, a, G + 2.3)],
                 (1, 0, 0))


# ===========================================================================
# SW4  121-123 Main, "Hardw' & Furniture"
# ===========================================================================
def build_sw4():
    p, S = "SW4", "SW4S"
    W = "sw:paint_white"
    x0, x1, y0, y1 = fp(-22.35, -12.71, 153.4, 168.4)
    eave, rise = G + 10.2, 1.6                                     # ridge along Main St at 11.8 (18 deg)
    gable_walls(p, "clap", x0, x1, y0, y1, eave, rise, "y")
    gable_roof(p, x0, x1, y0, y1, eave, rise, "y", oe=0.8, og=0.6, t=0.2, top="slate", under=W)
    # frieze board, modillions under the front eave, cornice returns on the north gable
    box(p, W, x1, x1 + 0.05, y0, y1, eave - 0.85, eave - 0.3, sides=("e", "b"))
    nm = 25
    for k in range(nm):
        a = y0 + (y1 - y0) * (k + 0.5) / nm
        box(p, W, x1, x1 + 0.55, a - 0.1, a + 0.1, eave - 0.52, eave - 0.3, sides=("e", "n", "b"))
    for xa, xb in ((x1 - 1.0, x1 + 0.8), (x0 - 0.8, x0 + 1.0)):
        box(p, W, xa, xb, y1, y1 + 0.6, eave - 0.42, eave - 0.12, sides=("t", "n", "e", "w", "b"))
    box(p, W, x0, x1, y1, y1 + 0.05, eave - 0.85, eave - 0.42, sides=("n", "b"))
    # corner pilasters (0.45 wide, full height)
    for ya, yb in ((y1 - 0.45, y1 + 0.06), (y0 - 0.06, y0 + 0.45)):
        box(p, W, x1, x1 + 0.06, ya, yb, 0.0, eave - 0.85, sides=("e", "n", "s"))
    for xa, xb in ((x1 - 0.45, x1 + 0.06), (x0 - 0.06, x0 + 0.45)):
        box(p, W, xa, xb, y1, y1 + 0.06, 0.0, eave - 0.85, sides=("n", "e", "w"))
    # front: store floor (two shop windows, double door with transom), 5 shuttered windows per upper floor
    ys = [y0 + (y1 - y0) * (i + 0.5) / 5 for i in range(5)]
    f = G + 0.3
    for a in ((ys[0] + ys[1]) / 2, (ys[3] + ys[4]) / 2):
        wall_poly(p, W, "+x", x1, [(a - 1.55, f + 0.25), (a + 1.55, f + 0.25), (a + 1.55, f + 3.0), (a - 1.55, f + 3.0)],
                  off=0.02)
        for da in (-0.7, 0.7):
            window(p, "small_window", "+x", (x1, a + da, f + 0.4), 1.36, 2.4, off=0.04)
    for da in (-0.45, 0.45):
        window(p, "door_brown", "+x", (x1, ys[2] + da, f), 0.9, 2.6)
    wins(p, "+x", x1, ys, G + 4.9, 1.0, 1.9, shut=True)
    wins(p, "+x", x1, ys, G + 7.55, 1.0, 1.7, shut=True)
    # north projection (2 storeys, shed roof against the wall): door + window, window above
    px0, px1, py1 = -19.53, -14.48, -151.7
    shed(p, "clap", "sw:tin_dark", px0, px1, y1, py1, G + 7.4, G + 6.8, "n")
    window(p, "door_brown", "+y", (-18.3, py1, f), 1.0, 2.3)
    wins(p, "+y", py1, (-15.9,), G + 1.2, 0.9, 1.7)
    wins(p, "+y", py1, (-17.0,), G + 4.6, 0.9, 1.6)
    # north gable wall: shuttered windows, attic window, chimney
    wins(p, "+y", y1, (-21.0,), G + 1.2, 0.9, 1.8, shut=True)
    wins(p, "+y", y1, (-21.0,), G + 4.9, 0.9, 1.7, shut=True)
    wins(p, "+y", y1, (-20.2, -14.9), G + 7.6, 0.9, 1.6, shut=True)
    window(p, "attic_window", "+y", ((x0 + x1) / 2, y1, eave + 0.2), 0.6, 0.75)
    chimney(p, -17.5, -153.9, eave + rise - 0.6, G + 12.6, 0.6, 0.6)
    # rear wing (2 storeys, low gable E-W) and the rear 1-storey part
    rx0, rx1, ry0, ry1 = fp(-31.62, x0 + 0.4, 153.4, 164.2)
    gable_walls(p, "clap", rx0, rx1, ry0, ry1, G + 6.4, 1.4, "x")
    gable_roof(p, rx0, rx1, ry0, ry1, G + 6.4, 1.4, "x", oe=0.35, og=0.3, top="slate", under=W)
    wins(p, "+y", ry1, (-29.6, -26.6, -23.9), G + 3.9, 0.9, 1.7)
    wins(p, "+y", ry1, (-29.6, -25.2), G + 1.2, 0.9, 1.7)
    shed(p, "clap", "sw:tin_dark", -31.62, -26.31, y0, ry0, G + 3.6, G + 3.0, "s")
    # porch along the whole front: floor 0.3, six square posts, shed roof, plain valance board
    a0, a1 = y0, -153.6
    posts = [a0 + 0.17 + (a1 - a0 - 0.34) * k / 5 for k in range(6)]
    porch("SW4P", "+x", x1, 2.08, a0, a1, f, G + 3.6, posts, kind="sq", pw=0.18, rail=False, rise=0.5,
          hip=(0, 0), lattice=False, roof="sw:tin_dark", valance=0.35, ov=0.2)


# ===========================================================================
# SW5  "Gro." south of Mine St (plain block), O1-O3 outbuildings
# ===========================================================================
def build_sw5():
    p = "SW5"
    W = "sw:paint_white"
    cs = [P(-17.0, 189.0, 0), P(-8.3, 187.2, 0), P(-8.3, 199.2, 0), P(-17.0, 199.2, 0)]     # NW, NE, SE, SW
    top = G + 10.4
    cen = sum(cs, Vector()) / 4
    for A, B in zip(cs, cs[1:] + cs[:1]):
        nrm = (B - A).cross(UP)
        nrm = nrm if nrm.dot((A + B) / 2 - cen) > 0 else -nrm
        face_out(p, "brick", [A, B, B + UP * top, A + UP * top], nrm)
    face_out(p, "sw:tin_dark", [c + UP * top for c in cs], UP)
    # plain cornice on the two street faces
    for A, B in ((cs[0], cs[1]), (cs[1], cs[2])):
        nrm = (B - A).cross(UP).normalized()
        nrm = nrm if nrm.dot((A + B) / 2 - cen) > 0 else -nrm
        A2, B2 = A + nrm * 0.14, B + nrm * 0.14
        strip(p, A2, B2, top - 0.45, 0.5, nrm, mat=W)
        face_out(p, W, [A + UP * (top - 0.45), B + UP * (top - 0.45), B2 + UP * (top - 0.45), A2 + UP * (top - 0.45)],
                 (0, 0, -1))
    xe = -8.3
    ys = (-189.3, -193.2, -197.1)
    for z, h in ((G + 4.5, 1.8), (G + 7.6, 1.7)):
        wins(p, "+x", xe, ys, z, 0.95, h)
        for t in (0.2, 0.5, 0.8):
            skew_win(p, cream(), cs[1], cs[0], t, z, 0.95, h)
    window(p, "door_brown", "+x", (xe, ys[1], G + 0.2), 1.0, 2.5)
    for a in (ys[0] - 0.1, ys[2] + 0.1):
        window(p, "small_window", "+x", (xe, a, G + 0.8), 2.4, 2.1)


def build_outbuildings():
    Wd = "sw:wood_grey"
    # O1 "Storage" behind lot 101: 2 storeys, gable E-W, barn doors + loft door to the street
    x0, x1, y0, y1 = fp(-45.43, -36.78, 71.9, 76.5)
    e, r = G + 5.5, (y1 - y0) / 2 * TAN(35)
    gable_walls("O1", "clap", x0, x1, y0, y1, e, r, "x")
    gable_roof("O1", x0, x1, y0, y1, e, r, "x", oe=0.3, og=0.25, top="slate", under=Wd)
    ym = (y0 + y1) / 2
    window("O1", "barn_doors", "+x", (x1, ym, G), 2.4, 2.6)
    window("O1", "barn_doors", "+x", (x1, ym, G + 3.5), 1.2, 1.4)
    for a in (-43.0, -39.4):
        window("O1", "small_window", "+y", (a, y1, G + 3.4), 0.7, 0.85)
    # O2 shed, lot 115
    shed("O2", "clap", "slate", -38.76, -33.03, -127.3, -124.9, G + 2.8, G + 2.2, "s", under=Wd)
    window("O2", "barn_doors", "+x", (-33.03, -126.1, G), 1.1, 2.0)
    # O3 "Storage", lot 121: 2 storeys, gable E-W, wagon doors on the east end
    x0, x1, y0, y1 = fp(-46.07, -35.55, 150.2, 157.8)
    e, r = G + 5.5, (y1 - y0) / 2 * TAN(30)
    gable_walls("O3", "clap", x0, x1, y0, y1, e, r, "x")
    gable_roof("O3", x0, x1, y0, y1, e, r, "x", oe=0.3, og=0.25, top="slate", under=Wd)
    ym = (y0 + y1) / 2
    window("O3", "barn_doors", "+x", (x1, ym - 1.2, G), 2.8, 2.8)
    window("O3", "barn_doors", "+x", (x1, ym, G + 3.7), 1.2, 1.4)
    for a in (-43.5, -39.0):
        window("O3", "small_window", "+y", (a, y1, G + 3.4), 0.7, 0.85)


# ===========================================================================
# GROUND: paths, apron, Mine St stub, lamp posts (scene x, z)
# ===========================================================================
PATHS = [(-14.6, 96.4, 97.6), (-14.2, 115.9, 117.1), (-18.06, 140.55, 142.05), (-36.15, 132.5, 133.7)]
MINE_ST = [(-7.76, 171.7), (-7.76, 181.4), (-45.0, 195.1), (-45.0, 185.4)]
LAMPS = [(-8.4, 139.9), (-8.4, 142.7)]


def build_ground():
    for xe, za, zb in PATHS:
        n = max(1, round((X_WALK - xe) / 10))                    # pieces of about 10 m
        xs = [X_WALK + (xe - X_WALK) * k / n for k in range(n + 1)]
        for xa, xb in zip(xs, xs[1:]):
            poly_flat("Paths", "concrete", [(xa, za), (xb, za), (xb, zb), (xa, zb)], GP)
    poly_flat("Paths", "concrete", [(-10.63, 153.6), (X_WALK, 153.6), (X_WALK, 168.4), (-10.63, 168.4)], GP)
    poly_flat("Mine", "earth", MINE_ST, GP)
    for x, z in LAMPS:
        c = P(x, z, 0)
        box("Lamps", "sw:iron_dark", c.x - 0.04, c.x + 0.04, c.y - 0.04, c.y + 0.04, 0.0, G + 2.42, sides=NSEW)
        rg = ring(c.x, c.y, 0.15, 6, G + 2.57)
        pyramid("Lamps", "sw:paint_cream", rg, Vector((c.x, c.y, G + 2.74)))
        for k in range(6):
            face_out("Lamps", "sw:paint_cream", [rg[k], rg[(k + 1) % 6], Vector((c.x, c.y, G + 2.4))],
                     (rg[k] + rg[(k + 1) % 6]) / 2 - c - UP * 2.9)


# ===========================================================================
# build
# ===========================================================================
BUCKETS.clear()
col = clear_collection()
build_sw1()
build_sw2()
build_sw3()
build_sw4()
build_sw5()
build_outbuildings()
build_ground()
OBJS = make_objects(col)
for o in OBJS:
    o.name = o.data.name = o.name.replace("SC_", "SWH_", 1)
tris = sum(sum(len(q.vertices) - 2 for q in o.data.polygons) for o in OBJS)
by = {}
for o in OBJS:
    m = re.match(r"SW3a|SW\d|O\d", o["part"])
    k = m.group(0) if m else "ground"
    by[k] = by.get(k, 0) + sum(len(q.vertices) - 2 for q in o.data.polygons)
print("SouthwestHouses built:", len(OBJS), "objects,", tris, "triangles")
print(sorted(by.items()))
