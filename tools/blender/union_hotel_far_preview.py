"""
union_hotel_far_preview.py - comparison previews of the Union Hotel's far version (PLAN.md
"Far versions of heavy buildings", F2 step 6). Run after union_hotel_far.py, in the same file:
    exec(open(r"<project>/tools/blender/union_hotel_far_preview.py").read())

Writes assets/models/previews/union-hotel-far-*.png:
  -80m.png, -90m.png        near (left) and far (right), each 800 x 600, 90 deg wide, from the
                            street-centre line north of the hotel at D = 80 m and D + 10 m
                            (ground distance to the near's footprint, as the scene's `lod`)
  -80m-zoom.png, -90m-zoom.png   the same two cameras narrowed to 18 deg (to judge detail)
  -silhouette-front.png, -silhouette-side.png   orthographic black-on-white: near | far | XOR
  -rear.png                 the far alone from the north-east rear corner (Bloomfield Ave side)
Prints the mean colour difference of each pair and the XOR area as a share of the near's
silhouette. Renders with EEVEE, view transform Standard, every material an unlit emission doing
the scene's maths: near = colour x lightmap x intensity (glass: 0.4 x tint + R x sky over the
window back), far = atlas x FAR_SCALE. Settings and materials are restored afterwards.
"""

import math
import bpy
import numpy as np
from mathutils import Vector

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
PREV = PROJECT + r"\assets\models\previews" + "\\"
NEAR_LM = PROJECT + r"\assets\textures\union-hotel-lightmap.jpg"
FAR_TEX = PROJECT + r"\assets\textures\union-hotel-far.jpg"
SKY = (0.42, 0.55, 0.78)
D = 80.0
EYE_Z = 1.45            # 1.6 m above the road (the road is 0.15 m below the sidewalk = origin)
STREET_Y = -11.6        # street-centre line (scene x = 0) in the hotel's local frame

scene = bpy.context.scene
near = bpy.data.objects["UH_Near"]
near_glass = bpy.data.objects["UH_NearGlass"]
far = bpy.data.objects["UnionHotel_Far"]
FAR_SCALE = float(far["far_scale"])
INTENSITY = float(far["near_intensity"])
R_SKY = globals().get("R_SKY", 0.15)
GLASS_ALPHA = 0.40

if scene.world is None:
    scene.world = bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")

pcol = bpy.data.collections.get("UHF_Preview")
if not pcol:
    pcol = bpy.data.collections.new("UHF_Preview")
    scene.collection.children.link(pcol)
cam_data = bpy.data.cameras.get("UHF_Cam") or bpy.data.cameras.new("UHF_Cam")
cam = bpy.data.objects.get("UHF_Cam") or bpy.data.objects.new("UHF_Cam", cam_data)
if cam.name not in pcol.objects:
    pcol.objects.link(cam)
cam_data.clip_start, cam_data.clip_end = 0.1, 1000


def emission_mat(name, rgb=None, image=None, uv=None, scale=1.0, lightmap=None, lm_uv=None, alpha=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial")
    e = N("ShaderNodeEmission")
    e.inputs["Strength"].default_value = scale
    colour = None
    if image:
        u = N("ShaderNodeUVMap")
        u.uv_map = uv
        t = N("ShaderNodeTexImage")
        t.image = image
        L(u.outputs["UV"], t.inputs["Vector"])
        colour = t.outputs["Color"]
    else:
        e.inputs["Color"].default_value = (*rgb, 1)
    if lightmap:
        u = N("ShaderNodeUVMap")
        u.uv_map = lm_uv
        t = N("ShaderNodeTexImage")
        t.image = lightmap
        L(u.outputs["UV"], t.inputs["Vector"])
        mix = N("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        a = next(s for s in mix.inputs if s.name == "A" and s.type == "RGBA")
        b = next(s for s in mix.inputs if s.name == "B" and s.type == "RGBA")
        if colour is not None:
            L(colour, a)
        else:
            a.default_value = (*rgb, 1)
        L(t.outputs["Color"], b)
        colour = next(s for s in mix.outputs if s.name == "Result" and s.type == "RGBA")
    if colour is not None:
        L(colour, e.inputs["Color"])
    if alpha is None:
        L(e.outputs["Emission"], out.inputs["Surface"])
    else:
        tr = N("ShaderNodeBsdfTransparent")
        mx = N("ShaderNodeMixShader")
        mx.inputs["Fac"].default_value = alpha
        L(tr.outputs[0], mx.inputs[1])
        L(e.outputs[0], mx.inputs[2])
        L(mx.outputs[0], out.inputs["Surface"])
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
    m.use_backface_culling = True
    return m


lm_img = bpy.data.images.load(NEAR_LM, check_existing=True)
lm_img.colorspace_settings.name = "sRGB"
far_img = bpy.data.images.load(FAR_TEX, check_existing=True)
far_img.reload()
far_img.colorspace_settings.name = "sRGB"
uv0, uv1 = near.data.uv_layers[0].name, near.data.uv_layers[1].name


def near_preview(src):
    if src.name.startswith("glass"):
        bsdf = next(n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        tint = np.array(bsdf.inputs["Base Color"].default_value[:3])
        # 0.4 x E + 0.6 x behind, with E = tint + R x sky / 0.4 -> 0.4 tint + R sky + 0.6 behind
        return emission_mat("UHFP_" + src.name, rgb=tuple(tint + R_SKY * np.array(SKY) / GLASS_ALPHA),
                            alpha=GLASS_ALPHA)
    tex = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    bsdf = next(n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    if tex:
        return emission_mat("UHFP_" + src.name, image=tex.image, uv=uv0, scale=INTENSITY, lightmap=lm_img, lm_uv=uv1)
    return emission_mat("UHFP_" + src.name, rgb=tuple(bsdf.inputs["Base Color"].default_value[:3]),
                        scale=INTENSITY, lightmap=lm_img, lm_uv=uv1)


def flat(name, x0, x1, y0, y1, z, mat):
    obj = bpy.data.objects.get(name)
    if not obj:
        gm = bpy.data.meshes.new(name)
        gm.from_pydata([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [], [(0, 1, 2, 3)])
        gm.materials.append(mat)
        obj = bpy.data.objects.new(name, gm)
        pcol.objects.link(obj)
    return obj


# context: the hotel's sidewalk (local y -5.08 ... 0), the west sidewalk, the road (unlit flat)
walk = emission_mat("UHFP_Walk", rgb=(0.36, 0.34, 0.31))
ground = [flat("UHFP_Walk", -400, 400, -5.08, 200, -0.005, walk),
          flat("UHFP_WalkW", -400, 400, -40, -18.1, -0.005, walk),
          flat("UHFP_Road", -400, 400, -200, 200, -0.15, emission_mat("UHFP_RoadMat", rgb=(0.30, 0.27, 0.23)))]

# --- remember and change settings ----------------------------------------------------------
saved = dict(camera=scene.camera, engine=scene.render.engine, vt=scene.view_settings.view_transform,
             look=scene.view_settings.look, rx=scene.render.resolution_x, ry=scene.render.resolution_y,
             pct=scene.render.resolution_percentage, film=scene.render.film_transparent,
             bg=(tuple(bg.inputs[0].default_value), bg.inputs[1].default_value), fmt=scene.render.image_settings.file_format,
             cmode=scene.render.image_settings.color_mode)
mats = {o: list(o.data.materials) for o in (near, near_glass, far)}
hidden = {o: o.hide_render for o in bpy.data.objects}
render_state = {c.name: c.hide_render for c in bpy.data.collections}
for c in bpy.data.collections:
    c.hide_render = c.name not in ("UnionHotel_NearRef", "UnionHotel_Far", "UHF_Preview")
near_mats = {m.name: near_preview(m) for o in (near, near_glass) for m in o.data.materials}
far_mat = emission_mat("UHFP_Far", image=far_img, uv="UVMap", scale=FAR_SCALE)
for o in (near, near_glass):
    for i, m in enumerate(o.data.materials):
        o.data.materials[i] = near_mats[m.name]
far.data.materials[0] = far_mat
scene.camera = cam
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        scene.render.engine = eng
        break
    except TypeError:
        pass
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
bg.inputs[0].default_value = (*SKY, 1)
bg.inputs[1].default_value = 1.0


def show(near_on, far_on, ground_on=True):
    near.hide_render = near_glass.hide_render = not near_on
    far.hide_render = not far_on
    for g in ground:
        g.hide_render = not ground_on


def render(path, w, h):
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)


def save(path, arr):
    h, w = arr.shape[:2]
    img = bpy.data.images.new("UHF_out", w, h, alpha=True)
    img.pixels.foreach_set(arr.astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def look_from(eye, target, fov_deg=None, ortho=None):
    cam.location = eye
    cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = ortho
    else:
        cam_data.type = "PERSP"
        cam_data.sensor_fit = "HORIZONTAL"
        cam_data.angle = math.radians(fov_deg)


TMP = PREV + "_uhf_tmp.png"
written, report = [], []
try:
    # (a) near | far from the street-centre line at D and D + 10 m (north of the hotel)
    for dist in (D, D + 10):
        dx = math.sqrt(dist ** 2 - (STREET_Y - (-1.2)) ** 2)
        eye = (-15.45 - dx, STREET_Y, EYE_Z)
        for fov, tag in ((90, ""), (18, "-zoom")):
            look_from(eye, (0, 4, 7), fov)
            show(False, False)
            base = render(TMP, 800, 600)
            show(True, False)
            a = render(TMP, 800, 600)
            show(False, True)
            b = render(TMP, 800, 600)
            bmask = (np.abs(a[..., :3] - base[..., :3]).max(axis=2) > 1e-3) | (np.abs(b[..., :3] - base[..., :3]).max(axis=2) > 1e-3)
            diff = np.abs(a[..., :3] - b[..., :3])[bmask]
            mean = 255 * diff.mean() if diff.size else 0
            report.append("%dm%s: building %d px, mean |near - far| = %.1f/255, near mean %s, far mean %s" % (
                dist, tag, bmask.sum(), mean, np.round(255 * a[..., :3][bmask].mean(0), 1),
                np.round(255 * b[..., :3][bmask].mean(0), 1)))
            sep = np.ones((600, 4, 4), dtype=np.float32)
            path = PREV + "union-hotel-far-%dm%s.png" % (dist, tag)
            save(path, np.concatenate([a, sep, b], axis=1))
            written.append(path)

    # (b) orthographic silhouettes, black on white: near | far | XOR
    black = emission_mat("UHFP_Black", rgb=(0, 0, 0))
    sil_saved = {o: list(o.data.materials) for o in (near, near_glass, far)}
    for o in (near, near_glass, far):
        for i in range(len(o.data.materials)):
            o.data.materials[i] = black
    bg.inputs[0].default_value = (1, 1, 1, 1)
    for name, eye, target, ortho, w, h in (("front", (0, -60, 9.2), (0, 0, 9.2), 33.0, 1100, 620),
                                           ("side", (-60, 10.45, 9.2), (0, 10.45, 9.2), 25.0, 1000, 760)):
        look_from(eye, target, ortho=ortho)
        show(True, False, False)
        a = render(TMP, w, h)
        show(False, True, False)
        b = render(TMP, w, h)
        na, nb = a[..., 0] < 0.5, b[..., 0] < 0.5
        x = na ^ nb
        report.append("silhouette %s: XOR = %.2f%% of the near silhouette (%d / %d px; near-only %d, far-only %d)" % (
            name, 100 * x.sum() / na.sum(), x.sum(), na.sum(), (na & ~nb).sum(), (nb & ~na).sum()))
        xo = np.ones_like(a)
        xo[x, :3] = 0
        sep = np.zeros((h, 4, 4), dtype=np.float32)
        sep[..., 0] = 1
        sep[..., 3] = 1
        path = PREV + "union-hotel-far-silhouette-%s.png" % name
        save(path, np.concatenate([a, sep, b, sep, xo], axis=1))
        written.append(path)
    for o, ms in sil_saved.items():
        for i, m in enumerate(ms):
            o.data.materials[i] = m
    bg.inputs[0].default_value = (*SKY, 1)

    # (c) the far alone from the rear corner seen from Bloomfield Ave (north-east)
    look_from((-38, 46, 1.7 + 0.15), (0, 9, 7.5), 50)
    show(False, True)
    path = PREV + "union-hotel-far-rear.png"
    render(path, 1280, 960)
    written.append(path)
finally:
    for o, ms in mats.items():
        for i, m in enumerate(ms):
            o.data.materials[i] = m
    for o, hr in hidden.items():
        if o.name in bpy.data.objects:
            o.hide_render = hr
    for name, state in render_state.items():
        if bpy.data.collections.get(name):
            bpy.data.collections[name].hide_render = state
    scene.camera = saved["camera"]
    try:
        scene.render.engine = saved["engine"]
    except TypeError:
        pass
    scene.view_settings.view_transform = saved["vt"]
    scene.view_settings.look = saved["look"]
    scene.render.resolution_x, scene.render.resolution_y = saved["rx"], saved["ry"]
    scene.render.resolution_percentage = saved["pct"]
    scene.render.film_transparent = saved["film"]
    scene.render.image_settings.file_format = saved["fmt"]
    scene.render.image_settings.color_mode = saved["cmode"]
    bg.inputs[0].default_value = saved["bg"][0]
    bg.inputs[1].default_value = saved["bg"][1]
    import os
    if os.path.exists(TMP):
        os.remove(TMP)

for line in report:
    print(line)
for p in written:
    print("wrote", p)
