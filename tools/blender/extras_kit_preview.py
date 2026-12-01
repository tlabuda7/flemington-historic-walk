"""
Preview renders of the background-extras kit for the reviewer (X1 sweeper; batch 2: X2 derby, X3 cap,
X9 motorist, the X2/X3 pair; batch 5: X4 delivery and the Model T driver; lineup of all five).
Set EXTRAS_PREVIEW_ONLY_B5 = True before exec to render only the lineup + batch-5 images.

Run in Blender after extras_kit_bake.py:
    exec(open(r"<project>/tools/blender/extras_kit_preview.py").read())

EEVEE, view transform "Standard", lit like the scene: warm late-afternoon sun from the WSW
(he stands on the east walk facing the street: "to sun" (0.40, -0.90, 0.36) in his frame), sky
(0.42, 0.55, 0.78) at 0.9. Writes assets/models/previews/extras-sweeper-*.png and
extras-lineup.png (1280 px wide) and restores the scene settings.
"""
import bpy, os, math
from mathutils import Vector

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
OUT = os.path.join(ROOT, r"assets\models\previews")
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit.blend")
RIG = "ExtrasMan_Rig"
SUN_DIR = Vector((0.40, -0.90, 0.36)).normalized()


def look_from(cam, eye, target):
    cam.location = eye
    d = (Vector(target) - Vector(eye)).normalized()
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def setup():
    sc = bpy.context.scene
    saved = dict(engine=sc.render.engine, vt=sc.view_settings.view_transform, look=sc.view_settings.look,
                 x=sc.render.resolution_x, y=sc.render.resolution_y, cam=sc.camera, world=sc.world,
                 frame=sc.frame_current, fp=sc.render.filepath, pct=sc.render.resolution_percentage)
    c = bpy.data.collections.get("EX_Preview") or bpy.data.collections.new("EX_Preview")
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    c.hide_render = False
    for o in list(c.objects):
        bpy.data.objects.remove(o)
    ld = bpy.data.lights.get("EX_Sun") or bpy.data.lights.new("EX_Sun", "SUN")
    ld.energy = 3.2; ld.color = (1.0, 0.86, 0.70); ld.angle = math.radians(1.5)
    sun = bpy.data.objects.new("EX_Sun", ld); c.objects.link(sun)
    sun.rotation_euler = (-SUN_DIR).to_track_quat("-Z", "Y").to_euler()
    w = bpy.data.worlds.get("EX_Sky") or bpy.data.worlds.new("EX_Sky")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.42, 0.55, 0.78, 1.0); bg.inputs[1].default_value = 0.9
    sc.world = w
    me = bpy.data.meshes.new("EX_Ground")
    me.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("EX_Ground", me); c.objects.link(g)
    gm = bpy.data.materials.get("EX_Ground") or bpy.data.materials.new("EX_Ground")
    gm.use_nodes = True
    gb = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    gb.inputs["Base Color"].default_value = (0.36, 0.34, 0.31, 1); gb.inputs["Roughness"].default_value = 0.95
    me.materials.append(gm)
    cube_v = [(x, y, z) for z in (-0.5, 0.5) for y in (-0.5, 0.5) for x in (-0.5, 0.5)]
    cube_f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for k in range(18):                 # 1.80 m reference pole, 10 cm bands
        cm = bpy.data.meshes.new(f"EX_Ref_{k:02d}")
        cm.from_pydata(cube_v, [], cube_f)
        b = bpy.data.objects.new(f"EX_Ref_{k:02d}", cm)
        c.objects.link(b)
        b.scale = (0.04, 0.04, 0.1); b.location = (0.75, 0.3, 0.05 + 0.1 * k)
        mn = "EX_RefW" if k % 2 == 0 else "EX_RefB"
        mm = bpy.data.materials.get(mn) or bpy.data.materials.new(mn)
        mm.use_nodes = True
        mb = next(n for n in mm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        mb.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1) if k % 2 == 0 else (0.03, 0.03, 0.03, 1)
        b.data.materials.append(mm)
        b.hide_render = True
    camd = bpy.data.cameras.get("EX_Cam") or bpy.data.cameras.new("EX_Cam")
    cam = bpy.data.objects.new("EX_Cam", camd); c.objects.link(cam)
    sc.camera = cam
    try:
        sc.render.engine = "BLENDER_EEVEE"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.resolution_percentage = 100
    return saved, c, cam


def render(name, cam, eye, target, lens, res, action, frame, show_ref=False, arm=None):
    sc = bpy.context.scene
    arm = arm or bpy.data.objects[RIG]
    arm.animation_data.action = bpy.data.actions[action] if action else None
    if action and hasattr(arm.animation_data, "action_slot") and len(getattr(arm.animation_data.action, "slots", [])):
        arm.animation_data.action_slot = arm.animation_data.action.slots[0]
    sc.frame_set(frame)
    for o in bpy.data.objects:
        if o.name.startswith("EX_Ref_"):
            o.hide_render = not show_ref
    cam.data.lens = lens
    look_from(cam, eye, target)
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(OUT, name)
    sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("PREVIEW", sc.render.filepath)


def twin(c, outfit, x, y, yaw, clip, z=0.0):
    """A duplicate of rig + one outfit mesh, placed and playing its own clip."""
    arm = bpy.data.objects[RIG]
    a2 = arm.copy(); a2.animation_data_clear(); c.objects.link(a2)
    b2 = bpy.data.objects[outfit].copy(); c.objects.link(b2)
    b2.hide_render = False
    b2.parent = a2
    for m in b2.modifiers:
        if m.type == "ARMATURE":
            m.object = a2
    a2.location = (x, y, z); a2.rotation_mode = "XYZ"; a2.rotation_euler = (0, 0, math.radians(yaw))
    a2.animation_data_create()
    act = bpy.data.actions[clip]
    a2.animation_data.action = act
    if hasattr(a2.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        a2.animation_data.action_slot = act.slots[0]
    a2.animation_data.action_extrapolation = "HOLD"
    return [a2, b2]


def import_model_t(c):
    """The Model T from assets/models/vehicles.glb (node model-t) at the origin (Blender car coords:
    front -Y, driver's seat on the left = +X)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "assets", "models", "vehicles.glb"))
    new = [o for o in bpy.data.objects if o not in before]
    keep = []
    for o in new:
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        if o.name.startswith("model-t"):
            c.objects.link(o); keep.append(o); o.location = (0, 0, 0); o.hide_render = False
        else:
            bpy.data.objects.remove(o)
    return keep


def old_renders(c, cam, body, full):
    """Batch 1-2 previews (unchanged)."""
    render("extras-sweeper-front.png", cam, (0.0, -4.0, 1.0), (0.0, -0.3, 0.82), 50, full, "Sweep", 10)
    render("extras-sweeper-three-quarter.png", cam, (2.4, -3.3, 1.25), (-0.05, -0.35, 0.80), 50, full, "Sweep", 20)
    # profile seen from the south in the scene (his right-hand side), mid-stroke
    render("extras-sweeper-sweep.png", cam, (-3.9, -0.9, 1.0), (0.0, -0.40, 0.75), 50, (1280, 1280), "Sweep", 7)
    render("extras-sweeper-closeup.png", cam, (0.35, -1.35, 1.45), (-0.02, -0.30, 1.33), 60, (1280, 1024), "Sweep", 14)
    render("extras-sweeper-broom.png", cam, (0.9, -2.2, 0.55), (-0.10, -0.75, 0.15), 55, (1280, 960), "Sweep", 12)
    # batch 2: X2 derby (Talk), X3 cap (Idle), X9 motorist (IdleHandsBack), front + three-quarter
    body.hide_render = True
    for outfit, clip, fr in (("derby", "Talk", 30), ("cap", "Idle", 40), ("motorist", "IdleHandsBack", 60)):
        ob = bpy.data.objects[outfit]
        ob.hide_render = False
        render(f"extras-{outfit}-front.png", cam, (0.0, -4.0, 1.05), (0.0, 0.0, 0.88), 50, full, clip, fr)
        render(f"extras-{outfit}-three-quarter.png", cam, (2.5, -3.2, 1.3), (0.0, 0.0, 0.88), 50, full, clip, fr)
        render(f"extras-{outfit}-closeup.png", cam, (0.45, -1.45, 1.55), (0.0, 0.0, 1.38), 60, (1280, 1024), clip, fr)
        if outfit == "motorist":       # hands clasped behind the back
            render("extras-motorist-back.png", cam, (-2.2, 3.4, 1.3), (0.0, 0.0, 0.9), 50, full, clip, fr)
        ob.hide_render = True
    # the X2 / X3 pair as placed in the scene: 1.1 m apart, facing each other (X2 talks, X3 listens)
    tmp = twin(c, "derby", -0.55, 0.0, 90, "Talk") + twin(c, "cap", 0.55, 0.0, -90, "Idle")
    render("extras-pair-x2-x3.png", cam, (0.6, -4.2, 1.35), (0.0, 0.0, 0.9), 45, (1280, 960), "Sweep", 30)
    for o in tmp:
        bpy.data.objects.remove(o)
    body.hide_render = False


def batch5_renders(c, cam, body, full):
    """X4 delivery (Shift) and the Model T driver (motorist playing Drive)."""
    body.hide_render = True
    dl = bpy.data.objects["delivery"]
    dl.hide_render = False
    render("extras-delivery-front.png", cam, (0.0, -4.4, 1.05), (0.0, -0.2, 0.80), 50, full, "Shift", 99)
    render("extras-delivery-three-quarter.png", cam, (2.6, -3.4, 1.4), (0.0, -0.2, 0.75), 50, full, "Shift", 52)
    render("extras-delivery-closeup.png", cam, (0.30, -1.50, 1.55), (0.12, -0.05, 1.40), 60, (1280, 1024), "Shift", 99)
    render("extras-delivery-action.png", cam, (-3.2, -2.2, 1.1), (0.0, -0.25, 0.65), 50, (1280, 1024), "Shift", 31)
    dl.hide_render = True
    car = import_model_t(c)
    tmp = twin(c, "motorist", 0.27, 0.10, 0, "Drive", z=0.64)       # CAR["origin"] in extras_kit.py
    render("extras-driver-in-model-t-side.png", cam, (4.6, -0.6, 1.25), (0.0, -0.3, 0.95), 50, (1280, 900), "Drive", 20)
    render("extras-driver-in-model-t-front.png", cam, (0.9, -5.4, 1.45), (0.1, 0.0, 1.0), 50, (1280, 900), "Drive", 20)
    render("extras-driver-in-model-t-closeup.png", cam, (1.55, -1.35, 1.75), (0.27, -0.05, 1.25), 50, (1280, 900),
           "Drive", 20)
    for o in tmp + car:
        bpy.data.objects.remove(o)
    body.hide_render = False


def run(only_b5=False):
    os.makedirs(OUT, exist_ok=True)
    saved, c, cam = setup()
    sc = bpy.context.scene
    arm = bpy.data.objects[RIG]
    body = bpy.data.objects["sweeper"]
    hidden = []
    for o in bpy.data.objects:
        if o.type == "MESH" and not (o == body or o.name.startswith("EX_")) and not o.hide_render:
            o.hide_render = True; hidden.append(o)
    full = (1280, 1600)
    if not only_b5:
        old_renders(c, cam, body, full)
    # lineup: delivery (Shift, standing) | derby (Talk) | sweeper (Sweep) | cap (Idle) | motorist + 1.8 m pole
    tmp = twin(c, "delivery", -2.45, 0.0, 0, "Shift") + twin(c, "derby", -1.1, 0.0, 0, "Talk") \
        + twin(c, "cap", 1.1, 0.0, 0, "Idle") + twin(c, "motorist", 2.2, 0.0, 0, "IdleHandsBack")
    for o in bpy.data.objects:
        if o.name.startswith("EX_Ref_"):
            o.location.x = -3.55
    render("extras-lineup.png", cam, (-0.45, -8.8, 1.0), (-0.45, 0.0, 0.85), 50, (1280, 800), "Sweep", 10,
           show_ref=True)
    for o in tmp:
        bpy.data.objects.remove(o)
    batch5_renders(c, cam, body, full)
    # restore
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


if not globals().get("EXTRAS_LIB_ONLY"):
    _w = bpy.context.window_manager.windows[0]
    _a = next(a for a in _w.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=_w, screen=_w.screen, area=_a):
        run(only_b5=bool(globals().get("EXTRAS_PREVIEW_ONLY_B5")))
