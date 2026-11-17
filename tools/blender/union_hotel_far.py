"""
union_hotel_far.py - the FAR version of the Union Hotel: a low-poly shell with everything the
scene shows baked into one 1K texture (PLAN.md "Far versions of heavy buildings", F1 #1 / F2).

Run inside Blender (any file; it works in assets/models/source/union-hotel-far.blend):
    exec(open(r"<project>/tools/blender/union_hotel_far.py").read())

Steps (F2):
 1. Import the near model the scene loads (assets/models/union-hotel.glb) into the collection
    UnionHotel_NearRef, with its lightmap and its `intensity` read from index.html.
 2. Build the shell by script from union_hotel.py's dimension constants (no decimation):
    wall blocks, cornice, mansard with end towers, dormers, the central pavilion with its curved
    top, chimneys, rear wing, the 2-storey veranda (24 posts as boxes, gallery floor, roof and
    cornice, flat arch spandrels, one quad per railing), steps. Window frames, glass, brackets,
    balusters, spindles and letters go into the texture.
 3. One atlas unwrap, copied to the two UV maps UVMap and Lightmap. Faces are grouped (the
    whole main front is one picture, the veranda front another, each side, the rear; dormers,
    chimneys, posts, roofs... packed in their own groups), weighted (fronts 1.0 > sides 0.62 >
    rear / soffits / roofs) and packed by a skyline packer with 16 px gaps between groups
    (4 px between items of one group). Front ~26 px/m. Bake margin 16 px plus a full fill.
 4. Cycles EMIT bake, selected-to-active, NearRef -> shell (cage 0.35 m, ray 0.8 m), of
    colour x lightmap x intensity (exactly what the scene's `baked-lighting` draws). Pass A
    without the glass (rays reach the window backs), pass B = glass mask, pass C = share of rays
    that hit (edge pixels are divided by it; misses and hits on hidden near faces are refilled
    from their neighbours). The veranda front's block (railing quads and the open gallery / arch
    openings between the rows) is ray-cast in Python instead, from the 80 m viewpoint up the
    street (see veranda_texels), and the rear frieze band is median-filtered (rear_frieze_clean).
    Composite:
        A * (1 - 0.4 m) + m * (0.4 * glass colour + R * sky)
    FAR_SCALE = 99.5th percentile; texture = result / FAR_SCALE, sRGB, JPEG q90.
 5. Export assets/models/union-hotel-far.glb (one mesh, one material UnionHotel_Far: white,
    opaque, single-sided, TEXCOORD_0 + TEXCOORD_1, no texture). Scene use (F3):
        baked-lighting="lightmap: assets/textures/union-hotel-far.jpg; intensity: <FAR_SCALE>"

Same origin and axes as the near: front faces -Y, origin = centre of the veranda front line at
ground level, so the far sits exactly on top of the near.
"""

import math
import re
import bpy
import bmesh
import numpy as np
from mathutils import Vector

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
NEAR_GLB = PROJECT + r"\assets\models\union-hotel.glb"
NEAR_LM = PROJECT + r"\assets\textures\union-hotel-lightmap.jpg"
NEAR_SCRIPT = PROJECT + r"\tools\blender\union_hotel.py"
INDEX = PROJECT + r"\index.html"
OUT_GLB = PROJECT + r"\assets\models\union-hotel-far.glb"
OUT_TEX = PROJECT + r"\assets\textures\union-hotel-far.jpg"
ATLAS = 1024
GAP_PX = 16                      # island gap and bake margin
SAMPLES = 16                     # anti-aliasing samples for the EMIT bake
CAGE = 0.35                      # cage extrusion (m)
RAY = 0.8                        # max ray distance (m)
# Railing quads (gallery balustrade, spindle frieze): the far is only ever seen from >= 80 m up
# the street to the NORTH (local -X), at <= ~10 deg to the front. From there the eye looks along
# the railing: it sees the balusters' shaded north sides, the posts and the dark gallery behind,
# not the sunny baluster fronts a straight-in bake gets. So the railing texels are not baked by
# Cycles but ray-cast in Python from each texel's point towards RAIL_EYE (the viewer on the
# street-centre line at D = 80 m), sampling the near's colour x lightmap x intensity at the hit.
RAIL_EYE = Vector((-15.45 - math.sqrt(80.0 ** 2 - 10.4 ** 2), -11.6, 1.45))
RAIL_SAMPLES = 4                 # jittered rays per texel
ITEM_GAP_PX = 4                  # gap between items inside a packed group (same kind of surface)
PX_PER_M_GUESS = 26.0            # ~ final scale at weight 1, to turn ITEM_GAP_PX into metres
GLASS_ALPHA = 0.40               # near `glass` alpha (union_hotel_bake.py)
R_SKY = 0.15                     # sky reflection strength in the windows (F2 step 4, to be tuned)
SKY = np.array((0.42, 0.55, 0.78))
NEAR_COL, FAR_COL = "UnionHotel_NearRef", "UnionHotel_Far"


# ---------------------------------------------------------------------------------------------
# 0. Near script's dimension constants (its "Dimensions" block), plus the ones defined inline
# ---------------------------------------------------------------------------------------------
_src = open(NEAR_SCRIPT, encoding="utf-8").read()
_dims = _src.split("# Dimensions", 1)[1].split("# Materials", 1)[0]
D = {}
exec("\n".join(l for l in _dims.splitlines() if re.match(r"^[A-Z_]+ = ", l)), {}, D)
W, FRONT, BACK, WALL, PLINTH, FLOOR = D["W"], D["FRONT"], D["BACK"], D["WALL"], D["PLINTH"], D["FLOOR"]
WALL_TOP, CORNICE_TOP, BAYS, BAY = D["WALL_TOP"], D["CORNICE_TOP"], D["BAYS"], D["BAY"]
HW = W / 2
TOWER_W = 3.2                                   # union_hotel.py: end towers
PW, PY0, PY1, PH = 5.0, FRONT + 0.15, FRONT + 4.5, 3.3   # central pavilion
PZ = CORNICE_TOP + PH
POST_Y = 0.3                                    # veranda posts
POSTS = [-HW + 0.2 + i * (W - 0.4) / 11 for i in range(12)]
GALLERY = PLINTH + FLOOR + 0.45                 # top of the gallery floor (4.85)
TOP = 7.65                                      # underside of the veranda roof
WING = (-2.35 - 3.4, -2.35 + 3.4, BACK, BACK + 10.3, 10.8)   # rear wing x0, x1, y0, y1, top
BAY_X = [-HW + BAY * (i + 0.5) for i in range(BAYS)]
CHIMNEYS = ((-9.6, 8.5), (-4.2, 9.5), (4.2, 9.5), (9.6, 8.5))

INTENSITY = float(re.search(r'id="union-hotel".*?intensity:\s*([0-9.]+)', open(INDEX, encoding="utf-8").read(),
                            re.S).group(1))
print("near LIGHTMAP_SCALE (index.html intensity) =", INTENSITY)


# ---------------------------------------------------------------------------------------------
# 1. Collections and the near reference
# ---------------------------------------------------------------------------------------------
def fresh_collection(name):
    col = bpy.data.collections.get(name)
    if col:
        for obj in list(col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
    else:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


near_col = fresh_collection(NEAR_COL)
far_col = fresh_collection(FAR_COL)
for _ in range(2):              # drop the previous run's data, so the import keeps its names
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for blk in [b for b in coll if b.users == 0]:
            coll.remove(blk)
for c in bpy.data.collections:                 # nothing else renders or bakes
    c.hide_render = c.name not in (NEAR_COL, FAR_COL)
bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[NEAR_COL]
bpy.ops.import_scene.gltf(filepath=NEAR_GLB)
near = next(o for o in near_col.objects if o.type == "MESH")
near.name = "UH_Near"
# The glass on its own object, so pass A can leave it out.
for o in bpy.context.view_layer.objects:
    o.select_set(o == near)
bpy.context.view_layer.objects.active = near
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="DESELECT")
near.active_material_index = [m.name for m in near.data.materials].index("glass")
bpy.ops.object.material_slot_select()
bpy.ops.mesh.separate(type="SELECTED")
bpy.ops.object.mode_set(mode="OBJECT")
near_glass = next(o for o in near_col.objects if o != near and o.type == "MESH")
near_glass.name = "UH_NearGlass"
near_tris = sum(len(p.vertices) - 2 for o in (near, near_glass) for p in o.data.polygons)
print("near:", near_tris, "triangles")

lm_img = bpy.data.images.load(NEAR_LM, check_existing=True)
lm_img.reload()
lm_img.colorspace_settings.name = "sRGB"         # three.js decodes it as sRGB too
UV_NEAR0, UV_NEAR1 = near.data.uv_layers[0].name, near.data.uv_layers[1].name


# ---------------------------------------------------------------------------------------------
# 2. The shell
# ---------------------------------------------------------------------------------------------
# Every face is tagged with an atlas GROUP (and an item inside it), so related surfaces sit
# together in the atlas and the 16 px gaps are only needed between groups:
#   elevation groups keep their faces where a flat projection puts them (the whole front of the
#   main block is one picture, the veranda front another, each side, the rear);
#   pack groups line up their items (dormers, chimneys, posts, roofs, soffits ...).
GROUPS = {   # name: (mode, texel weight, projection for elevation groups)
    "front":   ("elev", 1.0, "xz"),       # main block front: wall, cornice, mansard, towers
    "veranda": ("elev", 1.0, "xz"),       # veranda front from the frieze up (gallery, arches, roof)
    "attic":   ("pack", 1.0, None),       # dormer and pavilion fronts
    "low":     ("pack", 0.85, None),      # steps, porch floor and foundation fronts (long strips)
    "side_n":  ("elev", 0.62, "yz"),
    "side_s":  ("elev", 0.62, "yz"),
    "attic_sides": ("pack", 0.4, None),
    "wing":    ("pack", 0.35, None),      # rear wing sides
    "posts":   ("pack", 0.4, None),
    "chimneys": ("pack", 0.3, None),
    "back":    ("elev", 0.3, "xz"),
    "misc":    ("pack", 0.3, None),      # tower inner slopes, pavilion backs
    "soffit":  ("pack", 0.6, None),       # main cornice soffit strips
    "unders":  ("pack", 0.25, None),
    "tops":    ("pack", 0.12, None),
}
GROUP_USCALE = {}                # optional horizontal texel squeeze per group (none used)
DIR_GROUP = {"-y": "front", "+y": "back", "-x": "side_n", "+x": "side_s", "+z": "tops", "-z": "unders"}

bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
KIND = bm.faces.layers.int.new("far_kind")     # 0 shell, 1 railing quad, 2 post
GRP = bm.faces.layers.int.new("far_group")     # index into GROUPS (bake helper, not exported)
K_SHELL, K_RAIL, K_POST = 0, 1, 2
AX = {"x": 0, "y": 1, "z": 2}
TAGS = {}        # face -> (group, item)
EXPL = {}        # face -> {vert: (u, v)}: explicit local UVs in metres (unrolled strips)
_items = [0]


def new_item():
    _items[0] += 1
    return _items[0]


def dir_name(out):
    a = max(range(3), key=lambda i: abs(out[i]))
    return ("+" if out[a] > 0 else "-") + "xyz"[a]


def face(verts, out, kind=K_SHELL, group=None, item=None, uv=None):
    f = bm.faces.new(verts)
    f.normal_update()
    if f.normal.dot(Vector(out)) < 0:
        f.normal_flip()
    f[KIND] = kind
    TAGS[f] = (group or DIR_GROUP[dir_name(out)], item if item is not None else new_item())
    f[GRP] = list(GROUPS).index(TAGS[f][0])
    if uv:
        EXPL[f] = uv
    return f


def quad(pts, out, **kw):
    return face([bm.verts.new(p) for p in pts], out, **kw)


def box(x0, x1, y0, y1, z0, z1, faces="-x +x -y +y -z +z", route=None, kind=K_SHELL):
    """Box with shared corners; only the listed faces ('-y' = front, '+z' = top...).
    route: {'-y': group, ...} overrides the default group by direction."""
    lo, hi = (x0, y0, z0), (x1, y1, z1)
    V = {}
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                V[i, j, k] = bm.verts.new((hi[0] if i else lo[0], hi[1] if j else lo[1], hi[2] if k else lo[2]))
    for spec in faces.split():
        a, s = AX[spec[1]], 1 if spec[0] == "+" else 0
        b, c = [q for q in range(3) if q != a]
        corners = []
        for p, q in ((0, 0), (1, 0), (1, 1), (0, 1)):
            idx = [0, 0, 0]
            idx[a], idx[b], idx[c] = s, p, q
            corners.append(V[tuple(idx)])
        out = [0, 0, 0]
        out[a] = 1 if s else -1
        face(corners, out, kind, group=(route or {}).get(spec))


def vstrip(outline, z0, z1, group, kind=K_SHELL, item=None):
    """Vertical walls round a closed outline [(x, y)...] counter-clockwise from above, unrolled
    as one strip (u = distance round the outline, v = height): posts, chimneys."""
    item = item or new_item()
    lo = [bm.verts.new((x, y, z0)) for x, y in outline]
    hi = [bm.verts.new((x, y, z1)) for x, y in outline]
    u = 0.0
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        (xa, ya), (xb, yb) = outline[i], outline[j]
        L = math.hypot(xb - xa, yb - ya)
        face([lo[i], lo[j], hi[j], hi[i]], (yb - ya, -(xb - xa), 0), kind, group, item,
             {lo[i]: (u, 0), lo[j]: (u + L, 0), hi[j]: (u + L, z1 - z0), hi[i]: (u, z1 - z0)})
        u += L
    return item


def rect_xy(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def P(axis, u, d, v):
    return (u, d, v) if axis == "y" else (d, u, v)


def prism(pts, d0, d1, front=True, back=True, skip=(), front_group=None, back_group=None, side_group=None):
    """Extrude an outline [(x, z)...] from y = d0 (front, faces -Y) to y = d1. `skip` = side
    edges left open (hidden). With side_group the sides are one unrolled strip."""
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
               for i in range(len(pts)))
    ccw = 1 if area > 0 else -1
    a = [bm.verts.new((u, d0, v)) for u, v in pts]
    b = [bm.verts.new((u, d1, v)) for u, v in pts]
    if front:
        face(a, (0, -1, 0), group=front_group)
    if back:
        face(list(reversed(b)), (0, 1, 0), group=back_group)
    n = len(pts)
    item = new_item()
    u = 0.0
    dep = abs(d1 - d0)
    for i in range(n):
        if i in skip:
            continue
        j = (i + 1) % n
        du, dv = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
        L = math.hypot(du, dv)
        uv = {a[i]: (u, 0), a[j]: (u + L, 0), b[j]: (u + L, dep), b[i]: (u, dep)} if side_group else None
        face([a[i], a[j], b[j], b[i]], (dv * ccw, 0, -du * ccw), group=side_group,
             item=item if side_group else None, uv=uv)
        u += L


def arc(cu, zs, r, segs, a0=0.0, a1=math.pi):
    return [(cu + r * math.cos(a0 + (a1 - a0) * i / segs), zs + r * math.sin(a0 + (a1 - a0) * i / segs))
            for i in range(segs + 1)]


# --- main block: four walls (the rear wing covers part of the back wall) -----------------------
box(-HW, HW, FRONT, BACK, 0, WALL_TOP, "-y -x +x")
wx0, wx1, wy0, wy1, wtop = WING
for xa, xb, za, zb in ((-HW, wx0, 0, WALL_TOP), (wx1, HW, 0, WALL_TOP), (wx0, wx1, wtop + 0.25, WALL_TOP)):
    quad(((xa, BACK, za), (xb, BACK, za), (xb, BACK, zb), (xa, BACK, zb)), (0, 1, 0))

# --- cornice: lower step (0.5 m out) and upper fascia (0.6 m out); soffit ring under each -------
box(-HW - 0.5, HW + 0.5, FRONT - 0.5, BACK + 0.5, WALL_TOP, WALL_TOP + 0.15, "-y +y -x +x")
box(-HW - 0.6, HW + 0.6, FRONT - 0.6, BACK + 0.6, WALL_TOP + 0.15, CORNICE_TOP, "-y +y -x +x")


def under_frame(outer, inner, z, sides="-y +x +y -x", group="unders"):
    """Underside of an overhang: the frame between the inner rect (wall line) and the outer rect
    (edge of the overhang), both (x0, x1, y0, y1), facing down. Without it you can look up into
    the overhanging box and out through it."""
    xo0, xo1, yo0, yo1 = outer
    xi0, xi1, yi0, yi1 = inner
    for side, q in (("-y", ((xo0, yo0), (xo1, yo0), (xi1, yi0), (xi0, yi0))),
                    ("+x", ((xi1, yi0), (xo1, yo0), (xo1, yo1), (xi1, yi1))),
                    ("+y", ((xi0, yi1), (xi1, yi1), (xo1, yo1), (xo0, yo1))),
                    ("-x", ((xo0, yo0), (xi0, yi0), (xi0, yi1), (xo0, yo1)))):
        if side in sides:
            quad([(u, v, z) for u, v in q], (0, 0, -1), group=group)


def soffit_ring(o_in, o_out, z):
    """Cornice soffit between the wall line (inset o_in) and the overhang (o_out). Own atlas
    group at a higher weight: a 0.5 m strip at the 'unders' weight is only ~3 px tall and
    smudges from its neighbours at low mips."""
    under_frame((-HW - o_out, HW + o_out, FRONT - o_out, BACK + o_out),
                (-HW - o_in, HW + o_in, FRONT - o_in, BACK + o_in), z, group="soffit")


soffit_ring(0.0, 0.5, WALL_TOP)
soffit_ring(0.5, 0.6, WALL_TOP + 0.15)

# --- mansard: end towers, and the main roof's front and back slopes between them --------------
TOWER_PROFILE = [(0, 0), (0.1, 0.3), (0.45, 4.6), (0.5, 4.9)]


def tower_inset(dz):
    for (d0, z0), (d1, z1) in zip(TOWER_PROFILE, TOWER_PROFILE[1:]):
        if dz <= z1:
            return d0 + (d1 - d0) * (dz - z0) / (z1 - z0)
    return TOWER_PROFILE[-1][0]


# Each end of the main slopes follows the tower's inner slope (2 cm into it), so the two roofs
# never overlap face-on (no z-fighting). The last band is the near's 0.15 m trim box round the top.
MAIN_PROFILE = [(0, 0), (0.12, 0.3), (0.75, 3.0), (0.85, 3.3), (0.85, 3.45)]
TOWER_IN = -HW + TOWER_W - 0.1                  # inner foot of the left tower
rows = []
for d, dz in MAIN_PROFILE:
    xe = TOWER_IN - tower_inset(dz) - 0.02
    rows.append([bm.verts.new(p) for p in ((xe, FRONT + 0.1 + d, CORNICE_TOP + dz), (-xe, FRONT + 0.1 + d, CORNICE_TOP + dz),
                                           (-xe, BACK - 0.1 - d, CORNICE_TOP + dz), (xe, BACK - 0.1 - d, CORNICE_TOP + dz))])
for r0, r1 in zip(rows, rows[1:]):
    face([r0[0], r0[1], r1[1], r1[0]], (0, -1, 0))
    face([r0[2], r0[3], r1[3], r1[2]], (0, 1, 0))
face(rows[-1], (0, 0, 1))
ROOF_TOP = CORNICE_TOP + 3.45

for s in (-1, 1):
    x0, x1 = (-HW, -HW + TOWER_W) if s < 0 else (HW - TOWER_W, HW)
    inner = "+x" if s < 0 else "-x"
    rings = [[bm.verts.new(p) for p in ((x0 + 0.1 + d, FRONT + 0.1 + d, CORNICE_TOP + dz),
                                        (x1 - 0.1 - d, FRONT + 0.1 + d, CORNICE_TOP + dz),
                                        (x1 - 0.1 - d, BACK - 0.1 - d, CORNICE_TOP + dz),
                                        (x0 + 0.1 + d, BACK - 0.1 - d, CORNICE_TOP + dz))]
             for d, dz in TOWER_PROFILE]
    sides = [("-y", (0, -1, 0)), ("+x", (1, 0, 0)), ("+y", (0, 1, 0)), ("-x", (-1, 0, 0))]
    for r0, r1 in zip(rings, rings[1:]):
        for i, (nm, out) in enumerate(sides):
            j = (i + 1) % 4
            face([r0[i], r0[j], r1[j], r1[i]], out, group="misc" if nm == inner else None)
    box(x0 + 0.45, x1 - 0.45, FRONT + 0.45, BACK - 0.45, CORNICE_TOP + 4.9, CORNICE_TOP + 5.25,
        "-y +y -x +x +z", route={inner: "misc"})
    under_frame((x0 + 0.45, x1 - 0.45, FRONT + 0.45, BACK - 0.45), (x0 + 0.5, x1 - 0.5, FRONT + 0.5, BACK - 0.5),
                CORNICE_TOP + 4.9)


# --- dormers: slate body with the round hood's outline (window, frame, sill in the texture) ----
def dormer(cx, z0, w, h, y_face):
    zs = z0 + h
    r1, r2 = w / 2 + 0.15, w / 2 + 0.32
    pts = [(cx - r1, z0 - 0.08), (cx + r1, z0 - 0.08), (cx + r1, zs), (cx + r2, zs)] + \
        arc(cx, zs, r2, 8)[1:-1] + [(cx - r2, zs), (cx - r1, zs)]
    # 0.8 m deep: the back end is buried in the mansard slope at every height
    prism(pts, y_face - 0.2, y_face + 0.6, back=False, front_group="attic", side_group="attic_sides")


for i in (1, 2, 3, 7, 8, 9):
    dormer(BAY_X[i], CORNICE_TOP + 0.35, 0.9, 1.25, FRONT + 0.25)
for s in (-1, 1):
    dormer(s * (HW - TOWER_W / 2), CORNICE_TOP + 1.2, 1.0, 1.6, FRONT + 0.2)

# --- central pavilion: front frame (pilasters + round hood) and the curved-top body -------------
prism([(-PW / 2 - 0.15, CORNICE_TOP), (PW / 2 + 0.15, CORNICE_TOP), (PW / 2 + 0.15, PZ - 0.25),
       (PW / 2 + 0.25, PZ - 0.25), (PW / 2 + 0.25, PZ)] + arc(0, PZ, PW / 2 + 0.25, 12)[1:-1] +
      [(-PW / 2 - 0.25, PZ), (-PW / 2 - 0.25, PZ - 0.25), (-PW / 2 - 0.15, PZ - 0.25)],
      PY0 - 0.2, PY0 + 0.25, skip=(0,), front_group="attic", back_group="misc", side_group="attic_sides")
prism([(-PW / 2, CORNICE_TOP), (PW / 2, CORNICE_TOP)] + arc(0, PZ, PW / 2, 12),
      PY0 + 0.25, PY1, front=False, skip=(0,), back_group="misc", side_group="attic_sides")

# --- chimneys (above the roof only) ------------------------------------------------------------
for x, y in CHIMNEYS:
    it = vstrip(rect_xy(x - 0.45, x + 0.45, y - 0.3, y + 0.3), ROOF_TOP, CORNICE_TOP + 5.4, "chimneys")
    vstrip(rect_xy(x - 0.55, x + 0.55, y - 0.4, y + 0.4), CORNICE_TOP + 5.4, CORNICE_TOP + 5.6, "chimneys")
    under_frame((x - 0.55, x + 0.55, y - 0.4, y + 0.4), (x - 0.45, x + 0.45, y - 0.3, y + 0.3), CORNICE_TOP + 5.4,
                group="chimneys")
    quad(((x - 0.55, y - 0.4, CORNICE_TOP + 5.6), (x + 0.55, y - 0.4, CORNICE_TOP + 5.6),
          (x + 0.55, y + 0.4, CORNICE_TOP + 5.6), (x - 0.55, y + 0.4, CORNICE_TOP + 5.6)), (0, 0, 1), group="chimneys")

# --- rear wing ----------------------------------------------------------------------------------
box(wx0, wx1, wy0, wy1, 0, wtop, "+y -x +x", route={"-x": "wing", "+x": "wing"})
box(wx0 - 0.2, wx1 + 0.2, wy0, wy1 + 0.2, wtop, wtop + 0.25, "+y -x +x +z", route={"-x": "wing", "+x": "wing"})
under_frame((wx0 - 0.2, wx1 + 0.2, wy0, wy1 + 0.2), (wx0, wx1, wy0, wy1), wtop, "-x +x +y")   # cap overhang

# --- veranda ------------------------------------------------------------------------------------
V_ROUTE = {"-y": "veranda"}
box(-HW, HW, 0.1, FRONT, 0, PLINTH - 0.2, "-x +x")                          # foundation ends
for xa, xb in ((-HW, -HW + 0.6), (HW - 0.6, HW)):                         # foundation front beside the steps
    quad(((xa, 0.1, 0), (xb, 0.1, 0), (xb, 0.1, PLINTH - 0.2), (xa, 0.1, PLINTH - 0.2)), (0, -1, 0), group="low")
box(-HW, HW, 0, FRONT, PLINTH - 0.2, PLINTH, "-y -x +x +z", route={"-y": "low"})  # porch floor
for k in range(3):                                                          # steps
    box(-HW + 0.6, HW - 0.6, -0.4 * (k + 1), -0.4 * k, 0, PLINTH - 0.2 * (k + 1), "-y -x +x +z",
        route={"-y": "low", "+z": "low"})
for x in POSTS:                                                             # 24 posts as boxes
    vstrip(rect_xy(x - 0.12, x + 0.12, POST_Y - 0.12, POST_Y + 0.12), PLINTH, PLINTH + FLOOR, "posts", K_POST)
    vstrip(rect_xy(x - 0.1, x + 0.1, POST_Y - 0.1, POST_Y + 0.1), GALLERY, TOP, "posts", K_POST)
box(-HW, HW, 0, FRONT, PLINTH + FLOOR, GALLERY, "-y -x +x -z", route=V_ROUTE)   # gallery floor + fascia
for a, b in zip(POSTS, POSTS[1:]):
    # spindle frieze under the gallery and the gallery balustrade: one see-through quad each
    xa, xb = a + 0.12, b - 0.12
    quad(((xa, POST_Y - 0.06, PLINTH + FLOOR - 0.5), (xb, POST_Y - 0.06, PLINTH + FLOOR - 0.5),
          (xb, POST_Y - 0.06, PLINTH + FLOOR), (xa, POST_Y - 0.06, PLINTH + FLOOR)), (0, -1, 0),
         kind=K_RAIL, group="veranda")
    xa, xb = a + 0.1, b - 0.1
    quad(((xa, POST_Y - 0.1, GALLERY), (xb, POST_Y - 0.1, GALLERY),
          (xb, POST_Y - 0.1, GALLERY + 0.97), (xa, POST_Y - 0.1, GALLERY + 0.97)), (0, -1, 0),
         kind=K_RAIL, group="veranda")
    # arch spandrel: flat panel between the posts with the round opening (near: r = span/2 - 0.13)
    cx, span = (a + b) / 2, b - a
    r = span / 2 - 0.13
    zs = TOP - r - 0.12
    outline = [(xa, TOP), (xa, zs)] + arc(cx, zs, r, 10, math.pi, 0) + [(xb, zs), (xb, TOP)]
    quad([(u, POST_Y - 0.08, v) for u, v in outline], (0, -1, 0), group="veranda")
box(-HW - 0.1, HW + 0.1, -0.1, FRONT, TOP, TOP + 0.3, "-y -x +x -z", route=V_ROUTE)   # veranda roof fascia
box(-HW - 0.25, HW + 0.25, -0.25, FRONT, TOP + 0.3, TOP + 0.47, "-y -x +x +z", route=V_ROUTE)
under_frame((-HW - 0.25, HW + 0.25, -0.25, FRONT), (-HW - 0.1, HW + 0.1, -0.1, FRONT), TOP + 0.3, "+x -x")
quad(((-HW - 0.25, -0.25, TOP + 0.3), (HW + 0.25, -0.25, TOP + 0.3), (HW + 0.1, -0.1, TOP + 0.3),
      (-HW - 0.1, -0.1, TOP + 0.3)), (0, 0, -1))

FAR_TRIS = sum(len(f.verts) - 2 for f in bm.faces)
print("far shell:", len(bm.faces), "faces,", FAR_TRIS, "triangles")


# ---------------------------------------------------------------------------------------------
# 3. Atlas UVs
# ---------------------------------------------------------------------------------------------
def planar(f, proj=None):
    """Local 2D coordinates (metres) of a face's loops."""
    if f in EXPL:
        return [EXPL[f][l.vert] for l in f.loops]
    if proj is None:
        a = max(range(3), key=lambda i: abs(f.normal[i]))
        proj = {0: "yz", 1: "xz", 2: "xy"}[a]
    i, j = "xyz".index(proj[0]), "xyz".index(proj[1])
    return [(l.vert.co[i], l.vert.co[j]) for l in f.loops]


def bbox(pts):
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    return min(us), min(vs), max(us), max(vs)


ORDERS = (lambda r: -r[0] * r[1], lambda r: -max(r), lambda r: -r[0], lambda r: -r[1], lambda r: -(r[0] + r[1]))


def skyline(rects, s, gap, cw=1.0, ch=1.0, order=0):
    """Bottom-left skyline packing of rects (metres x scale s, plus gap) into a cw x ch box,
    each may turn 90 degrees. Returns {k: (x, y, turned)} or None if it does not fit."""
    sky = [(0.0, 0.0, cw)]                       # (x, y, width) segments
    out = {}
    for k in sorted(range(len(rects)), key=lambda k: ORDERS[order](rects[k])):
        best = None
        for turned in (False, True):
            w, h = rects[k] if not turned else rects[k][::-1]
            w, h = w * s + gap, h * s + gap
            for i, (sx, sy, sw) in enumerate(sky):
                if sx + w > cw + 1e-9:
                    break
                # height needed over [sx, sx + w)
                top, xend, j = sy, sx + w, i
                while j < len(sky) and sky[j][0] < xend - 1e-9:
                    top = max(top, sky[j][1])
                    j += 1
                if top + h <= ch + 1e-9 and (best is None or (top + h, sx) < (best[0], best[1])):
                    best = (top + h, sx, top, w, h, turned)
        if best is None:
            return None
        _, x, y, w, h, turned = best
        out[k] = (x, y, turned)
        # raise the skyline over [x, x + w)
        new = []
        for (sx, sy, sw) in sky:
            ex = sx + sw
            if ex <= x + 1e-12 or sx >= x + w - 1e-12:
                new.append((sx, sy, sw))
                continue
            if sx < x:
                new.append((sx, sy, x - sx))
            if ex > x + w:
                new.append((x + w, sy, ex - x - w))
        new.append((x, y + h, w))
        new.sort()
        merged = []
        for seg in new:
            if merged and abs(merged[-1][1] - seg[1]) < 1e-12 and abs(merged[-1][0] + merged[-1][2] - seg[0]) < 1e-9:
                merged[-1] = (merged[-1][0], merged[-1][1], merged[-1][2] + seg[2])
            else:
                merged.append(seg)
        sky = merged
    return out


# Lay out each group in its own metres.
group_faces = {}
for f, (g, it) in TAGS.items():
    group_faces.setdefault(g, {}).setdefault(it, []).append(f)
LOCAL = {}           # face -> [(u, v)] in group-local metres
GROUP_SIZE = {}
for g, items in group_faces.items():
    mode, wgt, proj = GROUPS[g]
    us = GROUP_USCALE.get(g, 1.0)
    if mode == "elev":
        for faces in items.values():
            for f in faces:
                LOCAL[f] = planar(f, proj)
    else:
        boxes = []
        for faces in items.values():
            if all(f in EXPL for f in faces):        # one unrolled strip
                coords = {f: planar(f) for f in faces}
            else:                                    # separate faces side by side
                coords, u0 = {}, 0.0
                for f in faces:
                    pts = planar(f)
                    b0 = bbox(pts)
                    coords[f] = [(p[0] - b0[0] + u0, p[1] - b0[1]) for p in pts]
                    u0 += b0[2] - b0[0]
            bb = bbox([p for c in coords.values() for p in c])
            boxes.append((coords, bb))
        rects = [(bb[2] - bb[0], bb[3] - bb[1]) for _, bb in boxes]
        best = None
        gm = ITEM_GAP_PX / (PX_PER_M_GUESS * wgt)      # item gap in this group's metres
        for aspect in (1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32):
            lo_s, hi_s = 0.0, 1.0 / max(max(r) for r in rects)
            for _ in range(30):
                mid = (lo_s + hi_s) / 2
                if skyline(rects, mid, gm * mid, aspect, 1.0):
                    lo_s = mid
                else:
                    hi_s = mid
            if lo_s > 0 and (best is None or aspect / lo_s ** 2 < best[0]):
                best = (aspect / lo_s ** 2, aspect, lo_s)
        _, aspect, sc = best
        pos = skyline(rects, sc, gm * sc, aspect, 1.0)
        for k, (coords, bb) in enumerate(boxes):
            px, py, turned = pos[k]
            w = bb[2] - bb[0]
            for f, pts in coords.items():
                loc = []
                for p in pts:
                    u, v = p[0] - bb[0], p[1] - bb[1]
                    if turned:
                        u, v = v, w - u
                    loc.append((px / sc + u, py / sc + v))
                LOCAL[f] = loc
    b = bbox([p for faces in items.values() for f in faces for p in LOCAL[f]])
    for faces in items.values():
        for f in faces:
            LOCAL[f] = [((p[0] - b[0]) * wgt * us, (p[1] - b[1]) * wgt) for p in LOCAL[f]]
    GROUP_SIZE[g] = ((b[2] - b[0]) * wgt * us, (b[3] - b[1]) * wgt)


names = list(GROUP_SIZE)
rects = [GROUP_SIZE[n] for n in names]
gap = GAP_PX / ATLAS
best = (0.0, 0)
for order in range(len(ORDERS)):                 # largest scale that still fits, best of a few orders
    lo, hi = 0.0, 1.0 / max(max(r) for r in rects)
    for _ in range(40):
        mid = (lo + hi) / 2
        if skyline(rects, mid, gap, order=order):
            lo = mid
        else:
            hi = mid
    best = max(best, (lo, order))
S, ORDER = best
placed = skyline(rects, S, gap, order=ORDER)
half = gap / 2
for k, g in enumerate(names):
    x, y, turned = placed[k]
    gw, gh = GROUP_SIZE[g]
    for f in [f for f, t in TAGS.items() if t[0] == g]:
        for loop, (u, v) in zip(f.loops, LOCAL[f]):
            if turned:
                u, v = v, gw - u
            loop[uvl].uv = (x + half + u * S, y + half + v * S)
print("atlas scale: %.1f px/m at weight 1" % (S * ATLAS))

mesh = bpy.data.meshes.new("UnionHotel_Far")
bm.to_mesh(mesh)
bm.free()
far = bpy.data.objects.new("UnionHotel_Far", mesh)
far_col.objects.link(far)
for p in mesh.polygons:
    p.use_smooth = False
uv = mesh.uv_layers["UVMap"]
lm_layer = mesh.uv_layers.new(name="Lightmap")
for i, d in enumerate(uv.data):
    lm_layer.data[i].uv = d.uv
mesh.uv_layers["UVMap"].active_render = True

# texel density report
_uvs = np.array([d.uv[:] for d in uv.data])
dens = {}
for p in mesh.polygons:
    pts = _uvs[list(p.loop_indices)]
    a2 = 0.5 * abs(np.dot(pts[:, 0], np.roll(pts[:, 1], 1)) - np.dot(pts[:, 1], np.roll(pts[:, 0], 1)))
    key = "front" if p.normal.y < -0.5 else ("side" if abs(p.normal.x) >= 0.5 else
                                             ("rear" if p.normal.y > 0.5 else ("top" if p.normal.z > 0 else "under")))
    d = dens.setdefault(key, [0.0, 0.0])
    d[0] += a2
    d[1] += p.area
for k, (a2, a3) in dens.items():
    print("  %-6s %5.1f%% of atlas, %5.1f px/m" % (k, 100 * a2, ATLAS * math.sqrt(a2 / a3)))
print("  atlas used: %.1f%%" % (100 * sum(v[0] for v in dens.values())))
for g in names:
    print("  group %-12s %5.1f x %5.1f m (weighted)" % (g, *GROUP_SIZE[g]))


# ---------------------------------------------------------------------------------------------
# 4. Bake what the scene shows
# ---------------------------------------------------------------------------------------------
def emit_material(src, mask=None):
    """colour (UVMap) x lightmap (2nd UV) x intensity, as emission. mask = 0/1: flat emission."""
    mat = bpy.data.materials.new("FARBAKE_" + src.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial")
    emit = N("ShaderNodeEmission")
    L(emit.outputs["Emission"], out.inputs["Surface"])
    if mask is not None:
        emit.inputs["Color"].default_value = (mask, mask, mask, 1)
        return mat
    emit.inputs["Strength"].default_value = INTENSITY
    src_tex = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    src_tint = next((n for n in src.node_tree.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"), None)
    bsdf = next(n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    uv1 = N("ShaderNodeUVMap")
    uv1.uv_map = UV_NEAR1
    lm = N("ShaderNodeTexImage")
    lm.image = lm_img
    L(uv1.outputs["UV"], lm.inputs["Vector"])
    mix = N("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    A = next(s for s in mix.inputs if s.name == "A" and s.type == "RGBA")
    B = next(s for s in mix.inputs if s.name == "B" and s.type == "RGBA")
    if src_tex:
        uv0 = N("ShaderNodeUVMap")
        uv0.uv_map = UV_NEAR0
        tex = N("ShaderNodeTexImage")
        tex.image = src_tex.image
        L(uv0.outputs["UV"], tex.inputs["Vector"])
        colour = tex.outputs["Color"]
        if src_tint:
            t = N("ShaderNodeMix")
            t.data_type, t.blend_type = "RGBA", "MULTIPLY"
            t.inputs["Factor"].default_value = 1.0
            L(colour, next(s for s in t.inputs if s.name == "A" and s.type == "RGBA"))
            next(s for s in t.inputs if s.name == "B" and s.type == "RGBA").default_value = \
                next(s for s in src_tint.inputs if s.name == "B" and s.type == "RGBA").default_value
            colour = next(s for s in t.outputs if s.name == "Result" and s.type == "RGBA")
        L(colour, A)
    else:
        A.default_value = bsdf.inputs["Base Color"].default_value
    L(lm.outputs["Color"], B)
    L(next(s for s in mix.outputs if s.name == "Result" and s.type == "RGBA"), emit.inputs["Color"])
    return mat


far_mat = bpy.data.materials.get("UnionHotel_Far") or bpy.data.materials.new("UnionHotel_Far")
far_mat.use_nodes = True
far_mat.use_backface_culling = True
_fn = far_mat.node_tree
_fn.nodes.clear()
_bsdf = _fn.nodes.new("ShaderNodeBsdfPrincipled")
_bsdf.inputs["Base Color"].default_value = (1, 1, 1, 1)
_bsdf.inputs["Roughness"].default_value = 1.0
_fn.links.new(_bsdf.outputs["BSDF"], _fn.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
mesh.materials.append(far_mat)

scene = bpy.context.scene
try:
    scene.render.engine = "CYCLES"
except TypeError as e:
    print("engine choices:", e)
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = kind
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            break
    except TypeError:
        pass
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False


def bake_copy(kinds):
    """Edge-split copy of the shell holding only faces of the given kinds (flat ray directions)."""
    bm2 = bmesh.new()
    bm2.from_mesh(mesh)
    kl = bm2.faces.layers.int["far_kind"]
    bmesh.ops.delete(bm2, geom=[f for f in bm2.faces if f[kl] not in kinds], context="FACES")
    bmesh.ops.split_edges(bm2, edges=bm2.edges[:])
    m2 = bpy.data.meshes.new("FARBAKE_copy")
    bm2.to_mesh(m2)
    bm2.free()
    m2.materials.append(far_mat)
    o2 = bpy.data.objects.new("FARBAKE_copy", m2)
    far_col.objects.link(o2)
    return o2


def bake_into(img, sources, src_mats):
    near_saved = {o: list(o.data.materials) for o in sources}
    for o in sources:
        for i, m in enumerate(o.data.materials):
            o.data.materials[i] = src_mats[m.name]
    nt = far_mat.node_tree
    node = nt.nodes.new("ShaderNodeTexImage")
    node.name = "FarBakeTarget"
    node.image = img
    nt.nodes.active = node
    o2 = bake_copy((K_SHELL, K_POST, K_RAIL))      # (railing texels are replaced below)
    for o in bpy.context.view_layer.objects:
        o.select_set(o in sources or o == o2)
    bpy.context.view_layer.objects.active = o2
    bpy.ops.object.bake(type="EMIT", use_selected_to_active=True, cage_extrusion=CAGE,
                        max_ray_distance=RAY, margin=GAP_PX, margin_type="EXTEND", use_clear=True,
                        target="IMAGE_TEXTURES")
    bpy.data.objects.remove(o2, do_unlink=True)
    nt.nodes.remove(node)
    for o, mats in near_saved.items():
        for i, m in enumerate(mats):
            o.data.materials[i] = m


def new_img(name):
    img = bpy.data.images.get(name)
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, ATLAS, ATLAS, alpha=True, float_buffer=True)
    img.generated_color = (0, 0, 0, 0)
    return img


def pixels(img):
    a = np.empty(ATLAS * ATLAS * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(ATLAS, ATLAS, 4)


colour_mats = {m.name: emit_material(m) for m in near.data.materials}
colour_mats.update({m.name: emit_material(m) for m in near_glass.data.materials})
mask_mats = {m.name: emit_material(m, mask=1.0 if m.name == "glass" else 0.0)
             for o in (near, near_glass) for m in o.data.materials}

hit_mats = {m.name: emit_material(m, mask=1.0) for m in near.data.materials}

img_a, img_b, img_c = new_img("UHF_PassA"), new_img("UHF_PassB"), new_img("UHF_PassC")
bake_into(img_a, [near], colour_mats)                 # pass A: no glass, rays reach the window backs
print("pass A baked")
bake_into(img_b, [near, near_glass], mask_mats)       # pass B: glass mask
print("pass B baked")
bake_into(img_c, [near], hit_mats)                    # pass C: share of each pixel's rays that hit
print("pass C baked")
for m in list(colour_mats.values()) + list(mask_mats.values()) + list(hit_mats.values()):
    bpy.data.materials.remove(m)

A, B, C = pixels(img_a), pixels(img_b), pixels(img_c)
# Pixels on the edge of a hit (baluster edges, roof edges) are partly black from the rays that
# missed: divide by the hit share so they keep their true colour; mostly-missed pixels are
# treated as misses and refilled below.
hit = C[..., 0]
hit_ok = hit > 0.25
A[..., :3] = np.where(hit_ok[..., None], A[..., :3] / np.maximum(hit, 1e-6)[..., None], 0)
B[..., :3] = np.where(hit_ok[..., None], np.clip(B[..., :3] / np.maximum(hit, 1e-6)[..., None], 0, 1), 0)


def coverage(polys=None):
    """Pixels whose centre lies inside a face's atlas triangle (the bake's own alpha cannot be
    trusted for this: the margin pass writes it everywhere). polys: only these polygon indices."""
    mesh.calc_loop_triangles()
    uvd = mesh.uv_layers["UVMap"].data
    cov = np.zeros((ATLAS, ATLAS), dtype=bool)
    for t in mesh.loop_triangles:
        if polys is not None and t.polygon_index not in polys:
            continue
        p = np.array([uvd[li].uv[:] for li in t.loops]) * ATLAS - 0.5
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, ATLAS - 1), min(y1, ATLAS - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (1 - l1 - l2 >= -1e-6)
        cov[y0:y1 + 1, x0:x1 + 1] |= inside
    return cov


def dilate(m, n):
    m = m.copy()
    for _ in range(n):
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m


inside = coverage()


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def image_array(img):
    a = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(img.size[1], img.size[0], 4)[..., :3]
    return srgb_to_linear(a) if img.colorspace_settings.name == "sRGB" and not img.is_float else a


def sample(arr, uv, wrap):
    """Bilinear lookup of arr (rows bottom-up) at uv [(u, v)...]."""
    h, w = arr.shape[:2]
    x, y = uv[:, 0] * w - 0.5, uv[:, 1] * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]

    def at(xx, yy):
        if wrap:
            xx, yy = xx % w, yy % h
        else:
            xx, yy = np.clip(xx, 0, w - 1), np.clip(yy, 0, h - 1)
        return arr[yy, xx]
    return (at(x0, y0) * (1 - fx) * (1 - fy) + at(x0 + 1, y0) * fx * (1 - fy) +
            at(x0, y0 + 1) * (1 - fx) * fy + at(x0 + 1, y0 + 1) * fx * fy)


def veranda_texels():
    """The veranda front's atlas block, ray-cast in Python instead of baked straight in: every
    texel of the block that is NOT a solid face (fascias, roof fronts, spandrels) - i.e. the
    railing quads and the empty space between the rows (the open gallery, the arch openings) - is
    given what the eye at RAIL_EYE sees through that point of the plane y = 0.2: baluster sides,
    posts, the shaded gallery behind. The railing then matches the near from the street, and at
    low mip levels the block blurs into the same colours the screen shows there (a cream fill
    between the rows made the railing band too pale). Returns {(row, col): linear colour}."""
    from mathutils.bvhtree import BVHTree
    nm = near.data
    nm.calc_loop_triangles()
    co = [v.co.copy() for v in nm.vertices]
    lts = list(nm.loop_triangles)
    tree = BVHTree.FromPolygons(co, [tuple(t.vertices) for t in lts])
    uv0, uv1 = nm.uv_layers[UV_NEAR0].data, nm.uv_layers[UV_NEAR1].data
    lm_arr = image_array(lm_img)
    tex_arr, plain = {}, {}
    for i, m in enumerate(nm.materials):
        t = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"), None)
        if t:
            tex_arr[i] = image_array(t.image)
        else:
            bs = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            plain[i] = np.array(bs.inputs["Base Color"].default_value[:3])
    n_poly = len(mesh.polygons)
    kinds, groups = [0] * n_poly, [0] * n_poly
    mesh.attributes["far_kind"].data.foreach_get("value", kinds)
    mesh.attributes["far_group"].data.foreach_get("value", groups)
    gi = list(GROUPS).index("veranda")
    ver = [p for p in mesh.polygons if groups[p.index] == gi]
    solid = [p.index for p in ver if kinds[p.index] != K_RAIL]
    uvd = mesh.uv_layers["UVMap"].data
    # affine map atlas pixel -> (x, z) of the veranda elevation (least squares over its corners)
    rows, rhs = [], []
    for p in ver:
        for li in p.loop_indices:
            u, v = uvd[li].uv
            c = mesh.vertices[mesh.loops[li].vertex_index].co
            rows.append((u * ATLAS, v * ATLAS, 1.0))
            rhs.append((c.x, c.z))
    M, *_ = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)
    pu = np.array([r[:2] for r in rows])
    x0, y0 = np.floor(pu.min(0)).astype(int)
    x1, y1 = np.ceil(pu.max(0)).astype(int)
    solid_cov = coverage(set(solid))
    rng = np.random.default_rng(1920)
    out = {}
    for yy in range(max(y0, 0), min(y1, ATLAS)):
        for xx in range(max(x0, 0), min(x1, ATLAS)):
            if solid_cov[yy, xx]:
                continue
            acc, n = np.zeros(3), 0
            for _ in range(RAIL_SAMPLES):
                jx, jy = xx + rng.uniform(0, 1), yy + rng.uniform(0, 1)
                x, z = np.array((jx, jy, 1.0)) @ M
                P = Vector((x, POST_Y - 0.1, z))
                d = (RAIL_EYE - P).normalized()
                loc, nrm, idx, dist = tree.ray_cast(P + d * 0.02, -d, 60.0)
                if idx is None:
                    acc += SKY
                    n += 1
                    continue
                lt = lts[idx]
                A3 = [co[v] for v in lt.vertices]
                v0, v1, v2 = A3[1] - A3[0], A3[2] - A3[0], loc - A3[0]
                d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
                d20, d21 = v2.dot(v0), v2.dot(v1)
                dd = d00 * d11 - d01 * d01
                if abs(dd) < 1e-14:
                    continue
                w1 = (d11 * d20 - d01 * d21) / dd
                w2 = (d00 * d21 - d01 * d20) / dd
                ws = (1 - w1 - w2, w1, w2)
                u0 = sum(np.array(uv0[l].uv[:]) * w for l, w in zip(lt.loops, ws))
                u1 = sum(np.array(uv1[l].uv[:]) * w for l, w in zip(lt.loops, ws))
                mi = lt.material_index
                col = sample(tex_arr[mi], u0[None], True)[0] if mi in tex_arr else plain[mi]
                acc += col * sample(lm_arr, u1[None], False)[0] * INTENSITY
                n += 1
            if n:
                out[(yy, xx)] = acc / n
    return out, (abs(M[0, 0]) >= abs(M[1, 0]))


ver_cols, x_along_cols = veranda_texels()
forced = np.zeros((ATLAS, ATLAS), dtype=bool)
for (yy, xx), c in ver_cols.items():
    A[yy, xx, :3] = c
    B[yy, xx, :3] = 0.0                  # no glass mix: it is in the ray-cast colour already
    hit_ok[yy, xx] = True
    forced[yy, xx] = True
# Soften along the street over about one baluster spacing (0.16 m): the per-texel rays alias
# on the 5 cm balusters into a speckle the near never shows.
_k = max(1, int(round(0.16 * S * ATLAS)))
_ax = 1 if x_along_cols else 0
_num = np.zeros_like(A[..., :3])
_den = np.zeros(forced.shape, dtype=np.float32)
for _o in range(-(_k // 2), _k - _k // 2):
    _num += np.roll(A[..., :3] * forced[..., None], _o, axis=_ax)
    _den += np.roll(forced, _o, axis=_ax)
A[..., :3] = np.where(forced[..., None], _num / np.maximum(_den, 1)[..., None], A[..., :3])
print("veranda front: %d texels ray-cast towards the 80 m viewpoint, softened over %d px" % (len(ver_cols), _k))
def rear_frieze_clean():
    """The near's frieze box ends flush with the back wall (both at y = BACK), so the straight-in
    rays tie between cream frieze and brick there and leave dark speckles along the rear frieze.
    Replace each texel of that band (rear group, z in the frieze) by the median of its row
    neighbours across ~1.1 m, which keeps the cream band and drops the speckles."""
    n_poly = len(mesh.polygons)
    groups = [0] * n_poly
    mesh.attributes["far_group"].data.foreach_get("value", groups)
    gi = list(GROUPS).index("back")
    uvd = mesh.uv_layers["UVMap"].data
    rows, rhs = [], []
    polys = [p for p in mesh.polygons if groups[p.index] == gi]
    for p in polys:
        for li in p.loop_indices:
            u, v = uvd[li].uv
            c = mesh.vertices[mesh.loops[li].vertex_index].co
            rows.append((u * ATLAS, v * ATLAS, 1.0))
            rhs.append((c.x, c.z))
    M, *_ = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)
    cov = coverage({p.index for p in polys})
    yy, xx = np.nonzero(cov)
    z = np.stack([xx + 0.5, yy + 0.5, np.ones(len(xx))], 1) @ M[:, 1]
    band = np.zeros_like(cov)
    sel = (z > WALL_TOP - 0.37) & (z < WALL_TOP + 0.01)
    band[yy[sel], xx[sel]] = True
    along_cols = abs(M[0, 0]) >= abs(M[1, 0])
    k = max(3, int(round(1.1 * S * 0.3 * ATLAS)) | 1)      # odd width (~1.1 m), rear weight 0.3
    src = A[..., :3].copy()
    stack = []
    for o in range(-(k // 2), k // 2 + 1):
        stack.append(np.roll(src, o, axis=1 if along_cols else 0))
        stack[-1] = np.where(np.roll(band, o, axis=1 if along_cols else 0)[..., None], stack[-1], np.nan)
    med = np.nanmedian(np.stack(stack), axis=0)
    A[..., :3] = np.where(band[..., None] & ~np.isnan(med), med, A[..., :3])
    hit_ok[band] = True
    return int(band.sum()), k


_n, _k = rear_frieze_clean()
print("rear frieze: %d texels median-filtered over %d px" % (_n, _k))

baked = dilate(inside, GAP_PX // 2)       # faces plus the bake margin (half the gap: no overlap)
mask = np.clip(B[..., 0], 0, 1)[..., None]
glass_rgb = np.array(next(n for n in near_glass.data.materials["glass"].node_tree.nodes
                          if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value[:3])
result = A[..., :3] * (1 - GLASS_ALPHA * mask) + mask * (GLASS_ALPHA * glass_rgb + R_SKY * SKY)
# black = missed, or hit a near face that is itself hidden (its lightmap is black there)
valid = hit_ok & (result.max(axis=2) >= 1e-4)
black = inside & ~valid
print("face pixels: %.1f%% of the atlas; black (missed / hidden) among them, refilled: %.2f%%" % (
    100 * inside.mean(), 100 * black.sum() / max(inside.sum(), 1)))
FAR_SCALE = round(float(np.percentile(result[inside & valid].max(axis=1), 99.5)), 4)

# fill every pixel outside the islands from its neighbours (low mip levels stay clean), and
# the black ones inside: they all lie on hidden surfaces (the steps' covered fronts, roof parts
# inside other roofs) and must not bleed black into their visible neighbours at low mips
img2 = result.copy()
filled = (baked & valid) | forced
for _ in range(ATLAS):
    if filled.all():
        break
    acc = np.zeros_like(img2)
    cnt = np.zeros(filled.shape, dtype=np.float32)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        f = np.roll(filled, (dy, dx), axis=(0, 1))
        acc += np.roll(img2, (dy, dx), axis=(0, 1)) * f[..., None]
        cnt += f
    grow = (~filled) & (cnt > 0)
    img2[grow] = acc[grow] / cnt[grow][:, None]
    filled |= grow

lin = np.clip(img2 / FAR_SCALE, 0, 1)
enc = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)   # exact sRGB
rgba = np.ones((ATLAS, ATLAS, 4), dtype=np.float32)
rgba[..., :3] = enc
out_img = bpy.data.images.get("UHF_Atlas") or bpy.data.images.new("UHF_Atlas", ATLAS, ATLAS)
out_img.scale(ATLAS, ATLAS)
out_img.colorspace_settings.name = "Non-Color"
out_img.pixels.foreach_set(rgba.ravel())
out_img.filepath_raw = OUT_TEX
out_img.file_format = "JPEG"
scene.render.image_settings.quality = 90
try:
    out_img.save(filepath=OUT_TEX, quality=90)
except TypeError:
    out_img.save()
far["far_scale"] = FAR_SCALE
far["near_intensity"] = INTENSITY
print("FAR_SCALE =", FAR_SCALE, "(use baked-lighting intensity:", FAR_SCALE, ")")

# ---------------------------------------------------------------------------------------------
# 5. Export
# ---------------------------------------------------------------------------------------------
for _a in ("far_kind", "far_group"):                 # bake helpers only, not exported
    if _a in mesh.attributes:
        mesh.attributes.remove(mesh.attributes[_a])
for o in bpy.context.view_layer.objects:
    o.select_set(o == far)
bpy.context.view_layer.objects.active = far
bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB", use_selection=True, export_apply=True,
                          export_yup=True, export_texcoords=True, export_normals=True, export_extras=False)
import os
print("exported", OUT_GLB, "| %d triangles | %.1f KB | atlas %.1f KB" % (
    FAR_TRIS, os.path.getsize(OUT_GLB) / 1024, os.path.getsize(OUT_TEX) / 1024))
