"""
southwest_houses_preview.py - review previews of the baked south-west houses (run after
southwest_houses_bake.py). Same method as street_ends_preview.py.

    exec(open(r"<project>/tools/blender/southwest_houses_preview.py", encoding="utf8").read())

EEVEE, view transform "Standard", every material of the model swapped for an unlit emission of
colour x lightmap x LIGHTMAP_SCALE (the web page's `baked-lighting` maths). Context, drawn the
same way: street-ends.glb (lawn, walk, road south of z 80, the east-side buildings), 95-97 Main,
100-102 / 106 Main and the south-east backdrop with their own lightmaps; the landscape's `Town`
silhouettes; flat planes for the Main St road and walks that js/ground.js draws (z .. 80);
backdrop-tree.glb at the scene's positions on the west side (without btree-end-20, which the
integrator removes), lit by a preview sun. Writes assets/models/previews/southwest-houses-*.png
(1280 px wide). No reference photo is read or written. Camera, engine, view transform,
resolution and the model's materials are restored.

Scene -> Blender: (x, y, z) -> (x, -z, y).
"""

import math
import bpy
from mathutils import Vector

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
PREV = PROJECT + r"\assets\models\previews" + "\\"
LIGHTMAP = PROJECT + r"\assets\textures\southwest-houses-lightmap.jpg"
M = PROJECT + r"\assets\models" + "\\"
T = PROJECT + r"\assets\textures" + "\\"
CONTEXT = [  # glb, lightmap, intensity, scene position (index.html), rotation y
    ("street-ends.glb", "street-ends-lightmap.jpg", 2.03, (0.0, 0.0, 0.0), 0),
    ("house-95-97.glb", "house-95-97-lightmap.jpg", 1.0812, (-13.00, 0.02, 54.01), 90),
    ("store-100-102.glb", "store-100-102-lightmap.jpg", 1.1366, (10.30, 0.15, 52.01), -90),
    ("store-106.glb", "store-106-lightmap.jpg", 1.1209, (8.06, 0.15, 58.80), -90),
    ("sidestreet-southeast.glb", "sidestreet-southeast-lightmap.jpg", 1.0105, (0.0, 0.0, 0.0), 0),
]
TREE_GLB = M + "backdrop-tree.glb"
# (x, z, scale, y): index.html `#backdrop-trees-south-end` without btree-end-20
TREES = [(-10.8, 70.0, 2.2, 0.15), (-12.8, 80.0, 2.3, 0.15), (-10.8, 89.0, 2.3, 0.15), (-10.8, 108.0, 2.2, 0.15),
         (-10.8, 127.0, 2.3, 0.15), (-10.8, 146.0, 2.2, 0.15), (12.6, 112.0, 1.4, 0.15), (40.0, 98.0, 2.2, 0.15),
         (40.0, 145.0, 2.1, 0.15), (16.0, 182.0, 2.3, 0.15), (24.0, 196.0, 2.2, 0.15)]

scene = bpy.context.scene
r_obj = bpy.data.objects["SouthwestHouses"]
mesh = r_obj.data
scale = float(r_obj.get("lightmap_scale", 1.0))

pcol = bpy.data.collections.get("SWP_Preview")
if not pcol:
    pcol = bpy.data.collections.new("SWP_Preview")
    scene.collection.children.link(pcol)
tcol = bpy.data.collections.get("SWP_PreviewTrees")
if not tcol:
    tcol = bpy.data.collections.new("SWP_PreviewTrees")
    scene.collection.children.link(tcol)
pcol.hide_viewport = pcol.hide_render = False
cam_data = bpy.data.cameras.get("SWP_Cam") or bpy.data.cameras.new("SWP_Cam")
cam = bpy.data.objects.get("SWP_Cam") or bpy.data.objects.new("SWP_Cam", cam_data)
if cam.name not in pcol.objects:
    pcol.objects.link(cam)
cam_data.clip_end = 1500
cam_data.sensor_fit = "HORIZONTAL"
cam_data.sensor_width = 36

lm_img = bpy.data.images.load(LIGHTMAP, check_existing=True)
lm_img.reload()
lm_img.colorspace_settings.name = "sRGB"


def sock(socks, name):
    return next(x for x in socks if x.name == name and x.type == "RGBA")


def preview_material(src, lm_image, lm_scale, lm_uv, uv0_name):
    mat = bpy.data.materials.new("SWP_" + src.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial")
    emit = N("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = lm_scale
    uv1 = N("ShaderNodeUVMap")
    uv1.uv_map = lm_uv
    lm = N("ShaderNodeTexImage")
    lm.image = lm_image
    L(uv1.outputs["UV"], lm.inputs["Vector"])
    mix = N("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    src_tex = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None) if src.node_tree else None
    src_tint = next((n for n in src.node_tree.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"),
                    None) if src.node_tree else None
    bsdf = next((n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if src.node_tree else None
    if src_tex:
        uv0 = N("ShaderNodeUVMap")
        uv0.uv_map = uv0_name
        tex = N("ShaderNodeTexImage")
        tex.image = src_tex.image
        L(uv0.outputs["UV"], tex.inputs["Vector"])
        colour = tex.outputs["Color"]
        if src_tint:
            t = N("ShaderNodeMix")
            t.data_type = "RGBA"
            t.blend_type = "MULTIPLY"
            t.inputs["Factor"].default_value = 1.0
            L(colour, sock(t.inputs, "A"))
            sock(t.inputs, "B").default_value = sock(src_tint.inputs, "B").default_value
            colour = sock(t.outputs, "Result")
        L(colour, sock(mix.inputs, "A"))
    elif bsdf:
        sock(mix.inputs, "A").default_value = bsdf.inputs["Base Color"].default_value
    L(lm.outputs["Color"], sock(mix.inputs, "B"))
    L(sock(mix.outputs, "Result"), emit.inputs["Color"])
    L(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def unlit(name, rgb):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*rgb, 1)
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs["Emission"], o.inputs["Surface"])
    return m


def sbox(name, x0, x1, z0, z1, y0, y1, mat):
    """scene-coordinate box (context, unlit)"""
    o = bpy.data.objects.get(name)
    if o:
        bpy.data.objects.remove(o, do_unlink=True)
    me = bpy.data.meshes.new(name)
    v = [(x, -z, y) for y in (y0, y1) for z in (z0, z1) for x in (x0, x1)]
    me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    pcol.objects.link(o)


# context ground (js/ground.js area: Main St z -180 .. 80) and the two placeholders south of Court St
sbox("SWP_Disc", -600, 600, -600, 600, -0.05, 0.0, unlit("SWP_DiscMat", (0.15, 0.14, 0.08)))
def unlit_tex(name, path, tile, k=(2.03, 1.53, 0.97)):
    """js/ground.js's lit ground: map (world-metre tile) x K (tools/blender/ground_match.py)"""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    g = nt.nodes.new("ShaderNodeNewGeometry")
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "SCALE"
    vm.inputs["Scale"].default_value = 1.0 / tile
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path, check_existing=True)
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs["Factor"].default_value = 1.0
    mx.inputs[7].default_value = (*k, 1)
    e = nt.nodes.new("ShaderNodeEmission")
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(g.outputs["Position"], vm.inputs[0])
    nt.links.new(vm.outputs["Vector"], t.inputs["Vector"])
    nt.links.new(t.outputs["Color"], mx.inputs[6])
    nt.links.new(mx.outputs[2], e.inputs["Color"])
    nt.links.new(e.outputs["Emission"], o.inputs["Surface"])
    return m


# QA 2026-11-30: road and walks drawn as the scene does (texture x K), so the joins can be judged
road = unlit_tex("SWP_RoadMat", T + "ground/road_oiled_earth.jpg", 6.4)
sbox("SWP_MainRoad", -6.4, 6.4, -180, 80, 0.0, 0.01, road)
walk = unlit_tex("SWP_WalkMat", T + "polyhaven/sidewalk_concrete.jpg", 3.0)
sbox("SWP_WalkW", -10.3, -6.4, -180, 10.4, 0.0, 0.15, walk)
sbox("SWP_WalkWS", -7.76, -4.4, 10.4, 80, 0.0, 0.15, walk)
sbox("SWP_WalkE", 6.4, 10.3, -164, 62.1, 0.0, 0.15, walk)
sbox("SWP_WalkEN", 3.5, 6.36, -180, -164, 0.0, 0.15, walk)
sbox("SWP_WalkES", 6.4, 9.3, 68.7, 80, 0.0, 0.15, walk)
# QA follow-up: the scene's stone curbs (js/ground.js: curb_stone.jpg mean x the scene light on the
# top / on a face turned east (no sun) / west (sun); numbers as tools/blender/ground_match.py)
_ctop = unlit("SWP_CurbTop", (0.540, 0.399, 0.234))
_cface = {1: unlit("SWP_CurbFaceE", (0.177, 0.136, 0.087)), -1: unlit("SWP_CurbFaceW", (0.456, 0.317, 0.171))}
def scurb(name, x, z0, z1, side):
    """side = +1: walk on the west (face looks east), -1: walk on the east"""
    sbox(name + "T", min(x, x - side * 0.24), max(x, x - side * 0.24), z0, z1, 0.15, 0.16, _ctop)
    sbox(name + "F", min(x, x + side * 0.003), max(x, x + side * 0.003), z0, z1, -0.03, 0.16, _cface[side])
scurb("SWP_CurbW", -6.4, -180, -1.5, 1)
scurb("SWP_CurbWS", -4.4, 10.4, 80, 1)
scurb("SWP_CurbE", 6.4, -164, 62.1, -1)
scurb("SWP_CurbES", 6.4, 68.7, 80, -1)
earth = unlit("SWP_EarthMat", (0.23, 0.19, 0.13))
sbox("SWP_LaneN", 6.3, 10.35, -180, -140.9, 0.0, 0.012, earth)
sbox("SWP_HigginsRoad", 6.4, 40.0, 62.9, 67.9, 0.0, 0.01, road)
sbox("SWP_HigginsN", 6.9, 40.0, 62.1, 62.9, 0.0, 0.15, earth)
sbox("SWP_HigginsS", 6.9, 40.0, 67.9, 68.7, 0.0, 0.15, earth)
sbox("SWP_Yards9197", -13.0, -7.9, 26.4, 58.4, 0.0, 0.015, unlit("SWP_LawnMat", (0.20, 0.25, 0.10)))

# the landscape's Town silhouettes (unlit vertex colours), as in the scene
for o in [o for o in pcol.objects if o.name.startswith("SWP_Town")]:
    bpy.data.objects.remove(o, do_unlink=True)
_before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=M + "landscape.glb")
for o in [o for o in bpy.data.objects if o not in _before]:
    if o.name.startswith("landscape_town"):
        for c in list(o.users_collection):
            c.objects.unlink(o)
        pcol.objects.link(o)
        o.name = "SWP_Town"
        tm = bpy.data.materials.new("SWP_TownMat")
        tm.use_nodes = True
        tn = tm.node_tree
        tn.nodes.clear()
        va = tn.nodes.new("ShaderNodeVertexColor")
        te = tn.nodes.new("ShaderNodeEmission")
        to = tn.nodes.new("ShaderNodeOutputMaterial")
        tn.links.new(va.outputs["Color"], te.inputs["Color"])
        tn.links.new(te.outputs["Emission"], to.inputs["Surface"])
        o.data.materials.clear()
        o.data.materials.append(tm)
    else:
        bpy.data.objects.remove(o, do_unlink=True)

# the built neighbours with their own lightmaps
for o in [o for o in pcol.objects if o.name.startswith("SWP_CTX")]:
    bpy.data.objects.remove(o, do_unlink=True)
for glb, lmf, inten, (px, py, pz), rot in CONTEXT:
    _before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=M + glb)
    img = bpy.data.images.load(T + lmf, check_existing=True)
    img.colorspace_settings.name = "sRGB"
    for o in [o for o in bpy.data.objects if o not in _before]:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        pcol.objects.link(o)
        o.name = "SWP_CTX_" + glb[:-4]
        if o.parent is None:
            o.rotation_mode = "XYZ"
            o.location = (px, -pz, py)
            o.rotation_euler = (0, 0, math.radians(rot))
        if o.type == "MESH":
            uvs = [u.name for u in o.data.uv_layers]
            for i, m in enumerate(list(o.data.materials)):
                if len(uvs) > 1:
                    o.data.materials[i] = preview_material(m, img, inten, uvs[1], uvs[0])

# trees (only for the "-trees" views)
for o in list(tcol.objects):
    bpy.data.objects.remove(o, do_unlink=True)
_before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=TREE_GLB)
tree_src = [o for o in bpy.data.objects if o not in _before]
for o in tree_src:
    for c in list(o.users_collection):
        c.objects.unlink(o)
roots = [o for o in tree_src if o.parent is None]
for i, (x, z, s, ty) in enumerate(TREES):
    for r in roots:
        for src in [r] + list(r.children_recursive):
            if src.type != "MESH":
                continue
            d = bpy.data.objects.new("SWP_Tree%d_%s" % (i, src.name), src.data)
            d.matrix_world = src.matrix_world.copy()
            d.location = Vector((x, -z, ty)) + d.location * s
            d.scale = d.scale * s
            d.rotation_euler.z += math.radians(90 * (i % 4))
            tcol.objects.link(d)
sun = bpy.data.objects.get("SWP_Sun") or bpy.data.objects.new("SWP_Sun", bpy.data.lights.new("SWP_Sun", "SUN"))
if sun.name not in tcol.objects:
    tcol.objects.link(sun)
sun.data.energy = 3.0
sun.data.color = (1.0, 0.85, 0.66)
sun.rotation_euler = (-Vector((-0.90, -0.40, 0.36)).normalized()).to_track_quat("-Z", "Y").to_euler()

# --- remember and change settings ----------------------------------------------
originals = list(mesh.materials)
previews = [preview_material(m, lm_img, scale, "Lightmap", "UVMap") for m in originals]
saved = dict(camera=scene.camera, engine=scene.render.engine, vt=scene.view_settings.view_transform,
             look=scene.view_settings.look, rx=scene.render.resolution_x, ry=scene.render.resolution_y,
             pct=scene.render.resolution_percentage)
render_state = {c.name: c.hide_render for c in bpy.data.collections}
loose_state = {o.name: o.hide_render for o in scene.collection.objects}
for o in scene.collection.objects:
    o.hide_render = True
for i, m in enumerate(previews):
    mesh.materials[i] = m
world = scene.world
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
saved_bg = (tuple(bg.inputs[0].default_value), bg.inputs[1].default_value)
bg.inputs[0].default_value = (0.42, 0.55, 0.78, 1)
bg.inputs[1].default_value = 1.0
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


def S(x, y, z):
    return (x, -z, y)


VIEWS = {
    # the three walk-limit viewpoints, eye 1.6 m, looking south
    "view-west-walk":   dict(eye=S(-8.5, 1.6, 60), target=S(-14.0, 5.0, 120), lens=24, h=720, trees=True),
    "view-road":        dict(eye=S(0.0, 1.6, 60), target=S(-14.0, 5.0, 115), lens=24, h=720, trees=True),
    "view-east-walk":   dict(eye=S(8.5, 1.6, 60), target=S(-16.0, 5.0, 112), lens=24, h=720, trees=True),
    "view-east-walk-zoom": dict(eye=S(8.5, 1.6, 60), target=S(-18.0, 6.0, 138), lens=60, h=720, trees=True),
    "view-no-trees":    dict(eye=S(8.5, 1.6, 60), target=S(-16.0, 5.0, 112), lens=24, h=720),
    # closer views of the four street fronts (not reachable in the scene; for the review)
    "front-111":        dict(eye=S(4.0, 1.6, 90.0), target=S(-22.0, 6.0, 97.8), lens=30, h=900),
    "front-115":        dict(eye=S(6.0, 1.6, 112.0), target=S(-21.0, 6.5, 118.0), lens=30, h=900),
    "front-119":        dict(eye=S(6.0, 1.6, 141.3), target=S(-22.0, 6.0, 141.3), lens=30, h=900),
    "front-123":        dict(eye=S(10.0, 1.6, 156.0), target=S(-14.0, 6.0, 161.0), lens=28, h=900),
    "front":            dict(eye=S(60.0, 30.0, 130.0), target=S(-22.0, 4.0, 133.0), lens=30, h=640),
    "three-quarter":    dict(eye=S(30.0, 26.0, 62.0), target=S(-22.0, 3.0, 135.0), lens=30, h=800),
    "detail":           dict(eye=S(-9.0, 1.6, 141.3), target=S(-22.0, 4.2, 141.3), lens=30, h=900),
    # from roughly the viewpoints of the primary reference photos
    "match-hawke-card":  dict(eye=S(-4.5, 1.6, 84.0), target=S(-24.0, 6.4, 97.0), lens=35, h=820),
    "match-large-1908":  dict(eye=S(3.0, 1.6, 139.0), target=S(-22.0, 5.6, 141.3), lens=35, h=830),
    "match-habs-nj396":  dict(eye=S(-2.0, 1.6, 156.0), target=S(-24.0, 6.0, 140.0), lens=35, h=920),
    "top":              dict(eye=S(-26.0, 190.0, 135.0), target=S(-26.0, 0.0, 134.99), lens=50, h=1500),
}
VIEWS = globals().get("PREVIEW_VIEWS") or VIEWS
PREFIX = globals().get("PREVIEW_PREFIX") or "southwest-houses-"
written = []
try:
    for name, v in VIEWS.items():
        for c in bpy.data.collections:
            c.hide_render = c.name not in ("SouthwestHouses", "SWP_Preview") + (
                ("SWP_PreviewTrees",) if v.get("trees") else ())
        eye, target = Vector(v["eye"]), Vector(v["target"])
        cam.location = eye
        cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
        cam_data.lens = v["lens"]
        scene.render.resolution_x, scene.render.resolution_y = 1280, v.get("h", 960)
        scene.render.filepath = PREV + PREFIX + name + ".png"
        bpy.ops.render.render(write_still=True)
        written.append(scene.render.filepath)
finally:
    for i, m in enumerate(originals):
        mesh.materials[i] = m
    for m in previews:
        bpy.data.materials.remove(m)
    for name, state in render_state.items():
        if bpy.data.collections.get(name):
            bpy.data.collections[name].hide_render = state
    for name, state in loose_state.items():
        if bpy.data.objects.get(name):
            bpy.data.objects[name].hide_render = state
    pcol.hide_render = pcol.hide_viewport = True
    tcol.hide_render = tcol.hide_viewport = True
    bg.inputs[0].default_value, bg.inputs[1].default_value = saved_bg
    scene.camera = saved["camera"] or cam
    scene.render.engine = saved["engine"]
    scene.view_settings.view_transform = saved["vt"]
    scene.view_settings.look = saved["look"]
    scene.render.resolution_x, scene.render.resolution_y = saved["rx"], saved["ry"]
    scene.render.resolution_percentage = saved["pct"]
print("previews written:", *written, sep="\n  ")
