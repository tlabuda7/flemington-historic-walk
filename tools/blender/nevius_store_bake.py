"""
nevius_store_bake.py - textures and baked lighting for the Nevius Store / Fulper's Dry
Goods Building (78 Main St), then export to assets/models/nevius-store.glb.

Run inside Blender:
    exec(open(r"<project>/tools/blender/nevius_store_bake.py").read())

Steps (pattern: bank_building_bake.py):
 1. Rebuild the geometry (nevius_store.py).
 2. Give every surface a CC0 colour texture tiled in real-world metres (box UVs). Seven
    materials (= seven draw calls): brick, trim, glass, dark, awning, window backs, shop interior. Brick and trim
    are multiplied by a constant colour (glTF baseColorFactor) to reach the spec colours.
    The awning canvas runs down the slope (U along the front, V down the canvas).
 3. Join the parts into one object, cut it along the wall planes and delete the faces
    nobody can see (inside walls, behind bands and quoins), then unwrap "Lightmap".
 4. Bake warm late-afternoon sun + sky (direct and bounced light) into one 2K lightmap
    with Cycles. East side of Main St (front faces west): the low WSW sun lights the front
    and the south wall; the north wall (Union Hotel side) is in shade.
 5. Bake a grime mask (splash near the ground, blotches, drip streaks, soot under the
    cornice, in the pediment and on the chimney top, side walls darker toward the rear,
    a cooler/greener shaded north base, worn step at the door, faded awning top, darker
    valance) and multiply it in.
 6. Export the GLB. Other collections are hidden from render during the bake.

Windows (PLAN.md "E. Windows that don't read as flat black"): every pane is a thin glass
face in its own material named `glass` (dark tint, alpha GLASS_ALPHA, roughness 0.05, alpha
blend) a few cm in front of a "window back" face (material NVR_WindowBack, UV'd onto one
cell of the shared atlas assets/textures/shared/window_backs.jpg). The window backs are
lightmapped like everything else; the glass keeps its Lightmap UVs (squeezed to almost
nothing) but is meant to be drawn by the scene WITHOUT the lightmap, with a sky reflection.
The glass is invisible to the hidden-face test and fully transparent during the bake, so
the backs behind it keep their faces and get their light.
v2 (owner, 2026-11-10): the atlas is darker with a reveal shadow per cell and muted blinds;
the shop-front panes (display windows, door glass, returns, transoms) moved to a seventh
material NVR_ShopInterior with the dedicated assets/textures/shared/shop_interior.jpg
(tools/prepare_shop_interior.py: perspective view of a dim dry-goods store); the glass
colour is a faint warm grey dust tint (GLASS_RGB).
Window displays trial (owner, 2026-11-11): behind the shop glass are real 3D display
spaces, partitions, goods and a short dim store space (nevius_store.py, object
NV_Displays). The shop-window glass is its own material `glass_shop` (GLASS_SHOP_RGB,
alpha 0.25; +1 draw call), and NVR_ShopInterior now points at the Nevius-only atlas
assets/textures/nevius-store/shop_display.jpg (tools/prepare_nevius_display.py: transoms,
the store's back picture, goods swatches; the shared shop_interior.jpg is no longer used
here). Display/store faces are never removed as hidden, are lightmapped at full scale
(store walls 0.5), and get no grime. Both glass materials are transparent during the bake.
"""

import json
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
PH = PROJECT + r"\assets\textures\polyhaven" + "\\"
CO = PROJECT + r"\assets\textures\county-offices" + "\\"
BB = PROJECT + r"\assets\textures\bank-building" + "\\"
NT = PROJECT + r"\assets\textures\nevius-store" + "\\"   # awning_canvas.jpg: tools/prepare_nevius_awning.py
WB = PROJECT + r"\assets\textures\shared\window_backs"
SI = PROJECT + r"\assets\textures\nevius-store\shop_display"   # displays trial: Nevius-only atlas
WB_CELLS = json.load(open(WB + ".json"))["cells"]
SI_CELLS = json.load(open(SI + ".json"))["cells"]      # transoms, store back, goods swatches
SI_INSET = 4 / 1024
GLASS_SHOP_ALPHA = 0.25
GLASS_SHOP_RGB = (0x14, 0x14, 0x12)     # displays trial: clearer shop-window glass
GLASS_ALPHA = 0.40
GLASS_RGB = (0x1A, 0x19, 0x16)       # v2: a faint warm grey dust tint (was a clean blue-black 0E1114)
GLB = PROJECT + r"\assets\models\nevius-store.glb"
LIGHTMAP = PROJECT + r"\assets\textures\nevius-store-lightmap.jpg"
LIGHTMAP_SIZE = 2048
SAMPLES = 384
TO_SUN = (0.40, -0.90, 0.36)          # east-side building (front faces west)
STORE_FILL_W = 120.0                   # displays trial: area light in the store space ceiling (W)
COLL, RIG, PREFIX = "NeviusStore", "NV_BakeRig", "NV_"

# 1. Geometry -----------------------------------------------------------------
exec(open(PROJECT + r"\tools\blender\nevius_store.py").read())

# 2. Materials ----------------------------------------------------------------


def srgb_to_lin(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def tint(avg, target):
    """Constant colour that turns a texture averaging `avg` (sRGB 0-255) into `target`."""
    return tuple(min(1.0, srgb_to_lin(t) / srgb_to_lin(a)) for a, t in zip(avg, target))


# part -> (texture file, metres per repeat, roughness, plain colour (linear) or None, tint or None)
TRIM_TARGET = (0xCF, 0xC4, 0xAA)       # spec #D8CDB4, a shade down so the sunlit cornice is not too bright
LOOK = {
    "Brick":  (PH + "red_brick.jpg", 1.4, 0.9, None, tint((142, 103, 80), (0x8E, 0x46, 0x32))),
    "Trim":   (PH + "trim_paint_cream.jpg", 2.0, 0.7, None, tint((230, 218, 191), TRIM_TARGET)),
    "Glass":  (None, 1.0, 0.05, tuple(srgb_to_lin(c) for c in GLASS_RGB), None),
    "Dark":   (CO + "door_varnish_dark.jpg", 0.8, 0.5, None, None),
    "Awning": (NT + "awning_canvas.jpg", 0.6, 0.9, None, None),   # plain pale canvas (1912 card)
    "WindowBack": (WB + ".jpg", 1.0, 0.9, None, None),       # UVs from WB_FRAMES, not tiled
    "ShopInterior": (SI + ".jpg", 1.0, 0.9, None, None),     # transoms (UVs from WB_FRAMES) + displays
    "Display": (SI + ".jpg", 1.0, 0.9, None, None),          # same final material as ShopInterior
    "GlassShop": (None, 1.0, 0.05, tuple(srgb_to_lin(c) for c in GLASS_SHOP_RGB), None),
}
GLASS_KEYS = {"Glass": "glass", "GlassShop": "glass_shop"}


def textured_material(name, image_file, roughness, colour, factor):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = roughness
    if image_file:
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(image_file, check_existing=True)
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        if factor:
            # texture x constant colour: the glTF exporter writes this as baseColorFactor
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            sock = lambda socks, n: next(x for x in socks if x.name == n and x.type == "RGBA")
            nt.links.new(tex.outputs["Color"], sock(mix.inputs, "A"))
            sock(mix.inputs, "B").default_value = (*factor, 1.0)
            nt.links.new(sock(mix.outputs, "Result"), bsdf.inputs["Base Color"])
        else:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*colour, 1)
    return mat


FINAL = {k: textured_material(GLASS_KEYS.get(k, "NVR_" + k), LOOK[k][0], *LOOK[k][2:]) for k in LOOK if k != "Display"}
FINAL["Display"] = FINAL["ShopInterior"]            # goods, display floors, store back: same atlas
bpy.data.images.load(SI + ".jpg", check_existing=True).reload()   # re-read after prepare_nevius_display.py
for _k, _a in (("Glass", GLASS_ALPHA), ("GlassShop", GLASS_SHOP_ALPHA)):
    _g = FINAL[_k]
    next(n for n in _g.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Alpha"].default_value = _a
    _g.use_backface_culling = True
    if hasattr(_g, "surface_render_method"):
        _g.surface_render_method = "BLENDED"
    elif hasattr(_g, "blend_method"):
        _g.blend_method = "BLEND"


def in_display(c):
    """Centre inside the display spaces / store space volume (behind the shop-front plane)."""
    return -3.47 < c.x < 2.52 and 0.105 < c.y < 2.85 and 0.05 < c.z < 3.45


def display_uv(poly, mesh, cid):
    """Atlas UVs for a Display face: goods (face attribute nv_cell), display floors
    (floor_cloth) or the store's back wall (store_back, the whole cell across the wall)."""
    n = poly.normal
    if cid:
        cell = CELL_NAMES[cid - 1]
    elif n.z > 0.9:
        cell = "floor_cloth"
    else:
        cell = "store_back"
    u0, v0, u1, v1 = SI_CELLS[cell]["uv"]
    cos = [mesh.vertices[mesh.loops[li].vertex_index].co for li in poly.loop_indices]
    if cell == "store_back":
        st = [((c.x - VOID_X0) / (VOID_X1 - VOID_X0), (c.z - VOID_FL) / (VOID_TOP - VOID_FL)) for c in cos]
    else:
        u0, v0, u1, v1 = u0 + SI_INSET, v0 + SI_INSET, u1 - SI_INSET, v1 - SI_INSET
        ax = max(range(3), key=lambda i: abs(n[i]))
        pr = [(c.y, c.z) if ax == 0 else (c.x, c.z) if ax == 1 else (c.x, c.y) for c in cos]
        mn = [min(p[i] for p in pr) for i in (0, 1)]
        ext = max(0.35, max(max(p[i] for p in pr) - mn[i] for i in (0, 1)))   # weave ~0.35 m per cell
        st = [((p[0] - mn[0]) / ext, (p[1] - mn[1]) / ext) for p in pr]
    return [(u0 + (u1 - u0) * min(1, max(0, a)), v0 + (v1 - v0) * min(1, max(0, b))) for a, b in st]


def wb_uv(co, n):
    """Atlas UV of a point on a window back: find the WB_FRAMES entry whose plane it lies in."""
    best = None
    for f in WB_FRAMES:
        if n.x * f["n"][0] + n.y * f["n"][1] < 0.7:
            continue
        dx, dy = co.x - f["origin"][0], co.y - f["origin"][1]
        dist = abs(dx * f["n"][0] + dy * f["n"][1])
        t = (dx * f["u"][0] + dy * f["u"][1]) / f["length"]
        s = (co.z - f["z0"]) / (f["z1"] - f["z0"])
        # the frame the point lies in (or nearest to, e.g. the returns' hidden bottoms)
        score = dist * 10 + max(0, -t, t - 1) + max(0, -s, s - 1)
        if dist < 0.03 and score < 0.6 and (best is None or score < best[0]):
            best = (score, f, t, s)
    if best is None:
        return None
    _, f, t, s = best
    cell = f["cell"]
    u0, v0, u1, v1 = (SI_CELLS.get(cell) or WB_CELLS[cell])["uv"]
    t, s = min(1, max(0, t)), min(1, max(0, s))
    return u0 + (u1 - u0) * t, v0 + (v1 - v0) * s, cell
AW_DY, AW_DZ = 1.90 / math.hypot(1.90, 0.80), 0.80 / math.hypot(1.90, 0.80)   # awning slope


def box_uvs(obj):
    """Project each face from its dominant axis so textures keep real-world scale; the
    tile size comes from the face's material. Sloping faces are projected along the
    slope. Awning canvas: U along the front (x), V down the slope, so the canvas weave runs
    downhill on the top, the underside and the valance alike."""
    mesh = obj.data
    while mesh.uv_layers:
        mesh.uv_layers.remove(mesh.uv_layers[0])
    uv = mesh.uv_layers.new(name="UVMap")
    keys = [m.name[len(PREFIX):] for m in mesh.materials]
    unmatched = 0
    si_slot = None
    cell_attr = mesh.attributes.get("nv_cell")
    cells_of = [d.value for d in cell_attr.data] if cell_attr else None

    def to_si(poly):
        nonlocal si_slot
        if si_slot is None:
            si_mat = (bpy.data.materials.get(PREFIX + "ShopInterior")
                      or bpy.data.materials.new(PREFIX + "ShopInterior"))
            mesh.materials.append(si_mat)
            si_slot = len(mesh.materials) - 1
        poly.material_index = si_slot

    for poly in mesh.polygons:
        key = keys[poly.material_index]
        tile = LOOK[key][1]
        n = poly.normal
        h = math.hypot(n.x, n.y)
        ax = max(range(3), key=lambda i: abs(n[i]))
        if key == "Display":
            for li, uvp in zip(poly.loop_indices, display_uv(poly, mesh, cells_of[poly.index] if cells_of else 0)):
                uv.data[li].uv = uvp
            to_si(poly)
            continue
        if key == "WindowBack":
            # each corner is mapped in the frame of the window back it lies on
            c = poly.center
            cells = set()
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                uvp = wb_uv(co + (c - co) * 0.02, n)   # nudged inward: corners on shared edges
                if uvp is None:
                    uvp = (0.03, 0.70, None)           # dark room area of the first cell
                    unmatched += 1
                uv.data[li].uv = uvp[:2]
                cells.add(uvp[2])
            if cells & set(SI_CELLS):
                to_si(poly)                    # a transom pane: the Nevius shop_display atlas
            continue
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if key == "Awning" and abs(n.x) > 0.7:
                u, v = co.y, co.z                               # side curtains
            elif key == "Awning" and poly.center.y > 0.05:
                u, v = co.x, co.z                               # roller shades behind the shop glass
            elif key == "Awning":
                u, v = co.x, -(AW_DY * co.y + AW_DZ * co.z)    # distance down the slope
            elif 0.25 < abs(n.z) < 0.97:
                tx, ty = -n.y / h, n.x / h
                u, v = co.x * tx + co.y * ty, co.z / h
            elif ax == 2:
                u, v = co.x, co.y
            elif ax == 0:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            uv.data[li].uv = (u / tile, v / tile)
    if unmatched:
        print(obj.name, "window-back corners without a frame (sides/backs of thin boxes):", unmatched)


parts = [o for o in col.objects if o.type == "MESH"]
for obj in parts:
    box_uvs(obj)                                  # reads the NV_<key> slot names
    for i, m in enumerate(obj.data.materials):
        obj.data.materials[i] = FINAL[m.name[len(PREFIX):]]
GLASS_NAMES = {FINAL["Glass"].name, FINAL["GlassShop"].name}

# 3. Join, drop hidden faces, unwrap the lightmap UVs --------------------------
nv_obj = bpy.data.objects["NV_Shell"]
with bpy.context.temp_override(active_object=nv_obj, selected_objects=parts, selected_editable_objects=parts):
    bpy.ops.object.join()
nv_obj.name = nv_obj.data.name = COLL
mesh = nv_obj.data


def drop_unused_slots():
    used = {p.material_index for p in mesh.polygons}
    for i in reversed(range(len(mesh.materials))):
        if i not in used:
            nv_obj.active_material_index = i
            with bpy.context.temp_override(object=nv_obj, active_object=nv_obj):
                bpy.ops.object.material_slot_remove()


# one slot per material (the join can leave duplicate / empty NVR_ShopInterior slots)
first = {}
for i, m in enumerate(mesh.materials):
    first.setdefault(m.name, i)
remap = [first[m.name] for m in mesh.materials]
for p in mesh.polygons:
    p.material_index = remap[p.material_index]
drop_unused_slots()
print("materials:", [m.name for m in mesh.materials])


def fibonacci(n):
    pts = []
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(1 - z * z)
        a = i * math.pi * (3 - math.sqrt(5))
        pts.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    return pts


def face_samples(f, tris, rng):
    """Points spread over the face (about one per 0.01 m2, 6 to 3000), so a face that
    is only partly covered still finds its visible part."""
    area = f.calc_area()
    n = int(min(3000, max(6, area / 0.01)))
    pts = [f.calc_center_median()]
    areas = [((t[1].vert.co - t[0].vert.co).cross(t[2].vert.co - t[0].vert.co)).length / 2 for t in tris]
    total = sum(areas) or 1.0
    for t, a in zip(tris, areas):
        for _ in range(max(1, round(n * a / total))):
            r1, r2 = rng.random(), rng.random()
            if r1 + r2 > 1:
                r1, r2 = 1 - r1, 1 - r2
            p0, p1, p2 = (l.vert.co for l in t)
            pts.append(p0 + (p1 - p0) * r1 + (p2 - p0) * r2)
    # Pull points a little in from the edges: a point right on the edge of a face that is
    # covered by a touching solid would otherwise "see" past it.
    c = pts[0]
    out = []
    for p in pts:
        v = c - p
        d = v.length
        out.append(p + v * (min(0.008, 0.25 * d) / d) if d > 1e-6 else p)
    return out


def remove_hidden_faces(obj, rays=120):
    """Delete faces that no ray from any of their sample points can leave the model
    through (inside walls, behind bands, quoins and the step). Downward faces at or below
    grade go too."""
    import random
    rng = random.Random(7)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for co, no in CUT_PLANES:
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-4,
                               plane_co=co, plane_no=no)
    bm.normal_update()
    # the glass does not block the view: build the ray test without it
    gi = {i for i, m in enumerate(obj.data.materials) if m.name in GLASS_NAMES}
    cl = bm.faces.layers.int.get("nv_cell")
    bm.verts.index_update()
    bvh = BVHTree.FromPolygons([v.co.copy() for v in bm.verts],
                               [[v.index for v in f.verts] for f in bm.faces if f.material_index not in gi])
    dirs = fibonacci(rays)
    face_tris = {}
    for t in bm.calc_loop_triangles():
        face_tris.setdefault(t[0].face, []).append(t)
    dead = []
    for f in bm.faces:
        n = f.normal
        c = f.calc_center_median()
        if n.z < -0.9 and c.z < 0.01:                     # undersides at or below grade
            dead.append(f)
            continue
        if in_display(c) or (cl is not None and f[cl]):                # displays trial: keep the whole display
            continue
        hemi = [d for d in dirs if d.dot(n) > 0.04]
        samples = face_samples(f, face_tris.get(f, []), rng)
        seen = False
        for p in samples:
            o = p + n * 0.003
            for d in hemi:
                if bvh.ray_cast(o, d, 1.0e4)[0] is None:
                    seen = True
                    break
            if seen:
                break
        if not seen:
            dead.append(f)
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    return len(dead)


# the main wall planes: sills, quoins and bands that run into or along the walls are cut
# there so their hidden parts become separate faces
CUT_PLANES = [((0, 0, 0), (0, 1, 0)), ((-HW, 0, 0), (1, 0, 0)), ((HW, 0, 0), (1, 0, 0)),
              ((0, DEPTH, 0), (0, 1, 0))]
before = sum(len(p.vertices) - 2 for p in mesh.polygons)
removed = remove_hidden_faces(nv_obj)
after = sum(len(p.vertices) - 2 for p in mesh.polygons)
print("hidden faces removed:", removed, "| triangles", before, "->", after)
# QA 2026-11-30: z-fighting - push trims 6 mm proud of the coplanar wall (tools/blender/zfight_fix.py)
exec(open(PROJECT + "/tools/blender/zfight_fix.py", encoding="utf8").read())
ZF_RESULT = zfight_fix(nv_obj)

lm = mesh.uv_layers.new(name="Lightmap")
mesh.uv_layers.active = lm
mesh.uv_layers["UVMap"].active_render = True
for o in bpy.context.view_layer.objects:
    o.select_set(o == nv_obj)
bpy.context.view_layer.objects.active = nv_obj
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004,
                         area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
bpy.ops.object.mode_set(mode="OBJECT")
# Give the lightmap's pixels to what matters: shrink dark, hidden-from-the-street parts.
LM_SHRINK = {"glass": 0.03, "glass_shop": 0.03, "NVR_Dark": 0.6, "NVR_WindowBack": 0.6,
             "NVR_ShopInterior": 0.6}   # glass: not lightmapped in the scene
lm_data = mesh.uv_layers["Lightmap"].data
mat_names = [m.name for m in mesh.materials]
_ca = mesh.attributes.get("nv_cell")
cell_of = [d.value for d in _ca.data] if _ca else [0] * len(mesh.polygons)
for p in mesh.polygons:
    name = mat_names[p.material_index]
    f = LM_SHRINK.get(name)
    c = p.center
    if name in GLASS_NAMES:
        pass
    elif cell_of[p.index] or in_display(c):
        # displays trial: goods, display floors and partitions at full scale, store space 0.5
        f = 0.5 if (c.y > 1.33 and not cell_of[p.index]) else None
    elif name == "NVR_Dark" and p.normal.z > 0.5 and c.z > 9.0:
        f = 0.2                                  # roof (never seen from the street)
    elif f is None and p.normal.z > 0.5 and c.z > 10.0 and c.y > 0.5:
        f = 0.3                                  # parapet and cornice tops, chimney top
    elif f is None and c.y > DEPTH - 0.3:
        f = 0.5                                  # rear wall
    elif f is None and c.z > 9.5 and abs(c.x) < HW - 0.2 and c.y > 0.3:
        f = 0.4                                  # parapet inner faces, pediment back
    if f:
        for li in p.loop_indices:
            lm_data[li].uv = lm_data[li].uv * f
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, margin_method="FRACTION",
                        margin=0.0015, shape_method="CONCAVE")
bpy.ops.object.mode_set(mode="OBJECT")

# 4. Light rig: sun, sky, ground (in NV_BakeRig, not exported) -------------------
scene = bpy.context.scene
rig = bpy.data.collections.get(RIG)
if not rig:
    rig = bpy.data.collections.new(RIG)
    scene.collection.children.link(rig)
sun = bpy.data.objects.get("NV_Sun")
if not sun:
    sun = bpy.data.objects.new("NV_Sun", bpy.data.lights.new("NV_Sun", "SUN"))
    rig.objects.link(sun)
sun.data.energy = 3.2
sun.data.color = (1.0, 0.80, 0.58)
sun.data.angle = math.radians(1.5)
to_sun = Vector(TO_SUN).normalized()            # about 21 degrees above the horizon
sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()

# displays trial: dim light from the rest of the (unmodelled, 32 m deep) store, so the short
# store space behind the displays and the door reads as a dim room, not a black hole
fill = bpy.data.objects.get("NV_StoreFill")
if not fill:
    fill = bpy.data.objects.new("NV_StoreFill", bpy.data.lights.new("NV_StoreFill", "AREA"))
    rig.objects.link(fill)
fill.data.shape = "RECTANGLE"
fill.data.size, fill.data.size_y = VOID_X1 - VOID_X0 - 0.2, 1.0
fill.data.energy = STORE_FILL_W
fill.data.color = (1.0, 0.86, 0.68)
fill.location = ((VOID_X0 + VOID_X1) / 2, 1.65, VOID_TOP - 0.05)
fill.rotation_euler = (math.radians(35), 0.0, 0.0)    # shines down and back onto the store's back wall

ground = bpy.data.objects.get("NV_Ground")
if not ground:
    gm = bpy.data.meshes.new("NV_Ground")
    S = 120.0
    gm.from_pydata([(-S, -S, 0), (S, -S, 0), (S, S, 0), (-S, S, 0)], [], [(0, 1, 2, 3)])
    gmat = bpy.data.materials.get("NV_GroundWarm") or bpy.data.materials.new("NV_GroundWarm")
    gmat.use_nodes = True
    # warm paving / dirt-road bounce (keeps the shaded north wall from turning blue)
    next(n for n in gmat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.32, 0.27, 0.19, 1)
    gm.materials.append(gmat)
    ground = bpy.data.objects.new("NV_Ground", gm)
    rig.objects.link(ground)

if scene.world is None:
    scene.world = bpy.data.worlds.new("NV_Sky")
world = scene.world
world.use_nodes = True
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
if bg is None:
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    wout = next((n for n in world.node_tree.nodes if n.type == "OUTPUT_WORLD"), None) \
        or world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wout.inputs["Surface"])
bg.inputs[0].default_value = (0.42, 0.55, 0.78, 1)
bg.inputs[1].default_value = 0.9

# Hide every other collection from render while baking (other buildings, previews).
render_state = {}
for c in bpy.data.collections:
    render_state[c.name] = c.hide_render
    c.hide_render = c.name not in (COLL, RIG)
loose_state = {o.name: o.hide_render for o in scene.collection.objects}
for o in scene.collection.objects:
    o.hide_render = True

try:
    scene.render.engine = "CYCLES"
except TypeError as e:
    print("engine choices:", e)
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = kind
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            break
    except TypeError:
        pass
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
print("Cycles device:", prefs.compute_device_type, [d.name for d in prefs.devices if d.use])


def bake_target(name, float_buffer):
    img = bpy.data.images.get(name)
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, LIGHTMAP_SIZE, LIGHTMAP_SIZE, alpha=True, float_buffer=float_buffer)
    img.generated_color = (0, 0, 0, 0)
    return img


def point_materials_at(img):
    """Cycles bakes into each material's active Image Texture node."""
    for mat in mesh.materials:
        nt = mat.node_tree
        node = nt.nodes.get("BakeTarget") or nt.nodes.new("ShaderNodeTexImage")
        node.name = "BakeTarget"
        node.image = img
        uvn = nt.nodes.get("BakeUV") or nt.nodes.new("ShaderNodeUVMap")
        uvn.name = "BakeUV"
        uvn.uv_map = "Lightmap"
        nt.links.new(uvn.outputs["UV"], node.inputs["Vector"])
        nt.nodes.active = node


glass_alphas = [(next(n for n in FINAL[k].node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Alpha"], a)
                for k, a in (("Glass", GLASS_ALPHA), ("GlassShop", GLASS_SHOP_ALPHA))]
for _s, _a in glass_alphas:
    _s.default_value = 0.0                  # light passes the panes to the window backs and displays
try:
    light_img = bake_target("NV_Light", True)
    point_materials_at(light_img)
    # No bake margin: the fill after the bake covers every empty pixel from its neighbours.
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, margin=0, use_clear=True)
    print("lighting baked")

    # 5. Grime mask --------------------------------------------------------------
    grime_mat = bpy.data.materials.get("NV_GrimeBake") or bpy.data.materials.new("NV_GrimeBake")
    grime_mat.use_nodes = True
    nt = grime_mat.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    emit = N("ShaderNodeEmission")
    geo = N("ShaderNodeNewGeometry")
    sep = N("ShaderNodeSeparateXYZ")
    L(geo.outputs["Position"], sep.inputs["Vector"])
    nsep = N("ShaderNodeSeparateXYZ")
    L(geo.outputs["Normal"], nsep.inputs["Vector"])
    X, Y, Z = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
    NX, NY, NZ = nsep.outputs["X"], nsep.outputs["Y"], nsep.outputs["Z"]

    def map_range(value_socket, a, b, c, d):
        m = N("ShaderNodeMapRange")
        m.inputs["From Min"].default_value, m.inputs["From Max"].default_value = a, b
        m.inputs["To Min"].default_value, m.inputs["To Max"].default_value = c, d
        L(value_socket, m.inputs["Value"])
        return m.outputs["Result"]

    def math_op(op, a, b=None):
        m = N("ShaderNodeMath")
        m.operation = op
        for i, s in enumerate((a, b)):
            if s is None:
                continue
            if isinstance(s, (int, float)):
                m.inputs[i].default_value = s
            else:
                L(s, m.inputs[i])
        return m.outputs["Value"]

    def mult(*socks):
        r = socks[0]
        for s in socks[1:]:
            r = math_op("MULTIPLY", r, s)
        return r

    # dirt and splash on the bottom ~0.5 m (piers, bulkheads, step), fading out by 1.2 m
    height = map_range(Z, -0.1, 1.2, 0.76, 1.0)
    noise = N("ShaderNodeTexNoise")                                       # blotchy fading
    noise.inputs["Scale"].default_value = 0.5
    noise.inputs["Detail"].default_value = 6.0
    L(geo.outputs["Position"], noise.inputs["Vector"])
    blotch = map_range(noise.outputs["Fac"], 0.0, 1.0, 0.88, 1.03)
    stretch = N("ShaderNodeVectorMath")                                   # drip streaks under sills, keystones, band
    stretch.operation = "MULTIPLY"
    stretch.inputs[1].default_value = (3.5, 3.5, 0.15)
    L(geo.outputs["Position"], stretch.inputs[0])
    streak_noise = N("ShaderNodeTexNoise")
    streak_noise.inputs["Scale"].default_value = 1.8
    streak_noise.inputs["Detail"].default_value = 2.0
    L(stretch.outputs["Vector"], streak_noise.inputs["Vector"])
    streaks = map_range(streak_noise.outputs["Fac"], 0.35, 0.75, 0.90, 1.0)
    # soot under the main corona (front 10.25, sides 10.00) and on the frieze; clean above
    soot = math_op("ADD", map_range(Z, 9.45, 10.24, 1.0, 0.82), map_range(Z, 10.24, 10.30, 0.0, 0.18))
    # soot in the pediment: tympanum and the underside of the raking moulding
    tymp = map_range(mult(map_range(Z, 10.72, 10.80, 0.0, 1.0), map_range(Y, -0.14, -0.10, 0.0, 1.0)), 0.0, 1.0, 1.0, 0.86)
    chim = map_range(Z, 10.9, 11.45, 1.0, 0.60)                         # chimney top
    # side walls a little darker / patchier toward the rear
    side = map_range(math_op("ABSOLUTE", NX), 0.6, 0.9, 0.0, 1.0)
    rear = map_range(mult(side, map_range(Y, 3.0, 32.0, 0.0, 1.0)), 0.0, 1.0, 1.0, 0.90)
    # worn step in front of the entrance (upward faces in front of the wall at the step top)
    centre = map_range(math_op("ABSOLUTE", math_op("SUBTRACT", X, -0.05)), 0.4, 1.0, 1.0, 0.0)
    up = map_range(NZ, 0.8, 0.95, 0.0, 1.0)
    in_front = map_range(Y, -0.02, 0.0, 1.0, 0.0)
    low = map_range(Z, 0.14, 0.2, 1.0, 0.0)
    wear = map_range(mult(centre, up, in_front, low), 0.0, 1.0, 1.0, 0.82)
    # awning: faded top, darker valance and fringe (only the canvas is out there, y < -0.4, z 2.2 - 3.6)
    aw = mult(map_range(Y, -0.45, -0.40, 1.0, 0.0), map_range(Z, 3.6, 3.7, 1.0, 0.0), map_range(Z, 2.2, 2.3, 0.0, 1.0))
    fade = map_range(mult(aw, map_range(NZ, 0.3, 0.6, 0.0, 1.0)), 0.0, 1.0, 1.0, 1.07)
    valance = map_range(mult(aw, map_range(math_op("ABSOLUTE", NY), 0.8, 0.95, 0.0, 1.0)), 0.0, 1.0, 1.0, 0.86)
    grey = mult(height, blotch, streaks, soot, tymp, chim, rear, wear, fade, valance)
    # displays trial: no grime inside the display / store spaces (behind the shop-front plane)
    inside = mult(map_range(Y, 0.105, 0.12, 0.0, 1.0), map_range(Y, 2.85, 2.90, 1.0, 0.0),
                  map_range(X, -3.48, -3.46, 0.0, 1.0), map_range(X, 2.50, 2.52, 1.0, 0.0),
                  map_range(Z, 3.44, 3.46, 1.0, 0.0))
    grey = math_op("ADD", grey, mult(inside, math_op("SUBTRACT", 1.0, grey), 0.85))
    # shaded north wall: cooler and a little greener at the base (damp)
    damp = mult(map_range(NX, -0.9, -0.6, 1.0, 0.0), map_range(Z, 0.0, 2.5, 1.0, 0.0),
                math_op("SUBTRACT", 1.0, inside))
    gc = N("ShaderNodeCombineXYZ")
    L(mult(grey, map_range(damp, 0, 1, 1.0, 0.86)), gc.inputs["X"])
    L(mult(grey, map_range(damp, 0, 1, 1.0, 0.95)), gc.inputs["Y"])
    L(mult(grey, map_range(damp, 0, 1, 1.0, 0.90)), gc.inputs["Z"])
    L(gc.outputs["Vector"], emit.inputs["Color"])
    L(emit.outputs["Emission"], out.inputs["Surface"])
    grime_img = bake_target("NV_Grime", True)
    target = N("ShaderNodeTexImage")
    target.image = grime_img
    target_uv = N("ShaderNodeUVMap")
    target_uv.uv_map = "Lightmap"
    L(target_uv.outputs["UV"], target.inputs["Vector"])
    nt.nodes.active = target

    saved = list(mesh.materials)
    for i in range(len(mesh.materials)):
        mesh.materials[i] = grime_mat
    bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True)
    for i, mat in enumerate(saved):
        mesh.materials[i] = mat
    print("grime baked")
finally:
    for _s, _a in glass_alphas:
        _s.default_value = _a
    for name, state in render_state.items():
        if bpy.data.collections.get(name):
            bpy.data.collections[name].hide_render = state
    for name, state in loose_state.items():
        if bpy.data.objects.get(name):
            bpy.data.objects[name].hide_render = state

# Combine, normalise and save as an sRGB-encoded JPEG.
px = LIGHTMAP_SIZE * LIGHTMAP_SIZE
light = np.empty(px * 4, dtype=np.float32)
grime = np.empty(px * 4, dtype=np.float32)
light_img.pixels.foreach_get(light)
grime_img.pixels.foreach_get(grime)
light = light.reshape(-1, 4)
grime = grime.reshape(-1, 4)
baked = light[:, 3] > 0.5
combined = light[:, :3] * np.where(baked[:, None], grime[:, :3], 1.0)
# Warm the shade: sky-only light is blue; pull each pixel's blue/green toward its red a
# little so the shaded north wall and the pale trim in shade stay warm.
lum = combined.mean(axis=1, keepdims=True)
combined = combined * 0.75 + lum * np.array([[1.0, 0.96, 0.88]]) * 0.25
scale = float(np.percentile(combined[baked].max(axis=1), 99.5))
# Fill every unbaked pixel (gaps between islands) from its baked neighbours.
img2 = combined.reshape(LIGHTMAP_SIZE, LIGHTMAP_SIZE, 3).copy()
filled = baked.reshape(LIGHTMAP_SIZE, LIGHTMAP_SIZE).copy()
for _ in range(96):
    if filled.all():
        break
    acc = np.zeros_like(img2)
    cnt = np.zeros(filled.shape, dtype=np.float32)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        f = np.roll(filled, (dy, dx), axis=(0, 1))
        acc += np.roll(img2, (dy, dx), axis=(0, 1)) * f[..., None]
        cnt += f
    grow = (~filled) & (cnt > 0)
    img2[grow] = acc[grow] / cnt[grow][:, None]
    filled |= grow
combined = img2.reshape(-1, 3)
encoded = np.clip(combined / scale, 0, 1) ** (1 / 2.2)
rgba = np.ones((px, 4), dtype=np.float32)
rgba[:, :3] = encoded
out_img = bpy.data.images.get("NV_Lightmap") or bpy.data.images.new("NV_Lightmap", LIGHTMAP_SIZE, LIGHTMAP_SIZE)
out_img.scale(LIGHTMAP_SIZE, LIGHTMAP_SIZE)
out_img.colorspace_settings.name = "Non-Color"
out_img.pixels.foreach_set(rgba.ravel())
out_img.filepath_raw = LIGHTMAP
out_img.file_format = "JPEG"
scene.render.image_settings.quality = 88
out_img.save()
LIGHTMAP_SCALE = round(scale, 4)
print("lightmap coverage: %.1f%% of pixels baked" % (100 * baked.mean()))
print("LIGHTMAP_SCALE =", LIGHTMAP_SCALE, "(use baked-lighting intensity:", LIGHTMAP_SCALE, ")")

# Remove the bake helper nodes so they are not exported.
for mat in mesh.materials:
    for name in ("BakeTarget", "BakeUV"):
        node = mat.node_tree.nodes.get(name)
        if node:
            mat.node_tree.nodes.remove(node)

# 6. Export ---------------------------------------------------------------------
for o in bpy.context.scene.objects:
    o.select_set(o == nv_obj)
bpy.context.view_layer.objects.active = nv_obj
bpy.ops.export_scene.gltf(filepath=GLB, export_format="GLB", use_selection=True,
                          export_apply=True, export_yup=True, export_texcoords=True,
                          export_normals=True)
tris = sum(len(p.vertices) - 2 for p in mesh.polygons)
print("exported", GLB, "|", tris, "triangles |", len(mesh.materials), "materials")
nv_obj["lightmap_scale"] = LIGHTMAP_SCALE            # read by nevius_store_preview.py
