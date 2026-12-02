"""
Close-up check renders for the kit fix round of 2026-12-01 (collar gaps, crotch wedge, coat
poke-through): one outfit of the kit that is open in Blender, in one clip frame, from any eye point.

    exec(open(r"<project>/tools/blender/kitfix_preview.py").read())
    kf_begin()                                   # preview light / ground / camera (extras_kit_preview.setup)
    kf_shot("cap", "Talk", 30, "hips-front-talk", (0, -1.6, 1.0), (0, 0, 0.85))
    kf_std("cap", trousers=True)                 # the standard set of the fix list
    kf_end()                                     # restores the scene settings (does NOT save the .blend)

Writes assets/models/previews/kitfix-<outfit>-<view>.jpg (or into KF_OUT if that global is set).
Heights are given for a 1.74 m man; kf_shot scales eye / target by the kit's height (h=).
"""
import bpy, os, math
from mathutils import Vector

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit_preview.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False
KF = {}


def kf_rig():
    return next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.endswith("_Rig"))


def kf_begin():
    saved, c, cam = setup()
    hidden = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("EX_") and not o.hide_render]
    for o in hidden:
        o.hide_render = True
    arm = kf_rig()
    arm.animation_data_create()
    mutes = [(t, t.mute) for t in arm.animation_data.nla_tracks]
    for t, _m in mutes:
        t.mute = True
    KF.update(saved=saved, c=c, cam=cam, hidden=hidden, arm=arm, mutes=mutes)


def kf_pose(clip, frame):
    arm = KF["arm"]
    act = bpy.data.actions[clip] if clip else None
    arm.animation_data.action = act
    if act and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]
    if not act:
        for pb in arm.pose.bones:
            pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.scene.frame_set(frame)


def kf_objects(outfit):
    """The joined outfit mesh (after the bake) or, before the bake, its PART_<outfit>_* objects
    + the kit's shared head and hands."""
    if outfit in bpy.data.objects:
        return [bpy.data.objects[outfit]]
    obs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(f"PART_{outfit}_")]
    names = {o.name.split("_", 2)[2] for o in obs}
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("PART_") and o.name.split("_", 2)[2] in ("head", "hands")                 and o.name.split("_", 2)[2] not in names:
            obs.append(o); names.add(o.name.split("_", 2)[2])
    return obs


def kf_shot(outfit, clip, frame, view, eye, target, lens=50, res=(900, 900), h=1.74, follow=None):
    """follow = bone name: eye and target are moved by that bone's displacement from its rest
    position (so a bent-over head stays in frame)."""
    sc = bpy.context.scene
    obs = kf_objects(outfit)
    for ob in obs:
        ob.hide_render = False
    kf_pose(clip, frame)
    k = h / 1.74
    eye = Vector(eye) * k; target = Vector(target) * k
    if follow:
        arm = KF["arm"]
        bpy.context.view_layer.update()
        d = (arm.matrix_world @ arm.pose.bones[follow].head) - (arm.matrix_world @ arm.data.bones[follow].head_local)
        eye += d; target += d
    cam = KF["cam"]
    cam.data.type = "PERSP"; cam.data.lens = lens; cam.data.clip_start = 0.02
    look_from(cam, eye, target)
    sc.render.resolution_x, sc.render.resolution_y = res
    out = globals().get("KF_OUT") or OUT
    sc.render.filepath = os.path.join(out, f"kitfix-{outfit}-{view}.jpg")
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 88
    bpy.ops.render.render(write_still=True)
    for ob in obs:
        ob.hide_render = True
    print("PREVIEW", sc.render.filepath)


def kf_std(outfit, clips=("Idle",), frames=(40,), trousers=False, h=1.74, walk_frame=8, talk="Talk", neck=True):
    """The fix list's standard set: neck from behind and from above (per clip), hips front / back."""
    if neck:
        for clip, fr in zip(clips, frames):
            tag = clip.lower()
            kf_shot(outfit, clip, fr, f"neck-back-{tag}", (0.10, 0.55, 1.70), (0.0, 0.02, 1.47), 50, h=h, follow="neck_01")
            kf_shot(outfit, clip, fr, f"neck-above-{tag}", (0.0, 0.16, 2.14), (0.0, 0.01, 1.45), 50, h=h, follow="neck_01")
    if trousers:
        for clip, fr in ((talk, 30), ("Walk", walk_frame)):
            if clip not in bpy.data.actions:
                continue
            tag = clip.lower()
            kf_shot(outfit, clip, fr, f"hips-front-{tag}", (0.25, -1.25, 0.95), (0.0, 0.0, 0.80), 50, h=h)
            kf_shot(outfit, clip, fr, f"hips-back-{tag}", (-0.25, 1.25, 0.95), (0.0, 0.0, 0.80), 50, h=h)


def kf_end():
    sc = bpy.context.scene
    saved, c, arm = KF["saved"], KF["c"], KF["arm"]
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    for t, m in KF["mutes"]:
        t.mute = m
    for o in KF["hidden"]:
        o.hide_render = False
    sc.render.engine = saved["engine"]
    sc.view_settings.view_transform = saved["vt"]; sc.view_settings.look = saved["look"]
    sc.render.resolution_x, sc.render.resolution_y = saved["x"], saved["y"]
    sc.render.resolution_percentage = saved["pct"]
    sc.camera = saved["cam"]; sc.world = saved["world"]; sc.frame_set(saved["frame"])
    sc.render.filepath = saved["fp"]
    sc.render.image_settings.file_format = "PNG"
    for o in list(c.objects):
        o.hide_render = True
        o.hide_set(True)
    c.hide_render = True
    KF.clear()


def kf_final(kit):
    """The reviewer's preview set of one kit (run with that kit's baked .blend open); then the
    atlas image is pointed back at the live file (a staged bake leaves it on the temporary one),
    the scene settings are restored and the .blend is saved."""
    kf_begin()
    if kit == "man":
        for o in ("cap", "boater", "derby", "clerk", "sweeper", "motorist", "delivery"):
            clip = {"motorist": "Drive", "delivery": "Shift", "sweeper": "Sweep"}.get(o, "Idle")
            kf_std(o, clips=(clip,), frames=(32,), trousers=True, talk="Idle" if o == "delivery" else "Talk")
        kf_shot("clerk", "Talk", 30, "neck-back-talk", (0.10, 0.55, 1.70), (0.0, 0.02, 1.47), 50, follow="neck_01")
        kf_shot("cap", "Sit", 20, "hips-front-sit", (0.9, -0.9, 0.9), (0, 0, 0.6), 50)
        kf_shot("cap", "IdleHandsBack", 60, "hips-back-idlehandsback", (-0.25, 1.25, 0.95), (0, 0, 0.80), 50)
        kf_shot("boater", "Walk", 8, "hems-back-walk", (-0.45, 0.8, 0.45), (0, 0, 0.10), 60)
        for f in (32, 96, 164):
            kf_shot("delivery", "Shift", f, "shift-front-f%03d" % f, (0.5, -1.5, 1.6), (0, -0.15, 0.8), 50)
            kf_shot("delivery", "Shift", f, "shift-side-f%03d" % f, (1.5, -0.5, 1.1), (0, -0.1, 0.8), 50)
        kf_shot("delivery", "Walk", 8, "coat-front-walk", (0.6, -1.6, 1.0), (0, 0, 0.75), 50)
        kf_shot("motorist", "Walk", 8, "duster-front-walk", (0.6, -1.6, 1.0), (0, 0, 0.75), 50)
        kf_shot("motorist", "Drive", 30, "duster-front-drive", (0.9, -1.4, 1.1), (0, -0.2, 0.7), 50)
    elif kit == "boy":
        h = 1.48
        for o, clips, frames in (("shirtboy", ("Idle", "Crouch", "Walk"), (40, 10, 8)),
                                 ("knickers", ("Idle", "Kneel", "Crouch"), (40, 30, 10)),
                                 ("shoeshine", ("Sit",), (20,))):
            kf_std(o, clips=clips, frames=frames, trousers=(o != "shoeshine"), h=h, talk="Idle")
            for clip, fr in zip(clips, frames):          # as the visitor sees him: eyes 1.75 m, 0.8 m behind
                kf_shot(o, clip, fr, f"adult-eye-{clip.lower()}", (0.25, 0.80, 1.75), (0.0, 0.0, 1.18), 50)
        kf_shot("shirtboy", "Idle", 40, "vest-hem-above", (0.15, -0.45, 1.85), (0, 0, 0.97), 60, h=h)
        kf_shot("shirtboy", "Idle", 40, "vest-hem-back", (-0.2, 0.5, 1.85), (0, 0, 0.97), 60, h=h)
    im = bpy.data.images.get("extras-atlas")
    live = os.path.join(_ROOT, "assets", "textures", "extras-atlas.jpg")
    if im and os.path.normcase(bpy.path.abspath(im.filepath)) != os.path.normcase(live):
        im.filepath = live
        im.reload()
    kf_end()
    bpy.ops.wm.save_mainfile()
