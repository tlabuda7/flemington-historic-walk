"""
Stage C (moving horse and buggy) - previews and rig checks (PLAN.md "Street traffic, round 2", T5).

Run in Blender on assets/models/source/horse_kit.blend after horse_kit.stage_c() and
horse_kit_bake.stage_c():
    exec(open(r"<project>/tools/blender/horse_trot_preview.py").read())

Uses horse_kit_preview.py as a library (same stage: EEVEE, "Standard", scene sun and sky, the
dark-bay coat through the scene's tint formula). Writes into assets/models/previews/:
    horse-trot-strip.jpg      8 side views across one Trot cycle (2560 px wide: 8 tiles of 640)
    horse-trot-front.jpg      4 front views
    buggy-rig.jpg             horse in `drive` trotting, hitched to the buggy (vehicles.glb), the
                              driver ALONE in the middle of the seat (owner decision 2026-12-02):
                              man kit, outfit cap, tint brown, clip Reins. Front three-quarter,
                              side, two close views of the driver.
    buggy-rig-lightmap.jpg    the same rig with the buggy shown as the web shows it: material
                              colour x vehicles-lightmap.jpg x LIGHTMAP_SCALE (two views).
Prints RIG lines: shaft clearance through the cycle, rein ends vs the driver's fists, his arms
vs the top's bow legs and joints, head room, the reins vs the dash and vs the horse's croup and
tail. Everything imported is removed again; the .blend is saved.
TROT_RIDERS (optional global): e.g. ("man", "boy") to put the boy back on the seat.
"""
import bpy, bmesh, os, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
HORSE_PREVIEW_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\horse_kit_preview.py"), encoding="utf-8").read())
HORSE_PREVIEW_LIB_ONLY = False

ALL = OUTFITS + ("drive",)
# seat points on the buggy (entity origin in the buggy's Blender frame)
SEAT = globals().get("TROT_SEATS") or {"man": (0.0, 0.224, 0.833), "boy": (0.200, 0.321, 0.837)}
# kit: (file, outfit, clip, tint hex or None, gain) - js/people.js EXTRAS.tints brown ['#6B4A2E', 1.0]
RIDERS = {"man": ("extras-man.glb", "cap", "Reins", "6B4A2E", 1.0), "boy": ("extras-boy.glb", "shirtboy", "Sit", None, 1.0)}
WHO = tuple(globals().get("TROT_RIDERS") or ("man",))
VEH_LIGHTMAP_SCALE = 1.5906            # printed by vehicles_bake.py for the lightmap on disk
TILE = (640, 400)


def eval_co(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, np.float64); me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    M = np.array(ob.matrix_world)
    co = co.reshape(-1, 3)
    return co @ M[:3, :3].T + M[:3, 3]


def tri_list(me):
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("vertices", t)
    return t.reshape(-1, 3)


def bvh_of(co, tris):
    return BVHTree.FromPolygons([Vector(v) for v in co], [tuple(int(i) for i in t) for t in tris])


def tint_material(name, image, hx, gain=1.0, white=(0.45, 0.70)):
    """The scene's extras tint (js/people.js extrasTintShader): mix(colour, luminance x tint,
    _TINT x (1 - smoothstep(white, brightest channel))), tint = hex x gain / luminance(hex)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    out = N("ShaderNodeOutputMaterial")
    bsdf = N("ShaderNodeBsdfPrincipled"); bsdf.inputs["Roughness"].default_value = 0.8
    tex = N("ShaderNodeTexImage"); tex.image = image
    col = tex.outputs["Color"]
    if hx:
        c = hexlin(hx)
        lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        tint = [x * gain / lum for x in c]
        sep = N("ShaderNodeSeparateColor"); nt.links.new(col, sep.inputs[0])
        mx = N("ShaderNodeMath"); mx.operation = "MAXIMUM"
        nt.links.new(sep.outputs[0], mx.inputs[0]); nt.links.new(sep.outputs[1], mx.inputs[1])
        mx2 = N("ShaderNodeMath"); mx2.operation = "MAXIMUM"
        nt.links.new(mx.outputs[0], mx2.inputs[0]); nt.links.new(sep.outputs[2], mx2.inputs[1])
        wh = N("ShaderNodeMapRange"); wh.interpolation_type = "SMOOTHSTEP"
        nt.links.new(mx2.outputs[0], wh.inputs["Value"])
        wh.inputs["From Min"].default_value = white[0]; wh.inputs["From Max"].default_value = white[1]
        wh.inputs["To Min"].default_value = 1.0; wh.inputs["To Max"].default_value = 0.0
        att = N("ShaderNodeAttribute"); att.attribute_name = "_TINT"
        wgt = N("ShaderNodeMath"); wgt.operation = "MULTIPLY"
        nt.links.new(att.outputs["Fac"], wgt.inputs[0]); nt.links.new(wh.outputs["Result"], wgt.inputs[1])
        dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
        nt.links.new(col, dot.inputs[0]); dot.inputs[1].default_value = (0.2126, 0.7152, 0.0722)
        scl = N("ShaderNodeVectorMath"); scl.operation = "SCALE"
        scl.inputs[0].default_value = tint
        nt.links.new(dot.outputs["Value"], scl.inputs["Scale"])
        mix = N("ShaderNodeMix"); mix.data_type = "RGBA"
        nt.links.new(wgt.outputs[0], mix.inputs[0]); nt.links.new(col, mix.inputs[6]); nt.links.new(scl.outputs[0], mix.inputs[7])
        col = mix.outputs[2]
    nt.links.new(col, bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    m.use_backface_culling = False
    return m


def show_drive(props, frame, lo=False, vehicle=True):
    arm = bpy.data.objects[RIG]
    for o in ALL:
        for nm in (o, o + "_lo"):
            ob = bpy.data.objects[nm]
            vis = nm == ("drive_lo" if lo else "drive")
            ob.hide_render = not vis
            ob.hide_set(not vis)
            if vis:
                ob.data.materials.clear()
                ob.data.materials.append(preview_material("darkbay"))
    arm.scale = (1, 1, 1)
    hitch = vehicle_layouts()["buggy"]["hitch"]
    for name, ob in props.items():
        on = vehicle and name == "buggy"
        ob.hide_render = not on
        ob.hide_set(not on)
        if on:
            ob.location = (0, hitch, 0)
            ob.rotation_euler = (0, 0, 0)
    assign_act(arm, bpy.data.actions["Trot"])
    bpy.context.scene.frame_set(frame)
    return hitch


def import_buggy_wheels(c, hitch):
    """vehicles.glb again for the buggy's wheel pairs (setup_stage keeps the body node only)."""
    out = []
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, r"assets\models\vehicles.glb"))
    new = set(bpy.data.objects) - before
    world = {o: o.matrix_world.copy() for o in new}
    for o in new:
        base = o.name.split(".")[0]
        if base in ("buggy-wheels-f", "buggy-wheels-r") and o.type == "MESH":
            for uc in list(o.users_collection):
                uc.objects.unlink(o)
            c.objects.link(o)
            o.parent = None
            o.matrix_world = Matrix.Translation((0, hitch, 0)) @ world[o]
            o.name = "PV_" + base
            out.append(o)
    for o in new:
        if o not in out:
            bpy.data.objects.remove(o)
    return out


def import_rider(c, kit, hitch):
    path, outfit, clip, hx, gain = RIDERS[kit]
    before_o, before_a = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "assets", "models", path))
    new = set(bpy.data.objects) - before_o
    acts = [a for a in bpy.data.actions if a not in before_a]
    arm = next(o for o in new if o.type == "ARMATURE")
    mesh = next(o for o in new if o.type == "MESH" and o.name.split(".")[0] == outfit)
    act = next((a for a in acts if a.name.split(".")[0] == clip), None)
    for o in new:
        if o not in (arm, mesh):
            bpy.data.objects.remove(o)
    for o in (arm, mesh):
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        c.objects.link(o)
    arm.name, mesh.name = "PV_rig_" + kit, "PV_" + kit
    q = SEAT[kit]
    arm.location = (q[0], hitch + q[1], q[2])
    img = bpy.data.images.load(os.path.join(ROOT, r"assets\textures\extras-atlas.jpg"), check_existing=True)
    m = tint_material("PV_extras_" + kit, img, hx, gain)
    mesh.data.materials.clear(); mesh.data.materials.append(m)
    if act is not None:
        arm.animation_data_create()
        arm.animation_data.action = act
        if hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
            arm.animation_data.action_slot = act.slots[0]
    arm.hide_render = True
    return arm, mesh, act, acts


def shaft_check(props, hitch):
    """Smallest distance from the horse (everything not hung on `root`) to the buggy, per frame."""
    bug = props["buggy"]
    bvh = bvh_of(eval_co(bug), tri_list(bug.data))
    ob = bpy.data.objects["drive"]
    gi = {g.index: g.name for g in ob.vertex_groups}
    free = np.array([not any(gi[g.group] == "root" and g.weight > 0.01 for g in v.groups) for v in ob.data.vertices])
    arm = bpy.data.objects[RIG]
    res, lat = {}, {}
    lay = vehicle_layouts()["buggy"]
    for clip, frames in (("Idle", (0,)), ("Trot", range(TROT["frames"]))):
        assign_act(arm, bpy.data.actions[clip])
        best = []
        for f in frames:
            bpy.context.scene.frame_set(f)
            pts = eval_co(ob)[free]
            for p in pts[(pts[:, 1] > -0.70) & (pts[:, 1] < 0.85) & (pts[:, 2] > 0.85) & (pts[:, 2] < 1.20)]:
                sx, sz = shaft_at(lay, float(p[1]))
                if abs(p[2] - sz) < 0.025:
                    lat[clip] = min(lat.get(clip, 9.0), sx - abs(float(p[0])))
            side = pts[(pts[:, 2] > 0.75) & (pts[:, 2] < 1.25) & (pts[:, 1] > -0.75) & (pts[:, 1] < 0.9)]
            d = min(bvh.find_nearest(Vector(p))[3] for p in side)
            best.append(d)
        res[clip] = (min(best), max(best))
    print("RIG shafts: nearest point of the horse's sides and harness (not hung on root) to the buggy's shafts: standing %.1f mm; "
          "through Trot %.1f .. %.1f mm (the horse does not move sideways; the body bobs %.1f cm between shafts that stay put)"
          % (res["Idle"][0] * 1000, res["Trot"][0] * 1000, res["Trot"][1] * 1000, TROT["bob"] * 100))
    print("RIG shafts, sideways: the horse's surface at shaft height (within 2.5 cm) stays inside the shaft centre lines by at least "
          "%.1f mm standing, %.1f mm through Trot (negative = the body would cross a shaft's centre line)"
          % (lat.get("Idle", float("nan")) * 1000, lat.get("Trot", float("nan")) * 1000))


def rein_parts(ob):
    """Vertex masks of the drive mesh at rest: the two reins, the coat (largest shell), the tail."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    comp = np.full(len(bm.verts), -1, np.int64)
    n = 0
    for v in bm.verts:
        if comp[v.index] >= 0:
            continue
        stack = [v]
        comp[v.index] = n
        while stack:
            a = stack.pop()
            for e in a.link_edges:
                b = e.other_vert(a)
                if comp[b.index] < 0:
                    comp[b.index] = n
                    stack.append(b)
        n += 1
    co = np.array([v.co[:] for v in bm.verts])
    bm.free()
    lay = vehicle_layouts()["buggy"]
    rein = np.zeros(len(co), bool)
    for s in (1, -1):
        e = np.array(to_horse(lay, DRIVE_HANDS[s])[:])
        i = int(np.linalg.norm(co - e, axis=1).argmin())
        rein |= comp == comp[i]
    sizes = np.bincount(comp)
    coat = comp == int(sizes.argmax())
    tail = np.zeros(len(co), bool)
    for k in range(n):
        m = comp == k
        if not (m & (rein | coat)).any() and sizes[k] > 20 and co[m][:, 1].max() > 0.85 and co[m][:, 2].min() < 0.9 and abs(co[m][:, 0]).max() < 0.15:
            tail |= m
    return rein, coat, tail


def reins_check(props, hitch):
    """Through Trot: the free span of the reins against the buggy (dash rail), the reins against
    the horse's coat (croup) and tail."""
    ob = bpy.data.objects["drive"]
    rein, coat, tail = rein_parts(ob)
    tris = tri_list(ob.data)
    ct = tris[coat[tris].all(axis=1)]
    tt = tris[tail[tris].all(axis=1)]
    bug = props["buggy"]
    bb = bvh_of(eval_co(bug), tri_list(bug.data))
    arm = bpy.data.objects[RIG]
    assign_act(arm, bpy.data.actions["Trot"])
    dash, croup, tl, inside = (9.0, None), (9.0, None), (9.0, None), 0
    up = Vector((0, 0, 1))
    for f in range(TROT["frames"]):
        bpy.context.scene.frame_set(f)
        co = eval_co(ob)
        cb, tb = bvh_of(co, ct), (bvh_of(co, tt) if len(tt) else None)
        for i in np.nonzero(rein)[0]:
            p = Vector(co[i])
            if p.y > 1.0 and p.y < hitch - 0.25:                    # behind the horse, in front of the hands
                d = bb.find_nearest(p)[3]
                if d < dash[0]:
                    dash = (d, (round(p.x, 2), round(p.y - hitch, 2), round(p.z, 2)))
            if -0.20 < p.y <= 1.0:
                d = cb.find_nearest(p)[3]
                hits, q = 0, p.copy()
                for _ in range(8):
                    h = cb.ray_cast(q, up)
                    if h[0] is None:
                        break
                    hits += 1
                    q = h[0] + up * 1e-4
                if hits % 2:
                    inside += 1
                    d = -d
                if d < croup[0]:
                    croup = (d, (round(p.x, 2), round(p.y, 2), round(p.z, 2)))
                if tb is not None:
                    d2 = tb.find_nearest(p)[3]
                    if d2 < tl[0]:
                        tl = (d2, (round(p.x, 2), round(p.y, 2), round(p.z, 2)))
    print("RIG reins vs buggy: free span (behind the horse) at least %.1f mm from the buggy through Trot, nearest at buggy %s (dash rail top z 1.376)"
          % (dash[0] * 1000, dash[1]))
    print("RIG reins vs horse: over the back and croup the rein surface is at least %.1f mm from the coat (negative = inside), %d rein-vertex samples inside the coat over the cycle; "
          "nearest at horse %s; at least %.1f mm from the tail (rein verts %d, coat %d, tail %d)"
          % (croup[0] * 1000, inside, croup[1], tl[0] * 1000, int(rein.sum()), int(coat.sum()), int(tail.sum())))


def rider_checks(riders, props, hitch):
    sc = bpy.context.scene
    bug = props["buggy"]
    bco = eval_co(bug)
    btri = tri_list(bug.data)
    lay = vehicle_layouts()["buggy"]
    man = riders.get("man")
    if man and man[2] is not None:
        arm = man[0]
        ends = {s: Vector(to_horse(lay, DRIVE_HANDS[s])) for s in (1, -1)}
        worst = {1: [0.0, 0.0], -1: [0.0, 0.0]}
        f0, f1 = int(man[2].frame_range[0]), int(man[2].frame_range[1])
        for f in range(f0, f1 + 1, 4):
            sc.frame_set(f)
            co = eval_co(man[1])
            for s, bn in ((1, "hand_l"), (-1, "hand_r")):
                e = np.array(ends[s][:])
                d = np.linalg.norm(co - e, axis=1)
                wrist = arm.matrix_world @ arm.pose.bones[bn].head
                worst[s][0] = max(worst[s][0], float(d.min()))
                worst[s][1] = max(worst[s][1], (wrist - ends[s]).length)
        print("RIG reins: rein end to the nearest point of the driver's fist, worst over Reins: left %.1f mm, right %.1f mm "
              "(the end lies inside the closed hand); rein end to the wrist joint: left %.1f mm, right %.1f mm"
              % (worst[1][0] * 1000, worst[-1][0] * 1000, worst[1][1] * 1000, worst[-1][1] * 1000))
    else:
        print("RIG reins: extras-man.glb has no clip Reins; riders not checked")
    # the top's frame: bow legs, top joints and their knobs, seat irons (everything of the buggy
    # beside the seat above the arm rail) against each rider's arms and shoulders, whole clip
    cen = bco[btri].mean(axis=1)
    fr = btri[(np.abs(cen[:, 0]) > 0.30) & (cen[:, 2] > 1.26) & (cen[:, 2] < 2.15)]
    fb = bvh_of(bco, fr)
    for kit, (arm, mesh, act, acts) in riders.items():
        if act is None:
            continue
        best, head = (9.0, None, 0), None
        for f in range(int(act.frame_range[0]), int(act.frame_range[1]) + 1, 2):
            sc.frame_set(f)
            co = eval_co(mesh)
            for p in co[(co[:, 2] > 1.26) & (np.abs(co[:, 0] - SEAT[kit][0]) > 0.12)]:
                d = fb.find_nearest(Vector(p))[3]
                if d < best[0]:
                    best = (d, (round(float(p[0]), 3), round(float(p[1] - hitch), 3), round(float(p[2]), 3)), f)
            i = int(co[:, 2].argmax())
            top = co[i]
            near = bco[(np.abs(bco[:, 0] - top[0]) < 0.12) & (np.abs(bco[:, 1] - top[1]) < 0.12) & (bco[:, 2] > 1.9)]
            gap = float(near[:, 2].min() - top[2]) if len(near) else float("nan")
            if head is None or gap < head[0]:
                head = (gap, float(top[2]), float(top[1] - hitch))
        sc.frame_set(0)
        co = eval_co(mesh)
        print("RIG %s at %s: arms and shoulders at least %.1f mm from the top's bow legs, joints, knobs and seat irons over the whole clip "
              "(nearest point of the rider, buggy frame %s, frame %d); x span %.3f .. %.3f; bow legs at x +-0.357 (pivot) to +-0.40 (roof)"
              % (kit, SEAT[kit], best[0] * 1000, best[1], best[2], co[:, 0].min(), co[:, 0].max()))
        print("RIG head room %s: top of the head / cap at most z %.3f (buggy y %.2f), %.1f cm under the lowest point of the top above it"
              % (kit, head[1], head[2], head[0] * 100))
    sc.frame_set(0)


def lightmap_materials(objs):
    """Each buggy material as the web shows it: its colour x the lightmap (2nd UV set) x scale."""
    img = bpy.data.images.load(os.path.join(ROOT, r"assets\textures\vehicles-lightmap.jpg"), check_existing=False)
    made = {}
    for ob in objs:
        uv2 = ob.data.uv_layers[1].name if len(ob.data.uv_layers) > 1 else None
        for slot in ob.material_slots:
            src = slot.material
            if src is None or uv2 is None:
                continue
            key = (src.name, uv2)
            if key not in made:
                # a copy of the vehicle's own material: whatever feeds its base colour (plain colour,
                # texture, or texture x tint) x the lightmap, shown as emission
                m = src.copy()
                m.name = "PV_lm_" + src.name
                nt = m.node_tree
                b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
                out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
                base = b.inputs["Base Color"]
                em = nt.nodes.new("ShaderNodeEmission")
                mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
                mul.inputs[0].default_value = 1.0
                lm = nt.nodes.new("ShaderNodeTexImage"); lm.image = img
                uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = uv2
                nt.links.new(uv.outputs[0], lm.inputs["Vector"])
                if base.is_linked:
                    nt.links.new(base.links[0].from_socket, mul.inputs[6])
                else:
                    mul.inputs[6].default_value = tuple(base.default_value)
                nt.links.new(lm.outputs["Color"], mul.inputs[7])
                em.inputs["Strength"].default_value = VEH_LIGHTMAP_SCALE
                nt.links.new(mul.outputs[2], em.inputs["Color"])
                nt.links.new(em.outputs[0], out.inputs[0])
                m.use_backface_culling = False
                made[key] = m
            slot.material = made[key]
    return img


def run_trot():
    sc = bpy.context.scene
    keep = dict(vt=sc.view_settings.view_transform, engine=sc.render.engine, world=sc.world, cam=sc.camera,
                rx=sc.render.resolution_x, ry=sc.render.resolution_y, fmt=sc.render.image_settings.file_format,
                look=sc.view_settings.look)
    cam, props = setup_stage()
    c = bpy.data.collections[C_PREV]
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            pass
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 90
    for cc in bpy.data.collections:
        cc.hide_render = cc.name not in (C_PREV, C_BODY) + tuple("Horse_" + o for o in ALL)
        cc.hide_viewport = cc.name == C_WORK
    for o in bpy.data.objects:
        if o.name.startswith("PART_") or o.name.startswith("HI_"):
            o.hide_render = True
    arm = bpy.data.objects[RIG]
    arm.hide_render = True
    hitch = show_drive(props, 0)
    wheels = import_buggy_wheels(c, hitch)
    made = []
    global W
    n = TROT["frames"]
    # 8 side views (from the street side, the horse trots to the right), shafts in the picture
    sc.render.resolution_x, sc.render.resolution_y = TILE
    tmp = []
    for i in range(8):
        f = round(i * n / 8)
        show_drive(props, f)
        aim(cam, (0, -0.02, 0.98), (-1.0, 0.0, 0.03), 5.6, 50)
        tmp.append(render("horse-tmp-trot-%d.jpg" % i))
    W = TILE[0] * 4
    stitch("horse-trot-strip.jpg", tmp, 4); made.append(os.path.join(PREV, "horse-trot-strip.jpg"))
    tmp = []
    for i in range(4):
        f = round(i * n / 8) + 1
        show_drive(props, f)
        aim(cam, (0, -0.3, 0.98), (-0.12, -1.0, 0.04), 6.2, 62)
        tmp.append(render("horse-tmp-trotf-%d.jpg" % i))
    stitch("horse-trot-front.jpg", tmp, 4); made.append(os.path.join(PREV, "horse-trot-front.jpg"))
    W = 1280
    shaft_check(props, hitch)
    reins_check(props, hitch)
    # the whole rig with the driver
    riders = {}
    for kit in WHO:
        try:
            riders[kit] = import_rider(c, kit, hitch)
        except Exception as e:
            print("RIG rider", kit, "not imported:", e)
    show_drive(props, 3)
    rider_checks(riders, props, hitch)
    show_drive(props, 3)
    sc.frame_set(3)
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    tmp = []
    aim(cam, (0, 1.3, 1.05), (-0.75, -1.0, 0.22), 8.4, 50); tmp.append(render("horse-tmp-rig-a.jpg"))
    aim(cam, (0, 1.3, 1.05), (-1.0, 0.0, 0.05), 8.6, 50); tmp.append(render("horse-tmp-rig-b.jpg"))
    aim(cam, (0.0, 2.45, 1.55), (-0.35, -1.0, 0.30), 3.0, 50); tmp.append(render("horse-tmp-rig-c.jpg"))
    aim(cam, (0.0, 2.55, 1.50), (-1.0, -0.15, 0.12), 3.0, 50); tmp.append(render("horse-tmp-rig-d.jpg"))
    W = 2560
    stitch("buggy-rig.jpg", tmp, 2); made.append(os.path.join(PREV, "buggy-rig.jpg"))
    # the buggy as the web shows it (colour x lightmap x scale)
    lm_img = lightmap_materials([props["buggy"]] + wheels)
    tmp = []
    aim(cam, (0, 2.55, 1.22), (-0.8, -1.0, 0.25), 6.4, 50); tmp.append(render("horse-tmp-lm-a.jpg"))
    aim(cam, (0, 2.75, 1.25), (-0.75, 1.0, 0.30), 6.4, 50); tmp.append(render("horse-tmp-lm-b.jpg"))
    stitch("buggy-rig-lightmap.jpg", tmp, 2); made.append(os.path.join(PREV, "buggy-rig-lightmap.jpg"))
    W = 1280
    # restore
    assign_act(arm, None)
    reset_pose(arm)
    sc.frame_set(0)
    final = bpy.data.materials["horse"]
    for o in ALL:
        for nm in (o, o + "_lo"):
            ob = bpy.data.objects[nm]
            ob.data.materials.clear(); ob.data.materials.append(final)
            ob.hide_render = False; ob.hide_set(False)
    for kit, (ra, rm, act, acts) in riders.items():
        for a in acts:
            bpy.data.actions.remove(a)
    for o in list(c.objects):
        bpy.data.objects.remove(o)
    bpy.data.collections.remove(c)
    for o in [o for o in bpy.data.objects if o.name.split(".")[0] == "Icosphere" and not o.users_collection]:
        bpy.data.objects.remove(o)                      # the glTF importer's bone shape
    for blk in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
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
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("HORSE_TROT_PREVIEW_LIB_ONLY"):
    with win_ctx():
        run_trot()
