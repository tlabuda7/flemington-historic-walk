"""
Background extras - the WOMAN body kit (batch 3: `basket` X6, `shirtwaist` X7).

Run inside Blender (MPFB 2.0.18 extension enabled, MakeHuman CC0 system-asset pack loaded):
    exec(open(r"<project>/tools/blender/extras_kit_woman.py").read())
then extras_kit_woman_bake.py and extras_kit_woman_preview.py.

Same pipeline as the talking woman shopper: tools/blender/npc_shopper.py is loaded as a library
(SHOPPER_LIB_ONLY) with its mesh resolutions cut by text replacement (fewer rows / columns in the
lofted clothes), as the shopper loads npc_pickell.py. What differs from the shopper:
  * ONE base woman (MakeHuman CC0, same macros as the shopper - all her hand-tuned heights stay
    valid - but a different face: rounder, fuller cheeks) on the UAL rig (65 bones, names
    unchanged) with the joints moved onto hers. Eyes painted (sockets filled, no eyeball mesh).
  * Head + neck, hands, stockinged lower legs from MakeHuman, decimated hard (HEAD/HAND/LEG_TRIS).
  * Clothes = the shopper's shirtwaist, skirt, sash, laced shoes at low resolution, built ONCE and
    copied per outfit with other colours:
      basket (X6, about 50): navy-blue dress (bodice, sleeves, skirt, self-colour sash), small
        white collar, black stockings + shoes, greying hair pinned up into a low bun, wide-brimmed
        dark straw hat with a black ribbon, wicker market basket on the left forearm.
      shirtwaist (X7, about 25): white shirtwaist, tan skirt with a loose brown sash at the hips,
        tan stockings, brown shoes, dark hair in a low bun, light straw cloche with a brown band,
        small dark handbag in her left hand.
  * Clips (24 fps): Idle (UAL Idle_Loop x2 slowed 1.2, both arms hanging), Talk (UAL
    Idle_Talking_Loop: right arm calmed 35 % toward the idle arm, the left (handbag)
    arm held in the idle pose), IdleBasket (Idle with the left
    forearm keyed forward in the shopper's carry pose; the basket hangs from it). Narrow stance,
    level gaze, the UAL's foot stagger cut to 7 cm (shopper tools).
  * Round 2 (street crowd, 2026-12-01): clip Walk = UAL Walk_Formal_Loop (32 frames = 1.333 s, in
    place, fingers relaxed, the left hand keeps the handbag grip, loop seam closed exactly; the
    swing leg's knee bend above 40 deg is eased to 60 % so the heel does not kick the hem up to
    the knee). The shopper's skirt weights (58 % thighs at the hem) let the legs through by 11 cm
    in a full stride, so the skirt is RE-WEIGHTED (skirt_weights_walk: the hips on the pelvis,
    from there down each side on its own thigh, the back below the knee on the calf; front /
    centre blended) - this is the one sanctioned change to the two live outfit meshes (their
    skirt vertices' weights only; positions, UVs and the standing clips' checks are as before).
    Legs / hands / handbag against the skirt are checked every 2nd frame (WALKCHECK). The
    prop-less variant `navy`, the far meshes `_lo` and the tint mask are made in the bake.
  * Street traffic round 2, stage B (2026-12-02): the UAL Sitting_Idle_Loop is KEPT in the file as
    the source of the clip `Sit` (the Dodge's front passenger). The clip itself is built in the
    bake (extras_kit_woman_bake.build_sit_w), after everything else, so nothing of the older
    meshes, weights or clips depends on it; here the action is only carried along (fake user;
    it is not on an NLA track, so it is not exported).
  Every part carries ob["block"] (skin_woman | basket | shirtwaist | props) and ob["outfit"].

Blender: Z up, metres, front faces -Y, origin on the ground between the feet.
File: assets/models/source/extras-kit-woman.blend (own file: the man kit script starts from an
empty file, so the two kits cannot share one .blend and stay rebuildable).
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix, Quaternion

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
SHOPPER_LIB_ONLY = True
_ssrc = open(os.path.join(_ROOT, r"tools\blender\npc_shopper.py"), encoding="utf-8").read()
_REPL = [
    # blouse: 18 columns, 12 body rows, 4-row placket, 3 buttons
    ('M = 36', 'M = 18'),
    ('zs = (list(np.linspace(ZS["blouse_lo"], 0.95, 3)) + [0.975, 1.0] + list(np.linspace(1.04, 1.235, 7))\n'
     '              + list(np.linspace(ZS["v_bot"], ZS["shoulder"], 6)))',
     'zs = (list(np.linspace(ZS["blouse_lo"], 0.95, 2)) + [1.0] + list(np.linspace(1.06, 1.235, 4))\n'
     '              + list(np.linspace(ZS["v_bot"], ZS["shoulder"], 4)))'),
    ('zp = list(np.linspace(0.945, ZS["v_bot"] - 0.004, 7))', 'zp = list(np.linspace(0.945, ZS["v_bot"] - 0.004, 4))'),
    ('for z in np.linspace(ZS["v_bot"] - 0.03, 0.975, 5):', 'for z in np.linspace(ZS["v_bot"] - 0.03, 0.975, 3):'),
    # collar strip
    ('E = resample([tuple(p) for p in self.open_edge], 60)', 'E = resample([tuple(p) for p in self.open_edge], 24)'),
    # sleeves: 10 sides, 8 + 3 rows, no cuff buttons (painted)
    ('K = 14', 'K = 10'),
    ('ss = [-0.06, -0.03, 0.0, 0.03, 0.08] + list(np.linspace(0.12, s_cuff - 0.012, 8))',
     'ss = [-0.06, -0.02, 0.03, 0.08] + list(np.linspace(0.15, s_cuff - 0.012, 4))'),
    ('for s, d in ((s_cuff - 0.004, 0.0085), (s_cuff + 0.002, 0.0075), (L - 0.004, 0.0072),\n'
     '                         (L - 0.001, 0.0060), (L - 0.0015, 0.0012)):',
     'for s, d in ((s_cuff - 0.004, 0.0085), (L - 0.004, 0.0072), (L - 0.0015, 0.0012)):'),
    ('for k in range(2):        # two cuff buttons', 'for k in range(0):        # two cuff buttons'),
    # skirt + sash: 24 columns, 9 skirt rows, 4-row sash tails, smaller bow
    ('Kn = 56', 'Kn = 24'),
    ('zs = sorted(list(np.linspace(0.735, 0.30, 10)) + [0.78, 0.82, 0.86, 0.895, ZS["skirt_top"]])',
     'zs = sorted(list(np.linspace(0.735, 0.30, 6)) + [0.80, 0.86, ZS["skirt_top"]])'),
    ('for k in range(7):', 'for k in range(4):'), ('u = k / 6', 'u = k / 3'), ('if k == 6:', 'if k == 3:'),
    ('for th in np.linspace(0.0, TAU, 13):', 'for th in np.linspace(0.0, TAU, 7):'),
    ('abs(math.sin(k * TAU / 24))', 'abs(math.sin(k * TAU / 12))'),
    # shoes: 5-point upper section
    ('for th in np.linspace(0.0, math.pi, 9):', 'for th in np.linspace(0.0, math.pi, 5):'),
    # collar lifted further off the coarser blouse (no cloth teeth through it)
    ('a_ = a_ + n_ * 0.0045 - o * 0.004', 'a_ = a_ + n_ * 0.0065 - o * 0.004'),
    ('b_, _ = snap(p + o * w, 0.0055)', 'b_, _ = snap(p + o * w, 0.0085)'),
    ('m_, _ = snap(p + o * w * 0.35, 0.0080)', 'm_, _ = snap(p + o * w * 0.35, 0.0110)'),
    ('for R_, off in ((mid, 0.006), (outer, 0.0045)):', 'for R_, off in ((mid, 0.009), (outer, 0.0075)):'),
    # stockinged legs end inside the shoe (the decimated ankle poked through the low vamp)
    ('(co[:, 2] > 0.045)', '(co[:, 2] > 0.068)'),
    # painted eyes: fill the sockets before the head is decimated
    ('decimate_to(lo, HEAD_TRIS)', 'fill_eye_sockets(lo, src["Eyes"])\n    decimate_to(lo, HEAD_TRIS)'),
]
for _a, _b in _REPL:
    assert _ssrc.count(_a) >= 1, _a
    _ssrc = _ssrc.replace(_a, _b)
_i0 = _ssrc.index("prof = [(0.0, 0.017, 0.058)")
_i1 = _ssrc.index("(1.0, 0.003, 0.015)]", _i0) + len("(1.0, 0.003, 0.015)]")
_ssrc = (_ssrc[:_i0] + "prof = [(0.0, 0.017, 0.058), (0.12, 0.028, 0.072), (0.42, 0.034, 0.070), "
         "(0.68, 0.040, 0.050), (0.89, 0.030, 0.031), (0.985, 0.010, 0.019), (1.0, 0.003, 0.015)]" + _ssrc[_i1:])
exec(_ssrc)
SHOPPER_LIB_ONLY = False
SIT_SRC = "Sitting_Idle_Loop"                 # kept for the bake's `Sit` (stage_rig_s keeps KEEP_CLIPS)
KEEP_CLIPS = dict(KEEP_CLIPS, **{SIT_SRC: "Sit"})
# round 2: close_loop + walk_report are the man kit's (text slice, the kit itself is not loaded)
_xsrc = open(os.path.join(_ROOT, r"tools\blender\extras_kit.py"), encoding="utf-8").read()
exec(_xsrc[_xsrc.index("def close_loop(act):"):_xsrc.index("def build_round2(")])
WALK_ARM_CALM = 0.0          # share of the left (handbag) arm's swing taken out, 0 .. 0.4 (only if WALKCHECK fails)
WALK_KNEE = (math.radians(40), 0.6)      # knee bend above 40 deg (stance stays below 33) is eased to 60 %
SKIRT_WALK = dict(z_hi=0.90, hf=0.08, hb=0.20, xw=0.10, kz=0.50, kh=0.10, yc=-0.03, yw=0.08, smooth=6)


def skirt_weights_walk(p):
    """Skirt weights that survive a walking stride (replaces npc_shopper.skirt_weights): pelvis at
    the hips, each side on its own thigh from just below them (the front sooner than the back, so
    the lifted thigh stays inside), left / right blended across the middle 20 cm (one surface, no
    two tubes), and at the BACK below the knee on the calf (the trailing heel kicks back; in
    front the cloth hangs on along the thigh line, clear of the shin)."""
    K_ = SKIRT_WALK
    fr = smooth01((K_["yc"] + K_["yw"] / 2 - p.y) / K_["yw"])          # 1 front .. 0 back
    h = K_["hb"] + (K_["hf"] - K_["hb"]) * fr
    t = smooth01((K_["z_hi"] - p.z) / h)
    sx = max(-1.0, min(1.0, p.x / K_["xw"]))
    c = (1.0 - fr) * smooth01((K_["kz"] - p.z) / K_["kh"])
    wl = t * (0.5 + 0.5 * sx); wr = t * (0.5 - 0.5 * sx)
    return {"pelvis": 1.0 - t, "thigh_l": wl * (1 - c), "thigh_r": wr * (1 - c), "calf_l": wl * c, "calf_r": wr * c}


def soften_knee(act, th0, k):
    """Ease the knee bend above th0 to the share k (the swing phase only: the stance knee stays
    below th0, so the planted foot is not moved)."""
    mx = 0.0
    for side in ("l", "r"):
        path = f'pose.bones["calf_{side}"].rotation_quaternion'
        fcs = {fc.array_index: fc for fc in iter_fcurves(act) if fc.data_path == path}
        if len(fcs) < 4:
            continue
        for i in range(len(fcs[0].keyframe_points)):
            q = Quaternion([fcs[j].keyframe_points[i].co.y for j in range(4)])
            sg = -1.0 if q.w < 0 else 1.0
            if sg < 0:
                q.negate()
            th = q.angle
            mx = max(mx, th)
            if th > th0:
                q2 = Quaternion((1, 0, 0, 0)).slerp(q, (th0 + k * (th - th0)) / th)
                for j in range(4):
                    kp = fcs[j].keyframe_points[i]
                    d = sg * q2[j] - kp.co.y
                    kp.co.y += d; kp.handle_left.y += d; kp.handle_right.y += d
        for fc in fcs.values():
            fc.update()
    print("WALK knee: largest bend", round(math.degrees(mx), 1), "deg -> ", round(math.degrees(th0 + k * (mx - th0)), 1))


def walk_skirt_check(arm, skirt, hands, clips=("Walk",), step=2, tol=0.010, basket=None):
    """Round 2 (shopper_check's tests with a tolerance, on the finished parts): per clip the worst
    frame's count of leg vertices of the hidden donor body (rest z above the hem + 3 cm, below
    0.80) standing more than `tol` outside the skirt shell, the largest distance outside, hand
    vertices inside the skirt, and (IdleBasket) basket vertices inside the skirt."""
    from mathutils.bvhtree import BVHTree
    body = bpy.data.objects["SRC_Body"]
    if body.parent != arm:
        body.parent = arm
        body.matrix_parent_inverse = arm.matrix_world.inverted()
    mod = body.modifiers.get("CheckArm") or body.modifiers.new("CheckArm", "ARMATURE")
    mod.object = arm
    B = BodyData(body)
    lw = B.ws(["thigh_l", "thigh_r", "calf_l", "calf_r"])
    zr = B.co[:, 2]
    leg_idx = np.where((lw > 0.5) & (zr > ZS["hem"] + 0.03) & (zr < 0.80))[0]
    out = {}
    for clip in clips:
        a = bpy.data.actions[clip]
        n_w = 0; d_w = 0.0; any_w = 0; hand_w = 0; bk_w = 0
        for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, step):
            pose_at(arm, clip, f)
            S, SF = _eval_world(skirt)
            bt = BVHTree.FromPolygons([Vector(v) for v in S], SF)
            Bc, _ = _eval_world(body)
            n = 0; n0 = 0
            for i in leg_idx:
                v = Vector(Bc[i])
                loc, nn, idx, d = bt.find_nearest(v)
                if loc is not None and (v - loc).dot(nn) > 0.0:
                    n0 += 1; d_w = max(d_w, d)
                    if d > tol:
                        n += 1
            n_w = max(n_w, n); any_w = max(any_w, n0)
            for ob_, key in ((hands, "h"), (basket if clip == "IdleBasket" else None, "b")):
                if ob_ is None:
                    continue
                H, _ = _eval_world(ob_)
                bad = 0
                for v in (H[::2] if key == "h" else H):
                    loc, nn, idx, d = bt.find_nearest(Vector(v))
                    if loc is not None and (Vector(v) - loc).dot(nn) < 0 and d < (0.03 if key == "h" else 0.08):
                        bad += 1
                if key == "h":
                    hand_w = max(hand_w, bad)
                else:
                    bk_w = max(bk_w, bad)
        out[clip] = (n_w, round(d_w * 1000, 1), any_w, hand_w, bk_w)
        print("WALKCHECK", skirt.name, clip, "legs outside the skirt by >", round(tol * 1000), "mm: worst frame", n_w, "of",
              len(leg_idx), "leg vertices; largest", round(d_w * 1000, 1), "mm; outside at all:", any_w,
              "; hand verts in skirt:", hand_w, "; basket verts in skirt:", bk_w)
    arm.animation_data.action = None
    body.modifiers.remove(mod)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    return out


# ---------------------------------------------------------------------------------------------
# overrides
# ---------------------------------------------------------------------------------------------
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit-woman.blend")
COLL = "Extras_Woman"
WORK = "Extras_Woman_Work"
RIG_NAME = "ExtrasWoman_Rig"
FACE_TARGETS = [            # not the shopper's face: rounder, fuller cheeks, softer chin
    (r"head\head-round.target.gz", 0.30),
    (r"head\head-fat-incr.target.gz", 0.15),
    (r"chin\chin-width-incr.target.gz", 0.20),
    (r"mouth\mouth-angles-down.target.gz", 0.10),
    (r"cheek\l-cheek-volume-incr.target.gz", 0.30),
    (r"cheek\r-cheek-volume-incr.target.gz", 0.30),
]
HEAD_TRIS = 820
HAND_TRIS = 400
HAIR_TRIS = 150
LEG_TRIS = 110
MATS = MATS + ["NAVY", "NAVY_SASH", "BTN_DARK", "STOCK_BLACK", "SHOE_BLACK", "STRAW_DARK", "RIBBON_BLACK",
               "HAIR_GREY", "SKIRT_TAN", "SASH_BROWN", "STOCK_TAN", "STRAW_LIGHT", "RIBBON_BROWN",
               "HAIR_DARK", "BAG", "BAG_FRAME"]
OUTFITS = ("basket", "shirtwaist")
CLOTHES = ("blouse", "collar", "sleeves", "capfill", "skirt", "sash", "shoes", "legs")


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def remap(ob, mp):
    idx = {MATS.index(a): MATS.index(b) for a, b in mp.items()}
    mi = [idx.get(p.material_index, p.material_index) for p in ob.data.polygons]
    ob.data.polygons.foreach_set("material_index", mi)
    ob.data.update()


def named(ob, outfit, part, block=None):
    ob.name = ob.data.name = f"PART_{outfit}_{part}"
    ob["block"] = block or outfit
    ob["outfit"] = outfit
    return ob


def assign_action(arm, act):
    arm.animation_data_create()
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def pose_at(arm, action, frame):
    assign_action(arm, bpy.data.actions[action] if action else None)
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()


def fill_eye_sockets(ob, eyes):
    """(extras_kit.py) every head vertex with the eyeball in front of it goes onto the eyeball's
    front surface: a smooth eye surface that takes the painted eye in the bake."""
    from mathutils.bvhtree import BVHTree
    ebvh = BVHTree.FromObject(eyes, bpy.context.evaluated_depsgraph_get())
    n = 0
    for v in ob.data.vertices:
        hit = ebvh.ray_cast(v.co + Vector((0, 0.0002, 0)), Vector((0, -1, 0)), 0.03)
        if hit[0] is not None:
            v.co = hit[0] + Vector((0, -0.0004, 0))
            n += 1
    ob.data.update()
    print("EYES socket verts moved", n)


# ---------------------------------------------------------------------------------------------
# clips: Idle + Talk with both arms free, IdleBasket with the left forearm carrying
# ---------------------------------------------------------------------------------------------
def build_clips_w(arm):
    src = {k: bpy.data.actions[k] for k in KEEP_CLIPS}
    src[SIT_SRC].use_fake_user = True          # untouched here; the bake builds `Sit` from it
    for a in arm.pose.bones:
        a.rotation_mode = "QUATERNION"
    for sname, dname, frames in (("Idle_Talking_Loop", "Talk", 72), ("Walk_Formal_Loop", "Walk", 32)):
        a = src[sname]
        a.name = dname
        a.use_fake_user = True
        f0, f1 = a.frame_range
        k = frames / (f1 - f0)
        if abs(k - 1.0) > 1e-6:
            for fc in iter_fcurves(a):
                for kp in fc.keyframe_points:
                    for attr in ("co", "handle_left", "handle_right"):
                        v = getattr(kp, attr); v.x = f0 + (v.x - f0) * k
        a.use_frame_range = True
        a.frame_start, a.frame_end = f0, f0 + frames
    a = src["Idle_Loop"]
    a.name = "Idle_Loop_src"
    L = a.frame_range[1] - a.frame_range[0]
    slow = 1.2
    total = int(round(2 * L * slow))
    idle = new_action_like("Idle", arm)
    frames = []
    for f in range(0, total + 1):
        t = (f / slow) % L
        if f == total:
            t = 0.0
        pose = sample_action(a, arm, t)
        u = (f - total * 0.5) / (total * 0.5)
        if 0.0 <= u <= 1.0:            # glance to her right and back
            w = math.sin(math.pi * u) ** 2
            for bone, ang in (("neck_01", -0.09), ("Head", -0.13), ("spine_03", -0.03)):
                if bone in pose and "rotation_quaternion" in pose[bone]:
                    q = pose[bone]["rotation_quaternion"]
                    qb = Quaternion((q.get(0, 1), q.get(1, 0), q.get(2, 0), q.get(3, 0)))
                    rest = arm.data.bones[bone].matrix_local.to_3x3()
                    ax = (rest.inverted() @ Vector((0, 0, 1))).normalized()
                    qn = qb @ Quaternion(ax, ang * w)
                    pose[bone]["rotation_quaternion"] = {0: qn.w, 1: qn.x, 2: qn.y, 3: qn.z}
        frames.append((f, pose))
    write_pose_keys(arm, idle, frames)
    idle.use_frame_range = True
    idle.frame_start, idle.frame_end = 0, total
    relax_fingers(arm)
    calm_arm(arm, "Talk", "Idle_Loop_src", k=0.35, side="r")
    calm_arm(arm, "Talk", "Idle_Loop_src", k=1.0, side="l")      # bag hand stays down
    bpy.data.actions.remove(a)
    for name, gaze in (("Idle", 1.0), ("Talk", 0.6)):
        straighten_spine(arm, name)
        adjust_stance_and_gaze(arm, name, ankle_sep=ANKLE_SEP, gaze_amount=gaze, toe_out_target=TOE_OUT)
        adjust_stagger(arm, name, STAGGER)
    ib = bpy.data.actions["Idle"].copy()
    ib.name = "IdleBasket"
    ib.use_fake_user = True
    rel = carry_rotations(arm)
    apply_carry(arm, "IdleBasket", rel)
    hold_fingers(src="Idle", dst=("Talk",), side="l")      # the handbag hand keeps its grip
    # round 2: the Walk is kept (it used to be removed here); the older clips are not touched
    hold_fingers(src="Idle", dst=("Walk",), side="l")
    if WALK_ARM_CALM > 0:
        calm_arm(arm, "Walk", "Idle", k=WALK_ARM_CALM, side="l")
    soften_knee(bpy.data.actions["Walk"], *WALK_KNEE)
    close_loop(bpy.data.actions["Walk"])
    for n in ("Idle", "Talk", "IdleBasket", "Walk"):
        bpy.data.actions[n].use_fake_user = True
    setup_tracks_w(arm)


def setup_tracks_w(arm, names=("Idle", "Talk", "IdleBasket", "Walk")):
    arm.animation_data_create()
    for tr in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(tr)
    for name in names:
        act = bpy.data.actions[name]
        tr = arm.animation_data.nla_tracks.new()
        tr.name = name
        st = tr.strips.new(name, int(act.frame_range[0]), act)
        st.name = name
        tr.mute = True
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)


# ---------------------------------------------------------------------------------------------
# hair pieces + hats (low poly)
# ---------------------------------------------------------------------------------------------
def build_bun(c, mat="HAIR"):
    mb = MB("bun")
    cz, cy = 1.497, 0.046
    rx, ry, rz = 0.037, 0.024, 0.027
    R, C = 4, 8
    rows = []
    for th in np.linspace(0.25, math.pi - 0.25, R):
        rows.append([Vector((rx * math.sin(th) * math.cos(f), cy + ry * math.sin(th) * math.sin(f) + 0.004 * math.sin(th),
                             cz + rz * math.cos(th))) for f in np.linspace(0, TAU, C, endpoint=False)])
    b0 = mb.grid(rows, mat, closed=True)
    mb.fan(list(range(b0, b0 + C)), Vector((0, cy, cz + rz)), mat, flip=True)
    mb.fan(list(range(b0 + (R - 1) * C, b0 + R * C)), Vector((0, cy, cz - rz)), mat)
    return mb.build(c, orient=lambda p: (0.0, cy, cz))


def build_hair_volume(c, body, shell, band_fn=None, mat="HAIR", K=18):
    """The shopper's low hair band under the hat brim (lofted round the head), low poly;
    band_fn = the hat's band height by azimuth (default: the wide-brimmed hat)."""
    from mathutils.bvhtree import BVHTree
    band_fn = band_fn or hat_band_z
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(body, dg), BVHTree.FromObject(shell, dg)]
    ax_y = HAT["axis_y"]
    phis = np.linspace(0, TAU, K, endpoint=False)
    us = [0.0, 0.45, 0.85, 1.0]

    def surf_r(p, z):
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        o = Vector((0.0, ax_y, z))
        best = None
        for t in trees:
            h = t.ray_cast(o + d * 0.25, -d, 0.25)
            if h[0] is not None:
                r = (h[0] - o).length
                best = r if best is None else max(best, r)
        return best if best is not None else 0.08
    zb = np.array([lin(HAIR_LOW, abs(math.degrees(((p + math.pi) % TAU) - math.pi))) for p in phis])
    zt = np.array([max(band_fn(p) + 0.012, zb[k] + 0.008) for k, p in enumerate(phis)])
    rows_z = [[zt[k] + (zb[k] - zt[k]) * u for k in range(K)] for u in us]
    RS = np.array([[surf_r(phis[k], rows_z[j][k]) for k in range(K)] for j in range(len(us))])
    RSs = RS.copy()
    for _ in range(3):
        RSs = 0.25 * np.roll(RSs, 1, 1) + 0.5 * RSs + 0.25 * np.roll(RSs, -1, 1)
        RSs[1:-1] = 0.25 * RSs[:-2] + 0.5 * RSs[1:-1] + 0.25 * RSs[2:]
        RSs = np.maximum(RSs, RS)
    full = np.array([lin(HAIR_FULL, abs(math.degrees(((p + math.pi) % TAU) - math.pi))) for p in phis])
    mb = MB("hairvol")
    rows = []
    for j, u in enumerate(us):
        puff = 0.8 + 0.35 * math.sin(math.pi * min(1.0, u / 0.85))
        if u >= 1.0:
            puff = 0.75
        rows.append([Vector((0.0, ax_y, rows_z[j][k])) + Vector((math.sin(phis[k]), -math.cos(phis[k]), 0.0))
                     * (RSs[j, k] + full[k] * puff) for k in range(K)])
    tuck = []
    for k in range(K):
        z = zb[k] + 0.004
        tuck.append(Vector((0.0, ax_y, z)) + Vector((math.sin(phis[k]), -math.cos(phis[k]), 0.0))
                    * (surf_r(phis[k], z) + 0.0005))
    rows.append(tuck)
    mb.grid(rows, mat, closed=True)
    return mb.build(c, orient=lambda q: (0.0, ax_y, q.z))


def build_hat(c, hair, head, *extra, straw="STRAW", ribbon="RIBBON", K=16):
    """X6: the shopper's wide-brimmed straw hat at low resolution (ribbon band, flat bow at her
    left side-back). Rigid on Head."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(o, dg) for o in (hair, head) + extra]
    phis = np.linspace(0, TAU, K, endpoint=False)
    ax_y = HAT["axis_y"]
    rr = []
    for p in phis:
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        best = 0.0
        for zz, k_ in ((hat_band_z(p), 1.0), (hat_band_z(p) + 0.03, 0.98), (hat_band_z(p) + 0.06, 0.96)):
            o = Vector((0.0, ax_y, zz))
            for t in trees:
                h = t.ray_cast(o + d * 0.2, -d, 0.2)
                if h[0] is not None:
                    best = max(best, (h[0] - o).length * k_)
        rr.append(best + 0.006)
    rr = np.array(rr)
    rr = np.maximum(rr, 0.25 * np.roll(rr, 1) + 0.5 * rr + 0.25 * np.roll(rr, -1))
    mb = MB("hat")
    dfac = lambda p: 0.55 + 0.45 * abs(math.cos(p))

    def ring(scale, dz, extra=0.0, droop=0.0):
        out = []
        for k, p in enumerate(phis):
            d = Vector((math.sin(p), -math.cos(p), 0.0))
            out.append(Vector((0.0, ax_y, hat_band_z(p) + dz - droop * dfac(p))) + d * (rr[k] * scale + extra))
        return out
    H = HAT["crown_h"]
    crown = [ring(1.0, 0.0), ring(1.04, 0.04), ring(0.96, 0.078), ring(0.62, H - 0.003), ring(0.28, H)]
    b0 = mb.grid(crown, straw, closed=True)
    mb.fan(list(range(b0 + 4 * K, b0 + 5 * K)), Vector((0.0, ax_y, HAT["z_band"] + H + 0.004)), straw)
    W = HAT["brim"]
    dr = lambda e: lin(BRIM_DROOP, e)
    brim = [ring(1.0, 0.0, 0.002), ring(1.0, -0.002, 0.060, dr(0.060)), ring(1.0, -0.001, W, dr(W)),
            ring(1.0, -0.0035, W + 0.0025, dr(W)), ring(1.0, -0.006, 0.060, dr(0.060)), ring(1.0, -0.005, 0.002)]
    mb.grid(brim, straw, closed=True)
    mb.grid([ring(1.0, 0.003, 0.0045), ring(1.03, 0.031, 0.0045)], ribbon, closed=True)
    p0 = math.radians(115)
    d = Vector((math.sin(p0), -math.cos(p0), 0.0))
    tan = Vector((0, 0, 1)).cross(d).normalized()
    k0 = int(round(p0 / TAU * K)) % K
    ctr = Vector((0.0, ax_y, hat_band_z(p0) + 0.017)) + d * (rr[k0] * 1.02 + 0.007)
    for sgn in (1, -1):
        path = []
        for th in np.linspace(0.0, TAU, 6):
            a = 0.030 * (1 - math.cos(th)) / 2
            path.append(ctr + d * (0.004 * abs(math.sin(th)) + 0.002) + tan * sgn * (0.008 + a)
                        + Vector((0, 0, 0.004 * math.sin(th))))
        mb.grid([[p + Vector((0, 0, s_ * 0.012)) for s_ in (-1, 1)] for p in path], ribbon)

    def orient(c_):
        p = hat_phi(c_)
        k = int(round((p % TAU) / TAU * K)) % K
        rel = math.hypot(c_.x, c_.y - ax_y) - rr[k]
        if rel > 0.012 and c_.z < hat_band_z(p) + 0.004:
            return (c_.x, c_.y, hat_band_z(p) - 0.0035 - lin(BRIM_DROOP, rel) * dfac(p))
        return (0.0, ax_y, min(c_.z, HAT["z_band"] + H - 0.03))
    ob = mb.build(c, orient=orient)
    print("HAT band radius", round(float(rr.min()), 3), round(float(rr.max()), 3), "tris", tri_count(ob))
    return ob


CLOCHE = {}          # set from the measured head in build_all (band heights by azimuth)


def cloche_band(p):
    pf = abs(((p + math.pi) % TAU) - math.pi)
    return lin(CLOCHE["band"], pf)


def build_cloche(objs, straw="STRAW_LIGHT", ribbon="RIBBON_BROWN", K=16):
    """X7: light straw cloche: a deep bell crown pulled down to the brows, a narrow brim turned
    down, a brown band. Lathe round a vertical axis; radius per row = the outermost hair / head
    surface at that height (+ ease), never narrower than the row above. Rigid on Head."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(o, dg) for o in objs]
    ax_y = CLOCHE["axis_y"]
    top = CLOCHE["top"]
    phis = np.linspace(0, TAU, K, endpoint=False)

    def ray_r(p, z):
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        o = Vector((0.0, ax_y, z))
        best = 0.0
        for t in trees:
            h = t.ray_cast(o + d * 0.25, -d, 0.25)
            if h[0] is not None:
                best = max(best, (h[0] - o).length)
        return best
    # crown rows: u = height share from the band (0) to the top (1); radius = an elliptical dome
    # on the band radius (smooth bell), never inside the hair / head (+ ease)
    us = [0.0, 0.42, 0.70, 0.90]
    R = np.zeros((len(us), K))
    Z = np.zeros((len(us), K))
    for k, p in enumerate(phis):
        zb = cloche_band(p)
        for j, u in enumerate(us):
            z = zb + (top - zb) * u
            Z[j, k] = z
            R[j, k] = max(ray_r(p, z + dz) for dz in (-0.006, 0.0, 0.006)) + 0.008
    for _ in range(2):
        R = np.maximum(R, 0.25 * np.roll(R, 1, 1) + 0.5 * R + 0.25 * np.roll(R, -1, 1))
    R0 = 0.5 * (R[0] + np.roll(R[0][::-1], 1))           # left-right symmetric band
    R0 = np.maximum(R0, R[0])
    R[0] = R0
    for j in range(1, len(us)):
        R[j] = np.maximum(R[j], (R0 + 0.002) * math.sqrt(1.0 - us[j] ** 2))
    mb = MB("hat")
    d = [Vector((math.sin(p), -math.cos(p), 0.0)) for p in phis]
    P = lambda k, r, z: Vector((0.0, ax_y, z)) + d[k] * r
    pf = [abs(((p + math.pi) % TAU) - math.pi) for p in phis]
    bw = [0.026 - 0.010 * (pf[k] / math.pi) for k in range(K)]          # brim wider at the front
    rows = [[P(k, R[0, k] - 0.003, Z[0, k] + 0.004) for k in range(K)],                       # under-brim, inside
            [P(k, R[0, k] + bw[k], Z[0, k] - 0.020 + 0.006 * pf[k] / math.pi) for k in range(K)],  # brim edge
            [P(k, R[0, k] + 0.003, Z[0, k] + 0.004) for k in range(K)],                       # brim root, top
            [P(k, R[0, k] + 0.002, Z[0, k] + 0.010) for k in range(K)]]                       # band bottom
    rows_b = [[P(k, R[0, k] + 0.002, Z[0, k] + 0.026) for k in range(K)]]                     # band top
    rows_c = [[P(k, R[j, k], Z[j, k]) for k in range(K)] for j in range(1, len(us))]
    b0 = mb.grid(rows, straw, closed=True)
    mb.grid([rows[-1]] + rows_b, ribbon, closed=True)
    b2 = mb.grid(rows_b + rows_c, straw, closed=True)
    n_last = len(rows_c)
    mb.fan(list(range(b2 + n_last * K, b2 + (n_last + 1) * K)), Vector((0.0, ax_y, top + 0.006)), straw)

    def orient(c_):
        p = math.atan2(c_.x, -(c_.y - ax_y))
        k = int(round((p % TAU) / TAU * K)) % K
        zb = cloche_band(p)
        r = math.hypot(c_.x, c_.y - ax_y)
        if c_.z < zb + 0.006 and r > R[0, k] - 0.004:       # brim wedge: inside = its mid-line
            t = min(1.0, max(0.0, (r - R[0, k]) / bw[k]))
            return (c_.x, c_.y, zb + 0.004 - 0.024 * t)
        return (0.0, ax_y, min(c_.z, top - 0.04))
    ob = mb.build(bpy.data.collections[COLL], orient=orient)
    print("CLOCHE radius", round(float(R.min()), 3), round(float(R.max()), 3), "tris", tri_count(ob))
    return ob


# ---------------------------------------------------------------------------------------------
# props: wicker market basket (X6, on the left forearm in IdleBasket) + handbag (X7, left hand)
# ---------------------------------------------------------------------------------------------
def build_basket_w(c, arm):
    """The shopper's basket at about 220 tris: built where it hangs in IdleBasket frame 0, stored
    in the left forearm's rest frame (rigid on lowerarm_l)."""
    pose_at(arm, "IdleBasket", 0)
    P = arm.pose.bones
    Mp = arm.matrix_world @ P["lowerarm_l"].matrix
    Mr = arm.matrix_world @ arm.data.bones["lowerarm_l"].matrix_local
    a = (Mp.to_3x3() @ Vector((0, 1, 0))).normalized()
    e = Mp.translation.copy()
    h = e + a * BASKET["along"]
    up = Vector((0, 0, 1))
    perp = a.cross(up); perp.z = 0; perp.normalize()
    if perp.x < 0:
        perp = -perp
    L = (perp * math.cos(BASKET["yaw"]) + Vector((0, 1, 0)) * math.sin(BASKET["yaw"])).normalized()
    Wd = up.cross(L).normalized()
    z_top = h.z + BASKET["sleeve_r"] + 0.006
    z_rim = z_top - BASKET["handle_h"]
    z_bot = z_rim - BASKET["depth"]
    ctr = Vector((h.x, h.y, 0.0))
    mb = MB("basket")
    N = 12

    def oval(hl, hw, z, n=N, pw=3.0):
        pts = []
        for k in range(n):
            th = TAU * k / n + TAU / (2 * n)
            cx, sx = math.cos(th), math.sin(th)
            x = hl * math.copysign(abs(cx) ** (2 / pw), cx)
            y = hw * math.copysign(abs(sx) ** (2 / pw), sx)
            pts.append(ctr + L * x + Wd * y + Vector((0, 0, z)))
        return pts
    hl, hw = BASKET["half_l"], BASKET["half_w"]
    outer = [oval(hl * 0.86, hw * 0.84, z_bot), oval(hl * 0.96, hw * 0.95, z_rim - 0.035),
             oval(hl + 0.006, hw + 0.006, z_rim + 0.002), oval(hl - 0.007, hw - 0.007, z_rim + 0.008),
             oval(hl - 0.008, hw - 0.008, z_rim - 0.006)]
    b0 = mb.grid(outer, "WICKER", closed=True)
    mb.fan(list(range(b0, b0 + N)), ctr + Vector((0, 0, z_bot)), "WICKER", flip=True)
    cov = [oval((hl - 0.008) * t, (hw - 0.008) * t, z_rim + dz) for t, dz in ((0.93, -0.004), (0.55, 0.020))]
    bc = mb.grid(cov, "CLOTH", closed=True)
    mb.fan(list(range(bc + N, bc + 2 * N)), ctr + Vector((0, 0, z_rim + 0.026)), "CLOTH")
    path = []
    for k in range(8):
        th = math.pi * k / 7
        x = -(hl - 0.012) * math.cos(th)
        zz = z_rim - 0.012 + (z_top - z_rim + 0.012) * math.sin(th) ** 0.75
        path.append(ctr + L * x + Vector((0, 0, zz)))
    rows = []
    for k, p in enumerate(path):
        t = (path[min(k + 1, 7)] - path[max(k - 1, 0)]).normalized()
        nb = t.cross(Wd).normalized()
        rows.append([p + Wd * sw * 0.011 + nb * sn * 0.0045 for sw, sn in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    mb.grid(rows, "WICKER", closed=True)
    ob = mb.build(c, orient=lambda p: (ctr.x, ctr.y, (z_bot + z_rim) * 0.5) if p.z < z_rim + 0.012
                  else (ctr.x, ctr.y, z_rim - 0.03))
    ob.data.transform(Mr @ Mp.inverted())
    ob.data.update()
    assign_action(arm, None)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    print("BASKET hook", tuple(round(x, 3) for x in h), "rim z", round(z_rim, 3), "bottom z", round(z_bot, 3),
          "tris", tri_count(ob))
    return ob


BAG = dict(w=0.165, h=0.125, t=0.045, drop=0.035, grip=0.070)


def handbag_world(arm, out_off):
    """Bag vertices (world, Idle frame 0): a small soft leather bag hanging straight down from
    her left fingers on a short handle, pushed `out_off` m away from her side."""
    pose_at(arm, "Idle", 0)
    P = arm.pose.bones
    Mp = arm.matrix_world @ P["hand_l"].matrix
    fdir = (Mp.to_3x3() @ Vector((0, 1, 0))).normalized()
    grip = Mp.translation + fdir * BAG["grip"]
    out = Vector((1.0, 0.0, 0.0))                      # her left = +x
    wid = Vector((0.0, 1.0, 0.0))
    top_z = grip.z - BAG["drop"]
    c0 = Vector((grip.x, grip.y, 0.0)) + out * out_off
    v = []
    for z, sw, st in ((top_z - BAG["h"], 0.92, 0.80), (top_z - 0.45 * BAG["h"], 1.0, 1.0), (top_z, 0.78, 0.55)):
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            v.append(c0 + wid * (sy * BAG["w"] / 2 * sw) + out * (sx * BAG["t"] / 2 * st) + Vector((0, 0, z)))
    # handle: an arch from the top corners up to the grip
    hp = []
    for k in range(5):
        th = math.pi * k / 4
        yv = -math.cos(th) * BAG["w"] * 0.30
        zv = top_z + (grip.z + 0.006 - top_z) * math.sin(th)
        hp.append(Vector((grip.x, grip.y, 0.0)) + out * out_off * (0.2 + 0.8 * (1 - math.sin(th)))
                  + wid * yv + Vector((0, 0, zv)))
    return v, hp, Mp


def build_handbag(c, arm, skirt):
    """Choose the smallest outward offset that keeps the bag clear of the skirt in every sampled
    Idle / Talk frame (bag rigid on hand_l), then build it in the hand's rest frame."""
    from mathutils.bvhtree import BVHTree
    Mr = arm.matrix_world @ arm.data.bones["hand_l"].matrix_local
    best = None
    for off in [0.0 + 0.005 * i for i in range(14)]:
        v, hp, Mp0 = handbag_world(arm, off)
        loc = [Mr @ Mp0.inverted() @ q for q in v + hp]          # hand rest frame -> world rest
        bad = 0
        for act in ("Idle", "Talk"):
            a = bpy.data.actions[act]
            for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, 6):
                pose_at(arm, act, f)
                Mf = arm.matrix_world @ arm.pose.bones["hand_l"].matrix
                S, SF = _eval_world(skirt)
                bt = BVHTree.FromPolygons([Vector(s) for s in S], SF)
                for q in loc:
                    w = Mf @ Mr.inverted() @ q
                    l_, n_, i_, d_ = bt.find_nearest(w)
                    if l_ is not None and (w - l_).dot(n_) < 0.004 and d_ < 0.10:
                        bad += 1
        print("BAG offset", round(off, 3), "verts in / near the skirt", bad)
        if bad == 0:
            best = off
            break
    if best is None:
        best = off
    v, hp, Mp0 = handbag_world(arm, best)
    mb = MB("bag")
    rows = [v[0:4], v[4:8], v[8:12]]
    b0 = mb.grid(rows, "BAG", closed=True)
    mb.poly([v[3], v[2], v[1], v[0]], "BAG")
    mb.poly([v[8], v[9], v[10], v[11]], "BAG_FRAME")
    hr = []
    for k, p in enumerate(hp):
        hr.append([p + Vector((0.004, 0, 0)), p + Vector((-0.002, 0, 0.0035)), p + Vector((-0.002, 0, -0.0035))])
    mb.grid(hr, "BAG_FRAME", closed=True)
    cc = sum((q for q in v), Vector()) / len(v)
    ob = mb.build(c, orient=lambda p: tuple(cc) if p.z < v[8].z - 0.002 else (p.x, p.y, p.z - 0.01))
    ob.data.transform(Mr @ Mp0.inverted())
    ob.data.update()
    assign_action(arm, None)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    print("BAG offset", round(best, 3), "tris", tri_count(ob))
    return ob


def rigid_weights(ob, arm, bone):
    transfer_weights(ob, None, arm, rigid=bone)
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()


def donor_weights(ob, donor, arm, smooth=0):
    transfer_weights(ob, donor, arm)
    finish_weights(ob, smooth=smooth)
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()


def copy_part(ob, outfit, part, block=None):
    n = ob.copy(); n.data = ob.data.copy()
    for c in ob.users_collection:
        c.objects.link(n)
    return named(n, outfit, part, block)


def trim_hair(ob, band_fn, keep_above=0.012):
    bm_ = bmesh.new(); bm_.from_mesh(ob.data)
    kill = [f for f in bm_.faces if all(v.co.z > band_fn(hat_phi(v.co)) + keep_above for v in f.verts)]
    bmesh.ops.delete(bm_, geom=kill, context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    bm_.to_mesh(ob.data); bm_.free()


def walk_bag_check(arm, bag, skirt, hands, step=2):
    """Round 2: over the Walk loop, handbag vertices inside the skirt shell (count, depth) and how
    far the bag swings fore / aft."""
    from mathutils.bvhtree import BVHTree
    a = bpy.data.actions["Walk"]
    worst = (0, 0.0)
    ys = []
    for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, step):
        pose_at(arm, "Walk", f)
        S, SF = _eval_world(skirt)
        tr = BVHTree.FromPolygons([Vector(v) for v in S], SF)
        Bc, _ = _eval_world(bag)
        bad = 0; dm = 0.0
        for v in Bc:
            loc, n, idx, d = tr.find_nearest(Vector(v))
            if loc is not None and (Vector(v) - loc).dot(n) < 0 and d < 0.08:
                bad += 1; dm = max(dm, d)
        worst = max(worst, (bad, round(dm * 1000, 1)))
        ys.append(float(np.mean([v[1] for v in Bc])))
    pose_at(arm, None, 0)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    print("WALKCHECK handbag in skirt (verts, mm)", worst, "bag swing y", round(min(ys), 3), round(max(ys), 3))
    return worst


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------
def build_all():
    new_file()
    with win_ctx():
        arm = stage_rig_s()
        if arm.animation_data:
            arm.animation_data.action = None
        src = stage_human_s(arm)
        build_clips_w(arm)
        main = bpy.data.collections[COLL]
        G = GarmentsS(src["Body"], arm)
        bl = G.build_blouse(main)
        parts = dict(blouse=bl, collar=None, sleeves=G.build_sleeves(main, bl),
                     skirt=G.build_skirt(main), sash=G.build_sash(main), shoes=G.build_shoes(main))
        parts["capfill"] = G.capfill
        parts["collar"] = G.build_collar(main, parts["blouse"])
        sk = stage_skin_s(src, G)
        for k in ("hair", "head", "hands", "legs", "bun", "hat", "hairvol"):
            parts[k] = sk[k]
        eyes = sk["eyes"]                      # bake source only (painted eyes)
        eyes.name = eyes.data.name = "HI_eyes"
        move_to(eyes, bpy.data.collections[WORK])
        eyes.hide_set(True)
        parts["basket"] = build_basket_w(main, arm)
        stage_weights_s(parts, src["Body"], arm)
        src["Body"].hide_set(True)
        src["Body"].hide_render = True
        tuck_caps()
        res = shopper_check(("Idle", "Talk", "IdleBasket"), step=6, verbose=False)
        worst = {}
        for (act, f), r in res.items():
            for k, v in r.items():
                val = v[0] if isinstance(v, tuple) else v
                if k.startswith("basket") and act != "IdleBasket":
                    continue
                worst[(act, k)] = max(worst.get((act, k), 0), val)
        print("CHECK worst", {f"{a}:{k}": v for (a, k), v in worst.items()})
        # ---------------- outfit X6 `basket` (the base parts, recoloured)
        o = "basket"
        for k, ob in parts.items():
            named(ob, o, k, "skin_woman" if k in ("head", "hands") else ("props" if k == "basket" else o))
        for k in ("blouse", "sleeves", "capfill", "skirt"):
            remap(parts[k], {"BLOUSE": "NAVY", "SKIRT": "NAVY", "BUTTON": "BTN_DARK"})
        remap(parts["sash"], {"SASH": "NAVY_SASH"})
        remap(parts["skirt"], {"SASH": "NAVY_SASH"})
        remap(parts["legs"], {"STOCKING": "STOCK_BLACK"})
        remap(parts["shoes"], {"SHOE": "SHOE_BLACK"})
        remap(parts["hat"], {"STRAW": "STRAW_DARK", "RIBBON": "RIBBON_BLACK"})
        for k in ("hair", "hairvol", "bun"):
            remap(parts[k], {"HAIR": "HAIR_GREY"})
        # ---------------- outfit X7 `shirtwaist`
        o = "shirtwaist"
        sw = {}
        for k in CLOTHES:
            sw[k] = copy_part(parts[k], o, k)
        for k in ("blouse", "sleeves", "capfill", "skirt"):
            remap(sw[k], {"NAVY": "BLOUSE", "BTN_DARK": "BUTTON"})
        remap(sw["skirt"], {"NAVY": "SKIRT_TAN", "BLOUSE": "SKIRT_TAN", "NAVY_SASH": "SASH_BROWN"})
        remap(sw["sash"], {"NAVY_SASH": "SASH_BROWN"})
        remap(sw["legs"], {"STOCK_BLACK": "STOCK_TAN"})
        remap(sw["shoes"], {"SHOE_BLACK": "SHOE"})
        # the cloche: band from just above the brows round to above the bun
        lm_top = max(v.co.z for v in src["Body"].data.vertices)
        ez = float(np.mean([v.co.z for v in eyes.data.vertices]))
        CLOCHE.update(axis_y=HAT["axis_y"], top=lm_top + 0.010,
                      band=[(0.0, ez + 0.037), (math.radians(60), ez + 0.032), (math.radians(100), ez + 0.030),
                            (math.radians(150), ez + 0.032), (math.pi, ez + 0.032)])    # above ears + bun
        print("CLOCHE band", [(round(math.degrees(a)), round(z, 3)) for a, z in CLOCHE["band"]], "top", round(lm_top, 3))
        hair2 = copy_part(parts["hair"], o, "hair")
        trim_hair(hair2, cloche_band, 0.014)
        remap(hair2, {"HAIR_GREY": "HAIR_DARK"})
        sw["hair"] = hair2
        vol = build_hair_volume(main, src["Body"], hair2, band_fn=cloche_band, mat="HAIR_DARK")
        sw["hairvol"] = named(vol, o, "hairvol")
        donor_weights(vol, src["Body"], arm)
        bun2 = copy_part(parts["bun"], o, "bun")
        remap(bun2, {"HAIR_GREY": "HAIR_DARK"})
        sw["bun"] = bun2
        hat2 = build_cloche([hair2, vol, parts["head"], bun2, src["Body"]])
        sw["hat"] = named(hat2, o, "hat")
        rigid_weights(hat2, arm, "Head")
        bag = build_handbag(main, arm, sw["skirt"])
        sw["bag"] = named(bag, o, "bag")
        rigid_weights(bag, arm, "hand_l")
        for ob in sw.values():
            if ob.parent != arm:
                ob.parent = arm
                ob.matrix_parent_inverse = arm.matrix_world.inverted()
        # ---------------- round 2: the walking skirt, LAST (the handbag above is fitted against the
        # standing skirt, and every earlier check ran as before, so nothing else of the two live
        # outfits moves); both outfits' skirts, then the checks on the finished parts
        for sk_ in (parts["skirt"], sw["skirt"]):
            set_weights(sk_, skirt_weights_walk)
            finish_weights(sk_, smooth=SKIRT_WALK["smooth"])
        walk_skirt_check(arm, parts["skirt"], parts["hands"], ("Idle", "Talk", "IdleBasket", "Walk"),
                         basket=parts["basket"])
        walk_bag_check(arm, bag, sw["skirt"], parts["hands"])
        walk_report(arm)          # here, not earlier: it resets the pose, and the cloche / hair are fitted on the posed head
        # ---------------- totals (head + hands are copied into `shirtwaist` by the bake)
        sk_tris = tri_count(parts["head"]) + tri_count(parts["hands"])
        for name, P_ in (("basket", parts), ("shirtwaist", sw)):
            tot = 0
            for k, ob in P_.items():
                t = tri_count(ob); tot += t
                print("PART", name, k, t)
            if name == "shirtwaist":
                tot += sk_tris
            print("OUTFIT", name, "TOTAL TRIS", tot)
        setup_tracks_w(arm)
        for ob in bpy.data.collections[WORK].objects:
            ob.hide_set(True)
        bpy.ops.wm.save_mainfile()
    return parts, sw


if not globals().get("EXTRAS_WOMAN_LIB_ONLY"):
    PARTS, PARTS_SW = build_all()
