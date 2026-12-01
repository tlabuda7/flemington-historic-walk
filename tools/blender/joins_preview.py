"""
joins_preview.py - close views of the places where a backdrop model's ground meets the ground that
js/ground.js draws (Main St z -180 and z +80), to compare a model before / after a change.

Unlike street_ends_preview.py this works from the exported files (GLB + lightmap), not from the
open .blend, so the "before" state can be rendered from the safety copies at any time:

    JP_JOBS = [dict(tag="after",
                    models=[(glb_path, lightmap_path, intensity), ...],
                    views={"south-20m": dict(eye=(x, y, z), target=(x, y, z), lens=22, w=1280, h=560), ...},
                    out=r"<folder>\\joins-")]          # writes <out><view>-<tag>.png
    exec(open(r"<project>/tools/blender/joins_preview.py", encoding="utf8").read())

Eye and target are SCENE coordinates (x east, y up, z south). EEVEE, view transform "Standard".
The models are drawn as the web page's `baked-lighting` does (colour x lightmap x intensity, unlit).
Context:
  * the scene's own ground within 40 m of the two joins, ported from js/ground.js: the crowned road
    with its damp vertex colours, the walks (concrete 3 m / bluestone flags 3.6 m), the granite curb
    (top strip + face, the scene's UVs), the earth lane by 24 Main and the Higgins Ave mouth, each
    drawn  texture x K  (K = tools/blender/ground_match.py; curb faces K x R(n));
  * the built neighbours at the two ends with their own lightmaps.
Everything it adds lives in the collection "JP_Preview" and is deleted again at the end; camera,
engine, view transform, resolution and the render visibility of the collections are restored.
"""

import math
import bpy
import numpy as np
from mathutils import Vector

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
M = PROJECT + r"\assets\models" + "\\"
T = PROJECT + r"\assets\textures" + "\\"
K = np.array([2.03, 1.53, 0.97])
NEIGHBOURS = [  # glb, lightmap, intensity (index.html), scene position, rotation y
    ("store-27.glb", "store-27-lightmap.jpg", 0.8992, (-10.30, 0.15, -158.49), 90),
    ("block-24-30.glb", "block-24-30-lightmap.jpg", 1.1509, (7.29, 0.15, -152.365), -90),
    ("store-100-102.glb", "store-100-102-lightmap.jpg", 1.1366, (10.30, 0.15, 52.01), -90),
    ("store-106.glb", "store-106-lightmap.jpg", 1.1209, (8.06, 0.15, 58.80), -90),
    ("sidestreet-southeast.glb", "sidestreet-southeast-lightmap.jpg", 1.0105, (0.0, 0.0, 0.0), 0),
]

# ---- js/ground.js, ported ------------------------------------------------------------------
Y_ROAD, CROWN, Y_WALK, Y_CURB, CURB_W = 0.01, 0.10, 0.15, 0.16, 0.24


def line(points):
    def fn(z):
        if z <= points[0][0]:
            return points[0][1]
        for (z0, x0), (z1, x1) in zip(points, points[1:]):
            if z <= z1:
                return x0 + (x1 - x0) * (z - z0) / (z1 - z0)
        return points[-1][1]
    fn.breaks = [p[0] for p in points]
    return fn


WEST_EDGE = line([(-180, -6.40), (-1.5, -6.40), (10.2, -4.55), (65, -4.24), (80, -4.19)])
EAST_EDGE = line([(-180, 3.51), (-89.9, 6.40), (80, 6.40)])
CROWN_X = line([(-180, -1.45), (-89.9, 0), (0, 0), (10.4, 0.93), (65, 1.08), (80, 1.08)])
WEST_BACK_S = line([(10.4, -8.15), (65, -7.84), (80, -7.76)])
EAST_BACK_N = line([(-180, 6.36), (-164, 6.87), (-163.999, 7.40), (-140.9, 7.40)])

SKY = np.array([1.0, 0.8714, 0.6584])
GROUND = np.array([0.1946, 0.1144, 0.0595])
SUN = np.array([1.0, 0.6939, 0.3663])
SUN_DIR = np.array([-40.0, 35.0, 25.0]) / np.linalg.norm([-40.0, 35.0, 25.0])


def side_light(n):
    up = 1.3 * SKY + 1.8 * SUN * SUN_DIR[1]
    side = 1.3 * (SKY * (0.5 + 0.5 * n[1]) + GROUND * (0.5 - 0.5 * n[1])) + 1.8 * SUN * max(0.0, float(np.dot(n, SUN_DIR)))
    return K * side / up


def stations(z0, z1, fns, step=None, extra=()):
    zs = {z0, z1}
    for f in fns:
        zs |= {z for z in getattr(f, "breaks", ()) if z0 < z < z1}
    zs |= {z for z in extra if z0 < z < z1}
    if step:
        z = math.ceil(z0 / step) * step
        while z < z1:
            if z > z0:
                zs.add(z)
            z += step
    return sorted(zs)


class Geo:
    """faces with scene-coordinate corners (x, y, z), uv and a light colour per corner"""
    def __init__(self):
        self.faces = []

    def face(self, pts, uvs, cols):
        self.faces.append((pts, uvs, cols))

    def flat(self, outline, y, tile, col=K, uv=None):
        uv = uv or (lambda x, z: (x / tile, z / tile))
        self.face([(x, y, z) for x, z in outline], [uv(x, z) for x, z in outline], [col] * len(outline))

    def build(self, name, mat, coll):
        me = bpy.data.meshes.new(name)
        verts, faces = [], []
        for pts, uvs, cols in self.faces:
            faces.append(list(range(len(verts), len(verts) + len(pts))))
            verts += [(x, -z, y) for x, y, z in pts]
        me.from_pydata(verts, [], faces)
        uvl = me.uv_layers.new(name="UVMap")
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
        li = 0
        for pts, uvs, cols in self.faces:
            for uv, c in zip(uvs, cols):
                uvl.data[li].uv = uv
                ca.data[li].color = (*c, 1.0)
                li += 1
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        return ob


def tex_mat(name, path):
    """unlit: texture x the corner colour "Col" (two-sided)"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    uv = N("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    t = N("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path, check_existing=True)
    L(uv.outputs["UV"], t.inputs["Vector"])
    a = N("ShaderNodeAttribute")
    a.attribute_name = "Col"
    mx = N("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs["Factor"].default_value = 1.0
    L(t.outputs["Color"], mx.inputs[6])
    L(a.outputs["Color"], mx.inputs[7])
    e = N("ShaderNodeEmission")
    o = N("ShaderNodeOutputMaterial")
    L(mx.outputs[2], e.inputs["Color"])
    L(e.outputs["Emission"], o.inputs["Surface"])
    return m


def road(g, z0, z1, mouth_w=lambda z: False, mouth_e=lambda z: False, extra=()):
    damp = K * np.array([0.78, 0.76, 0.74])
    rows = []
    for z in stations(z0, z1, [WEST_EDGE, EAST_EDGE, CROWN_X], 5, extra):
        c, w, e = CROWN_X(z), WEST_EDGE(z), EAST_EDGE(z)
        row = []
        for t in (-1, -1 + 0.5 / (c - w), -0.6, -0.3, 0, 0.3, 0.6, 1 - 0.5 / (e - c), 1):
            x = c + t * (c - w) if t < 0 else c + t * (e - c)
            d = (t == -1 and not mouth_w(z)) or (t == 1 and not mouth_e(z))
            row.append(((x, Y_ROAD + CROWN * (1 - t * t), z), ((x - c) / 6.4, z / 6.4), damp if d else K))
        rows.append(row)
    for r0, r1 in zip(rows, rows[1:]):
        for j in range(1, 9):
            q = [r0[j - 1], r0[j], r1[j], r1[j - 1]]
            g.face([p[0] for p in q], [p[1] for p in q], [p[2] for p in q])


def walk(g, z0, z1, front, back, tile):
    zs = stations(z0, z1, [front, back])
    for a, b in zip(zs, zs[1:]):
        g.flat([(front(a), a), (back(a), a), (back(b), b), (front(b), b)], Y_WALK, tile)


def curb(g, pts, dist0=0.0):
    """pts: [x, z, drop] with the walk on the left, as js/ground.js curb(); dist0 = the distance
    already run when this piece starts (keeps the scene's u)"""
    n = len(pts)
    normals = []
    for a, b in zip(pts, pts[1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dz)
        normals.append((-dz / ln, dx / ln))
    rows, dist = [], dist0
    for i, p in enumerate(pts):
        a, b = normals[max(0, i - 1)], normals[min(n - 2, i)]
        nx, nz = a[0] + b[0], a[1] + b[1]
        ln = math.hypot(nx, nz)
        nx, nz = nx / ln, nz / ln
        w = CURB_W / max(0.5, nx * a[0] + nz * a[1])
        if i:
            dist += math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1])
        y = Y_CURB - 0.11 * (p[2] if len(p) > 2 else 0)
        rows.append((p[0], p[1], p[0] + nx * w, p[1] + nz * w, y, dist / 8))
    for i in range(1, n):
        r0, r1 = rows[i - 1], rows[i]
        g.face([(r0[0], r0[4], r0[1]), (r0[2], r0[4], r0[3]), (r1[2], r1[4], r1[3]), (r1[0], r1[4], r1[1])],
               [(r0[5], 0.05), (r0[5], 0.95), (r1[5], 0.95), (r1[5], 0.05)], [K] * 4)
        nrm = normals[i - 1]
        lit = side_light(np.array([-nrm[0], 0.0, -nrm[1]]))
        g.face([(r0[0], Y_ROAD - 0.04, r0[1]), (r0[0], r0[4], r0[1]), (r1[0], r1[4], r1[1]), (r1[0], Y_ROAD - 0.04, r1[1])],
               [(r0[5], 0.75), (r0[5], 0.05), (r1[5], 0.05), (r1[5], 0.75)], [lit] * 4)


def edge_points(edge, za, zb):
    zs = stations(min(za, zb), max(za, zb), [edge])
    if za > zb:
        zs.reverse()
    return [(edge(z), z, 0) for z in zs]


def scene_ground(coll):
    g = {k: Geo() for k in ("road", "concrete", "flags", "curb", "soft", "grass")}
    # north of the north join: z -180 .. -140
    road(g["road"], -180, -140)
    walk(g["concrete"], -180, -140, WEST_EDGE, lambda z: -10.30, 3.0)
    walk(g["flags"], -180, -140.9, EAST_EDGE, EAST_BACK_N, 3.6)
    curb(g["curb"], edge_points(WEST_EDGE, -180, -140))
    curb(g["curb"], edge_points(EAST_EDGE, -140, -180), dist0=146.431 - 90.1463 * 40 / 90.1)
    earth = K * np.array([0.2623, 0.1981, 0.1221])              # #8c7b62
    g["soft"].flat([(6.3, -180), (10.35, -180), (10.35, -140.9), (6.3, -140.9)], 0.012, 2.0, earth)
    # south join: z 40 .. 80
    mouth_e = lambda z: 62.4 < z < 68.4
    road(g["road"], 40, 80, mouth_e=mouth_e, extra=(62.4, 63.0, 67.8, 68.4))
    g["road"].flat([(6.40, 68.4), (6.9, 67.9), (40, 67.9), (40, 62.9), (6.9, 62.9), (6.40, 62.4)], Y_ROAD, 6.4,
                   uv=lambda x, z: ((z - 65.4) / 6.4 + 0.5, x / 6.4))
    walk(g["concrete"], 40, 80, WEST_EDGE, WEST_BACK_S, 3.0)
    walk(g["concrete"], 40, 62.1, EAST_EDGE, lambda z: 10.30, 3.0)
    g["concrete"].flat([(6.40, 62.1), (6.9, 62.1), (6.9, 62.9), (6.40, 62.4)], Y_WALK, 3.0)
    g["concrete"].flat([(6.40, 68.4), (6.9, 67.9), (6.9, 68.7), (9.3, 68.7), (9.3, 80), (6.40, 80)], Y_WALK, 3.0)
    g["soft"].flat([(6.9, 62.1), (40, 62.1), (40, 62.9), (6.9, 62.9)], Y_WALK, 2.0, earth)
    g["soft"].flat([(6.9, 67.9), (40, 67.9), (40, 68.7), (6.9, 68.7)], Y_WALK, 2.0, earth)
    g["grass"].flat([(-13.0, 26.4), (-7.9, 26.4), (-7.9, 58.4), (-13.0, 58.4)], 0.015, 2.0)
    curb(g["curb"], edge_points(WEST_EDGE, 40, 80), dist0=126.204 - 15.00008 - 54.8009 * 25 / 54.8)
    curb(g["curb"], edge_points(EAST_EDGE, 80, 68.4) + [(6.9, 67.9, 0), (40, 67.9, 0)])
    curb(g["curb"], [(40, 62.9, 0), (6.9, 62.9, 0)] + edge_points(EAST_EDGE, 62.4, 40))
    curb(g["curb"], [(6.40, 68.4, 1), (6.40, 62.4, 1)])
    files = {"road": "ground/road_oiled_earth.jpg", "concrete": "polyhaven/sidewalk_concrete.jpg",
             "flags": "ground/walk_bluestone_flags.jpg", "curb": "ground/curb_stone.jpg",
             "soft": "ground/ground_detail.jpg", "grass": "ground/grass_lawn.jpg"}
    for k, geo in g.items():
        geo.build("JP_ground_" + k, tex_mat("JP_" + k, T + files[k].replace("/", "\\")), coll)
    # far ground under everything
    far = Geo()
    far.flat([(-600, -600), (600, -600), (600, 600), (-600, 600)], -0.06, 2.0, np.array([0.15, 0.14, 0.08]) / 0.586)
    far.build("JP_far", tex_mat("JP_far", T + r"ground\ground_detail.jpg"), coll)


# ---- models drawn as `baked-lighting` does ---------------------------------------------------
def sock(socks, name):
    return next(x for x in socks if x.name == name and x.type == "RGBA")


def baked_material(src, lm_image, lm_scale, lm_uv, uv0_name):
    mat = bpy.data.materials.new("JP_m_" + src.name)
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
    src_tex = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    src_tint = next((n for n in src.node_tree.nodes if n.type == "MIX" and n.blend_type == "MULTIPLY"), None)
    bsdf = next((n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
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


def add_model(coll, glb, lightmap, intensity, pos=(0, 0, 0), rot=0, tag=""):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb)
    img = bpy.data.images.load(lightmap, check_existing=False)
    img.colorspace_settings.name = "sRGB"
    objs = [o for o in bpy.data.objects if o not in before]
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
        o.name = "JP_" + tag + o.name
        if o.parent is None:
            o.rotation_mode = "XYZ"
            o.location = (pos[0], -pos[2], pos[1])
            o.rotation_euler = (0, 0, math.radians(rot))
        if o.type == "MESH":
            uvs = [u.name for u in o.data.uv_layers]
            for i, m in enumerate(list(o.data.materials)):
                if len(uvs) > 1:
                    o.data.materials[i] = baked_material(m, img, intensity, uvs[1], uvs[0])
    return objs


def jp_run(jobs):
    scene = bpy.context.scene
    known = {k: set(getattr(bpy.data, k)) for k in ("objects", "meshes", "materials", "images", "cameras")}
    coll = bpy.data.collections.new("JP_Preview")
    scene.collection.children.link(coll)
    saved = dict(camera=scene.camera, engine=scene.render.engine, vt=scene.view_settings.view_transform,
                 look=scene.view_settings.look, rx=scene.render.resolution_x, ry=scene.render.resolution_y,
                 pct=scene.render.resolution_percentage, path=scene.render.filepath)
    render_state = {c.name: c.hide_render for c in bpy.data.collections}
    world = scene.world
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    saved_bg = (tuple(bg.inputs[0].default_value), bg.inputs[1].default_value)
    written = []
    try:
        for c in bpy.data.collections:
            c.hide_render = c != coll
        scene_ground(coll)
        for glb, lmf, inten, pos, rot in NEIGHBOURS:
            add_model(coll, M + glb, T + lmf, inten, pos, rot, "ctx_")
        cam_data = bpy.data.cameras.new("JP_Cam")
        cam = bpy.data.objects.new("JP_Cam", cam_data)
        coll.objects.link(cam)
        cam_data.clip_start, cam_data.clip_end = 0.05, 1500
        cam_data.sensor_fit = "HORIZONTAL"
        cam_data.sensor_width = 36
        bg.inputs[0].default_value = (0.62, 0.70, 0.80, 1)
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
        for job in jobs:
            objs = []
            for glb, lmf, inten in job["models"]:
                objs += add_model(coll, glb, lmf, inten, tag="model_")
            for name, v in job["views"].items():
                eye = Vector((v["eye"][0], -v["eye"][2], v["eye"][1]))
                tgt = Vector((v["target"][0], -v["target"][2], v["target"][1]))
                cam.location = eye
                cam.rotation_euler = (tgt - eye).to_track_quat("-Z", "Y").to_euler()
                cam_data.lens = v.get("lens", 24)
                scene.render.resolution_x, scene.render.resolution_y = v.get("w", 1280), v.get("h", 720)
                scene.render.filepath = job["out"] + name + "-" + job["tag"] + ".png"
                bpy.ops.render.render(write_still=True)
                written.append(scene.render.filepath)
            for o in objs:
                bpy.data.objects.remove(o, do_unlink=True)
    finally:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(coll)
        for k in ("objects", "meshes", "materials", "images", "cameras"):
            for d in [d for d in getattr(bpy.data, k) if d not in known[k] and d.users == 0]:
                getattr(bpy.data, k).remove(d)
        for name, state in render_state.items():
            if bpy.data.collections.get(name):
                bpy.data.collections[name].hide_render = state
        bg.inputs[0].default_value, bg.inputs[1].default_value = saved_bg
        scene.camera = saved["camera"]
        scene.render.engine = saved["engine"]
        scene.view_settings.view_transform = saved["vt"]
        scene.view_settings.look = saved["look"]
        scene.render.resolution_x, scene.render.resolution_y = saved["rx"], saved["ry"]
        scene.render.resolution_percentage = saved["pct"]
        scene.render.filepath = saved["path"]
    print("joins previews written:", *written, sep="\n  ")
    return written


if globals().get("JP_JOBS"):
    jp_run(JP_JOBS)
