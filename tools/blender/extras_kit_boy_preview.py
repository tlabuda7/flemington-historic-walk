"""
Preview renders of the BOY extras kit for the reviewer (batch 4: X5 `knickers` kneeling, X8
`shoeshine` sitting on his box, and a height line-up of both standing in Idle with the 1.80 m pole).

Run in Blender after extras_kit_boy_bake.py:
    exec(open(r"<project>/tools/blender/extras_kit_boy_preview.py").read())

Same set-up as extras_kit_preview.py (loaded as a library): EEVEE, view transform "Standard",
warm late-afternoon sun ("to sun" (0.40, -0.90, 0.36)), sky (0.42, 0.55, 0.78) at 0.9, the atlas
material as exported. Writes assets/models/previews/extras-{knickers,shoeshine}-{front,
three-quarter,closeup}.png and extras-boys-lineup.png (1280 px wide); restores the scene settings.
"""
import bpy, os, math

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit_preview.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit-boy.blend")
RIG = "ExtrasBoy_Rig"


def run_b():
    os.makedirs(OUT, exist_ok=True)
    saved, c, cam = setup()
    sc = bpy.context.scene
    arm = bpy.data.objects[RIG]
    hidden = []
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.name.startswith("EX_") and not o.hide_render:
            o.hide_render = True; hidden.append(o)
    full = (1280, 1280)
    # X5 kneeling (low): camera lower and closer
    ob = bpy.data.objects["knickers"]; ob.hide_render = False
    render("extras-knickers-front.png", cam, (0.0, -3.0, 0.85), (0.0, -0.12, 0.45), 50, full, "Kneel", 24, arm=arm)
    render("extras-knickers-three-quarter.png", cam, (2.0, -2.4, 1.05), (0.0, -0.12, 0.42), 50, full, "Kneel", 48, arm=arm)
    render("extras-knickers-closeup.png", cam, (0.45, -1.30, 0.50), (0.0, -0.25, 0.60), 55, (1280, 1024), "Kneel", 36, arm=arm)
    ob.hide_render = True
    # X8 sitting on his box
    ob = bpy.data.objects["shoeshine"]; ob.hide_render = False
    render("extras-shoeshine-front.png", cam, (0.0, -3.3, 0.95), (0.05, 0.1, 0.62), 50, full, "Sit", 30, arm=arm)
    render("extras-shoeshine-three-quarter.png", cam, (-2.2, -2.6, 1.15), (0.05, 0.1, 0.6), 50, full, "Sit", 60, arm=arm)
    render("extras-shoeshine-closeup.png", cam, (-0.45, -1.35, 1.15), (0.02, 0.1, 0.88), 55, (1280, 1024), "Sit", 30, arm=arm)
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
    # height line-up: both standing (Idle) + X5 kneeling + X8 sitting, 1.80 m pole (10 cm bands)
    tmp = (twin("knickers", -1.6, 0.0, 0, "Idle") + twin("shoeshine", -0.6, 0.0, 0, "Idle")
           + twin("knickers", 0.6, 0.0, 0, "Kneel") + twin("shoeshine", 1.7, 0.0, 0, "Sit"))
    for o in bpy.data.objects:
        if o.name.startswith("EX_Ref_"):
            o.location.x = -2.5
    render("extras-boys-lineup.png", cam, (0.0, -7.0, 0.95), (0.0, 0.0, 0.85), 45, (1280, 800), "Idle", 30,
           show_ref=True, arm=arm)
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


if not globals().get("EXTRAS_BOY_LIB_ONLY"):
    _w = bpy.context.window_manager.windows[0]
    _a = next(a for a in _w.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=_w, screen=_w.screen, area=_a):
        run_b()
