"""
Background extras - the BOY body kit (batch 4: `knickers` X5, `shoeshine` X8).

Run inside Blender (MPFB 2.0.18 extension enabled, MakeHuman CC0 system-asset pack loaded):
    exec(open(r"<project>/tools/blender/extras_kit_boy.py").read())
then extras_kit_boy_bake.py and extras_kit_boy_preview.py.

The man kit (tools/blender/extras_kit.py) is loaded as a library (EXTRAS_LIB_ONLY): same UAL rig
(65 bones, names unchanged), same low-poly garment helpers. What makes the boy:
  * MakeHuman CC0 young male with the grocer's-boy macros (age 0.36, slim, height slider tuned to
    ~1.71 m so every garment height of the man kit still fits) and young-face targets (round head,
    small upturned nose, fuller cheeks, small chin). Head + neck, hands + forearms, hair as the man.
  * Clothes built on that adult-sized frame, then EVERYTHING (rig joints, all meshes, the
    high-res bake sources) is WARPED to a 12-13 year old's proportions: body scaled S_B (height) and
    a little narrower (SLIM), the head by HEAD_S about the skull base (blend by the MakeHuman Head
    weights), so the head is relatively bigger (~6.9 heads tall) and the top of the head is 1.48 m.
    Rotation keys play unchanged; location keys are scaled by S_B; every clip is then levelled so
    its lowest point is on the ground.
      knickers (X5, about 12): white shirt (closed; braces painted in the bake), sleeves rolled,
        dark knickerbockers banded below the knee, long dark stockings, black boots, light grey
        newsboy cap (full crown, button).
      shoeshine (X8, about 13): grey work shirt, sleeves rolled, open dark waistcoat, braces, dark
        knickerbockers, stockings, scuffed boots, darker grey flat cap, a rag over his left
        shoulder; his wooden shoeshine box (he sits on it, foot-rest at its left end) and a brush
        in his right hand. Box weighted 100 % to `root`, brush to hand_r.
  * Clips (24 fps): Idle (the man kit's), Kneel (UAL Fixing_Kneeling frames 26..94 - the kneeling
    hold - as a loop: the last 14 source frames cross-faded into the start, legs + pelvis frozen in
    one pose (right knee and left foot exactly planted), spine raised 12 deg so the hands work at
    about crate-top height, arms / spine / head sort on; 72 frames =
    3.0 s), Sit (extras_kit.build_sit: UAL Sitting_Idle_Loop x2 slowed 1.2 = 4.0 s).
  * Round 2 (street crowd, 2026-12-01): clips Walk (UAL Walk_Loop, 32 frames = 1.333 s, in place,
    fingers relaxed, seam closed) and Crouch (UAL Crouch_Idle_Loop resampled to 72 frames = 3.0 s:
    two boys at marbles), both levelled like the other clips. The prop-less variant `shirtboy`,
    the far meshes `_lo` and the tint mask are made in the bake.
  Every part carries ob["block"] (skin_boy | knickers | shoeshine | boyprops) and ob["outfit"].

Blender: Z up, metres, front faces -Y, origin on the ground between the feet.
File: assets/models/source/extras-kit-boy.blend (own file).
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix, Quaternion

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False

# ---------------------------------------------------------------------------------------------
# overrides
# ---------------------------------------------------------------------------------------------
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit-boy.blend")
COLL = "Extras_Boy"
WORK = "Extras_Boy_Work"
RIG_NAME = "ExtrasBoy_Rig"
KEEP_CLIPS = dict(KEEP_CLIPS, Fixing_Kneeling="Kneel", Walk_Loop="Walk", Crouch_Idle_Loop="Crouch")
MACRO = dict(gender=1.0, age=0.36, muscle=0.45, weight=0.42, proportions=0.6, height=0.627)
MH_TARGETS = os.path.join(os.environ["APPDATA"], r"Blender Foundation\Blender\5.2\extensions"
                          r"\user_default\mpfb\data\targets")
FACE_TARGETS = [
    (r"head\head-round.target.gz", 0.40),
    (r"nose\nose-point-up.target.gz", 0.40),
    (r"nose\nose-scale-vert-decr.target.gz", 0.35),
    (r"nose\nose-volume-decr.target.gz", 0.25),
    (r"chin\chin-width-decr.target.gz", 0.25),
    (r"cheek\l-cheek-volume-incr.target.gz", 0.35),
    (r"cheek\r-cheek-volume-incr.target.gz", 0.35),
    (r"mouth\mouth-angles-up.target.gz", 0.20),
]
PART_X = 0.022
MATS = MATS + ["SHIRT_BOY", "SHIRT_GREY", "KNICKERS", "STOCK_DARK", "BOOT_SCUFF", "TWEED_GREY",
               "TWEED_DARK", "RAG", "BOX_WOOD", "BOX_DARK", "BRUSH_WOOD", "BRISTLE"]
OUTFITS = ("knickers", "shoeshine")
FINAL_H = 1.48            # top of the head (bareheaded), m
HEAD_S = 0.92             # head scale relative to the man-sized head
SLIM = 0.95               # x / y of the body relative to its height scale
Z_BAND = 0.44             # knickerbocker band (man-sized frame, ~5 cm below the knee)
LIFT = (("spine_01", -6.0), ("spine_02", -6.0))      # deg about the body x axis (- = back)
LOWER = ("root", "pelvis", "thigh_l", "calf_l", "foot_l", "ball_l", "ball_leaf_l",
         "thigh_r", "calf_r", "foot_r", "ball_r", "ball_leaf_r")


def stage_human():
    """extras_kit.stage_human + the young-face targets (npc_grocer_boy.py)."""
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    work = bpy.data.collections[WORK]
    md = TargetService.get_default_macro_info_dict()
    md.update(MACRO)
    md["race"] = {"asian": 0.0, "caucasian": 1.0, "african": 0.0}
    bm_obj = HumanService.create_human(macro_detail_dict=md)
    for rel, w in FACE_TARGETS:
        p = os.path.join(MH_TARGETS, rel)
        if os.path.exists(p):
            TargetService.load_target(bm_obj, p, weight=w)
        else:
            print("TARGET missing", rel)
    bpy.context.view_layer.update()
    activate(bm_obj)
    rig = HumanService.add_builtin_rig(bm_obj, "game_engine")
    prox = {}
    for kind, rel in PROXIES:
        activate(bm_obj)
        prox[kind] = HumanService.add_mhclo_asset(os.path.join(MH_DATA, rel), bm_obj, asset_type=kind,
                                                  subdiv_levels=0, material_type="NONE")
    bpy.context.view_layer.update()
    D = retarget_deltas(rig, arm_global())
    src = {}
    co = evaluated_coords(bm_obj)
    src["Body"] = bake_copy(bm_obj, lbs(bm_obj, co, D), "SRC_Body", work, keep_group="body")
    for kind, ob in prox.items():
        co = evaluated_coords(ob)
        src[kind] = bake_copy(ob, lbs(ob, co, D), "SRC_" + kind, work)
    for ob in [bm_obj, rig] + list(prox.values()):
        bpy.data.objects.remove(ob, do_unlink=True)
    for o in src.values():
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
    print("HUMAN", {k: len(v.data.vertices) for k, v in src.items()})
    return src


def assign_action(arm, act):
    arm.animation_data_create()
    arm.animation_data.action = act
    if act is not None and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]


def pose_at(arm, action, frame):
    assign_action(arm, bpy.data.actions[action] if action else None)
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()


def reset_pose(arm):
    assign_action(arm, None)
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


# ---------------------------------------------------------------------------------------------
# clip Kneel
# ---------------------------------------------------------------------------------------------
def _q(d):
    return Quaternion((d.get(0, 1.0), d.get(1, 0.0), d.get(2, 0.0), d.get(3, 0.0)))


def blend_pose(pa, pb, w):
    """pa -> pb by w (quaternions slerped, the rest lerped)."""
    out = {}
    for bone in set(pa) | set(pb):
        A, B_ = pa.get(bone, {}), pb.get(bone, {})
        ob_ = out.setdefault(bone, {})
        for prop in set(A) | set(B_):
            a, b = A.get(prop), B_.get(prop)
            if a is None or b is None:
                ob_[prop] = dict(a or b)
                continue
            if prop == "rotation_quaternion":
                qa, qb = _q(a), _q(b)
                if qa.dot(qb) < 0:
                    qb.negate()
                q = qa.slerp(qb, w)
                ob_[prop] = {0: q.w, 1: q.x, 2: q.y, 3: q.z}
            else:
                ob_[prop] = {i: a.get(i, 0.0) * (1 - w) + b.get(i, 0.0) * w for i in set(a) | set(b)}
    return out


def build_kneel(arm, a0=26, a1=94, blend=14, out_n=72, ref=60):
    a = bpy.data.actions["Fixing_Kneeling"]
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    L = a1 - a0 - blend
    lower = sample_action(a, arm, ref)
    frames = []
    for f in range(out_n + 1):
        t = L * f / out_n if f < out_n else 0.0
        pose = sample_action(a, arm, a0 + t)
        if t < blend:
            pose = blend_pose(sample_action(a, arm, a0 + L + t), pose, smooth01(t / blend))
        for b in LOWER:
            if b in lower:
                pose[b] = {k: dict(v) for k, v in lower[b].items()}
        for bone, ang in LIFT:          # sit up a little: hands over the crate top, not the walk
            if bone in pose and "rotation_quaternion" in pose[bone]:
                rest = arm.data.bones[bone].matrix_local.to_3x3()
                ax = (rest.inverted() @ Vector((1, 0, 0))).normalized()
                qn = _q(pose[bone]["rotation_quaternion"]) @ Quaternion(ax, math.radians(ang))
                pose[bone]["rotation_quaternion"] = {0: qn.w, 1: qn.x, 2: qn.y, 3: qn.z}
        frames.append((f, pose))
    kn = new_action_like("Kneel", arm)
    write_pose_keys(arm, kn, frames)
    kn.use_frame_range = True
    kn.frame_start, kn.frame_end = 0, out_n
    kn.use_fake_user = True
    bpy.data.actions.remove(a)
    print("KNEEL clip", out_n, "frames from source", a0, "..", a1, "blend", blend)
    return kn


# ---------------------------------------------------------------------------------------------
# round 2: clips Walk + Crouch
# ---------------------------------------------------------------------------------------------
def relax_fingers_of(act, amount=0.5, thumb=0.3):
    """npc_pickell.relax_fingers for ONE action (that one always re-keys Idle / Talk / Walk)."""
    groups = {}
    for fc in iter_fcurves(act):
        if fc.data_path.endswith("rotation_quaternion"):
            bone = fc.data_path.split('"')[1]
            if bone.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb"):
                groups.setdefault(bone, {})[fc.array_index] = fc
    for bone, fcs in groups.items():
        if len(fcs) < 4:
            continue
        k = thumb if bone.startswith("thumb") else amount
        frames = sorted({kp.co.x for fc in fcs.values() for kp in fc.keyframe_points})
        vals = [(f, Quaternion([fcs[i].evaluate(f) for i in range(4)]).slerp(Quaternion((1, 0, 0, 0)), k))
                for f in frames]
        for i in range(4):
            fc = fcs[i]
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(vals))
            for kp, (f, q) in zip(fc.keyframe_points, vals):
                kp.co = (f, q[i]); kp.interpolation = "LINEAR"


def build_walk_boy(arm, frames=32):
    """Walk: UAL Walk_Loop (the plain walk, livelier than the men's formal one), 32 frames."""
    a = bpy.data.actions.get("Walk_Loop")
    if a is None:
        print("WALK: no Walk_Loop (KEEP_CLIPS?)")
        return None
    f0, f1 = a.frame_range
    k = frames / (f1 - f0)
    if abs(k - 1.0) > 1e-6:
        for fc in iter_fcurves(a):
            for kp in fc.keyframe_points:
                for attr in ("co", "handle_left", "handle_right"):
                    v = getattr(kp, attr); v.x = f0 + (v.x - f0) * k
    a.name = "Walk"
    a.use_frame_range = True
    a.frame_start, a.frame_end = f0, f0 + frames
    a.use_fake_user = True
    relax_fingers_of(a)
    close_loop(a)
    print("WALK clip (boy)", frames, "frames from Walk_Loop", round(f1 - f0, 3))
    return a


def build_crouch(arm, out_n=72):
    """Crouch: UAL Crouch_Idle_Loop (70.4 frames) resampled to 72 frames = 3.0 s, last = first."""
    a = bpy.data.actions.get("Crouch_Idle_Loop")
    if a is None:
        print("CROUCH: no Crouch_Idle_Loop")
        return None
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    f0 = a.frame_range[0]
    L = a.frame_range[1] - f0
    frames = []
    for f in range(out_n + 1):
        frames.append((f, sample_action(a, arm, f0 + (L * f / out_n if f < out_n else 0.0))))
    cr = new_action_like("Crouch", arm)
    write_pose_keys(arm, cr, frames)
    cr.use_frame_range = True
    cr.frame_start, cr.frame_end = 0, out_n
    cr.use_fake_user = True
    bpy.data.actions.remove(a)
    relax_fingers_of(cr, amount=0.35)
    close_loop(cr)
    print("CROUCH clip", out_n, "frames from", round(L, 2))
    return cr


def crouch_check(arm, parts, hands):
    """Round 2: knees and hands above the ground over the Crouch loop, feet planted."""
    a = bpy.data.actions.get("Crouch")
    if a is None:
        return None
    knee = []; hz = []; low = []
    tr = {b: [] for b in ("ball_l", "ball_r", "foot_l", "foot_r")}
    for f in range(0, int(a.frame_range[1]) + 1, 3):
        pose_at(arm, "Crouch", f)
        for s in ("l", "r"):
            knee.append((arm.matrix_world @ arm.pose.bones[f"calf_{s}"].matrix).translation.z)
        for b in tr:
            tr[b].append((arm.matrix_world @ arm.pose.bones[b].matrix).translation.copy())
        hz.append(min(p.z for p in eval_parts([hands])))
        low.append(min(p.z for p in eval_parts(parts)))
    drift = {b: round(1000 * max((p - pts[0]).length for p in pts), 1) for b, pts in tr.items()}
    print("CROUCH knee joint z min", round(min(knee), 3), "hands lowest z", round(min(hz), 3),
          "lowest point", round(min(low), 4), round(max(low), 4), "foot drift mm", drift)
    reset_pose(arm)
    return min(knee), min(hz), drift


# ---------------------------------------------------------------------------------------------
# garments (man-sized frame; warped with everything else afterwards)
# ---------------------------------------------------------------------------------------------
def make_knickers(tro, body):
    """Turn build_legs' trousers into knickerbockers: below Z_BAND the leg tube is pulled onto the
    leg (+2.5 mm) and becomes the stocking; the band row hugs the leg; the rows above it bag out."""
    from mathutils.bvhtree import BVHTree
    bt = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    me = tro.data
    for v in me.vertices:
        z = v.co.z
        if z > 0.66:
            continue
        loc, nrm, i, d = bt.find_nearest(v.co)
        if loc is None:
            continue
        if z < Z_BAND - 0.02:
            v.co = loc + nrm * 0.0025
        elif z < Z_BAND + 0.02:
            v.co = loc + nrm * 0.0095
        else:
            out = (v.co - loc).length
            bag = 0.012 * (1.0 - smooth01((z - 0.53) / 0.13))
            v.co = loc + nrm * (out + bag)
    me.update()
    # the hem rows end up folded flat on the ankle, inside the boot: drop them
    bm_ = bmesh.new(); bm_.from_mesh(me)
    kill = [f for f in bm_.faces if all(v.co.z < 0.09 for v in f.verts)]
    bmesh.ops.delete(bm_, geom=kill, context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    bm_.to_mesh(me); bm_.free()
    stock = MATS.index("STOCK_DARK"); kn = MATS.index("KNICKERS")
    for p in me.polygons:
        zs = [me.vertices[i].co.z for i in p.vertices]
        p.material_index = stock if max(zs) < Z_BAND + 0.001 else kn
    me.update()


def boy_legs(G, outfit, body, boot):
    tro, sho = G.build_legs(bpy.data.collections[COLL])
    seat_flare(tro, G)
    close_crotch(tro, G.crotch)
    make_knickers(tro, body)
    remap(sho, {"SHOE": boot})
    return named(tro, outfit, "trousers"), named(sho, outfit, "shoes")


def build_closed_shirt(G, mat):
    """X5: a plain shirt all round (no waistcoat), tucked in (its lowest ring sits inside the
    trouser waistband), soft collar; braces are painted in the bake."""
    S, N = G.S, G.N
    mb = MBX("shirt")
    M = 22
    phis = np.linspace(0, TAU, M, endpoint=False)
    zs = [1.000, 1.045, 1.10, 1.16, 1.22, 1.28, 1.33, 1.37]
    rows = [[S.surf(z, p, -0.004 if zi == 0 else (0.0015 if zi == 1 else 0.002)) for p in phis]
            for zi, z in enumerate(zs)]
    neck_row = [N.surf(G.zneck_v(p), p, 0.0075) for p in phis]
    mid = []
    for a_, b_ in zip(rows[-1], neck_row):
        q = a_.lerp(b_, 0.45); q.z += 0.006
        mid.append(q)
    rows += [mid, neck_row]
    mb.grid(rows, mat, closed=True)
    soft_collar(mb, G, mat, tuck_from=0.0)        # kit fix 2026-12-01: tucked into the neckline all round
    return mb.build(bpy.data.collections[COLL], orient=G.ref_torso())


def build_open_vest(G, mat):
    """X8: the cap outfit's unbuttoned waistcoat (extras_kit.build_cap)."""
    W, N = G.W, G.N
    mb = MBX("vest")
    xo = lambda z: lin([(ZX["wc_bot"], 0.062), (1.10, 0.050), (1.25, 0.050), (1.36, 0.064), (1.44, 0.076)], z)
    zs = [ZX["wc_bot"], 0.975, 1.03, 1.09, 1.15, 1.21, 1.27, 1.33, 1.37]
    M = 22
    rows = []
    for zi, z in enumerate(zs):
        pl = solve_phi_for_x(W, z, xo(z), +1)
        pr = solve_phi_for_x(W, z, xo(z), -1)
        if pr <= pl:
            pr += TAU
        row = []
        for k, p in enumerate(np.linspace(pl, pr, M)):
            zz = z
            if zi == 0:
                u = min(k, M - 1 - k) / (M - 1)
                zz = z - 0.030 * max(0.0, 1 - u / 0.10) + 0.012 * smooth01((u - 0.05) / 0.25)
            row.append(W.surf(zz, p % TAU, 0.004 if zi == 0 else 0.002))
        rows.append(row)
    last_phis = np.linspace(pl, pr, M)
    neck_row = [N.surf(G.zneck_v(p), p % TAU, 0.0095) for p in last_phis]
    mid = []
    for a_, b_ in zip(rows[-1], neck_row):
        q = a_.lerp(b_, 0.45); q.z += 0.006
        mid.append(q)
    rows += [mid, neck_row]
    mb.grid(rows, mat)
    return mb.build(bpy.data.collections[COLL], orient=G.ref_torso())


def build_front_braces(G, mat):
    """X8: shirt front in the waistcoat opening + soft collar + braces (build_cap)."""
    mb = MBX("front")
    shirt_panel(mb, G, mat, 1.00, 1.425, n_rows=6, half=1.00, cols=5)    # kit fix 2026-12-01: was 0.70 (a see-through wedge beside the collar under the open waistcoat)
    soft_collar(mb, G, mat)
    S = G.S
    for sg in (1, -1):
        rows = []
        for z in (1.02, 1.12, 1.22, 1.32, 1.39):
            xc = lin([(1.02, 0.056), (1.39, 0.070)], z)
            row = [S.surf(z, solve_phi_for_x(S, z, xc + dx, sg), 0.0035) for dx in (-0.011, 0.011)]
            rows.append(row if sg > 0 else row[::-1])
        mb.grid(rows, "BRACES")
    return mb.build(bpy.data.collections[COLL], orient=G.ref_torso(0.02))


CAPB = dict(axis_y=-0.014, ease=0.0045, K=14, tip=0.012, z_band=1.646, top=1.718)


def capb_band(p):
    return CAPB["z_band"] + CAPB["tip"] * (0.5 - 0.5 * math.cos(p))


def build_boy_cap(objs, mat, newsboy):
    """extras_kit.build_flat_cap with heights relative to the measured head top; newsboy = the
    fuller 8-panel crown (overhangs the band all round, a cloth button on top)."""
    ax_y = CAPB["axis_y"]; top = CAPB["top"]
    phis, rr = head_radii(objs, ax_y, capb_band, CAPB["K"], CAPB["ease"])
    K = len(phis)
    mb = MBX("hat")

    def P(k, dr, dz, fwd=0.0):
        p = phis[k]
        return (Vector((0.0, ax_y - fwd, capb_band(p) + dz))
                + Vector((math.sin(p), -math.cos(p), 0.0)) * (rr[k] + dr))
    r0 = [P(k, 0.0, -0.001) for k in range(K)]
    r1 = [P(k, 0.0012, 0.018) for k in range(K)]
    r2, r3 = [], []
    for k in range(K):
        fr = (0.5 + 0.5 * math.cos(phis[k])) ** 1.5
        d = Vector((math.sin(phis[k]), -math.cos(phis[k]), 0.0))
        if newsboy:
            r2.append(P(k, 0.020 + 0.024 * fr, 0.040 - 0.010 * fr, fwd=0.010 * fr))
            r3.append(Vector((0.0, ax_y - 0.012 * fr, top + 0.012 - 0.008 * fr)) + d * (0.80 * rr[k] + 0.030 * fr))
        else:
            r2.append(P(k, 0.005 + 0.030 * fr, 0.034 - 0.012 * fr, fwd=0.014 * fr))
            r3.append(Vector((0.0, ax_y - 0.016 * fr, top + 0.004 - 0.012 * fr)) + d * (0.78 * rr[k] + 0.022 * fr))
    b0 = mb.grid([r0, r1, r2, r3], mat, closed=True)
    ctop = Vector((0.0, ax_y - 0.012, top + (0.022 if newsboy else 0.016)))
    mb.fan(list(range(b0 + 3 * K, b0 + 4 * K)), ctop, mat)
    if newsboy:              # cloth-covered button
        btn = [ctop + Vector((0.008 * math.cos(TAU * j / 6), 0.008 * math.sin(TAU * j / 6), -0.001)) for j in range(6)]
        bb = mb.grid([btn, [q + Vector((0, 0, 0.006)) for q in btn]], mat, closed=True)
        mb.fan(list(range(bb + 6, bb + 12)), ctop + Vector((0, 0, 0.0075)), mat)
    pk = np.linspace(math.radians(-72), math.radians(72), 7)

    def pkp(p, out, dz):
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        k = int(round((p % TAU) / TAU * K)) % K
        L = 0.050 * max(0.0, math.cos(p)) ** 0.7
        return Vector((0.0, ax_y, capb_band(p) + dz - 0.22 * L * out)) + d * (rr[k] + 0.002 + L * out)
    mb.grid([[pkp(p, 0.0, 0.001) for p in pk], [pkp(p, 1.0, 0.001) for p in pk],
             [pkp(p, 1.0, -0.003) for p in pk], [pkp(p, 0.0, -0.004) for p in pk]], mat)

    def orient(c_):
        p = math.atan2(c_.x, -(c_.y - ax_y))
        return (0.0, ax_y - 0.01, min(c_.z, capb_band(p) + 0.03) - (0.01 if c_.z < capb_band(p) + 0.003 else 0.0))
    ob = mb.build(bpy.data.collections[COLL], orient=orient)
    print("BOY CAP newsboy" if newsboy else "BOY CAP flat", "radius", round(float(rr.min()), 4),
          round(float(rr.max()), 4), "tris", tri_count(ob))
    return ob


def boy_hair(src_hair, outfit):
    ob = src_hair.copy(); ob.data = src_hair.data.copy()
    bpy.data.collections[COLL].objects.link(ob)
    bm_ = bmesh.new(); bm_.from_mesh(ob.data)
    kill = [f for f in bm_.faces
            if all(v.co.z > capb_band(math.atan2(v.co.x, -(v.co.y - CAPB["axis_y"]))) + 0.010 for v in f.verts)]
    bmesh.ops.delete(bm_, geom=kill, context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    bm_.to_mesh(ob.data); bm_.free()
    return named(ob, outfit, "hair")


def skin_weights(ob, donor, arm):
    transfer_weights(ob, donor, arm)
    finish_weights(ob, smooth=0)
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()


def build_outfits(G, sk, donor, arm):
    head, hands, src_hair = sk["head"], sk["hands"], sk["hair"]
    # ---- X5 knickers
    o = "knickers"
    K_ = {}
    K_["shirt"] = named(build_closed_shirt(G, "SHIRT_BOY"), o, "shirt")
    K_["sleeves"] = named(build_rolled_sleeves(G, "SHIRT_BOY"), o, "sleeves")
    K_["trousers"], K_["shoes"] = boy_legs(G, o, donor, "SHOE")
    K_["hat"] = named(build_boy_cap([src_hair, head], "TWEED_GREY", True), o, "hat")
    K_["hair"] = boy_hair(src_hair, o)
    stage_weights_b2(K_, donor, arm, G.crotch, "shirt", "shirt")
    sh = K_["shirt"]

    def collar_f(p):
        rr = math.hypot(p.x, p.y + 0.005)
        return 0.85 * min(1.0, max(0.0, (p.z - 1.37) / 0.03)) * min(1.0, max(0.0, (0.15 - rr) / 0.04))
    # kit fix 2026-12-01: the collar's upper rows follow the neck as the man kit's shirt fronts do
    # (it stayed on spine_03 and the bent neck left it in Kneel / Crouch), and the collar lid's
    # inner ring (inside the neck: extras_kit.collar_lid) stays 100 % on the neck.
    N = G.N

    def in_neck(p):
        if p.z < 1.42:
            return False
        c = N.centre(p.z); u1 = -p.y - c[0]; u2 = p.x - c[1]
        return math.hypot(u1, u2) < N.radius(p.z, math.atan2(u2, u1)) - 0.012

    def neck_f(p):
        if in_neck(p):
            return 1.0
        if p.z > 1.42 and math.hypot(p.x, p.y + 0.01) < 0.085:
            return 0.55 if p.y < 0.0 else 0.30
        return 0.0
    blend_to_bone(sh, "spine_03", lambda p: 0.0 if in_neck(p) else collar_f(p))
    blend_to_bone(sh, "neck_01", neck_f)
    blend_to_bone(sh, "pelvis", lambda p: 0.85 * smooth01((ZX["band_lo"] + 0.03 - p.z) / 0.08))
    # ---- X8 shoeshine
    o = "shoeshine"
    S_ = {}
    S_["vest"] = named(build_open_vest(G, "WC_DARK"), o, "vest")
    S_["front"] = named(build_front_braces(G, "SHIRT_GREY"), o, "front")
    S_["sleeves"] = named(build_rolled_sleeves(G, "SHIRT_GREY"), o, "sleeves")
    S_["trousers"], S_["shoes"] = boy_legs(G, o, donor, "BOOT_SCUFF")
    S_["hat"] = named(build_boy_cap([src_hair, head], "TWEED_DARK", False), o, "hat")
    S_["hair"] = boy_hair(src_hair, o)
    stage_weights_b2(S_, donor, arm, G.crotch, "vest", "vest")
    for ob in list(K_.values()) + list(S_.values()):
        if ob.parent != arm:
            ob.parent = arm
            ob.matrix_parent_inverse = arm.matrix_world.inverted()
    return K_, S_


# ---------------------------------------------------------------------------------------------
# warp to a boy's proportions
# ---------------------------------------------------------------------------------------------
def warp_to_boy(arm, top):
    from mathutils.kdtree import KDTree
    body = bpy.data.objects["SRC_Body"]
    A = arm.data.bones["Head"].head_local.copy()
    s_b = (FINAL_H - HEAD_S * (top - A.z)) / A.z
    sx = sy = s_b * SLIM
    A2 = Vector((A.x * sx, A.y * sy, A.z * s_b))
    bm_map = lambda p: Vector((p.x * sx, p.y * sy, p.z * s_b))
    hd_map = lambda p: A2 + (p - A) * HEAD_S
    F = lambda p, w: bm_map(p).lerp(hd_map(p), w)
    gi = body.vertex_groups["Head"].index
    hw = np.zeros(len(body.data.vertices))
    for v in body.data.vertices:
        for g in v.groups:
            if g.group == gi:
                hw[v.index] = g.weight
    kd = KDTree(len(body.data.vertices))
    for v in body.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()

    def wfun(p):
        near = kd.find_n(p, 8)
        num = den = 0.0
        for co, i, d in near:
            k = 1.0 / (d + 0.004)
            num += hw[i] * k; den += k
        return num / den if den else 0.0
    n_obj = 0
    for ob in list(bpy.data.objects):
        if ob.type != "MESH":
            continue
        if ob.name == "UAL_Mannequin_donor":
            bpy.data.objects.remove(ob, do_unlink=True)
            continue
        mw = ob.matrix_world.copy(); mi = mw.inverted()
        me = ob.data
        if me.users > 1:
            ob.data = me = me.copy()
        new = []
        for v in me.vertices:
            p = mw @ v.co
            w = hw[v.index] if ob == body else wfun(p)
            new.append(mi @ F(p, w))
        for v, c_ in zip(me.vertices, new):
            v.co = c_
        me.update()
        n_obj += 1
    activate(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in arm.data.edit_bones:
        w = 1.0 if eb.name == "Head" or (eb.parent and eb.parent.name == "Head") else 0.0
        roll = eb.roll
        eb.head = F(eb.head, w)
        eb.tail = F(eb.tail, 1.0 if eb.name in ("Head", "neck_01") or w else 0.0)
        eb.roll = roll
    bpy.ops.object.mode_set(mode="OBJECT")
    for act in bpy.data.actions:
        for fc in iter_fcurves(act):
            if fc.data_path.endswith(".location"):
                for kp in fc.keyframe_points:
                    kp.co.y *= s_b; kp.handle_left.y *= s_b; kp.handle_right.y *= s_b
    sc = bpy.context.scene
    sc["boy_warp"] = (s_b, sx, sy, HEAD_S, A.z, top)
    print("WARP body", round(s_b, 4), "xy", round(sx, 4), "head", HEAD_S, "skull base z", round(A.z, 3),
          "->", round(A2.z, 3), "top", round(top, 4), "->", round(A2.z + HEAD_S * (top - A.z), 4), "objects", n_obj)
    return s_b


def eval_parts(parts):
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for ob in parts:
        ev = ob.evaluated_get(dg); me = ev.to_mesh()
        out += [ob.matrix_world @ v.co for v in me.vertices]
        ev.to_mesh_clear()
    return out


def level_clip(arm, parts, name):
    a = bpy.data.actions[name]
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    lows = []
    for f in range(f0, f1 + 1, 4):
        pose_at(arm, name, f)
        lows.append(min(p.z for p in eval_parts(parts)))
    dz = -float(np.mean(lows))
    d_local = arm.data.bones["pelvis"].matrix_local.to_3x3().inverted() @ Vector((0, 0, dz))
    for fc in iter_fcurves(a):
        if fc.data_path == 'pose.bones["pelvis"].location':
            for kp in fc.keyframe_points:
                for attr in ("co", "handle_left", "handle_right"):
                    vv = getattr(kp, attr); vv.y += d_local[fc.array_index]
    lows2 = []
    for f in range(f0, f1 + 1, 4):
        pose_at(arm, name, f)
        lows2.append(min(p.z for p in eval_parts(parts)))
    print("LEVEL", name, "pelvis", round(dz * 1000, 1), "mm; lowest point now", round(min(lows2), 4), round(max(lows2), 4))
    reset_pose(arm)


# ---------------------------------------------------------------------------------------------
# props (final frame): shoeshine box (root), brush (hand_r), rag (over the left shoulder)
# ---------------------------------------------------------------------------------------------
BOX = {}


def mb_box(mb, x0, x1, y0, y1, z0, z1, mat, bottom=False):
    v = [Vector((x, y, z)) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    q = lambda *i: mb.poly([v[k] for k in i], mat)
    q(4, 5, 7, 6)                       # top
    q(0, 1, 5, 4); q(2, 6, 7, 3)        # front (-y), back
    q(0, 4, 6, 2); q(1, 3, 7, 5)        # left (-x), right (+x)
    if bottom:
        q(0, 2, 3, 1)


def build_box(arm, parts):
    """Seat = the lowest point of his seat (trousers) over the whole Sit clip; box under it."""
    tro = parts["trousers"]
    pose_at(arm, "Sit", 0)
    pel = arm.matrix_world @ arm.pose.bones["pelvis"].head
    a = bpy.data.actions["Sit"]
    seat = 9.0
    for f in range(int(a.frame_range[0]), int(a.frame_range[1]) + 1, 4):
        pose_at(arm, "Sit", f)
        pts = [p for p in eval_parts([tro]) if abs(p.x) < 0.14 and pel.y - 0.10 < p.y < pel.y + 0.16]
        seat = min(seat, min(p.z for p in pts))
    reset_pose(arm)
    y0, y1 = pel.y - 0.11, pel.y + 0.14
    x0, x1 = -0.19, 0.31
    h = seat - 0.002
    mb = MBX("box")
    mb_box(mb, x0, x1, y0, y1, 0.0, h - 0.012, "BOX_WOOD")
    mb_box(mb, x0 - 0.006, x1 + 0.006, y0 - 0.006, y1 + 0.006, h - 0.012, h, "BOX_DARK")       # lid
    # foot-rest (for the customer's shoe) on the lid at his left: post + sole plate
    fx = x1 - 0.045
    fy = 0.5 * (y0 + y1)
    mb_box(mb, fx - 0.018, fx + 0.018, fy - 0.025, fy + 0.025, h, h + 0.06, "BOX_DARK")
    mb_box(mb, fx - 0.032, fx + 0.032, fy - 0.11, fy + 0.07, h + 0.06, h + 0.075, "BOX_DARK", bottom=True)
    ob = mb.build(bpy.data.collections[COLL], orient=lambda p: (0.5 * (x0 + x1), fy, h * 0.5))
    BOX.update(seat=seat, top=h, x0=x0, x1=x1, y0=y0, y1=y1, pelvis=tuple(pel))
    print("BOX seat (lowest trouser point in Sit)", round(seat, 4), "lid top", round(h, 4),
          "x", x0, x1, "y", round(y0, 3), round(y1, 3), "pelvis", tuple(round(c, 3) for c in pel), "tris", tri_count(ob))
    return ob


def build_brush(arm):
    """A shoe brush held in the right hand (made in the Sit pose, stored in the hand's rest frame)."""
    pose_at(arm, "Sit", 0)
    Mp = arm.matrix_world @ arm.pose.bones["hand_r"].matrix
    Mr = arm.matrix_world @ arm.data.bones["hand_r"].matrix_local
    R = Mp.to_3x3()
    ax = (R @ Vector((0, 1, 0))).normalized()          # along the hand (wrist -> fingers)
    side = (R @ Vector((1, 0, 0))).normalized()
    up = ax.cross(side).normalized()
    if up.z < 0:
        up = -up
    c = Mp.translation + ax * 0.055 + up * 0.035
    L, W, Hb = 0.115, 0.042, 0.022
    mb = MBX("brush")
    v = []
    for dz, sc in ((0.0, 1.0), (Hb, 0.92)):
        for sx_, sy_ in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            v.append(c + side * (sx_ * W / 2 * sc) + ax * (sy_ * L / 2 * sc) + up * dz)
    mb.grid([v[0:4], v[4:8]], "BRUSH_WOOD", closed=True)
    mb.poly([v[4], v[5], v[6], v[7]], "BRUSH_WOOD")
    w = [p - up * 0.018 for p in v[0:4]]
    mb.grid([w, v[0:4]], "BRISTLE", closed=True)
    mb.poly([w[3], w[2], w[1], w[0]], "BRISTLE")
    ob = mb.build(bpy.data.collections[COLL], orient=lambda p: tuple(c + up * 0.005))
    ob.data.transform(Mr @ Mp.inverted())
    ob.data.update()
    reset_pose(arm)
    print("BRUSH tris", tri_count(ob))
    return ob


def build_rag(parts):
    """A cloth over his left shoulder, cast onto the waistcoat / shirt in the rest pose."""
    from mathutils.bvhtree import BVHTree
    arm = arm_global()
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(parts[k], dg) for k in ("vest", "front", "sleeves")]

    def cast(o, d):
        best = None
        for t in trees:
            h = t.ray_cast(o, d, 1.0)
            if h[0] is not None and (best is None or h[3] < best[1]):
                best = (h[0], h[3])
        return best[0] if best else None
    xs = (0.075, 0.125)
    cols = []
    for x in xs:
        topz = None
        hit_t = cast(Vector((x, 0.0, 2.0)), Vector((0, 0, -1)))
        topz = hit_t.z
        pts = []
        for z in (topz - 0.13, topz - 0.085, topz - 0.04):
            h = cast(Vector((x, -0.5, z)), Vector((0, 1, 0)))
            pts.append(h + Vector((0, -0.012, 0)))
        pts.append(hit_t + Vector((0, 0, 0.011)))
        for z in (topz - 0.04, topz - 0.075):
            h = cast(Vector((x, 0.5, z)), Vector((0, -1, 0)))
            pts.append(h + Vector((0, 0.012, 0)))
        cols.append(pts)
    rows = [[cols[0][i], cols[1][i]] for i in range(len(cols[0]))]
    mb = MBX("rag")
    mb.grid(rows, "RAG")
    ob = mb.build(bpy.data.collections[COLL])
    arm.data.pose_position = "POSE"
    print("RAG tris", tri_count(ob))
    return ob


# ---------------------------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------------------------
def clip_checks(arm):
    for name, bones in (("Kneel", ("calf_r", "foot_l", "ball_l", "ball_r")), ("Sit", ("foot_l", "foot_r", "ball_l", "ball_r")),
                        ("Idle", ("foot_l", "foot_r", "ball_l", "ball_r")),
                        ("Walk", ("pelvis",)), ("Crouch", ("foot_l", "foot_r", "ball_l", "ball_r"))):
        if name not in bpy.data.actions:
            continue
        a = bpy.data.actions[name]
        f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
        tr = {b: [] for b in bones}
        mats0 = mats1 = None
        for f in range(f0, f1 + 1):
            pose_at(arm, name, f)
            for b in bones:
                tr[b].append((arm.matrix_world @ arm.pose.bones[b].matrix).translation.copy())
            if f == f0:
                mats0 = [pb.matrix.copy() for pb in arm.pose.bones]
            if f == f1:
                mats1 = [pb.matrix.copy() for pb in arm.pose.bones]
        drift = {b: round(1000 * max((p - pts[0]).length for p in pts), 2) for b, pts in tr.items()}
        seam = max((m0.translation - m1.translation).length for m0, m1 in zip(mats0, mats1))
        print("CHECK", name, f1 - f0, "frames", "drift mm", drift, "seam mm", round(seam * 1000, 3))
    a = bpy.data.actions["Kneel"]
    hp = []
    for f in range(0, int(a.frame_range[1]) + 1, 3):
        pose_at(arm, "Kneel", f)
        for s in ("l", "r"):
            M = arm.matrix_world @ arm.pose.bones[f"hand_{s}"].matrix
            hp.append(M.translation + (M.to_3x3() @ Vector((0, 1, 0))) * 0.06)
    hp = np.array([tuple(p) for p in hp])
    print("KNEEL palms x", hp[:, 0].min().round(3), hp[:, 0].max().round(3), "y", hp[:, 1].min().round(3),
          hp[:, 1].max().round(3), "z", hp[:, 2].min().round(3), hp[:, 2].max().round(3))
    reset_pose(arm)


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------
def build_all():
    new_file()
    with win_ctx():
        arm = stage_rig_x()
        build_sit(arm)
        build_kneel(arm)
        for n in ("Talk", "Walk"):
            if n in bpy.data.actions:
                bpy.data.actions.remove(bpy.data.actions[n])
        build_walk_boy(arm)            # round 2 (the formal walk is removed above: the name is free)
        build_crouch(arm)
        reset_pose(arm)
        src = stage_human()
        lm = head_landmarks(src["Body"], src["Eyes"])
        set_hairline(lm["top"], lm["eye_front"])
        CAPB.update(top=lm["top"], z_band=lm["top"] - 0.072)
        G = GarmentsX(src["Body"], arm)
        sk = stage_skin(src, G, lm)
        for k in ("hair", "head", "hands"):
            named(sk[k], "knickers", "base_hair" if k == "hair" else k, "skin_boy" if k != "hair" else "knickers")
            skin_weights(sk[k], src["Body"], arm)
        K_, S_ = build_outfits(G, sk, src["Body"], arm)
        K_["head"], K_["hands"] = sk["head"], sk["hands"]
        bpy.data.objects.remove(sk["hair"], do_unlink=True)        # each outfit has its trimmed copy
        src["Body"].hide_set(True); src["Body"].hide_render = True
        reset_pose(arm)
        warp_to_boy(arm, lm["top"])
        for n in ("Idle", "Kneel", "Sit"):
            level_clip(arm, list(K_.values()), n)
        for n in ("Walk", "Crouch"):                 # round 2
            if n in bpy.data.actions:
                level_clip(arm, list(K_.values()), n)
        crouch_check(arm, list(K_.values()), K_["hands"])
        S_["box"] = named(build_box(arm, S_), "shoeshine", "box", "boyprops")
        S_["brush"] = named(build_brush(arm), "shoeshine", "brush", "boyprops")
        S_["rag"] = named(build_rag(S_), "shoeshine", "rag", "boyprops")
        rigid_bone = {"box": "root", "brush": "hand_r"}
        for k in ("box", "brush"):
            transfer_weights(S_[k], None, arm, rigid=rigid_bone[k])
            m = S_[k].modifiers.new("Armature", "ARMATURE"); m.object = arm
        transfer_weights(S_["rag"], S_["vest"], arm)
        finish_weights(S_["rag"], smooth=1)
        m = S_["rag"].modifiers.new("Armature", "ARMATURE"); m.object = arm
        for ob in S_.values():
            ob.parent = arm
            ob.matrix_parent_inverse = arm.matrix_world.inverted()
        for name, P_ in (("knickers", K_), ("shoeshine", S_)):
            tot = 0
            for k, ob in P_.items():
                t = tri_count(ob); tot += t
                print("PART", name, k, t)
            if name == "shoeshine":
                tot += tri_count(K_["head"]) + tri_count(K_["hands"])
            print("OUTFIT", name, "TOTAL TRIS", tot)
        clip_checks(arm)
        setup_tracks(arm, tuple(n for n in ("Idle", "Kneel", "Sit", "Walk", "Crouch") if n in bpy.data.actions))
        for o in bpy.data.collections[WORK].objects:
            o.hide_set(True)
        bpy.ops.wm.save_mainfile()
    global LAST
    LAST = dict(G=G, arm=arm, K=K_, S=S_)
    return K_, S_


if not globals().get("EXTRAS_BOY_LIB_ONLY"):
    PARTS_K, PARTS_S = build_all()
