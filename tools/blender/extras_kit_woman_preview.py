"""
Preview renders of the WOMAN extras kit for the reviewer (batch 3: X6 `basket`, X7 `shirtwaist`,
and the X6 / X7 pair as placed: 1.1 m apart, facing each other, X7 talking).

Run in Blender after extras_kit_woman_bake.py:
    exec(open(r"<project>/tools/blender/extras_kit_woman_preview.py").read())

Same set-up as extras_kit_preview.py (loaded as a library): EEVEE, view transform "Standard",
warm late-afternoon sun ("to sun" (0.40, -0.90, 0.36)), sky (0.42, 0.55, 0.78) at 0.9, the atlas
material as exported. Writes assets/models/previews/extras-{basket,shirtwaist}-{front,
three-quarter,closeup}.png and extras-pair-x6-x7.png (1280 px wide); restores the scene settings.
"""
import bpy, os, math

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit_preview.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit-woman.blend")
RIG = "ExtrasWoman_Rig"


def run_w():
    os.makedirs(OUT, exist_ok=True)
    saved, c, cam = setup()
    sc = bpy.context.scene
    arm = bpy.data.objects[RIG]
    hidden = []
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.name.startswith("EX_") and not o.hide_render:
            o.hide_render = True; hidden.append(o)
    full = (1280, 1600)
    for outfit, clip, fr in (("basket", "IdleBasket", 40), ("shirtwaist", "Talk", 30)):
        ob = bpy.data.objects[outfit]
        ob.hide_render = False
        render(f"extras-{outfit}-front.png", cam, (0.0, -4.0, 1.0), (0.0, 0.0, 0.83), 50, full, clip, fr, arm=arm)
        render(f"extras-{outfit}-three-quarter.png", cam, (2.5, -3.2, 1.25), (0.0, 0.0, 0.83), 50, full, clip, fr, arm=arm)
        render(f"extras-{outfit}-closeup.png", cam, (0.45, -1.45, 1.50), (0.0, 0.0, 1.33), 60, (1280, 1024), clip, fr, arm=arm)
        ob.hide_render = True

    def twin(outfit, x, y, yaw, clip):
        a2 = arm.copy(); a2.animation_data_clear(); c.objects.link(a2)
        b2 = bpy.data.objects[outfit].copy(); c.objects.link(b2)
        b2.hide_render = False
        b2.parent = a2
        for m in b2.modifiers:
            if m.type == "ARMATURE":
                m.object = a2
        a2.location = (x, y, 0.0); a2.rotation_mode = "XYZ"; a2.rotation_euler = (0, 0, math.radians(yaw))
        a2.animation_data_create()
        act = bpy.data.actions[clip]
        a2.animation_data.action = act
        if hasattr(a2.animation_data, "action_slot") and len(getattr(act, "slots", [])):
            a2.animation_data.action_slot = act.slots[0]
        return [a2, b2]
    # X7 (talking, left) and X6 (listening with her basket, right), 1.1 m apart, facing each other
    tmp = twin("shirtwaist", -0.55, 0.0, 90, "Talk") + twin("basket", 0.55, 0.0, -90, "IdleBasket")
    render("extras-pair-x6-x7.png", cam, (0.6, -4.2, 1.35), (0.0, 0.0, 0.85), 45, (1280, 960), "Idle", 30, arm=arm)
    for o in tmp:
        bpy.data.objects.remove(o)
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0)
    for o in hidden:
        o.hide_render = False
    sc.render.engine = saved["engine"]
    sc.view_settings.view_transform = saved["vt"]; sc.view_settings.look = saved["look"]
    sc.render.resolution_x, sc.render.resolution_y = saved["x"], saved["y"]
    sc.render.resolution_percentage = saved["pct"]
    sc.camera = saved["cam"]; sc.world = saved["world"]; sc.frame_set(saved["frame"])
    sc.render.filepath = saved["fp"]
    for o in list(c.objects):
        o.hide_render = True
        o.hide_set(True)
    c.hide_render = True
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("EXTRAS_WOMAN_LIB_ONLY"):
    _w = bpy.context.window_manager.windows[0]
    _a = next(a for a in _w.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=_w, screen=_w.screen, area=_a):
        run_w()
