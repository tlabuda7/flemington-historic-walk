"""
Standing horses - preview renders for the reviewer (PLAN.md "Street traffic, round 2", T3).

Run in Blender on assets/models/source/horse_kit.blend after horse_kit.py + horse_kit_bake.py:
    exec(open(r"<project>/tools/blender/horse_kit_preview.py").read())

EEVEE, view transform "Standard", 1280 x 720, JPEG into assets/models/previews/horse-*.jpg.
The kit is lit like the people in the scene (one material, atlas colour, scene sun + sky), and
the three coats are shown with the scene's tint formula (js/people.js extrasTintShader:
luminance of the atlas x tint, weighted by `_TINT`, whites protected), so the pictures match
the web. The vehicles (assets/models/vehicles.glb) and a hitching post (street-props.glb) are
imported into the collection Horse_Preview for the pictures and removed again afterwards.
The scene's view transform and engine are restored at the end and the .blend is saved.
"""
import bpy, os, math
import numpy as np
from mathutils import Vector, Matrix

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
HORSE_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\horse_kit.py"), encoding="utf-8").read())
HORSE_LIB_ONLY = False

PREV = os.path.join(ROOT, r"assets\models\previews")
C_PREV = "Horse_Preview"
W, H = 1280, 720
TO_SUN = Vector((-0.90, -0.40, 0.36))        # east-curb vehicles facing scene south (vehicles_bake.py)
# coat presets of T3: (hex or None = as painted, gain). gain = luminance(hex) / COAT_LUMA (printed by the bake)
COAT_LUMA = 0.081
COATS = {"bay": None, "brown": "3B2A20", "irongrey": "8F8C86", "darkbay": "4E3122"}
SHOW = {"buggy": ("bay", "Idle"), "wagon": ("brown", "Nosebag"), "saddle": ("irongrey", "Idle")}


def srgb_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hexlin(h):
    return [srgb_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]


def coat_gain(hx):
    c = hexlin(hx)
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / COAT_LUMA


def preview_material(coat):
    name = "PV_horse_" + coat
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    out = N("ShaderNodeOutputMaterial")
    bsdf = N("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.8
    tex = N("ShaderNodeTexImage"); tex.image = bpy.data.images["horse-atlas"]
    uv = N("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    nt.links.new(uv.outputs[0], tex.inputs["Vector"])
    col = tex.outputs["Color"]
    hx = COATS[coat]
    if hx:
        c = hexlin(hx)
        lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        g = coat_gain(hx)
        tint = [x * g / lum for x in c]
        sep = N("ShaderNodeSeparateColor"); nt.links.new(col, sep.inputs[0])
        mx = N("ShaderNodeMath"); mx.operation = "MAXIMUM"
        nt.links.new(sep.outputs[0], mx.inputs[0]); nt.links.new(sep.outputs[1], mx.inputs[1])
        mx2 = N("ShaderNodeMath"); mx2.operation = "MAXIMUM"
        nt.links.new(mx.outputs[0], mx2.inputs[0]); nt.links.new(sep.outputs[2], mx2.inputs[1])
        white = N("ShaderNodeMapRange"); white.interpolation_type = "SMOOTHSTEP"
        nt.links.new(mx2.outputs[0], white.inputs["Value"])
        white.inputs["From Min"].default_value = 0.45; white.inputs["From Max"].default_value = 0.70
        white.inputs["To Min"].default_value = 1.0; white.inputs["To Max"].default_value = 0.0
        att = N("ShaderNodeAttribute"); att.attribute_name = "_TINT"
        wgt = N("ShaderNodeMath"); wgt.operation = "MULTIPLY"
        nt.links.new(att.outputs["Fac"], wgt.inputs[0]); nt.links.new(white.outputs["Result"], wgt.inputs[1])
        dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
        nt.links.new(col, dot.inputs[0]); dot.inputs[1].default_value = (0.2126, 0.7152, 0.0722)
        sc = N("ShaderNodeVectorMath"); sc.operation = "SCALE"
        sc.inputs[0].default_value = tint
        nt.links.new(dot.outputs["Value"], sc.inputs["Scale"])
        mix = N("ShaderNodeMix"); mix.data_type = "RGBA"
        nt.links.new(wgt.outputs[0], mix.inputs[0]); nt.links.new(col, mix.inputs[6]); nt.links.new(sc.outputs[0], mix.inputs[7])
        col = mix.outputs[2]
    nt.links.new(col, bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    m.use_backface_culling = False
    return m


def setup_stage():
    sc = bpy.context.scene
    c = coll(C_PREV)
    for o in list(c.objects):
        bpy.data.objects.remove(o)
    # ground: road grey
    me = bpy.data.meshes.new("PV_ground")
    me.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("PV_ground", me); c.objects.link(g)
    gm = bpy.data.materials.get("PV_road") or bpy.data.materials.new("PV_road")
    gm.use_nodes = True
    b = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.21, 0.19, 0.16, 1); b.inputs["Roughness"].default_value = 0.95
    me.materials.append(gm)
    # sun + sky as in the scene
    ld = bpy.data.lights.new("PV_sun", "SUN"); ld.energy = 2.3; ld.color = (1.0, 0.93, 0.80); ld.angle = math.radians(3)
    sun = bpy.data.objects.new("PV_sun", ld); c.objects.link(sun)
    sun.rotation_euler = TO_SUN.to_track_quat("Z", "Y").to_euler()
    w = bpy.data.worlds.get("PV_world") or bpy.data.worlds.new("PV_world")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.55, 0.62, 0.74, 1); bg.inputs[1].default_value = 1.0     # sky + the scene's ambient fill
    sc.world = w
    cam_d = bpy.data.cameras.new("PV_cam"); cam_d.lens = 50
    cam = bpy.data.objects.new("PV_cam", cam_d); c.objects.link(cam)
    sc.camera = cam
    # vehicles and a hitching post
    props = {}
    for path, wanted in ((r"assets\models\vehicles.glb", ("buggy", "delivery-wagon")),
                         (r"assets\models\street-props.glb", ("hitching_post",))):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, path))
        for o in set(bpy.data.objects) - before:
            base = o.name.split(".")[0]
            for uc in list(o.users_collection):
                uc.objects.unlink(o)
            if base in wanted and o.type == "MESH":
                c.objects.link(o)
                o.name = "PV_" + base
                props[base] = o
            else:
                bpy.data.objects.remove(o)
    return cam, props


def aim(cam, target, eye_dir, dist, lens=50):
    target = Vector(target)
    eye = target + Vector(eye_dir).normalized() * dist
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


def show(outfit, lo=False, props=None, with_vehicle=True, frame=0, clip=None, coat=None):
    arm = bpy.data.objects[RIG]
    coat_, clip_ = SHOW[outfit]
    coat, clip = coat or coat_, clip or clip_
    for o in OUTFITS:
        for nm in (o, o + "_lo"):
            ob = bpy.data.objects[nm]
            vis = nm == (outfit + ("_lo" if lo else ""))
            ob.hide_render = not vis
            ob.hide_set(not vis)
            if vis:
                ob.data.materials.clear()
                ob.data.materials.append(preview_material(coat))
    s = 1.04 if outfit == "wagon" else 1.0
    arm.scale = (s, s, s)
    lay = vehicle_layouts()
    place = {"buggy": ("buggy", lay["buggy"]["hitch"]), "wagon": ("delivery-wagon", lay["wagon"]["hitch"])}
    for name, ob in (props or {}).items():
        on = with_vehicle and ((outfit in place and place[outfit][0] == name) or (outfit == "saddle" and name == "hitching_post"))
        ob.hide_render = not on
        ob.hide_set(not on)
        if on and outfit in place:
            ob.location = (0, place[outfit][1], 0)
            ob.rotation_euler = (0, 0, 0)
        elif on:
            # the post stands on the walk (0.15 m above the road at the curb) with its ring towards the horse
            ob.rotation_euler = (0, 0, math.radians(-90))
            ob.location = (HITCH_RING.x - 0.132, HITCH_RING.y, HITCH_RING.z - 0.75)
    assign_act(arm, bpy.data.actions[clip])
    bpy.context.scene.frame_set(frame)


def render(name):
    sc = bpy.context.scene
    path = os.path.join(PREV, name)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def stitch(name, files, cols):
    ims = []
    for f in files:
        im = bpy.data.images.load(f, check_existing=False)
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(a)
        ims.append(a.reshape(im.size[1], im.size[0], 4)); bpy.data.images.remove(im)
    h, w = ims[0].shape[:2]
    rows = (len(ims) + cols - 1) // cols
    out = np.zeros((rows * h, cols * w, 4), np.float32); out[..., 3] = 1
    for i, a in enumerate(ims):
        r, c = divmod(i, cols)
        out[(rows - 1 - r) * h:(rows - r) * h, c * w:(c + 1) * w] = a
    # down to 1280 wide
    k = max(1, (cols * w) // W)
    if k > 1:
        out = out[:out.shape[0] // k * k, :out.shape[1] // k * k].reshape(out.shape[0] // k, k, out.shape[1] // k, k, 4).mean((1, 3))
    im = bpy.data.images.new("PV_stitch", out.shape[1], out.shape[0], alpha=False)
    im.pixels.foreach_set(out.ravel())
    im.filepath_raw = os.path.join(PREV, name); im.file_format = "JPEG"
    im.save()
    bpy.data.images.remove(im)
    for f in files:
        if os.path.basename(f).startswith("horse-tmp-"):
            os.remove(f)


def run():
    sc = bpy.context.scene
    keep = dict(vt=sc.view_settings.view_transform, engine=sc.render.engine, world=sc.world, cam=sc.camera,
                rx=sc.render.resolution_x, ry=sc.render.resolution_y, fmt=sc.render.image_settings.file_format,
                look=sc.view_settings.look)
    cam, props = setup_stage()
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            pass
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 90
    for c in bpy.data.collections:
        c.hide_render = c.name not in (C_PREV, C_BODY) + tuple("Horse_" + o for o in OUTFITS)
        c.hide_viewport = c.name == C_WORK
    for o in bpy.data.objects:
        if o.name.startswith("PART_") or o.name.startswith("HI_"):
            o.hide_render = True
    arm = bpy.data.objects[RIG]
    arm.hide_render = True
    made = []
    # each horse: front three-quarter, side and rear, hitched (3 m from the horse for the close ones)
    mid = {"buggy": (0, 0.9, 1.0), "wagon": (0, 1.1, 1.0), "saddle": (-0.3, -0.2, 0.95)}
    frames = {"buggy": 40, "wagon": 30, "saddle": 84}
    for outfit in OUTFITS:
        show(outfit, props=props, frame=frames[outfit])
        s = 1.04 if outfit == "wagon" else 1.0
        # the street (and the sun) is on the right of the east-curb horses, on the left of the saddle horse
        k = 1 if outfit == "saddle" else -1
        aim(cam, (0, -0.15, 1.0 * s), (0.75 * k, -1.0, 0.22), 4.6, 50); made.append(render("horse-%s-front.jpg" % outfit))
        aim(cam, mid[outfit], (k, 0.0, 0.06), 7.2 if outfit != "saddle" else 5.4, 50); made.append(render("horse-%s-side.jpg" % outfit))
        if outfit != "saddle":
            aim(cam, mid[outfit], (1, 0.0, 0.06), 7.2, 50); made.append(render("horse-%s-side-curb.jpg" % outfit))
        aim(cam, (0, 0.2, 1.0 * s), (-0.55, 1.0, 0.28), 4.4 if outfit == "saddle" else 6.0, 50)
        if outfit != "saddle":
            aim(cam, (0, 0.3, 1.0), (-1.0, 0.55, 0.22), 4.8, 50)
        made.append(render("horse-%s-rear.jpg" % outfit))
    show("saddle", props=props, frame=20)
    aim(cam, (0, -0.12, 1.30), (1.0, 0.0, 0.10), 3.0, 50); made.append(render("horse-saddle-side-3m.jpg"))
    aim(cam, (0, -0.12, 1.30), (-1.0, -0.35, 0.22), 3.0, 50); made.append(render("horse-saddle-walk-3m.jpg"))
    aim(cam, (0, -0.10, 1.35), (0.25, 1.0, 0.45), 2.6, 50); made.append(render("horse-saddle-seat.jpg"))
    # off (right) side of the saddle horse with the lead rope and post
    show("saddle", props=props, frame=20)
    aim(cam, (-0.4, -0.4, 0.95), (-1.0, -0.75, 0.15), 4.6, 50); made.append(render("horse-saddle-post.jpg"))
    # the nosebag pose, the head and bridle close up
    show("wagon", props=props, frame=30)
    aim(cam, (0, -0.95, 1.35), (-0.85, -1.0, 0.08), 2.6, 50); made.append(render("horse-nosebag.jpg"))
    show("buggy", props=props, frame=40)
    aim(cam, (0, -1.02, 1.62), (-0.9, -1.0, 0.05), 1.7, 50); made.append(render("horse-head-bridle.jpg"))
    show("saddle", props=props, frame=20)
    aim(cam, (0, -1.02, 1.62), (-0.9, -1.0, 0.05), 1.7, 50); made.append(render("horse-head-halter.jpg"))
    # harness close-ups: shaft tug, traces and breeching
    show("buggy", props=props, frame=40)
    aim(cam, (-0.2, 0.25, 1.05), (-1.0, -0.25, 0.25), 3.0, 50); made.append(render("horse-buggy-harness.jpg"))
    show("wagon", props=props, frame=30)
    aim(cam, (-0.2, 0.25, 1.08), (-1.0, -0.25, 0.25), 3.1, 50); made.append(render("horse-wagon-harness.jpg"))
    # far meshes: each close (to inspect) and near | far at 16 m
    for outfit in OUTFITS:
        show(outfit, lo=True, props=props, frame=frames[outfit])
        s = 1.04 if outfit == "wagon" else 1.0
        aim(cam, (0, -0.1, 1.0 * s), (-0.9, -1.0, 0.18), 4.6, 50); made.append(render("horse-lo-%s.jpg" % outfit))
    tmp = []
    for outfit in OUTFITS:
        for lo in (False, True):
            show(outfit, lo=lo, props=props, frame=frames[outfit])
            aim(cam, (0, 0.3, 1.0), (-0.9, -1.0, 0.10), 16.0, 50)
            tmp.append(render("horse-tmp-lo-%s-%d.jpg" % (outfit, lo)))
    stitch("horse-lo-compare.jpg", tmp, 2); made.append(os.path.join(PREV, "horse-lo-compare.jpg"))
    # Idle: frames through the clip (rear three-quarter: hind legs, tail, ears), plus a strip
    tmp = []
    for i, f in enumerate((0, 34, 60, 96, 132, 160)):
        show("saddle", props=props, with_vehicle=False, frame=f)
        aim(cam, (0, 0.05, 0.95), (-0.9, 1.0, 0.16), 4.4, 50)
        p = render("horse-idle-%d-f%03d.jpg" % (i + 1, f)); made.append(p); tmp.append(p)
    stitch("horse-idle-strip.jpg", tmp, 3); made.append(os.path.join(PREV, "horse-idle-strip.jpg"))
    tmp = []
    for i, f in enumerate((0, 30, 60, 96, 132, 160)):
        show("buggy", props=props, frame=f)
        aim(cam, (0, 0.0, 1.0), (-1.0, -0.15, 0.06), 4.8, 50)
        tmp.append(render("horse-tmp-idle-%d.jpg" % i))
    stitch("horse-idle-strip-buggy-side.jpg", tmp, 3); made.append(os.path.join(PREV, "horse-idle-strip-buggy-side.jpg"))
    tmp = []
    for i, f in enumerate((0, 24, 48, 90, 96, 120)):
        show("wagon", props=props, frame=f)
        aim(cam, (0, -0.2, 1.05), (-1.0, -0.35, 0.06), 4.6, 50)
        tmp.append(render("horse-tmp-nose-%d.jpg" % i))
    stitch("horse-nosebag-strip.jpg", tmp, 3); made.append(os.path.join(PREV, "horse-nosebag-strip.jpg"))
    # both hitched vehicles, side and three-quarter (T3: vehicles-hitched)
    tmp = []
    for outfit in ("buggy", "wagon"):
        show(outfit, props=props, frame=frames[outfit])
        aim(cam, (0, 1.2, 1.0), (-1, 0.0, 0.05), 8.2, 50); tmp.append(render("horse-tmp-h-%s-a.jpg" % outfit))
        aim(cam, (0, 1.0, 1.0), (-0.8, -1.0, 0.25), 8.0, 50); tmp.append(render("horse-tmp-h-%s-b.jpg" % outfit))
    stitch("horse-vehicles-hitched.jpg", tmp, 2); made.append(os.path.join(PREV, "horse-vehicles-hitched.jpg"))
    # restore
    arm.scale = (1, 1, 1)
    assign_act(arm, None)
    reset_pose(arm)
    sc.frame_set(0)
    final = bpy.data.materials["horse"]
    for o in OUTFITS:
        for nm in (o, o + "_lo"):
            ob = bpy.data.objects[nm]
            ob.data.materials.clear(); ob.data.materials.append(final)
            ob.hide_render = False; ob.hide_set(False)
    c = bpy.data.collections[C_PREV]
    for o in list(c.objects):
        bpy.data.objects.remove(o)
    bpy.data.collections.remove(c)
    for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for d in list(blk):
            if d.users == 0 and not d.use_fake_user:
                blk.remove(d)
    sc.view_settings.view_transform = keep["vt"]
    sc.view_settings.look = keep["look"]
    sc.render.engine = keep["engine"]
    sc.world = keep["world"]
    sc.render.resolution_x, sc.render.resolution_y = keep["rx"], keep["ry"]
    sc.render.image_settings.file_format = keep["fmt"]
    for p in made:
        print("PREVIEW", p)
    print("COAT GAINS (luminance of the preset / coat luminance %.3f):" % COAT_LUMA,
          {k: round(coat_gain(v), 2) for k, v in COATS.items() if v})
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("HORSE_PREVIEW_LIB_ONLY"):
    with win_ctx():
        run()
