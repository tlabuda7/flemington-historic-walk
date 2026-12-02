"""
Standing horses (PLAN.md "Street traffic, round 2", T3 stage A) - geometry, rig, harness, clips.

Run in Blender (Z up, metres):
    exec(open(r"<project>/tools/blender/horse_kit.py").read())
then horse_kit_bake.py (atlas + GLB) and horse_kit_preview.py (previews).

Builds everything by script, no downloads (start from an empty file saved as
assets/models/source/horse_kit.blend, or re-run on that file: every object is rebuilt):

  * Horse: light harness type, 1.57 m at the withers, about 2.45 m nose to tail, barrel 0.62 m.
    Frame: origin = ground under the middle of the barrel, FRONT = -Y, +X = the horse's LEFT
    (near side), Z up (the vehicles' frame).
    The body is lofted from cross-sections (torso, neck, head, four legs), unioned with a voxel
    remesh, smoothed and collapsed to BODY_TRIS triangles; ears, hooves, mane, forelock and tail
    are separate closed parts.
  * Rig `Horse_Rig`, 32 deform joints: root, pelvis, spine1-3, neck1-3, head, jaw, ear_L/R,
    tail1-4, and per leg (fore_L/R, hind_L/R) _upper / _lower / _cannon / _pastern.
    Four non-deform IK targets (ik_<leg> = copies of the pastern bones, parented to root) keep
    the hooves planted; they are not exported (export_def_bones). The leg chains (upper, lower,
    cannon, pastern + hoof, with elbow / stifle and knee / hock hinges) are complete for a later
    Trot clip (stage C): key the ik_<leg> targets, nothing in the skin or the joint list changes.
  * Outfits (PART_<outfit>_tack = near tack, PART_<outfit>_tacklo = the same tack built coarser
    for the far mesh; horse_kit_bake.py joins body + tack into one mesh each):
      buggy   breast collar + neck strap, harness saddle with terrets, belly band, shaft tugs,
              back strap, hip strap + breeching + hold-backs, traces, bridle with square blinkers,
              check rein, reins to the buggy's dash rail, tie strap to a cast-iron weight.
      wagon   full collar + hames, saddle pad, belly band, tugs, back strap, breeching, traces,
              bridle with blinkers, reins to the wagon's seat rail, canvas nosebag.
              (built for entity scale 1.04: the wagon's points are divided by it, to_horse)
      saddle  brown flat saddle (pommel, dipped seat, cantle, skirts over lighter flaps), girth,
              dark iron stirrups run up, bridle (no blinkers) with the
              reins on the neck, rope halter, lead rope to the post ring at HITCH_RING.
    Strap ends that touch a vehicle, the ground or the post are skinned 100 % to `root`.
  * Clips (24 fps, NLA tracks, hooves held by IK): Idle 8.0 s, Nosebag 6.0 s.
  * Stage C (moving horse and buggy, 2026-12-02): outfit `drive` (= buggy without the tie
    weight, reins to the driver's hands at DRIVE_HANDS) and the in-place clip `Trot` (0.75 s,
    section 6b; prints TROT_STRIDE). stage_c() adds both to the saved file without rebuilding
    the body, so the stage-A meshes and clips stay bit-identical:
        HORSE_LIB_ONLY = True; exec(open(r"<project>/tools/blender/horse_kit.py").read()); stage_c()

Collections: Horse_Body (rig + body parts), Horse_buggy, Horse_wagon, Horse_saddle (tack parts),
Horse_Work (high-resolution union, hidden).
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
BLEND = os.path.join(ROOT, r"assets\models\source\horse_kit.blend")
RIG = "Horse_Rig"
C_BODY, C_WORK = "Horse_Body", "Horse_Work"
OUTFITS = ("buggy", "wagon", "saddle")
BODY_TRIS = 2900
FPS = 24

# ---- where the tack meets the world (horse frame, metres) -------------------------------------
# The buggy's and the wagon's shafts, singletree, hitch distance and rein tie points come from
# vehicles.py (shaft_layout); the wagon horse is drawn at scale 1.04, so its vehicle points are
# divided by that (to_horse).
HITCH_RING = Vector((-1.00, -1.15, 0.95))                 # saddle horse: the post ring (right, forward, up)
TIE_WEIGHT = Vector((0.36, -0.82, 0.0))                   # buggy horse: on the road by the near (left) fore
# outfit `drive`: where the driver holds the reins, in the BUGGY's frame (x, y, z; +x = left).
# The man kit's clip `Reins` (extras_kit.py, REINS) puts his knuckles here: 0.20 m apart,
# 0.25 m above the cushion top (z 1.2275), in front of his belt: he sits upright, elbows bent
# (extras_kit_reins.py; reviewer round 1 of stage C). The driver sits on the right, his origin at x -0.18.
DRIVE_HANDS = {1: (0.10, 0.10, 1.50), -1: (-0.10, 0.10, 1.50)}


def lerp(a, b, t):
    return a + (b - a) * t


def sstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def win_ctx():
    win = bpy.context.window_manager.windows[0]
    scr = win.screen
    area = next((a for a in scr.areas if a.type == "VIEW_3D"), scr.areas[0])
    region = next((r for r in area.regions if r.type == "WINDOW"), area.regions[0])
    return bpy.context.temp_override(window=win, screen=scr, area=area, region=region,
                                     scene=bpy.context.scene, view_layer=bpy.context.scene.view_layers[0])


def deselect_all():
    for o in bpy.data.objects:
        try:
            o.select_set(False)
        except Exception:
            pass


def coll(name, hide=False):
    sc = bpy.context.scene
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    c.hide_render = hide
    return c


def new_obj(name, bm, cname, smooth=True):
    old = bpy.data.objects.get(name)
    if old:
        me0 = old.data
        bpy.data.objects.remove(old)
        if me0.users == 0:
            bpy.data.meshes.remove(me0)
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    coll(cname).objects.link(ob)
    return ob


def catmull(pts, sub=4):
    pts = [Vector(p) for p in pts]
    if len(pts) < 3:
        return pts
    out = []
    P = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(sub):
            t = k / sub
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1])
    return out


def resample(pts, n):
    pts = [Vector(p) for p in pts]
    d = [0.0]
    for a, b in zip(pts, pts[1:]):
        d.append(d[-1] + (b - a).length)
    out = []
    j = 0
    for i in range(n):
        s = d[-1] * i / (n - 1)
        while j < len(pts) - 2 and d[j + 1] < s:
            j += 1
        seg = d[j + 1] - d[j]
        t = 0 if seg < 1e-9 else (s - d[j]) / seg
        out.append(pts[j].lerp(pts[j + 1], min(1.0, max(0.0, t))))
    return out


def smooth_path(pts, n, sub=6):
    return resample(catmull(pts, sub), n)


# ================================================================================================
# 1. body: lofted sections -> voxel union -> smooth -> collapse
# ================================================================================================
def ring_pts(c, S, D, a, ru, rd, n, p=2.0):
    """Closed section: centre c, side axis S (half width a), depth axis D (+ru / -rd), superellipse p."""
    out = []
    for i in range(n):
        th = 2 * math.pi * i / n
        cs, sn = math.cos(th), math.sin(th)
        ex = 2.0 / p
        x = a * (abs(cs) ** ex) * (1 if cs >= 0 else -1)
        r = ru if sn >= 0 else rd
        y = r * (abs(sn) ** ex) * (1 if sn >= 0 else -1)
        out.append(c + S * x + D * y)
    return out


def loft(bm, rings, cap=(True, True)):
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    for a, b in zip(vr, vr[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    if cap[0]:
        bm.faces.new(list(reversed(vr[0])))
    if cap[1]:
        bm.faces.new(vr[-1])
    return vr


def dense(stations, sub):
    """Catmull-Rom through station tuples (lists of floats), `sub` steps per span."""
    arr = [np.array(s, float) for s in stations]
    P = [arr[0] * 2 - arr[1]] + arr + [arr[-1] * 2 - arr[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(sub):
            t = k / sub
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(arr[-1])
    return out


X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))

# torso: y, z_top, z_bottom, half width, z of the widest point, superellipse exponent
TORSO = [
    (-0.770, 1.200, 1.040, 0.090, 1.12, 2.0),
    (-0.720, 1.330, 0.975, 0.185, 1.14, 2.0),
    (-0.620, 1.455, 0.900, 0.240, 1.15, 2.0),
    (-0.500, 1.540, 0.850, 0.262, 1.14, 1.9),
    (-0.380, 1.570, 0.825, 0.275, 1.12, 1.8),
    (-0.240, 1.530, 0.810, 0.295, 1.11, 1.9),
    (-0.080, 1.492, 0.800, 0.308, 1.11, 2.1),
    (0.080, 1.485, 0.800, 0.310, 1.12, 2.2),
    (0.230, 1.495, 0.820, 0.308, 1.14, 2.2),
    (0.370, 1.530, 0.880, 0.296, 1.18, 2.2),
    (0.500, 1.560, 0.940, 0.290, 1.24, 2.2),
    (0.630, 1.548, 0.990, 0.280, 1.27, 2.2),
    (0.740, 1.490, 1.040, 0.245, 1.27, 2.1),
    (0.815, 1.400, 1.100, 0.170, 1.26, 2.0),
    (0.850, 1.330, 1.170, 0.080, 1.25, 2.0),
]
# neck: (y, z) of the crest, (y, z) of the underline, half width
NECK = [
    ((-0.360, 1.545), (-0.720, 1.020), 0.200),
    ((-0.470, 1.660), (-0.800, 1.200), 0.160),
    ((-0.600, 1.775), (-0.860, 1.390), 0.120),
    ((-0.740, 1.865), (-0.905, 1.545), 0.098),
    ((-0.870, 1.915), (-0.925, 1.680), 0.085),
    ((-0.960, 1.915), (-0.955, 1.745), 0.078),
    ((-1.020, 1.880), (-0.990, 1.755), 0.066),
]
# head: along the axis poll -> muzzle: t, dorsal radius (face), ventral radius (jaw), half width, exponent
HEAD_A, HEAD_B = Vector((0, -0.975, 1.835)), Vector((0, -1.335, 1.406))
HEAD = [
    (-0.06, 0.045, 0.060, 0.060, 2.0),
    (0.04, 0.078, 0.125, 0.092, 2.2),
    (0.16, 0.088, 0.168, 0.106, 2.3),
    (0.30, 0.084, 0.170, 0.108, 2.3),
    (0.44, 0.070, 0.128, 0.090, 2.3),
    (0.58, 0.060, 0.092, 0.074, 2.3),
    (0.72, 0.054, 0.074, 0.059, 2.3),
    (0.84, 0.054, 0.070, 0.057, 2.3),
    (0.93, 0.052, 0.066, 0.053, 2.3),
    (0.99, 0.040, 0.052, 0.041, 2.2),
    (1.03, 0.018, 0.026, 0.020, 2.0),
]
# legs, horizontal slices: z, y front, y back, x centre, half width
FORE = [
    (1.300, -0.640, -0.380, 0.165, 0.070),
    (1.150, -0.700, -0.360, 0.185, 0.095),
    (1.000, -0.690, -0.350, 0.190, 0.100),
    (0.900, -0.640, -0.330, 0.185, 0.085),
    (0.830, -0.600, -0.355, 0.178, 0.072),
    (0.740, -0.575, -0.385, 0.172, 0.062),
    (0.640, -0.550, -0.400, 0.166, 0.052),
    (0.550, -0.530, -0.412, 0.162, 0.044),
    (0.490, -0.538, -0.408, 0.160, 0.050),
    (0.440, -0.522, -0.415, 0.158, 0.043),
    (0.360, -0.502, -0.425, 0.156, 0.033),
    (0.260, -0.498, -0.422, 0.154, 0.032),
    (0.205, -0.512, -0.405, 0.153, 0.042),
    (0.150, -0.528, -0.432, 0.152, 0.039),
    (0.095, -0.550, -0.455, 0.151, 0.040),
    (0.060, -0.565, -0.460, 0.150, 0.043),
]
HIND = [
    (1.380, 0.420, 0.760, 0.150, 0.080),
    (1.250, 0.340, 0.850, 0.170, 0.115),
    (1.120, 0.320, 0.870, 0.180, 0.125),
    (1.000, 0.320, 0.862, 0.185, 0.118),
    (0.910, 0.335, 0.845, 0.188, 0.100),
    (0.820, 0.410, 0.830, 0.186, 0.080),
    (0.730, 0.500, 0.822, 0.183, 0.066),
    (0.650, 0.585, 0.822, 0.180, 0.056),
    (0.585, 0.655, 0.842, 0.178, 0.052),
    (0.530, 0.690, 0.830, 0.177, 0.046),
    (0.470, 0.708, 0.812, 0.176, 0.038),
    (0.370, 0.712, 0.795, 0.175, 0.034),
    (0.270, 0.706, 0.790, 0.174, 0.034),
    (0.215, 0.692, 0.800, 0.173, 0.043),
    (0.160, 0.669, 0.765, 0.172, 0.040),
    (0.100, 0.642, 0.742, 0.171, 0.041),
    (0.060, 0.625, 0.735, 0.170, 0.044),
]
# hooves: (z, y front, y back, half width) from the coronet down to the ground; the toe is in front
HOOF_F = [(0.085, -0.560, -0.452, 0.046), (0.060, -0.578, -0.447, 0.051), (0.0, -0.612, -0.440, 0.062)]
HOOF_H = [(0.085, 0.630, 0.742, 0.046), (0.060, 0.613, 0.748, 0.050), (0.0, 0.580, 0.756, 0.060)]
HOOF_X = {"fore": 0.150, "hind": 0.170}
LEG_FAT, LEG_FAT_Y = 1.14, 1.08                  # makes up for what the smoothing and the collapse take off


def head_frame():
    d = (HEAD_B - HEAD_A)
    L = d.length
    d = d / L
    up = Vector((0, d.z, -d.y))                 # perpendicular in the YZ plane ...
    if up.y > 0:
        up = -up                                # ... pointing to the face (forward / up)
    return d, up, L


def build_hires():
    bm = bmesh.new()
    N = 28
    # torso
    rings = []
    for y, zt, zb, w, zw, p in dense(TORSO, 3):
        rings.append(ring_pts(Vector((0, y, zw)), X, Z, w, zt - zw, zw - zb, N, p))
    loft(bm, rings)
    # neck
    rings = []
    for cy, cz, uy, uz, w in dense([(a[0], a[1], b[0], b[1], w) for a, b, w in NECK], 3):
        top, bot = Vector((0, cy, cz)), Vector((0, uy, uz))
        D = (top - bot)
        h = D.length
        D = D / h
        c = bot + D * (h * 0.42)
        rings.append(ring_pts(c, X, D, w, h * 0.58, h * 0.42, N, 2.0))
    loft(bm, rings)
    # head
    d, up, L = head_frame()
    rings = []
    for t, rd_, rv, w, p in dense(HEAD, 3):
        rings.append(ring_pts(HEAD_A + d * (t * L), X, up, w, rd_, rv, N, p))
    loft(bm, rings)
    # legs
    for tab in (FORE, HIND):
        for s in (1, -1):
            rings = []
            for z, yf, yb, xc, w in dense(tab, 3):
                rings.append(ring_pts(Vector((s * xc, (yf + yb) / 2, z)), X, Y, w * LEG_FAT, (yb - yf) / 2 * LEG_FAT_Y, (yb - yf) / 2 * LEG_FAT_Y, 16, 2.1))
            loft(bm, rings)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return new_obj("HI_union", bm, C_WORK)


def remesh_body(hi, tris=BODY_TRIS):
    coll(C_WORK).hide_viewport = False             # a hidden collection is not evaluated
    m = hi.modifiers.new("VOX", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = 0.009
    m.adaptivity = 0.0
    m.use_smooth_shade = True
    s = hi.modifiers.new("SM", "SMOOTH")
    s.factor = 0.5
    s.iterations = 5
    d = hi.modifiers.new("DEC", "DECIMATE")
    d.decimate_type = "COLLAPSE"
    d.use_collapse_triangulate = True
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    d.ratio = 1.0
    dg.update()
    n0 = sum(len(p.vertices) - 2 for p in hi.evaluated_get(dg).data.polygons)
    d.ratio = tris / n0
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(hi.evaluated_get(dg))
    for mod in list(hi.modifiers):
        hi.modifiers.remove(mod)
    coll(C_WORK).hide_viewport = True
    old = bpy.data.objects.get("PART_body_coat")
    if old:
        bpy.data.objects.remove(old)
    me.name = "PART_body_coat"
    ob = bpy.data.objects.new("PART_body_coat", me)
    coll(C_BODY).objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    print("BODY hi", n0, "->", sum(len(p.vertices) - 2 for p in me.polygons), "tris")
    return ob


# ================================================================================================
# 2. separate parts: hooves, ears, mane, forelock, tail
# ================================================================================================
TAIL_PATH = [(0, 0.760, 1.405), (0, 0.860, 1.385), (0, 0.905, 1.260), (0, 0.925, 1.040), (0, 0.940, 0.800),
             (0, 0.940, 0.590), (0, 0.930, 0.430)]
TAIL_R = [0.040, 0.054, 0.068, 0.078, 0.074, 0.058, 0.016]


def build_hooves():
    bm = bmesh.new()
    for tab, key in ((HOOF_F, "fore"), (HOOF_H, "hind")):
        for s in (1, -1):
            rings = [ring_pts(Vector((s * HOOF_X[key], (yf + yb) / 2, z)), X, Y, w, (yb - yf) / 2, (yb - yf) / 2, 10, 2.3)
                     for z, yf, yb, w in tab]
            loft(bm, rings)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return new_obj("PART_body_hooves", bm, C_BODY)


EAR_LEN = 0.155


def ear_base(s):
    d, up, L = head_frame()
    base = HEAD_A + d * (0.005 * L) + up * 0.058 + X * (s * 0.056)
    axis = Vector((s * 0.20, -0.22, 1.0)).normalized()
    return base, axis


def build_ears():
    bm = bmesh.new()
    for s in (1, -1):
        base, axis = ear_base(s)
        side = Vector((s * 0.80, -0.60, 0.0))                 # the ear's opening faces forward and outward
        side = (side - axis * side.dot(axis)).normalized()
        wide = axis.cross(side).normalized()
        rings = []
        for t, w, th in ((-0.12, 0.024, 0.020), (0.18, 0.030, 0.018), (0.48, 0.028, 0.013), (0.78, 0.017, 0.008)):
            rings.append(ring_pts(base + axis * (t * EAR_LEN), wide, side, w, th, th * 0.5, 6, 2.0))
        vr = loft(bm, rings, cap=(True, False))
        tip = bm.verts.new(base + axis * EAR_LEN)
        last = vr[-1]
        for i in range(6):
            bm.faces.new((last[i], last[(i + 1) % 6], tip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return new_obj("PART_body_ears", bm, C_BODY)


def neck_section(k):
    """Neck section at parameter k (0 = withers end, 1 = poll end): centre, depth axis, half width, radii."""
    arr = dense([(a[0], a[1], b[0], b[1], w) for a, b, w in NECK], 8)
    f = k * (len(arr) - 1)
    i = min(int(f), len(arr) - 2)
    cy, cz, uy, uz, w = arr[i] * (1 - (f - i)) + arr[i + 1] * (f - i)
    top, bot = Vector((0, cy, cz)), Vector((0, uy, uz))
    D = top - bot
    h = D.length
    D /= h
    return bot + D * (h * 0.42), D, w, h * 0.58


def build_mane(body):
    """Falls on the off (right, -X) side, lying on the neck (every point is snapped to the body
    and lifted 1-2 cm, review round 1); a forelock between the ears."""
    bm = bmesh.new()
    me = body.data
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(p.vertices) for p in me.polygons])

    def on_neck(p, off):
        loc, nrm, idx, dist = bvh.find_nearest(p)
        out = p - loc
        if out.length < 1e-5 or out.dot(nrm) < 0:
            out = nrm
        return loc + out.normalized() * off
    rows = []
    n = 12
    for i in range(n):
        k = lerp(0.955, 0.10, i / (n - 1))
        c, D, w, ru = neck_section(k)
        rd = ru * 0.42 / 0.58
        fall = (1.0 + 0.16 * math.sin(i * 2.1) + 0.08 * math.sin(i * 5.3)) * (0.8 if i in (0, n - 1) else 1.0)
        row = []
        for th, off in ((70, 0.002), (90, 0.020), (115, 0.019), (140, 0.017), (140 + 30 * fall, 0.014),
                        (140 + 54 * fall, 0.007)):
            a = math.radians(th)
            r = ru if math.sin(a) >= 0 else rd
            row.append(on_neck(c + X * (w * math.cos(a)) + D * (r * math.sin(a)), off))
        rows.append([bm.verts.new(p) for p in row])
    for a, b in zip(rows, rows[1:]):
        for j in range(len(a) - 1):
            bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
    # forelock
    d, up, L = head_frame()
    fl = []
    for t, w, off in ((-0.03, 0.030, 0.012), (0.08, 0.036, 0.020), (0.19, 0.028, 0.016), (0.27, 0.010, 0.010)):
        c = HEAD_A + d * (t * L) + up * (0.082 + off)
        fl.append([bm.verts.new(c + X * (-w)), bm.verts.new(c + up * 0.008), bm.verts.new(c + X * w)])
    for a, b in zip(fl, fl[1:]):
        for j in range(2):
            bm.faces.new((a[j], a[j + 1], b[j + 1], b[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    ob = new_obj("PART_body_mane", bm, C_BODY)
    return ob


def build_tail():
    bm = bmesh.new()
    pts = smooth_path(TAIL_PATH, 9)
    rad = [np.interp(i / 8, np.linspace(0, 1, len(TAIL_R)), TAIL_R) for i in range(9)]
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, 8)] - pts[max(i - 1, 0)]).normalized()
        side = X
        dep = t.cross(side).normalized()
        rings.append(ring_pts(p, side, dep, rad[i], rad[i] * 0.78, rad[i] * 0.78, 8, 2.0))
    loft(bm, rings)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return new_obj("PART_body_tail", bm, C_BODY)


# ================================================================================================
# 3. rig
# ================================================================================================
LEGS = ("fore_L", "fore_R", "hind_L", "hind_R")


def bone_table():
    """name: (head, tail, parent, deform)"""
    d, up, L = head_frame()
    T = {}
    T["root"] = ((0, 0, 0), (0, 0.25, 0), None, True)
    chain = [("pelvis", (0, 0.66, 1.36), (0, 0.36, 1.34)), ("spine1", None, (0, 0.08, 1.30)),
             ("spine2", None, (0, -0.20, 1.30)), ("spine3", None, (0, -0.46, 1.34)),
             ("neck1", None, (0, -0.60, 1.50)), ("neck2", None, (0, -0.74, 1.66)),
             ("neck3", None, (0, -0.895, 1.805))]
    prev, last = "root", None
    for name, h, t in chain:
        h = h or last
        T[name] = (h, t, prev, True)
        prev, last = name, t
    T["head"] = (last, tuple(HEAD_A + d * (0.92 * L)), "neck3", True)
    T["jaw"] = (tuple(HEAD_A + d * (0.18 * L) - up * 0.10), tuple(HEAD_A + d * (0.90 * L) - up * 0.045), "head", True)
    for s, n in ((1, "L"), (-1, "R")):
        b, ax = ear_base(s)
        T["ear_" + n] = (tuple(b), tuple(b + ax * EAR_LEN), "head", True)
    tp = smooth_path(TAIL_PATH, 5)
    prev = "pelvis"
    for i in range(4):
        T["tail%d" % (i + 1)] = (tuple(tp[i]), tuple(tp[i + 1]), prev, True)
        prev = "tail%d" % (i + 1)
    for s, n in ((1, "L"), (-1, "R")):
        pts = [(s * 0.170, -0.660, 1.100), (s * 0.176, -0.400, 0.900), (s * 0.161, -0.472, 0.490),
               (s * 0.153, -0.458, 0.205), (s * 0.150, -0.575, 0.012)]
        prev = "spine3"
        for i, part in enumerate(("upper", "lower", "cannon", "pastern")):
            T["fore_%s_%s" % (n, part)] = (pts[i], pts[i + 1], prev, True)
            prev = "fore_%s_%s" % (n, part)
        T["ik_fore_" + n] = (pts[3], pts[4], "root", False)
        pts = [(s * 0.170, 0.520, 1.220), (s * 0.188, 0.400, 0.930), (s * 0.178, 0.768, 0.585),
               (s * 0.173, 0.746, 0.215), (s * 0.170, 0.612, 0.012)]
        prev = "pelvis"
        for i, part in enumerate(("upper", "lower", "cannon", "pastern")):
            T["hind_%s_%s" % (n, part)] = (pts[i], pts[i + 1], prev, True)
            prev = "hind_%s_%s" % (n, part)
        T["ik_hind_" + n] = (pts[3], pts[4], "root", False)
    return T


def build_rig():
    old = bpy.data.objects.get(RIG)
    if old:
        bpy.data.objects.remove(old)
    ad = bpy.data.armatures.new(RIG)
    arm = bpy.data.objects.new(RIG, ad)
    coll(C_BODY).objects.link(arm)
    bpy.context.view_layer.update()
    deselect_all()
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    with win_ctx():
        bpy.ops.object.mode_set(mode="EDIT")
        T = bone_table()
        for name, (h, t, par, deform) in T.items():
            b = ad.edit_bones.new(name)
            b.head, b.tail = Vector(h), Vector(t)
            b.use_deform = deform
            b.roll = 0.0
        for name, (h, t, par, deform) in T.items():
            if par:
                b = ad.edit_bones[name]
                b.parent = ad.edit_bones[par]
                b.use_connect = False
        bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    # IK: 3-bone chains to the fetlock targets; the pastern + hoof copies its target's rotation
    for leg in LEGS:
        can = arm.pose.bones[leg + "_cannon"]
        c = can.constraints.new("IK")
        c.target = arm
        c.subtarget = "ik_" + leg
        c.chain_count = 3
        c.iterations = 200
        c.use_stretch = False
        for part in ("upper", "lower", "cannon"):
            pb = arm.pose.bones["%s_%s" % (leg, part)]
            pb.lock_ik_y = True                       # no twist
            pb.lock_ik_z = part != "upper"            # elbow / stifle, knee / hock: hinges
        if leg.startswith("fore"):
            can.lock_ik_x = True                      # the knee stays locked straight when standing
        pas = arm.pose.bones[leg + "_pastern"]
        c = pas.constraints.new("COPY_ROTATION")      # the hoof keeps the orientation of its target
        c.target = arm
        c.subtarget = "ik_" + leg
        c.target_space = "WORLD"
        c.owner_space = "WORLD"
        c.mix_mode = "REPLACE"
    arm.show_in_front = True
    return arm


# ================================================================================================
# 4. skinning
# ================================================================================================
def set_weights(ob, table):
    """table: list per vertex of {bone: weight}."""
    ob.vertex_groups.clear()
    groups = {}
    for i, wd in enumerate(table):
        tot = sum(wd.values()) or 1.0
        for b, w in wd.items():
            if w <= 1e-4:
                continue
            g = groups.get(b) or groups.setdefault(b, ob.vertex_groups.new(name=b))
            g.add([i], w / tot, "REPLACE")
    m = ob.modifiers.get("Armature") or ob.modifiers.new("Armature", "ARMATURE")
    m.object = bpy.data.objects[RIG]
    ob.parent = bpy.data.objects[RIG]


def get_weights(ob):
    names = [g.name for g in ob.vertex_groups]
    return [{names[g.group]: g.weight for g in v.groups if g.weight > 1e-4} for v in ob.data.vertices]


class BodyField:
    """Nearest-surface lookups on the skinned body: weights and outward normals."""

    def __init__(self, body):
        me = body.data
        self.co = [v.co.copy() for v in me.vertices]
        self.polys = [tuple(p.vertices) for p in me.polygons]
        self.bvh = BVHTree.FromPolygons(self.co, self.polys)
        self.w = get_weights(body)

    def weights(self, p):
        loc, nrm, idx, dist = self.bvh.find_nearest(Vector(p))
        vs = self.polys[idx]
        a, b, c = (self.co[i] for i in vs[:3])
        v0, v1, v2 = b - a, c - a, loc - a
        d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
        den = d00 * d11 - d01 * d01 or 1e-12
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
        out = {}
        for i, f in zip(vs[:3], (1 - v - w, v, w)):
            for bname, bw in self.w[i].items():
                out[bname] = out.get(bname, 0.0) + bw * max(f, 0.0)
        return out

    def cast(self, origin, direction, offset=0.0):
        """From inside the body outwards: (surface point pushed out by offset, outward normal)."""
        d = Vector(direction).normalized()
        loc, nrm, idx, dist = self.bvh.ray_cast(Vector(origin), d, 3.0)
        if loc is None:
            return None, None
        if nrm.dot(d) < 0:
            nrm = -nrm
        return loc + nrm * offset, nrm

    def snap(self, p, offset):
        loc, nrm, idx, dist = self.bvh.find_nearest(Vector(p))
        out = (Vector(p) - loc)
        if out.length < 1e-6 or out.dot(nrm) < 0:
            out = nrm
        return loc + out.normalized() * offset


def skin_body(arm, body):
    deselect_all()
    body.vertex_groups.clear()
    for m in list(body.modifiers):
        body.modifiers.remove(m)
    body.parent = None
    body.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    with win_ctx():
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    W = get_weights(body)
    empty = sum(1 for w in W if not w)
    W = [dict(sorted(w.items(), key=lambda kv: -kv[1])[:4]) for w in W]       # 4 strongest, normalised
    set_weights(body, W)
    print("SKIN body verts", len(W), "without weights", empty)
    return W


def skin_parts(arm, body):
    F = BodyField(body)
    P = {n: bpy.data.objects["PART_body_" + n] for n in ("hooves", "ears", "mane", "tail")}
    # hooves: all to their pastern bone
    ob = P["hooves"]
    tab = []
    for v in ob.data.vertices:
        leg = ("fore_" if v.co.y < 0 else "hind_") + ("L" if v.co.x > 0 else "R")
        tab.append({leg + "_pastern": 1.0})
    set_weights(ob, tab)
    # ears: ear bone, blended into the head at the base
    ob = P["ears"]
    tab = []
    for v in ob.data.vertices:
        s = 1 if v.co.x > 0 else -1
        b, ax = ear_base(s)
        t = (v.co - b).dot(ax) / EAR_LEN
        k = sstep((t + 0.05) / 0.30)
        tab.append({"ear_" + ("L" if s > 0 else "R"): k, "head": 1 - k})
    set_weights(ob, tab)
    # mane: what the neck under it does (the forelock: the head)
    ob = P["mane"]
    set_weights(ob, [F.weights(v.co) for v in ob.data.vertices])
    # tail: along its four bones
    ob = P["tail"]
    tp = smooth_path(TAIL_PATH, 5)
    tab = []
    for v in ob.data.vertices:
        best, bt = 0, 0.0
        bd = 1e9
        for i in range(4):
            a, b = tp[i], tp[i + 1]
            t = max(0.0, min(1.0, (v.co - a).dot(b - a) / (b - a).length_squared))
            dd = (v.co - a.lerp(b, t)).length
            if dd < bd:
                bd, best, bt = dd, i, t
        f = best + bt                                   # 0 .. 4 along the tail
        wd = {}
        if f < 0.25:
            wd["pelvis"] = 1 - f / 0.25
            wd["tail1"] = f / 0.25
        else:
            i = min(3, int(f))
            u = f - i
            wd["tail%d" % (i + 1)] = 1.0
            if u > 0.6 and i < 3:
                k = (u - 0.6) / 0.8
                wd["tail%d" % (i + 1)] = 1 - k
                wd["tail%d" % (i + 2)] = k
            elif u < 0.4 and i > 0:
                k = (0.4 - u) / 0.8
                wd["tail%d" % (i + 1)] = 1 - k
                wd["tail%d" % i] = k
        tab.append(wd)
    set_weights(ob, tab)
    return F


def build_body():
    hi = build_hires()
    body = remesh_body(hi)
    build_hooves(); build_ears(); build_mane(body); build_tail()
    arm = build_rig()
    skin_body(arm, body)
    F = skin_parts(arm, body)
    return arm, body, F


# ================================================================================================
# 5. tack
# ================================================================================================
MATS = ("SRC_HARNESS", "SRC_SADDLE", "SRC_NICKEL", "SRC_BRASS", "SRC_CANVAS", "SRC_IRON", "SRC_ROPE", "SRC_FELT",
        "SRC_FLAP")


def vehicle_layouts():
    """shaft_layout() of the two horse-drawn vehicles, straight from vehicles.py (one source)."""
    ns = {"VEHICLES_LIB_ONLY": True}
    exec(open(os.path.join(ROOT, r"tools\blender\vehicles.py"), encoding="utf-8").read(), ns)
    return {"buggy": ns["shaft_layout"]("buggy"), "wagon": ns["shaft_layout"]("delivery-wagon")}


def to_horse(lay, p):
    """Vehicle-frame point -> the horse frame of that vehicle's horse (drawn at lay['scale'])."""
    s = lay["scale"]
    return Vector((p[0] / s, (p[1] + lay["hitch"]) / s, p[2] / s))


def shaft_at(lay, yl):
    """(x, z) of the +X shaft centre line at horse-frame y."""
    s = lay["scale"]
    yv = yl * s - lay["hitch"]
    q = min(smooth_path(lay["raw"], 200), key=lambda q: abs(q.y - yv))
    return q.x / s, q.z / s


def hull2d(pts):
    pts = sorted(set((round(x, 5), round(y, 5)) for x, y in pts))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    up = []
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


class Section:
    """Convex hull of the body's cut with a plane (origin inside the body, axes u, v): where a
    strap under tension lies. Angles in degrees from u towards v."""

    def __init__(self, F, origin, u, v, n=144, rmax=0.6):
        self.o, self.u, self.v = Vector(origin), Vector(u).normalized(), Vector(v).normalized()
        pts = []
        for i in range(n):
            a = 2 * math.pi * i / n
            d = self.u * math.cos(a) + self.v * math.sin(a)
            # from outside inwards: the OUTERMOST skin on this ray (a ray from inside would stop
            # in the groove between the chest and a shoulder)
            loc, nrm, idx, dist = F.bvh.ray_cast(self.o + d * rmax, -d, rmax)
            if loc is not None:
                r = loc - self.o
                pts.append((r.dot(self.u), r.dot(self.v)))
        self.poly = hull2d(pts)

    def at(self, ang, off=0.0):
        a = math.radians(ang)
        dx, dy = math.cos(a), math.sin(a)
        P = self.poly
        best = None
        for i in range(len(P)):
            (x1, y1), (x2, y2) = P[i], P[(i + 1) % len(P)]
            ex, ey = x2 - x1, y2 - y1
            den = dx * ey - dy * ex
            if abs(den) < 1e-12:
                continue
            t = (x1 * ey - y1 * ex) / den
            s = (x1 * dy - y1 * dx) / den
            if t > 0 and -1e-6 <= s <= 1 + 1e-6 and (best is None or t < best[0]):
                L = math.hypot(ex, ey)
                best = (t, ey / L, -ex / L)
        t, nx, ny = best
        n3 = (self.u * nx + self.v * ny).normalized()
        # blend the facet normal with the radial direction: smoother straps
        n3 = (n3 * 0.6 + (self.u * dx + self.v * dy) * 0.4).normalized()
        return self.o + (self.u * dx + self.v * dy) * t + n3 * off, n3

    def arc(self, a0, a1, nseg, off=0.0):
        """nseg equal-LENGTH steps along the hull between two angles (corners get their share)."""
        m = max(2, int(abs(a1 - a0) / 1.5))
        dense_ = [self.at(lerp(a0, a1, i / m), off) for i in range(m + 1)]
        d = [0.0]
        for (p, _), (q, _) in zip(dense_, dense_[1:]):
            d.append(d[-1] + (q - p).length)
        P, N = [], []
        j = 0
        for i in range(nseg + 1):
            t = d[-1] * i / nseg
            while j < m - 1 and d[j + 1] < t:
                j += 1
            f = 0.0 if d[j + 1] - d[j] < 1e-9 else (t - d[j]) / (d[j + 1] - d[j])
            P.append(dense_[j][0].lerp(dense_[j + 1][0], f))
            N.append(dense_[j][1].lerp(dense_[j + 1][1], f).normalized())
        return P, N

    def angle_at_z(self, z, side):
        """Angle on the +X (side = 1) or -X (side = -1) flank where the hull is at height z."""
        a, b = 90.0, 90.0 - side * 175.0
        for _ in range(40):
            m = (a + b) / 2
            if self.at(m)[0].z > z:
                a = m
            else:
                b = m
        return (a + b) / 2


def wblend(wa, wb, t):
    out = {}
    for k, v in wa.items():
        out[k] = out.get(k, 0.0) + v * (1 - t)
    for k, v in wb.items():
        out[k] = out.get(k, 0.0) + v * t
    return out


ROOTW = {"root": 1.0}
HEADW = {"head": 1.0}


class Tack:
    """Collects one outfit's tack. lo=True builds the FAR version of the same tack from the same
    paths: every second station, straps as single faces, three-sided ropes, no rings (a collapse
    of the near tack turns the thin straps into shards)."""

    def __init__(self, outfit, F, lo=False):
        self.outfit, self.F, self.lo = outfit, F, lo
        self.bm = bmesh.new()
        self.w = []

    @staticmethod
    def thin(seq, closed=False):
        """Every second station (ends kept)."""
        idx = list(range(0, len(seq), 2))
        if not closed and idx[-1] != len(seq) - 1:
            idx.append(len(seq) - 1)
        return idx

    def vert(self, p, w):
        self.w.append(dict(w))
        return self.bm.verts.new(p)

    def quad(self, vs, mat, out=None):
        f = self.bm.faces.new(vs)
        f.material_index = MATS.index(mat)
        if out is not None:
            f.normal_update()
            if f.normal.dot(out) < 0:
                f.normal_flip()
        return f

    def _w(self, w, i, p):
        if w is None:
            return self.F.weights(p)
        if isinstance(w, dict):
            return w
        return w[i]

    def strap(self, pts, nrms, width, mat, w=None, closed=False, tuck=0.016, edges=True):
        """Ribbon lying on the body: top face (+ two edge faces going down into the coat)."""
        if self.lo:
            idx = self.thin(pts, closed)
            w = None if w is None else (w if isinstance(w, dict) else [w[i] for i in idx])
            pts = [pts[i] + nrms[i] * 0.008 for i in idx]
            nrms = [nrms[i] for i in idx]
            edges = False
        n = len(pts)
        rows = []
        for i in range(n):
            a = pts[i - 1] if i > 0 else (pts[-1] if closed else pts[0])
            b = pts[i + 1] if i < n - 1 else (pts[0] if closed else pts[-1])
            t = (b - a).normalized()
            nr = nrms[i]
            side = t.cross(nr).normalized()
            wd = self._w(w, i, pts[i])
            h = width / 2
            if edges:
                row = [pts[i] - side * (h + 0.003) - nr * tuck, pts[i] - side * h, pts[i] + side * h,
                       pts[i] + side * (h + 0.003) - nr * tuck]
            else:
                row = [pts[i] - side * h, pts[i] + side * h]
            rows.append([self.vert(p, wd) for p in row])
        pairs = list(zip(rows, rows[1:])) + ([(rows[-1], rows[0])] if closed else [])
        m = len(rows[0]) - 1
        for k, (a, b) in enumerate(pairs):
            top = self.quad((a[m // 2], a[m // 2 + 1], b[m // 2 + 1], b[m // 2]), mat, out=nrms[k])
            if edges:
                sd = (a[2].co - a[1].co).normalized()
                self.quad((a[0], a[1], b[1], b[0]), mat, out=nrms[k] * 0.3 - sd)
                self.quad((a[2], a[3], b[3], b[2]), mat, out=nrms[k] * 0.3 + sd)
        return rows

    def tube(self, pts, r, mat, w=None, sides=3, flat=1.0, hint=None):
        """Closed tube (free straps, ropes); r may be a list; flat < 1 squashes it along `hint`."""
        if self.lo:
            idx = self.thin(pts)
            w = None if w is None else (w if isinstance(w, dict) else [w[i] for i in idx])
            r = [(r[i] if isinstance(r, (list, tuple)) else r) * 1.25 for i in idx]
            pts = [pts[i] for i in idx]
            sides = 3
        pts = [Vector(p) for p in pts]
        n = len(pts)
        faces = []
        rings = []
        ref = Vector(hint) if hint else Z
        for i in range(n):
            t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            rf = ref if abs(t.dot(ref)) < 0.95 else Y
            sx = t.cross(rf).normalized()
            sy = sx.cross(t).normalized()
            rr = r[i] if isinstance(r, (list, tuple)) else r
            wd = self._w(w, i, pts[i])
            ring = []
            for k in range(sides):
                a = 2 * math.pi * (k + 0.5) / sides
                ring.append(self.vert(pts[i] + sx * (rr * math.cos(a)) + sy * (rr * flat * math.sin(a)), wd))
            rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            for k in range(sides):
                j = (k + 1) % sides
                faces.append(self.quad((a[k], a[j], b[j], b[k]), mat))
        faces.append(self.quad(list(reversed(rings[0])), mat))
        faces.append(self.quad(rings[-1], mat))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        return rings

    def box(self, M, size, mat, w):
        sx, sy, sz = (c / 2 for c in size)
        vs = [self.vert(M @ Vector((x, y, z)), w) for x in (-sx, sx) for y in (-sy, sy) for z in (-sz, sz)]
        idx = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
        faces = [self.quad([vs[i] for i in f], mat) for f in idx]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)

    def ring(self, c, axis, R, r, mat, w, seg=6):
        if self.lo:
            return
        axis = Vector(axis).normalized()
        rf = Z if abs(axis.dot(Z)) < 0.9 else Y
        a1 = axis.cross(rf).normalized()
        a2 = axis.cross(a1).normalized()
        rings = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            rad = a1 * math.cos(a) + a2 * math.sin(a)
            ring = []
            for k in range(3):
                b = 2 * math.pi * k / 3
                ring.append(self.vert(Vector(c) + rad * (R + r * math.cos(b)) + axis * (r * math.sin(b)), w))
            rings.append(ring)
        faces = []
        for i in range(seg):
            a, b = rings[i], rings[(i + 1) % seg]
            for k in range(3):
                j = (k + 1) % 3
                faces.append(self.quad((a[k], a[j], b[j], b[k]), mat))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)

    def lathe(self, c, prof, seg, mat, w):
        """Profile (radius, z) turned about the vertical through c; closed top and bottom."""
        if self.lo:
            seg = min(seg, 5)
        rings = []
        for rr, z in prof:
            rings.append([self.vert(Vector(c) + Vector((rr * math.cos(2 * math.pi * k / seg),
                                                        rr * math.sin(2 * math.pi * k / seg), z)), w) for k in range(seg)])
        faces = []
        for a, b in zip(rings, rings[1:]):
            for k in range(seg):
                j = (k + 1) % seg
                faces.append(self.quad((a[k], a[j], b[j], b[k]), mat))
        faces.append(self.quad(list(reversed(rings[0])), mat))
        faces.append(self.quad(rings[-1], mat))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)

    def finish(self):
        name = "PART_%s_tack%s" % (self.outfit, "lo" if self.lo else "")
        table = self.w
        ob = new_obj(name, self.bm, "Horse_" + self.outfit)
        for m in MATS:
            mat = bpy.data.materials.get(m) or bpy.data.materials.new(m)
            ob.data.materials.append(mat)
        set_weights(ob, [dict(sorted(w.items(), key=lambda kv: -kv[1])[:4]) for w in table])
        ob["outfit"] = self.outfit
        print("TACK", self.outfit, "far" if self.lo else "near", sum(len(p.vertices) - 2 for p in ob.data.polygons), "tris")
        return ob


def hp(t, upoff=0.0):
    d, up, L = head_frame()
    return HEAD_A + d * (t * L) + up * upoff


def push_x(F, p, clear):
    p = Vector(p)
    s = 1 if p.x >= 0 else -1
    loc, n = F.cast((0, p.y, p.z), (s, 0, 0))
    if loc is not None and abs(p.x) < abs(loc.x) + clear:
        p.x = s * (abs(loc.x) + clear)
    return p


def push_up(F, p, clear, z_in=1.15):
    p = Vector(p)
    loc, n = F.cast((p.x, p.y, z_in), (0, 0, 1))
    if loc is not None and p.z < loc.z + clear:
        p.z = loc.z + clear
    return p


def clear_path(F, p0, p1, n, clear=0.02, sag=0.0):
    out = []
    for i in range(n + 1):
        t = i / n
        p = Vector(p0).lerp(Vector(p1), t)
        p.z -= sag * 4 * t * (1 - t)
        loc, nrm, idx, dist = F.bvh.find_nearest(p)
        if (p - loc).dot(nrm) < 0 or dist < clear:
            p = loc + nrm * clear
        out.append(p)
    return out


def span_weights(F, pts, w0, w1, power=1.0):
    """Weights along a free strap from w0 at its start to w1 at its end (by length)."""
    d = [0.0]
    for a, b in zip(pts, pts[1:]):
        d.append(d[-1] + (b - a).length)
    return [wblend(w0, w1, (x / d[-1]) ** power) for x in d]


# ---- bridle -------------------------------------------------------------------------------------
def bridle(T, blinkers=True, mat="SRC_HARNESS"):
    F = T.F
    d, up, L = head_frame()
    bits = {}

    def head_sec(t):
        return Section(F, hp(t, -0.03), X, up, rmax=0.21)
    # noseband
    P, N = head_sec(0.64).arc(0, 360, 10, 0.008)
    T.strap(P[:-1], N[:-1], 0.020, mat, HEADW, closed=True, edges=False)
    # crown piece behind the ears, browband in front of them, throat latch
    P, N = head_sec(-0.05).arc(-8, 188, 7, 0.008)
    T.strap(P, N, 0.022, mat, HEADW, edges=False)
    crown_ends = {1: P[0], -1: P[-1]}
    P, N = head_sec(0.085).arc(28, 152, 5, 0.008)
    T.strap(P, N, 0.018, mat, HEADW, edges=False)
    P, N = head_sec(0.03).arc(186, 354, 6, 0.008)
    T.strap(P, N, 0.014, mat, HEADW, edges=False)
    for s in (1, -1):
        # cheek piece: crown -> bit
        P, N = [crown_ends[s]], [X * s]
        for k in range(1, 6):
            t = lerp(-0.02, 0.80, k / 5)
            p, n = F.cast(hp(t, lerp(0.0, -0.035, k / 5)), X * s, 0.007)
            P.append(p); N.append(n)
        T.strap(P, N, 0.018, mat, HEADW, edges=False)
        bit = P[-1] + N[-1] * 0.008 + d * 0.012
        bits[s] = bit
        T.ring(bit, X, 0.026, 0.0045, "SRC_NICKEL", HEADW, seg=8)
        if blinkers:
            c, n = F.cast(hp(0.29, 0.030), X * s, 0.0)
            out = (X * s * math.cos(math.radians(22)) + up * math.sin(math.radians(22))).normalized()
            ax_d = d
            ax_u = out.cross(ax_d).normalized()
            M = Matrix.Translation(c + out * 0.016 + up * 0.012) @ Matrix((out, ax_d, ax_u)).transposed().to_4x4()
            T.box(M, (0.010, 0.095, 0.100), mat, HEADW)
    return bits


def saddle_tree(T, lay, yS, pad_w, felt=False):
    """Harness saddle on the belly band, terrets, shaft tugs. Returns (section, terret centres)."""
    F = T.F
    S = Section(F, (0, yS, 1.15), X, Z)
    P, N = S.arc(0, 360, 22, 0.011)
    T.strap(P[:-1], N[:-1], 0.045, "SRC_HARNESS", None, closed=True)
    if felt:
        P, N = S.arc(28, 152, 8, 0.016)
        T.strap(P, N, pad_w + 0.035, "SRC_FELT", edges=False)
    P, N = S.arc(34, 146, 8, 0.024)
    T.strap(P, N, pad_w, "SRC_HARNESS", tuck=0.02)
    ter = {}
    for s in (1, -1):
        p, n = S.at(90 - s * 20, 0.024)
        c = p + n * 0.026
        ter[s] = c
        T.ring(c, Y, 0.021, 0.0045, "SRC_NICKEL", F.weights(p), seg=8)
        # shaft tug: a loop round the shaft, hung from the saddle
        sx, sz = shaft_at(lay, yS)
        T.ring((s * sx, yS, sz), Y, 0.040, 0.009, "SRC_HARNESS", ROOTW, seg=5)
        a = S.angle_at_z(sz + 0.16, s)
        p0, n0 = S.at(a, 0.012)
        pts = [p0, Vector((s * sx, yS, sz + 0.045))]
        T.tube(pts, 0.012, "SRC_HARNESS", [F.weights(p0), ROOTW], sides=4, flat=0.35, hint=X)
    return S, ter


def back_and_breeching(T, lay, yS):
    F = T.F
    # back strap from the saddle to the dock
    P, N = [], []
    for i in range(9):
        y = lerp(yS + 0.04, 0.775, i / 8)
        p, n = F.cast((0, y, 1.20), Z, 0.010)
        P.append(p); N.append(n)
    T.strap(P, N, 0.026, "SRC_HARNESS", edges=False)
    # hip strap over the croup, breeching round the quarters
    H = Section(F, (0, 0.50, 1.20), X, Z)
    B = Section(F, (0, 0.45, 1.07), X, Y)
    b0, b1 = -22, 202
    P, N = B.arc(b0, b1, 12, 0.012)
    T.strap(P, N, 0.050, "SRC_HARNESS")
    a = H.angle_at_z(1.085, 1)
    P, N = H.arc(a, 180 - a, 12, 0.010)
    T.strap(P, N, 0.024, "SRC_HARNESS", edges=False)
    # hold-back straps: breeching ring -> shaft
    for s, ang in ((1, b0), (-1, b1)):
        p0, n0 = B.at(ang, 0.012)
        yl = 0.12
        sx, sz = shaft_at(lay, yl)
        pts = [p0, p0.lerp(Vector((s * sx, yl, sz)), 0.5) + Vector((s * 0.01, 0, -0.012)), Vector((s * sx, yl, sz + 0.02))]
        T.tube(pts, 0.010, "SRC_HARNESS", span_weights(F, pts, F.weights(p0), ROOTW), sides=3, flat=0.4, hint=X)
        T.ring((s * sx, yl, sz), Y, 0.030, 0.006, "SRC_HARNESS", ROOTW, seg=4)


def traces(T, lay, starts):
    F = T.F
    st = lay["singletree"]
    for s in (1, -1):
        p0 = starts[s]
        p1 = to_horse(lay, (s * st[0], st[1], st[2]))
        pts = clear_path(F, p0, p1, 7, clear=0.022)
        T.tube(pts, 0.016, "SRC_HARNESS", span_weights(F, pts, F.weights(p0), ROOTW, 1.3), sides=4, flat=0.3, hint=X)


def reins(T, lay, bits, ter, hands=None):
    """Bit -> along the neck -> terret -> over the croup -> tied on the vehicle (root).
    hands: {side: vehicle-frame point} = the reins run to the driver's hands instead (outfit drive)."""
    F = T.F
    end = to_horse(lay, lay["rein_end"])
    for s in (1, -1):
        a, b = bits[s], ter[s]
        pts = [a]
        for k in range(1, 5):
            pts.append(push_x(F, a.lerp(b, k / 5) + Vector((0, 0, 0.03 * math.sin(math.pi * k / 5))), 0.018))
        pts.append(b)
        w = [HEADW] + [F.weights(p) for p in pts[1:]]
        n_body = len(pts)
        e = Vector((s * 0.035, end.y, end.z + 0.012))
        sag = 0.10
        if hands:
            e, sag = to_horse(lay, hands[s]), 0.05          # held: nearly taut, clear of the dash rail
        for k in range(1, 7):
            t = k / 7
            p = b.lerp(e, t)
            p.z -= sag * 4 * t * (1 - t)
            pts.append(push_up(F, p, 0.014))
        pts.append(e)
        pts.append(e + (Vector((0, 0.05, -0.10)) if hands else Vector((0, 0.035, -0.07))))
        # weights: body under the rein up to the croup, then blended to the tie point
        free = pts[n_body:]
        last_body = 0
        for i, p in enumerate(free):
            loc, nrm, idx, dist = F.bvh.find_nearest(p)
            if dist < 0.03:
                last_body = i
        for i, p in enumerate(free):
            if i <= last_body:
                w.append(F.weights(p))
            else:
                t = (i - last_body) / max(1, len(free) - 2 - last_body)
                w.append(wblend(F.weights(free[last_body]), ROOTW, min(1.0, t)))
        T.tube(pts, 0.0085, "SRC_HARNESS", w, sides=3, flat=0.5)
    return end


# ---- the three outfits ----------------------------------------------------------------------------
def outfit_buggy(F, LAY, lo=False, drive=False):
    """drive=True: outfit `drive` (stage C): the same harness, no tie weight, reins to DRIVE_HANDS.
    Its faces are the buggy tack's first faces in the same order (the bake copies their UVs)."""
    lay = LAY["buggy"]
    T = Tack("drive" if drive else "buggy", F, lo)
    bits = bridle(T, blinkers=True)
    yS = -0.27
    S, ter = saddle_tree(T, lay, yS, 0.085)
    back_and_breeching(T, lay, yS)
    # breast collar round the chest, neck strap over the neck in front of the withers
    C = Section(F, (0, -0.45, 1.12), X, Y)
    P, N = C.arc(158, 382, 16, 0.012)
    T.strap(P, N, 0.058, "SRC_HARNESS")
    ends = {-1: P[0] + N[0] * 0.01, 1: P[-1] + N[-1] * 0.01}
    v = Vector((0, 0.24, 0.43)).normalized()
    Nk = Section(F, (0, -0.57, 1.33), X, v)
    P, N = Nk.arc(-32, 212, 12, 0.010)
    T.strap(P, N, 0.024, "SRC_HARNESS", edges=False)
    traces(T, lay, ends)
    end = reins(T, lay, bits, ter, DRIVE_HANDS if drive else None)
    # check rein: bit -> cheek -> along the top of the neck -> hook on the saddle
    top, n = S.at(90, 0.024)
    hook = top + Vector((0, -0.01, 0.030))
    T.box(Matrix.Translation(hook), (0.014, 0.03, 0.03), "SRC_NICKEL", F.weights(top))
    for s in (1, -1):
        c1, n1 = F.cast(hp(0.06, 0.0), X * s, 0.016)
        pts = [bits[s], bits[s].lerp(c1, 0.5) + X * s * 0.006, c1]
        w = [HEADW, HEADW, HEADW]
        # up behind the ear, then along the top of the crest above the mane (review round 1)
        for kk in (0.97, 0.86, 0.72, 0.56, 0.40, 0.24, 0.10):
            c, D, wn, ru = neck_section(kk)
            p, n_ = F.cast(c, D, 0.036)
            p = p + X * (s * 0.010)
            pts.append(p); w.append(F.weights(p))
        pts.append(hook + Vector((s * 0.006, 0, 0.0))); w.append(F.weights(top))
        T.tube(pts, 0.006, "SRC_HARNESS", w, sides=3)
    if drive:
        if not lo:
            print("REINS drive ends (horse frame)", {k: [round(c, 3) for c in to_horse(lay, v)] for k, v in DRIVE_HANDS.items()},
                  "= buggy frame", DRIVE_HANDS)
        return T.finish()
    # tie strap from the near (left) bit ring to the cast-iron weight on the road
    wt = TIE_WEIGHT
    T.lathe(wt, [(0.100, 0.0), (0.100, 0.035), (0.070, 0.085), (0.030, 0.100)], 8, "SRC_IRON", ROOTW)
    T.ring(wt + Vector((0, 0, 0.118)), X, 0.022, 0.006, "SRC_IRON", ROOTW, seg=5)
    a, b = bits[1], wt + Vector((0, 0, 0.13))
    pts = []
    for k in range(8):
        t = k / 7
        p = a.lerp(b, t) + Vector((0.03, -0.06, 0)) * (4 * t * (1 - t))
        pts.append(p)
    T.tube(pts, 0.008, "SRC_HARNESS", span_weights(F, pts, HEADW, ROOTW, 1.4), sides=3, flat=0.5, hint=X)
    if not lo:
        print("REINS buggy end (horse frame)", [round(c, 3) for c in end], "tie weight", [round(c, 3) for c in TIE_WEIGHT])
    return T.finish()


def outfit_wagon(F, LAY, lo=False):
    lay = LAY["wagon"]
    T = Tack("wagon", F, lo)
    bits = bridle(T, blinkers=True)
    yS = -0.25
    S, ter = saddle_tree(T, lay, yS, 0.125, felt=True)
    back_and_breeching(T, lay, yS)
    # full collar on the shoulders, hames with brass tops, hame tugs
    v = Vector((0, 0.27, 0.43)).normalized()
    nrm_f = Vector((0, -v.z, v.y))                             # the collar plane's front normal
    Ck = Section(F, (0, -0.585, 1.30), X, v)
    ns, nk = (8, 4) if lo else (12, 5)
    P, N = Ck.arc(0, 360, ns, 0.030)
    P, N = P[:-1], N[:-1]
    rings = []
    faces = []
    for i, (p, n) in enumerate(zip(P, N)):
        wd = F.weights(p)
        ang = 360 * i / ns
        fat = 0.050 + 0.012 * max(0.0, -math.sin(math.radians(ang)))       # thicker at the draught (lower half)
        ring = []
        for k in range(nk):
            a = 2 * math.pi * k / nk
            ring.append(T.vert(p + n * (fat * math.cos(a)) + nrm_f * (0.040 * math.sin(a)), wd))
        rings.append(ring)
    for i in range(ns):
        a, b = rings[i], rings[(i + 1) % ns]
        for k in range(nk):
            j = (k + 1) % nk
            faces.append(T.quad((a[k], a[j], b[j], b[k]), "SRC_HARNESS"))
    bmesh.ops.recalc_face_normals(T.bm, faces=faces)
    tug = {}
    for s in (1, -1):
        pts, w = [], []
        for k in range(6):
            ang = 90 - s * lerp(108, 8, k / 5)
            p, n = Ck.at(ang, 0.030)
            p = p + n * 0.040 + nrm_f * 0.034
            pts.append(p); w.append(F.weights(p))
        pts.append(pts[-1] + (pts[-1] - pts[-2]).normalized() * 0.06 + Vector((s * 0.01, 0, 0.02)))
        w.append(w[-1])
        T.tube(pts, 0.011, "SRC_IRON", w, sides=3)
        T.lathe(pts[-1] + Vector((0, 0, -0.012)), [(0.0, 0.0), (0.016, 0.006), (0.016, 0.022), (0.0, 0.030)], 5,
                "SRC_BRASS", w[-1])
        p, n = Ck.at(90 - s * 82, 0.030)
        tug[s] = p + n * 0.05 + Vector((0, 0.03, 0))
        T.ring(tug[s], n, 0.022, 0.005, "SRC_NICKEL", F.weights(p), seg=8)
    traces(T, lay, tug)
    end = reins(T, lay, bits, ter)
    # canvas nosebag on the muzzle, strap over the poll behind the ears
    d, up, L = head_frame()
    rows = []
    bag_step = 60 if lo else 45
    nb = 360 // bag_step
    for t, grow in ((0.60, 0.012), (0.72, 0.030), (0.90, 0.040), (1.05, 0.036), (1.10, 0.012)):
        if t <= 1.0:
            Sx = Section(F, hp(t, -0.01), X, up, rmax=0.2)
            ring = [Sx.at(a, grow)[0] for a in range(0, 360, bag_step)]
        else:
            c = hp(t, -0.012)
            ring = [c + (X * math.cos(math.radians(a)) + up * math.sin(math.radians(a))) * (0.078 if t < 1.08 else 0.058)
                    for a in range(0, 360, bag_step)]
        rows.append([T.vert(p, {"head": 1.0 if (p - hp(t)).dot(up) > -0.01 else 0.6,
                                "jaw": 0.0 if (p - hp(t)).dot(up) > -0.01 else 0.4}) for p in ring])
    faces = []
    for a, b in zip(rows, rows[1:]):
        for k in range(nb):
            j = (k + 1) % nb
            faces.append(T.quad((a[k], a[j], b[j], b[k]), "SRC_CANVAS"))
    faces.append(T.quad(rows[-1], "SRC_CANVAS"))
    faces.append(T.quad(list(reversed(rows[0])), "SRC_CANVAS"))
    bmesh.ops.recalc_face_normals(T.bm, faces=faces)
    Sx = Section(F, hp(0.60, -0.01), X, up, rmax=0.2)
    for s in (1, -1):
        p0 = Sx.at(90 - s * 80, 0.014)[0]
        P, N = [p0], [X * s]
        for k in range(1, 5):
            t = lerp(0.60, -0.085, k / 4)
            p, n = F.cast(hp(t, lerp(-0.01, 0.02, k / 4)), X * s, 0.011)
            P.append(p); N.append(n)
        T.strap(P, N, 0.020, "SRC_CANVAS", HEADW, edges=False)
    P, N = Section(F, hp(-0.085, -0.03), X, up, rmax=0.21).arc(8, 172, 6, 0.011)
    T.strap(P, N, 0.020, "SRC_CANVAS", HEADW, edges=False)
    if not lo:
        print("REINS wagon end (horse frame, scale %.2f)" % lay["scale"], [round(c, 3) for c in end])
    return T.finish()


def outfit_saddle(F, LAY, lo=False):
    T = Tack("saddle", F, lo)
    bits = bridle(T, blinkers=False)
    d, up, L = head_frame()
    # ---- flat (park) saddle, review round 1: flaps, seat with pommel / dip / cantle and skirts,
    #      girth below the flaps, dark iron stirrups run up on their leathers ----
    def sec(y):
        return Section(F, (0, y, 1.15), X, Z, n=96)

    def orient(faces):
        bmesh.ops.recalc_face_normals(T.bm, faces=faces)
        T.bm.normal_update()
        cen = sum((f.calc_center_median() for f in faces), Vector()) / len(faces)
        if sum(f.normal.dot(f.calc_center_median() - Vector((0, cen.y, 1.15))) for f in faces) < 0:
            for f in faces:
                f.normal_flip()
    # flaps: lighter leather, one sheet a side from under the seat down the barrel, cut forward
    f_rows = [(-0.400, 58), (-0.385, 80), (-0.300, 102), (-0.200, 108), (-0.100, 104), (-0.020, 88), (0.020, 62)]
    f_cols = (0.0, 0.34, 0.67, 1.0, 1.05)
    lift = 0.012 if lo else 0.0                      # the far body is coarser: keep the leather clear of it
    if lo:
        f_rows = [f_rows[i] for i in (0, 2, 4, 6)]        # (the columns stay: a coarser sheet cuts into the barrel)
    for s in (1, -1):
        faces, rows = [], []
        for y, ext in f_rows:
            S = sec(y)
            row = []
            for t in f_cols:
                ang = 90 - s * lerp(30, ext, min(t, 1.0) if t <= 1.0 else 1.03)
                p, n = S.at(ang, 0.020 + lift if t <= 1.0 else -0.004)
                row.append(T.vert(p, F.weights(p)))
            rows.append(row)
        for a, b in zip(rows, rows[1:]):
            for j in range(len(f_cols) - 1):
                faces.append(T.quad((a[j], a[j + 1], b[j + 1], b[j]), "SRC_FLAP"))
        orient(faces)
    # seat: y, height of the centre line above the back, degrees it reaches down each side, roundness
    s_rows = [(-0.410, 0.020, 26, 2.0), (-0.390, 0.050, 30, 2.0), (-0.350, 0.062, 34, 2.0), (-0.280, 0.046, 50, 2.0),
              (-0.200, 0.036, 58, 2.0), (-0.100, 0.034, 54, 2.0), (0.000, 0.046, 50, 2.2), (0.080, 0.082, 48, 2.6),
              (0.140, 0.128, 44, 3.0), (0.175, 0.122, 40, 3.0), (0.200, 0.020, 36, 2.0)]
    s_cols = (-1.08, -1.0, -0.6, -0.25, 0.0, 0.25, 0.6, 1.0, 1.08)
    if lo:
        s_rows = [s_rows[i] for i in (0, 2, 5, 8, 10)]
        s_cols = (-1.08, -1.0, -0.5, 0.0, 0.5, 1.0, 1.08)
    rows, faces = [], []
    for y, h, ext, pw in s_rows:
        S = sec(y)
        row = []
        for f in s_cols:
            ang = 90 - f * ext
            if abs(f) > 1.0:
                off = 0.016
            else:
                off = lerp(h, 0.034, abs(f) ** pw)
            p, n = S.at(ang, off)
            if abs(f) <= 1.0:                       # the seat is built up, not blown out sideways
                p0, n0 = S.at(ang, 0.034 + lift)
                p = Vector((p0.x, p0.y, p0.z + max(0.0, off - 0.034)))
            row.append(T.vert(p, F.weights(p)))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for j in range(len(s_cols) - 1):
            faces.append(T.quad((a[j], a[j + 1], b[j + 1], b[j]), "SRC_SADDLE"))
    orient(faces)
    # girth: shows below the flaps
    G = sec(-0.24)
    P, N = G.arc(193, 347, 12, 0.011)          # from just under one flap's lower edge to the other
    T.strap(P, N, 0.070, "SRC_SADDLE")
    # stirrups run up: leather from the bar under the skirt, the iron lying on the flap
    S = sec(-0.21)
    Rb = 0.30                                        # radius of the barrel there: arc length -> angle
    for s in (1, -1):
        def on_flap(u, v, off):
            p, n = S.at(90 - s * (52 + math.degrees(v / Rb)), off)
            return p + Y * u
        pts = [on_flap(0.0, -0.02, 0.026), on_flap(0.0, 0.05, 0.030), on_flap(0.0, 0.10, 0.030)]
        nr = [S.at(90 - s * 60, 0)[1]] * 3
        T.strap(pts, nr, 0.026, "SRC_SADDLE", [F.weights(p) for p in pts], edges=False)
        iron = [(-0.060, 0.150), (0.060, 0.150), (0.058, 0.090), (0.042, 0.042), (0.0, 0.020), (-0.042, 0.042),
                (-0.058, 0.090), (-0.060, 0.150)]
        pts = [on_flap(u, v, 0.034) for u, v in iron]
        T.tube(pts, [0.011, 0.011, 0.0065, 0.0065, 0.0065, 0.0065, 0.0065, 0.011], "SRC_IRON",
               [F.weights(p) for p in pts], sides=4)
    # reins lying on the neck in front of the pommel
    ytop = -0.47
    top, ntop = F.cast((0, ytop, 1.35), Z, 0.012)
    for s in (1, -1):
        a = bits[s]
        b = push_x(F, Vector((s * 0.10, ytop - 0.03, top.z - 0.10)), 0.014)
        pts = [a]
        for k in range(1, 5):
            p = a.lerp(b, k / 5) + Vector((0, 0, -0.05 * math.sin(math.pi * k / 5)))
            pts.append(push_x(F, p, 0.016))
        pts += [b, push_x(F, Vector((s * 0.05, ytop, top.z - 0.02)), 0.012), top + Vector((s * 0.004, 0, 0))]
        w = [HEADW] + [F.weights(p) for p in pts[1:]]
        T.tube(pts, 0.008, "SRC_SADDLE", w, sides=3, flat=0.5)
    # rope halter under the bridle, lead rope to the hitching-post ring
    Sn = Section(F, hp(0.56, -0.03), X, up, rmax=0.2)
    P = [Sn.at(a, 0.007)[0] for a in range(0, 360, 45)]
    T.tube(P + [P[0]], 0.006, "SRC_ROPE", HEADW, sides=3)
    chin = Sn.at(270, 0.012)[0]
    for s in (1, -1):
        p0 = Sn.at(90 - s * 75, 0.007)[0]
        pts = [p0]
        for k in range(1, 4):
            t = lerp(0.56, -0.02, k / 3)
            pts.append(F.cast(hp(t, lerp(-0.045, -0.03, k / 3)), X * s, 0.007)[0])
        T.tube(pts, 0.005, "SRC_ROPE", HEADW, sides=3)
    T.lathe(chin + Vector((0, 0, -0.03)), [(0.0, 0.0), (0.014, 0.008), (0.014, 0.022), (0.0, 0.03)], 5, "SRC_ROPE", HEADW)
    a, b = chin + Vector((0, 0, -0.02)), HITCH_RING
    pts = []
    for k in range(9):
        t = k / 8
        p = a.lerp(b, t)
        p.z -= 0.16 * 4 * t * (1 - t)
        pts.append(p)
    pts.append(b + Vector((0.0, 0.02, -0.10)))
    w = span_weights(F, pts[:-1], HEADW, ROOTW, 1.3) + [ROOTW]
    w[-2] = ROOTW
    T.tube(pts, 0.008, "SRC_ROPE", w, sides=4)
    if not lo:
        print("LEAD ROPE ends at the post ring (horse frame)", [round(c, 3) for c in HITCH_RING])
    return T.finish()


def build_tack(F):
    LAY = vehicle_layouts()
    for name, lay in LAY.items():
        print("HITCH", name, "horse origin %.3f m in front of the vehicle origin, scale %.2f" % (lay["hitch"], lay["scale"]))
    out = []
    for fn in (outfit_buggy, outfit_wagon, outfit_saddle):
        out += [fn(F, LAY), fn(F, LAY, lo=True)]
    out += [outfit_buggy(F, LAY, drive=True), outfit_buggy(F, LAY, lo=True, drive=True)]
    return out


# ================================================================================================
# 6. clips (procedural; the hooves are held by the IK targets)
# ================================================================================================
CLIPS = {"Idle": 8.0, "Nosebag": 6.0}
ANIMATED = ("pelvis", "spine1", "spine2", "neck1", "neck2", "neck3", "head", "jaw", "ear_L", "ear_R",
            "tail1", "tail2", "tail3", "tail4", "ik_hind_R")


def pulse(t, t0, dur):
    """0 -> 1 -> 0 over [t0, t0 + dur] (sin^2)."""
    x = (t - t0) / dur
    return math.sin(math.pi * x) ** 2 if 0.0 < x < 1.0 else 0.0


def plateau(t, t0, t1, ramp):
    return sstep((t - t0) / ramp) * (1.0 - sstep((t - t1) / ramp))


class Poser:
    def __init__(self, arm):
        self.arm = arm
        self.rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
        self.rot = {}
        self.loc = {}
        self.scl = {}
        self.mat = {}

    def clear(self):
        self.rot.clear(); self.loc.clear(); self.scl.clear(); self.mat.clear()

    def turn(self, bone, pitch=0.0, yaw=0.0, roll=0.0):
        """Degrees about the armature's X (pitch: + lowers what points forward), Z (yaw) and Y (roll)."""
        q = (Quaternion(Z, math.radians(yaw)) @ Quaternion(X, math.radians(pitch)) @ Quaternion(Y, math.radians(roll)))
        self.rot[bone] = self.rot[bone] @ q if bone in self.rot else q

    def move(self, bone, v):
        self.loc[bone] = self.loc.get(bone, Vector()) + Vector(v)

    def apply(self, names=None):
        pbs = self.arm.pose.bones
        for name in names or ANIMATED:
            pb = pbs[name]
            M3 = self.rest[name].to_3x3()
            if name in self.mat:                                   # full armature-space transform (IK targets)
                B = self.rest[name].inverted() @ self.mat[name] @ self.rest[name]
                pb.location = B.to_translation()
                pb.rotation_quaternion = B.to_quaternion()
                continue
            q = self.rot.get(name, Quaternion())
            pb.rotation_quaternion = (M3.inverted() @ q.to_matrix() @ M3).to_quaternion()
            if name == "pelvis":
                pb.location = M3.inverted() @ self.loc.get(name, Vector())
            if name == "spine2":
                pb.scale = self.scl.get(name, Vector((1, 1, 1)))


def pose_idle(P, t, T=8.0):
    w = 2 * math.pi / T
    # breathing: 2 breaths, the ribcage 0.5 % wider and deeper
    br = 0.5 - 0.5 * math.cos(2 * w * t)
    P.scl["spine2"] = Vector((1 + 0.005 * br, 1.0, 1 + 0.005 * br))
    # the right hind rests on its toe for half the clip; the quarters sink on that side
    r = plateau(t, 1.6, 5.6, 0.9)
    toe = Vector((-HOOF_X["hind"], HOOF_H[-1][1], 0.0))          # the front edge of the hoof on the ground
    P.mat["ik_hind_R"] = (Matrix.Translation(toe) @ Matrix.Rotation(math.radians(30.0 * r), 4, "X")
                          @ Matrix.Translation(-toe))
    P.move("pelvis", (0.022 * r, 0.004 * r, -0.006 * r))
    P.turn("pelvis", roll=-5.5 * r, pitch=-0.4 * r)
    P.turn("spine1", roll=3.0 * r)
    P.turn("spine2", roll=1.8 * r)
    # slow head lower / raise, a small look to the side
    hd = math.sin(w * t - 0.6)
    P.turn("neck1", pitch=1.9 * hd)
    P.turn("neck2", pitch=0.7 * hd, yaw=0.8 * math.sin(2 * w * t + 1.0))
    P.turn("head", pitch=-1.3 * hd)
    # ear flicks (each ear on its own), small listening drift
    for ear, times, sgn in (("ear_L", (0.9, 3.5, 6.3), 1), ("ear_R", (2.2, 4.8, 7.0), -1)):
        f = sum(pulse(t, t0, 0.32) for t0 in times)
        P.turn(ear, pitch=-26.0 * f + 3.0 * math.sin(w * t + sgn), yaw=sgn * (14.0 * f + 3.0 * math.sin(2 * w * t)))
    # two tail swishes travelling down the tail, a little sway in between
    for i in range(4):
        lag = 0.07 * i
        sw = 0.0
        for t0, side in ((1.1, 1), (5.0, -1)):
            sw += side * pulse(t, t0 + lag, 0.95) * math.sin(2 * math.pi * (t - t0 - lag) / 0.95 * 1.5)
        P.turn("tail%d" % (i + 1), yaw=(20.0 - 2.5 * i) * sw + 1.5 * math.sin(w * t + 0.8 * i),
               pitch=-4.0 * abs(sw) if i == 0 else 0.0)


def pose_nosebag(P, t, T=6.0, drop=1.0):
    w = 2 * math.pi / T
    br = 0.5 - 0.5 * math.cos(2 * w * t)
    P.scl["spine2"] = Vector((1 + 0.005 * br, 1.0, 1 + 0.005 * br))
    # head down in the bag (drop scales the angles: solved for 0.25 m at the muzzle), one small toss
    toss = pulse(t, 3.7, 0.8)
    chew = 0.5 - 0.5 * math.cos(2 * math.pi * 1.5 * t)                 # 9 chews
    P.turn("neck1", pitch=10.0 * drop - 2.6 * toss + 0.3 * chew)
    P.turn("neck2", pitch=5.0 * drop - 1.0 * toss)
    P.turn("neck3", pitch=3.0 * drop)
    P.turn("head", pitch=-3.0 * drop - 3.5 * toss + 0.5 * chew, yaw=0.6 * math.sin(2 * math.pi * 1.5 * t + 1.2))
    P.turn("jaw", pitch=4.5 * chew * (1 - toss), yaw=2.0 * math.sin(2 * math.pi * 1.5 * t) * (1 - toss))
    # weight eases from side to side
    sway = math.sin(w * t)
    P.move("pelvis", (0.008 * sway, 0, 0))
    P.turn("pelvis", roll=-0.8 * sway)
    P.turn("spine1", roll=0.5 * sway)
    for ear, times, sgn in (("ear_L", (1.3, 4.1), 1), ("ear_R", (0.5, 2.9, 4.0), -1)):
        f = sum(pulse(t, t0, 0.32) for t0 in times)
        P.turn(ear, pitch=-24.0 * f - 6.0 + 3.0 * math.sin(w * t + sgn), yaw=sgn * (12.0 * f + 3.0 * math.sin(2 * w * t)))
    for i in range(4):
        lag = 0.07 * i
        sw = pulse(t, 1.9 + lag, 0.95) * math.sin(2 * math.pi * (t - 1.9 - lag) / 0.95 * 1.5)
        P.turn("tail%d" % (i + 1), yaw=(16.0 - 2.0 * i) * sw + 1.5 * math.sin(w * t + 0.8 * i))


POSES = {"Idle": pose_idle, "Nosebag": pose_nosebag}


def assign_act(arm, act):
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)


def muzzle_point(arm):
    """A point on the bit, carried by the head bone (armature space)."""
    d, up, L = head_frame()
    rest = HEAD_A + d * (0.80 * L) - up * 0.035
    pb = arm.pose.bones["head"]
    return pb.matrix @ arm.data.bones["head"].matrix_local.inverted() @ rest, rest


def build_clips(arm):
    sc = bpy.context.scene
    sc.render.fps = FPS
    arm.data.bones["spine3"].inherit_scale = "NONE"          # the breath does not scale the forehand
    if arm.animation_data is None:
        arm.animation_data_create()
    ad = arm.animation_data
    for tr in list(ad.nla_tracks):
        ad.nla_tracks.remove(tr)
    P = Poser(arm)
    # Nosebag: scale the neck angles so the muzzle hangs 0.25 m lower than at rest
    drop = 1.0
    for _ in range(4):
        reset_pose(arm); P.clear()
        pose_nosebag(P, 0.0, drop=drop); P.apply()
        bpy.context.view_layer.update()
        now, rest = muzzle_point(arm)
        drop *= 0.25 / max(1e-4, rest.z - now.z)
    print("NOSEBAG neck angle scale", round(drop, 3))
    for name, secs in CLIPS.items():
        old = bpy.data.actions.get(name)
        if old:
            bpy.data.actions.remove(old)
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        reset_pose(arm)
        assign_act(arm, act)
        n = int(round(secs * FPS))
        for f in range(n + 1):
            t = (f % n) / FPS                                  # frame n == frame 0: seam 0
            P.clear()
            if name == "Nosebag":
                pose_nosebag(P, t, secs, drop)
            else:
                pose_idle(P, t, secs)
            P.apply()
            for b in ANIMATED:
                pb = arm.pose.bones[b]
                pb.keyframe_insert("rotation_quaternion", frame=f)
                if b in ("pelvis", "ik_hind_R"):
                    pb.keyframe_insert("location", frame=f)
                if b == "spine2":
                    pb.keyframe_insert("scale", frame=f)
            if f == 0:
                assign_act(arm, act)
        act.frame_range = (0, n)
        act.use_frame_range = True
    assign_act(arm, None)
    reset_pose(arm)
    for name in CLIPS:
        act = bpy.data.actions[name]
        tr = ad.nla_tracks.new()
        tr.name = name
        st = tr.strips.new(name, 0, act)
        st.name = name
        tr.mute = True
    check_clips(arm)
    build_trot(arm)


def check_clips(arm):
    """Hoof drift (toe points on the ground), how far the bit travels, loop seam."""
    sc = bpy.context.scene
    toes = {leg: Vector(arm.data.bones[leg + "_pastern"].tail_local) for leg in LEGS}
    for name, secs in CLIPS.items():
        assign_act(arm, bpy.data.actions[name])
        n = int(round(secs * FPS))
        drift = {leg: 0.0 for leg in LEGS}
        bit = []
        first = last = None
        for f in range(0, n + 1):
            sc.frame_set(f)
            for leg in LEGS:
                p = arm.pose.bones[leg + "_pastern"].tail
                drift[leg] = max(drift[leg], (p - toes[leg]).length)
            bit.append(muzzle_point(arm)[0].copy())
            snap = [pb.matrix.copy() for pb in arm.pose.bones if arm.data.bones[pb.name].use_deform]
            if f == 0:
                first = snap
            last = snap
        seam = max((a.to_translation() - b.to_translation()).length for a, b in zip(first, last))
        mid = sum(bit, Vector()) / len(bit)
        print("CLIP %s %.1f s: toe-bone drift mm %s (Idle: hind_R tips onto the front edge of its hoof, which stays put); bit travels %.1f cm around its mean (span z %.1f cm); loop seam %.2f mm"
              % (name, secs, {k: round(v * 1000, 2) for k, v in drift.items()},
                 100 * max((b - mid).length for b in bit), 100 * (max(b.z for b in bit) - min(b.z for b in bit)), seam * 1000))
    assign_act(arm, None)
    reset_pose(arm)
    sc.frame_set(0)


# ================================================================================================
# 6b. clip Trot (stage C): in place, 2-beat, diagonal pairs together
# ================================================================================================
# The hoof paths are prescribed (toe point on the road, hoof pitch) and so is the knee / hock
# fold; shoulder + elbow (hip + stifle) are solved exactly in the sagittal plane and keyed as
# plain rotations, with the IK targets keyed on the same fetlock points (the IK then has nothing
# left to do; the fore knees, locked for the standing clips, fold because they are keyed).
# While a hoof is planted its toe moves back at exactly stride / cycle, so a mover that travels
# TROT_STRIDE per cycle shows no sliding.
TROT = dict(frames=18, stride=2.00, duty=7 / 18,   # planted for 7 of the 18 frames: lift-off and landing fall on keys
             bob=0.034, drop=0.012, tilt=0.6, nod=1.6,
            fore=dict(yc=-0.655, lift=0.24, heel=36.0, fold=92.0, flex=74.0, peak=0.40),
            hind=dict(yc=0.50, lift=0.15, heel=40.0, fold=66.0, flex=-52.0, peak=0.40))
TROT_PHASE = {"fore_L": 0.0, "hind_R": 0.0, "fore_R": 0.5, "hind_L": 0.5}
TROT_BODY = ("pelvis", "spine1", "spine2", "neck1", "neck2", "neck3", "head", "jaw", "ear_L", "ear_R",
             "tail1", "tail2", "tail3", "tail4")
TROT_LEG = tuple("%s_%s" % (leg, part) for leg in LEGS for part in ("upper", "lower", "cannon"))
TROT_IK = tuple("ik_" + leg for leg in LEGS)


def _keys(s, pts):
    """Smooth (zero-slope) interpolation through (s, value) points."""
    if s <= pts[0][0]:
        return pts[0][1]
    for (s0, v0), (s1, v1) in zip(pts, pts[1:]):
        if s <= s1:
            return lerp(v0, v1, sstep((s - s0) / (s1 - s0)))
    return pts[-1][1]


def _ang(v):
    return math.atan2(v[1], v[0])


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def trot_toe_rest(leg):
    s = 1 if leg.endswith("L") else -1
    if leg.startswith("fore"):
        return Vector((s * HOOF_X["fore"], HOOF_F[-1][1], 0.0))
    return Vector((s * HOOF_X["hind"], HOOF_H[-1][1], 0.0))


def trot_hoof(leg, u):
    """u = phase of the cycle (0..1) -> (toe y, toe z, hoof pitch deg, knee / hock fold deg, planted)."""
    C = TROT["fore" if leg.startswith("fore") else "hind"]
    b, L = TROT["duty"], TROT["stride"]
    u = (u - TROT_PHASE[leg]) % 1.0
    D = b * L
    y0 = C["yc"] - D / 2
    if u < b:
        s = u / b
        heel = C["heel"] * sstep((s - 0.70) / 0.30) ** 1.5
        return y0 + L * u, 0.0, heel, 0.0, True
    s = (u - b) / (1 - b)
    m = L * (1 - b)                                    # the toe leaves and meets the road at road speed
    p0, p1 = y0 + D, y0
    y = ((2 * s ** 3 - 3 * s ** 2 + 1) * p0 + (s ** 3 - 2 * s ** 2 + s) * m + (-2 * s ** 3 + 3 * s ** 2) * p1
         + (s ** 3 - s ** 2) * m)
    z = C["lift"] * math.sin(math.pi * s ** 0.80) ** 2
    pk = C["peak"]
    pitch = _keys(s, [(0.0, C["heel"]), (pk - 0.08, C["fold"]), (0.80, 0.0), (0.90, -6.0), (1.0, 0.0)])
    flex = _keys(s, [(0.0, 0.0), (pk, C["flex"]), (0.88, 0.0)])
    return y, z, pitch, flex, False


def trot_leg_solve(arm, leg, S, a_par, Fk, flex):
    """Sagittal 3-bone solve with the knee / hock fold given. S, Fk = (y, z) of the shoulder / hip
    joint and of the fetlock; a_par = pitch of the parent (deg). Returns local pitches (deg) of
    upper, lower, cannon and how far the leg is from straight (0 = at full reach)."""
    B = arm.data.bones
    pt = lambda v: Vector((v.y, v.z))
    S0, E0 = pt(B[leg + "_upper"].head_local), pt(B[leg + "_lower"].head_local)
    K0, F0 = pt(B[leg + "_cannon"].head_local), pt(B[leg + "_pastern"].head_local)
    d1, d2, d3 = E0 - S0, K0 - E0, F0 - K0
    k = math.radians(flex)
    c = d2 + Vector((d3.x * math.cos(k) - d3.y * math.sin(k), d3.x * math.sin(k) + d3.y * math.cos(k)))
    delta = _wrap(_ang(c) - _ang(d2))
    l1, Lc = d1.length, c.length
    v = Vector(Fk) - Vector(S)
    d = v.length
    slack = (l1 + Lc) - d
    d = min(d, (l1 + Lc) * 0.9995)
    al = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - Lc * Lc) / (2 * l1 * d))))
    side = 1.0 if _wrap(_ang(d1) - _ang(F0 - S0)) > 0 else -1.0
    p1 = _ang(v) + side * al
    E = Vector(S) + Vector((math.cos(p1), math.sin(p1))) * l1
    p2 = _ang(Vector(Fk) - E) - delta
    A1 = math.degrees(_wrap(p1 - _ang(d1)))
    A2 = math.degrees(_wrap(p2 - _ang(d2)))
    return A1 - a_par, A2 - A1, flex, slack


def pose_trot_body(P, u):
    b = TROT["duty"]
    c = math.cos(4 * math.pi * (u - b / 2))             # +1 at each mid-stance, -1 in the suspension
    P.move("pelvis", (0, 0, -TROT["drop"] - 0.5 * TROT["bob"] * c))
    # reviewer fix 2 (stage C): the body tips a little with each beat (forehand down as a diagonal
    # lands, 1.2 degrees peak to peak) and the neck nods with it, so the top line is not a plank.
    # Pitch only: the leg solve is sagittal and takes the parent's pitch into account.
    q = math.sin(4 * math.pi * (u - b / 2) + 0.9)
    P.turn("pelvis", pitch=TROT["tilt"] * q)
    P.turn("spine2", pitch=-0.4 * TROT["tilt"] * q)
    # the neck gives so the head travels less than the body; carried a touch higher
    P.turn("neck1", pitch=-2.5 - 1.3 * c - TROT["nod"] * q, yaw=0.8 * math.sin(2 * math.pi * u))
    P.turn("neck2", pitch=-0.8 - 0.4 * TROT["nod"] * q)
    P.turn("head", pitch=3.5 + 1.5 * c + 0.9 * TROT["nod"] * q, yaw=0.6 * math.sin(2 * math.pi * u))
    for ear, sgn in (("ear_L", 1), ("ear_R", -1)):
        P.turn(ear, pitch=2.0 * math.sin(4 * math.pi * u + sgn))
    # tail carried a little off the quarters, bouncing with the beat, swinging once per stride
    for i in range(4):
        lag = 0.9 * i
        P.turn("tail%d" % (i + 1), pitch=(13.0, 7.0, 3.0, 1.0)[i] + (2.0 + 1.2 * i) * math.cos(4 * math.pi * u - lag),
               yaw=(2.5 + 1.2 * i) * math.sin(2 * math.pi * u - 0.6 * i))


def pose_trot(P, arm, u):
    """Poses body, legs and IK targets for phase u. Returns the smallest reach slack (m)."""
    B = arm.data.bones
    P.clear()
    pose_trot_body(P, u)
    P.apply(TROT_BODY)
    bpy.context.view_layer.update()
    slack = 9.0
    for leg in LEGS:
        par = arm.pose.bones[leg + "_upper"].parent
        D = par.matrix @ B[par.name].matrix_local.inverted()        # the parent's armature-space motion
        S = D @ B[leg + "_upper"].head_local
        R = D.to_3x3()
        a_par = math.degrees(math.atan2(R[2][1], R[1][1]))
        y, z, pitch, flex, down = trot_hoof(leg, u)
        toe0 = trot_toe_rest(leg)
        M = (Matrix.Translation(Vector((toe0.x, y, z))) @ Matrix.Rotation(math.radians(pitch), 4, "X")
             @ Matrix.Translation(-toe0))
        P.mat["ik_" + leg] = M
        Fk = M @ B[leg + "_pastern"].head_local
        a1, a2, a3, sl = trot_leg_solve(arm, leg, (S.y, S.z), a_par, (Fk.y, Fk.z), flex)
        slack = min(slack, sl)
        P.turn(leg + "_upper", pitch=a1)
        P.turn(leg + "_lower", pitch=a2)
        P.turn(leg + "_cannon", pitch=a3)
    P.apply(TROT_LEG + TROT_IK)
    return slack


def trot_toe_now(arm, leg):
    pb = arm.pose.bones[leg + "_pastern"]
    return pb.matrix @ arm.data.bones[pb.name].matrix_local.inverted() @ trot_toe_rest(leg)


def action_fcurves(act):
    out = list(getattr(act, "fcurves", []) or [])
    if not out:
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    out += list(bag.fcurves)
    return out


def build_trot(arm):
    sc = bpy.context.scene
    sc.render.fps = FPS
    if arm.animation_data is None:
        arm.animation_data_create()
    ad = arm.animation_data
    for tr in [t for t in ad.nla_tracks if t.name == "Trot"]:
        ad.nla_tracks.remove(tr)
    old = bpy.data.actions.get("Trot")
    if old:
        bpy.data.actions.remove(old)
    P = Poser(arm)
    act = bpy.data.actions.new("Trot")
    act.use_fake_user = True
    reset_pose(arm)
    assign_act(arm, act)
    n = TROT["frames"]
    slack = 9.0
    for f in range(n + 1):
        slack = min(slack, pose_trot(P, arm, (f % n) / n))          # frame n == frame 0: seam 0
        for b in TROT_BODY + TROT_LEG + TROT_IK:
            pb = arm.pose.bones[b]
            pb.keyframe_insert("rotation_quaternion", frame=f)
            if b == "pelvis" or b in TROT_IK:
                pb.keyframe_insert("location", frame=f)
        if f == 0:
            assign_act(arm, act)
    act.frame_range = (0, n)
    act.use_frame_range = True
    for fc in action_fcurves(act):                      # as the web plays it: straight between the keys
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    assign_act(arm, None)
    reset_pose(arm)
    tr = ad.nla_tracks.new()
    tr.name = "Trot"
    st = tr.strips.new("Trot", 0, act)
    st.name = "Trot"
    tr.mute = True
    print("TROT %d frames = %.3f s, duty %.2f, least reach slack %.1f mm (0 = a leg at full stretch)"
          % (n, n / FPS, TROT["duty"], slack * 1000))
    check_trot(arm)


def check_trot(arm, sub=4):
    """With the IK live: how far each toe is from its prescribed point, the slide of each planted
    toe against a road moving at stride / cycle, body bob, head travel, seam."""
    sc = bpy.context.scene
    assign_act(arm, bpy.data.actions["Trot"])
    n, L = TROT["frames"], TROT["stride"]
    err = {leg: 0.0 for leg in LEGS}
    road = {leg: [] for leg in LEGS}
    low = 9.0
    wz, bit, first, last = [], [], None, None
    wither0 = Vector((0, -0.38, 1.50))
    for k in range(n * sub + 1):
        f, fr = divmod(k, sub)
        sc.frame_set(f, subframe=fr / sub)
        u = k / (n * sub)
        for leg in LEGS:
            y, z, pitch, flex, down = trot_hoof(leg, u % 1.0)
            p = trot_toe_now(arm, leg)
            if fr == 0:
                err[leg] = max(err[leg], (Vector((p.y, p.z)) - Vector((y, z))).length)
            ul = (u - TROT_PHASE[leg]) % 1.0
            if 0.5 / n <= ul <= TROT["duty"] - 1.0 / n:              # planted on both neighbouring keys
                road[leg].append((p.y - L * ul, p.z))
            low = min(low, p.z)
        pb = arm.pose.bones["spine3"]
        wz.append((pb.matrix @ arm.data.bones["spine3"].matrix_local.inverted() @ wither0).z)
        bit.append(muzzle_point(arm)[0].copy())
        snap = [pb.matrix.copy() for pb in arm.pose.bones if arm.data.bones[pb.name].use_deform]
        if k == 0:
            first = snap
        last = snap
    seam = max((a.to_translation() - b.to_translation()).length for a, b in zip(first, last))
    slide = {leg: 1000 * (max(q[0] for q in v) - min(q[0] for q in v)) for leg, v in road.items()}
    lift = {leg: 1000 * max(q[1] for q in v) for leg, v in road.items()}
    print("TROT toes vs prescribed (IK live, on the keys) mm", {k: round(v * 1000, 2) for k, v in err.items()})
    print("TROT planted toe slide per step mm (incl. between the keys)", {k: round(v, 1) for k, v in slide.items()},
          "| planted toe lifts mm", {k: round(v, 1) for k, v in lift.items()}, "| lowest toe %.1f mm" % (low * 1000))
    print("TROT body bob %.1f cm; bit travels z %.1f cm, y %.1f cm; loop seam %.2f mm"
          % (100 * (max(wz) - min(wz)), 100 * (max(b.z for b in bit) - min(b.z for b in bit)),
             100 * (max(b.y for b in bit) - min(b.y for b in bit)), seam * 1000))
    print("TROT_STRIDE %.3f m per cycle (%.3f s; at 3.0 m/s timeScale = %.3f)" % (L, n / FPS, 3.0 * (n / FPS) / L))
    assign_act(arm, None)
    reset_pose(arm)
    sc.frame_set(0)


def stage_c():
    """Adds outfit `drive` (source parts) and clip `Trot` to the saved file without rebuilding the
    body or the stage-A tack and clips. Then run horse_kit_bake.py's stage_c()."""
    arm = bpy.data.objects[RIG]
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    coll("Horse_drive")
    F = BodyField(bpy.data.objects["PART_body_coat"])
    LAY = vehicle_layouts()
    outfit_buggy(F, LAY, drive=True)
    outfit_buggy(F, LAY, lo=True, drive=True)
    arm.data.pose_position = "POSE"
    build_trot(arm)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


# ================================================================================================
# 7. everything
# ================================================================================================
def run():
    for c in (C_BODY, C_WORK) + tuple("Horse_" + o for o in OUTFITS + ("drive",)):
        coll(c)
    arm, body, F = build_body()
    build_tack(F)
    d, up, L = head_frame()
    sc = bpy.context.scene
    for s, key in ((1, "horse_eye_L"), (-1, "horse_eye_R")):
        p, n = F.cast(hp(0.285, 0.030), X * s)
        sc[key] = list(p)
    for s, key in ((1, "horse_nostril_L"), (-1, "horse_nostril_R")):
        p, n = F.cast(hp(0.93, 0.012), X * s)
        sc[key] = list(p)
    build_clips(arm)
    for n in ("root", "pelvis", "spine1", "spine2", "spine3", "neck1", "neck2", "neck3", "head", "jaw"):
        pass
    print("RIG", RIG, "deform bones", sum(1 for b in arm.data.bones if b.use_deform), "of", len(arm.data.bones))
    for o in bpy.data.collections[C_BODY].objects:
        if o.type == "MESH":
            print("PART", o.name, sum(len(p.vertices) - 2 for p in o.data.polygons), "tris")
    zmax = max(v.co.z for v in body.data.vertices)
    ys = [v.co.y for v in body.data.vertices]
    xs = [v.co.x for v in body.data.vertices]
    wz, _ = F.cast((0, -0.38, 1.2), Z)
    print("SIZE withers %.3f m, poll/top of head %.3f, nose y %.3f, tail y %.3f, barrel %.3f wide"
          % (wz.z, zmax, min(ys), max(v.co.y for v in bpy.data.objects["PART_body_tail"].data.vertices), max(xs) - min(xs)))
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("HORSE_LIB_ONLY"):
    with win_ctx():
        run()
