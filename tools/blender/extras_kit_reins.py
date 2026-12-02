"""
Man kit - clip `Reins` (PLAN.md "Street traffic, round 2", T5: the buggy driver), stage C.

Run in Blender (it opens assets/models/source/extras-kit.blend itself, the state AFTER
extras_kit_bake.py: final scale 1.74 m, clips levelled):
    exec(open(r"<project>/tools/blender/extras_kit_reins.py").read())

Adds ONE action to the saved kit and exports it again; nothing else is rebuilt, so every mesh
and the eight older clips stay bit-identical (check with tools/blender/glb_compare.py).
extras_kit_bake.run() calls build_reins() too (after the rescale), so a full rebuild of the kit
ends with the same clip.

`Reins` = the clip `Sit` (96 frames, 4.0 s) with
  * both hands closed on the reins: the grip points stand still on the rein ends of the horse
    kit's outfit `drive` (horse_kit.py DRIVE_HANDS, buggy frame) for a driver whose entity
    origin is REINS["seat"] on the buggy: 0.20 m apart, 0.25 m above the cushion top, over
    his knees; forearms forward, thumbs up;
  * the driver sitting 5 cm lower than the `Sit` seat point and leaning forward with a rounded
    back, so his cap clears the buggy's low top (see REINS);
  * the body riding the buggy: 2 cm up and down, 6 times per loop (1.5 Hz; T5 says 1.4 Hz, which
    does not fit a 4.0 s loop), the hips sway a little; the feet stay on the floor and the hands
    on the reins.
Prints REINS_HANDS (kit frame and buggy frame) and the arm reach.

Globals (optional, set before running): EXTRAS_OUT_DIR (the bake's: write the GLB there instead
of the live path), EXTRAS_REINS_LIB_ONLY (define only).
"""
import bpy, os, math
import numpy as np
from mathutils import Vector, Matrix

_ROOT_R = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
if "SweepPose" not in globals():
    EXTRAS_LIB_ONLY = True
    exec(open(os.path.join(_ROOT_R, r"tools\blender\extras_kit.py"), encoding="utf-8").read())
if "level_new_clips" not in globals():
    EXTRAS_LIB_ONLY = True
    exec(open(os.path.join(_ROOT_R, r"tools\blender\extras_kit_bake.py"), encoding="utf-8").read())

# buggy frame (Blender x, y, z; front -Y; +x = left). hands = horse_kit.py DRIVE_HANDS.
# Reviewer round 1 of stage C (2026-12-02): the hunched driver was rejected. He now sits at the
# normal `Sit` height (drop 0), leans 8 degrees, elbows bent; the buggy's top is raised 0.14 m in
# vehicles.py instead. The older note, kept for the reason behind `drop` and `lean`:
# The buggy's top was only 0.86 m above the cushion (underside z 2.09): a man sitting upright as in
# `Sit` (crown of the cap 0.996 m above the cushion) would stand 11 cm through it. So the driver
# sits `drop` lower than the `Sit` seat point (as the Model T's front passenger does) and leans
# forward over the reins with a rounded back (`lean`, degrees at pelvis, spine_01..03; the neck and
# head turn back up by `look`). His feet stay on the floor where `Sit` has them.
REINS = dict(seat=Vector((0.0, 0.224, 0.833)),                    # the driver's entity origin on the buggy
             drop=0.0, lean=(("pelvis", 2.0), ("spine_01", 2.0), ("spine_02", 2.0), ("spine_03", 2.0)),
             look=(("neck_01", -3.0), ("Head", -3.0)),
             hands={"l": Vector((0.10, 0.10, 1.50)), "r": Vector((-0.10, 0.10, 1.50))},
             bob=0.020, bobs=6, sway=0.004, frames=96,
             pole={"l": Vector((0.18, 0.60, -0.80)), "r": Vector((-0.18, 0.60, -0.80))},
             curl=1.0)
ARM_BONES = ("upperarm", "lowerarm", "hand")


def _under(SP, name, roots):
    while name:
        if name in roots:
            return True
        name = SP.par[name]
    return False


def build_reins(arm):
    sit = bpy.data.actions.get("Sit")
    if sit is None:
        print("REINS: no clip Sit")
        return None
    global CURL_SIGNS
    CURL_SIGNS = finger_curl_signs(arm)
    SP = SweepPose(arm)
    R = SP.R
    P = arm.pose.bones
    for pb in P:
        pb.rotation_mode = "QUATERNION"
    n = REINS["frames"]
    f0 = int(round(sit.frame_range[0]))
    rec = _record(arm, sit, [f0 + (f % n) for f in range(n + 1)], SP.order)
    old = bpy.data.actions.get("Reins")
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new("Reins")
    act.use_fake_user = True
    arm.animation_data.action = act
    arms = {f"upperarm_{s}" for s in ("l", "r")}
    legs = {f"thigh_{s}" for s in ("l", "r")}
    keep = [b for b in SP.order if not _under(SP, b, arms) and not _under(SP, b, legs)]
    X, Zu = Vector((1, 0, 0)), Vector((0, 0, 1))
    prev_q = {}
    rep = dict(reach=[], grip={"l": [], "r": []}, wrist={"l": [], "r": []}, head=[])
    for f, r in enumerate(rec):
        ph = 2 * math.pi * (f % n) / n
        d = Vector((REINS["sway"] * math.sin(ph * REINS["bobs"] / 2), 0.0, 0.5 * REINS["bob"] * math.sin(ph * REINS["bobs"])))
        pose = {}
        for b in keep:
            pose[b] = R["root"].copy() if b == "root" else Matrix.Translation(d) @ r[b]
        # lean forward: each joint turns everything above it about its own head (+X = forward)
        for joint, deg in REINS["lean"] + REINS["look"]:
            if joint not in pose:
                continue
            c = pose[joint].translation.copy()
            Rj = Matrix.Translation(c) @ Matrix.Rotation(math.radians(deg), 4, "X") @ Matrix.Translation(-c)
            for b in keep:
                if _under(SP, b, (joint,)):
                    pose[b] = Rj @ pose[b]
        # legs: the feet stay where Sit has them
        for side in ("l", "r"):
            S = SP.fk(pose, f"thigh_{side}").translation
            lift = Matrix.Translation((0, 0, REINS["drop"]))          # the floor is `drop` higher under this seat point
            A = (lift @ r[f"foot_{side}"]).translation
            knee = r[f"calf_{side}"].translation
            kpole = knee - (S + A) / 2
            SP.chain(pose, f"thigh_{side}", f"calf_{side}", f"foot_{side}", S, A, kpole, SP.len[f"leg_{side}"])
            pose[f"foot_{side}"] = lift @ r[f"foot_{side}"]
        # arms: the grip point of each fist on its rein end
        for side, sg in (("l", 1.0), ("r", -1.0)):
            Pr = REINS["hands"][side] - REINS["seat"]
            palm_l, thumb_l, grip_l = SP.hand_loc[side]
            inward = (-sg * X + Vector((0, 0.10, -0.25))).normalized()        # palms face each other, a little down
            up = Vector((0, -0.30, 1.0)).normalized()                          # thumbs up, tipped forward
            H3 = _map(palm_l, thumb_l, inward, up)
            Wt = Pr - H3 @ grip_l
            S = SP.fk(pose, f"upperarm_{side}").translation
            a, b = SP.len[f"arm_{side}"]
            rep["reach"].append((Wt - S).length / (a + b))
            Wr = SP.chain(pose, f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}", S, Wt, REINS["pole"][side], (a, b))
            SP.twist_split(pose, f"lowerarm_{side}", H3, 0.5)
            pose[f"hand_{side}"] = Matrix.Translation(Wr) @ H3.to_4x4()
            rep["grip"][side].append(Wr + H3 @ grip_l)
            rep["wrist"][side].append(Wr.copy())
        rep["head"].append(pose["Head"].translation.z if "Head" in pose else 0.0)
        key_pose(SP, P, f, pose, prev_q, CURL, THUMB, {"l": REINS["curl"], "r": REINS["curl"]})
    for fc in iter_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, n
    arm.animation_data.action = None
    for pb in P:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    # NLA track (exported clip)
    ad = arm.animation_data
    for tr in [t for t in ad.nla_tracks if t.name == "Reins"]:
        ad.nla_tracks.remove(tr)
    tr = ad.nla_tracks.new()
    tr.name = "Reins"
    st = tr.strips.new("Reins", 0, act)
    st.name = "Reins"
    tr.mute = True
    seat = REINS["seat"]
    out = {}
    for side in ("l", "r"):
        g = np.array([p[:] for p in rep["grip"][side]])
        w = np.array([p[:] for p in rep["wrist"][side]])
        out[side] = dict(grip=[round(float(v), 3) for v in g.mean(0)], wrist=[round(float(v), 3) for v in w.mean(0)],
                         grip_moves_mm=round(1000 * float(np.linalg.norm(g - g.mean(0), axis=1).max()), 2))
    print("REINS clip %d frames = %.2f s; body bob %.1f cm x %d per loop (%.2f Hz); arm reach (1 = straight) %.3f .. %.3f; head z travel %.1f cm"
          % (n, n / 24.0, REINS["bob"] * 100, REINS["bobs"], REINS["bobs"] / (n / 24.0), min(rep["reach"]), max(rep["reach"]),
             100 * (max(rep["head"]) - min(rep["head"]))))
    print("REINS_HANDS kit frame (Blender x, y, z from the entity origin; +x = his left): grip points left %s right %s; wrists left %s right %s; "
          "the grip points move %.2f / %.2f mm over the loop"
          % (out["l"]["grip"], out["r"]["grip"], out["l"]["wrist"], out["r"]["wrist"], out["l"]["grip_moves_mm"], out["r"]["grip_moves_mm"]))
    print("REINS_HANDS buggy frame, driver's origin at %s (scene child position \"%.3f %.3f %.3f\"): left %s right %s = the rein ends of the horse outfit `drive`"
          % ([round(v, 3) for v in seat], seat.x, seat.z, -seat.y,
             [round(v, 3) for v in (Vector(out["l"]["grip"]) + seat)], [round(v, 3) for v in (Vector(out["r"]["grip"]) + seat)]))
    return out


def run_reins():
    arm = bpy.data.objects[RIG]
    for c in bpy.data.collections:
        c.hide_viewport = False
    build_reins(arm)
    live = os.path.join(_ROOT_R, "assets", "models", "extras-man.glb")       # the same meshes as the live kit
    names = [nd["name"] for nd in __import__("json").loads(_glb_json(live))["nodes"] if "mesh" in nd]
    bodies = [bpy.data.objects[nm] for nm in names]
    for b in bodies:
        b.hide_set(False)
    arm.hide_set(False)
    export(arm, bodies)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


def _glb_json(path):
    import struct
    with open(path, "rb") as f:
        data = f.read()
    jl = struct.unpack_from("<I", data, 12)[0]
    return data[20:20 + jl].decode("utf-8")


if not globals().get("EXTRAS_REINS_LIB_ONLY"):
    if os.path.normcase(bpy.data.filepath) != os.path.normcase(BLEND):
        bpy.ops.wm.open_mainfile(filepath=BLEND)             # outside win_ctx: opening a file ends that context
    with win_ctx():
        run_reins()
