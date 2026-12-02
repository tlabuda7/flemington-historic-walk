"""
cars_preview.py - review previews for "Street traffic, round 2", stage B (PLAN.md T4): the Model T
coupe, the Dodge Brothers touring car, the far versions and the seated riders.

Run in Blender on assets/models/source/vehicles.blend after vehicles_bake.py (and after the kits'
GLBs exist: extras-man / extras-woman (with `Sit`) / extras-boy):
    exec(open(r"<project>/tools/blender/cars_preview.py").read())

EEVEE, view transform "Standard". Vehicles: every material is swapped for an unlit emission of
colour x lightmap x LIGHTMAP_SCALE (the web page's baked-lighting maths), glass as a dark
see-through tint. They stand on a lit road-coloured ground with the bake's sun, so they cast soft
shadows. Riders: the kits' exported GLBs are imported, shown with the shared atlas on a lit
material (in the scene they are lit by the scene lights; clothing tints are NOT applied here) and
put at the SEAT points that vehicles.py prints.
Also prints the checks: seat gap, door / roof clearance, hands on the wheel, KIT_SIT numbers.
Writes assets/models/previews/cars-*.jpg (1280 px wide); old cars-*.jpg are removed first. The
scene settings are put back and the .blend is saved.
"""
import glob
import math
import os
import bpy
import numpy as np
from mathutils import Vector, Matrix

PROJECT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
VEHICLES_LIB_ONLY = True
exec(open(PROJECT + r"\tools\blender\vehicles.py", encoding="utf-8").read())
VEHICLES_LIB_ONLY = False
PREV = PROJECT + r"\assets\models\previews" + "\\"
LIGHTMAP = PROJECT + r"\assets\textures\vehicles-lightmap.jpg"
ATLAS = PROJECT + r"\assets\textures\extras-atlas.jpg"
BLEND = PROJECT + r"\assets\models\source\vehicles.blend"
TO_SUN = (-0.90, -0.40, 0.36)
PC = "CARS_Preview"
FAR = (0.0, 400.0, 0.0)                    # where everything not in the shot is parked
W_PX = 1280

scene = bpy.context.scene


def win_ctx():
    win = bpy.context.window_manager.windows[0]
    scr = win.screen
    area = next((a for a in scr.areas if a.type == "VIEW_3D"), scr.areas[0])
    region = next((r for r in area.regions if r.type == "WINDOW"), area.regions[0])
    return bpy.context.temp_override(window=win, screen=scr, area=area, region=region, scene=bpy.context.scene,
                                     view_layer=bpy.context.scene.view_layers[0])


def sock(socks, name):
    return next(x for x in socks if x.name == name and x.type == "RGBA")


def vehicle_material(src, lm, scale):
    bsdf = next(n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    mat = bpy.data.materials.new("CARSP_" + src.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial")
    emit = N("ShaderNodeEmission")
    mat.use_backface_culling = True
    if src.name == "glass":
        emit.inputs["Color"].default_value = bsdf.inputs["Base Color"].default_value
        tr = N("ShaderNodeBsdfTransparent")
        mix = N("ShaderNodeMixShader")
        mix.inputs["Fac"].default_value = bsdf.inputs["Alpha"].default_value
        L(tr.outputs[0], mix.inputs[1])
        L(emit.outputs[0], mix.inputs[2])
        L(mix.outputs[0], out.inputs["Surface"])
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        return mat
    emit.inputs["Strength"].default_value = scale
    uv1 = N("ShaderNodeUVMap")
    uv1.uv_map = "Lightmap"
    lmn = N("ShaderNodeTexImage")
    lmn.image = lm
    L(uv1.outputs["UV"], lmn.inputs["Vector"])
    mix = N("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    tex0 = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    tint0 = next((n for n in src.node_tree.nodes if n.type == "MIX"), None)
    if tex0:
        uv0 = N("ShaderNodeUVMap")
        uv0.uv_map = "UVMap"
        tex = N("ShaderNodeTexImage")
        tex.image = tex0.image
        L(uv0.outputs["UV"], tex.inputs["Vector"])
        t = N("ShaderNodeMix")
        t.data_type = "RGBA"
        t.blend_type = "MULTIPLY"
        t.inputs["Factor"].default_value = 1.0
        L(tex.outputs["Color"], sock(t.inputs, "A"))
        sock(t.inputs, "B").default_value = sock(tint0.inputs, "B").default_value
        L(sock(t.outputs, "Result"), sock(mix.inputs, "A"))
    else:
        sock(mix.inputs, "A").default_value = bsdf.inputs["Base Color"].default_value
    L(lmn.outputs["Color"], sock(mix.inputs, "B"))
    L(sock(mix.outputs, "Result"), emit.inputs["Color"])
    # single-sided, as in the scene: back faces are not drawn
    geo = N("ShaderNodeNewGeometry")
    tr = N("ShaderNodeBsdfTransparent")
    ms = N("ShaderNodeMixShader")
    L(geo.outputs["Backfacing"], ms.inputs["Fac"])
    L(emit.outputs["Emission"], ms.inputs[1])
    L(tr.outputs[0], ms.inputs[2])
    L(ms.outputs[0], out.inputs["Surface"])
    return mat


def lit(name, rgb, rough=0.9, image=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    if image:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(b.outputs["BSDF"], o.inputs["Surface"])
    m.use_backface_culling = False
    return m


def box(pcol, name, c, s, mat):
    x0, y0, z0 = (c[i] - s[i] / 2 for i in range(3))
    x1, y1, z1 = (c[i] + s[i] / 2 for i in range(3))
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)])
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    pcol.objects.link(o)
    return o


# ---------------------------------------------------------------------------------------------
# riders: the exported kits
# ---------------------------------------------------------------------------------------------
class Kit:
    def __init__(self, kit, outfits, pcol, mat):
        before_o, before_a = set(bpy.data.objects), set(bpy.data.actions)
        with win_ctx():
            bpy.ops.import_scene.gltf(filepath=PROJECT + r"\assets\models\extras-%s.glb" % kit, disable_bone_shape=True)
        new = [o for o in bpy.data.objects if o not in before_o]
        self.kit = kit
        self.arm = next(o for o in new if o.type == "ARMATURE")
        self.actions = {a.name.split(".")[0]: a for a in bpy.data.actions if a not in before_a}
        self.meshes = {}
        self.junk = []
        for o in new:
            if o is self.arm:
                continue
            base = o.name.split(".")[0]
            if o.type == "MESH" and base in outfits:
                self.meshes[base] = o
                o.data.materials.clear()
                o.data.materials.append(mat)
            else:
                self.junk.append(o)
        for o in self.junk:
            bpy.data.objects.remove(o, do_unlink=True)
        self.objs = [self.arm] + list(self.meshes.values())
        for o in self.objs:
            for uc in list(o.users_collection):
                uc.objects.unlink(o)
            pcol.objects.link(o)
        self.arm.animation_data_create()
        for tr in list(self.arm.animation_data.nla_tracks):
            self.arm.animation_data.nla_tracks.remove(tr)
        self.park()

    def park(self):
        self.arm.location = FAR
        for m in self.meshes.values():
            m.hide_render = True

    def pose(self, outfit, clip, pos, frame=0, yaw=0.0):
        act = self.actions[clip]
        ad = self.arm.animation_data
        ad.action = act
        if hasattr(ad, "action_slot") and len(getattr(act, "slots", [])):
            ad.action_slot = act.slots[0]
        self.frame = frame
        self.arm.location = pos
        self.arm.rotation_mode = "XYZ"
        self.arm.rotation_euler = (0, 0, yaw)
        for n, m in self.meshes.items():
            m.hide_render = n != outfit
        self.shown = self.meshes[outfit]

    def verts(self):
        """Evaluated vertices of the shown outfit, world space."""
        dg = bpy.context.evaluated_depsgraph_get()
        ev = self.shown.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        ev.to_mesh_clear()
        M = np.array(self.shown.matrix_world)
        return co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]

    def bone(self, name):
        return (self.arm.matrix_world @ self.arm.pose.bones[name].matrix).translation.copy()

    def sit_numbers(self, outfit, clip="Sit"):
        self.pose(outfit, clip, (0, 0, 0))
        rows = []
        act = self.actions[clip]
        for f in range(0, int(act.frame_range[1]) + 1, 8):
            scene.frame_set(f)
            co = self.verts()
            pel = self.bone("pelvis")
            butt = co[(co[:, 1] > pel.y - 0.05) & (co[:, 2] < pel.z + 0.05)]
            rows.append((butt[:, 2].min(), co[co[:, 2] < pel.z + 0.25][:, 1].max(), co[:, 2].max(), co[:, 2].min(),
                         np.abs(co[:, 0]).max()))
        r = np.array(rows)
        self.park()
        return dict(seat=round(float(r[:, 0].min()), 3), back=round(float(r[:, 1].max()), 3), top=round(float(r[:, 2].max()), 3),
                    low=round(float(r[:, 3].min()), 3), half_width=round(float(r[:, 4].max()), 3))


# ---------------------------------------------------------------------------------------------
def run():
    for f in glob.glob(PREV + "cars-*.jpg"):
        os.remove(f)
    pcol = bpy.data.collections.get(PC) or bpy.data.collections.new(PC)
    if pcol.name not in scene.collection.children:
        scene.collection.children.link(pcol)
    pcol.hide_render = False
    pcol.hide_viewport = False
    for o in list(pcol.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    cam_data = bpy.data.cameras.get("CARS_Cam") or bpy.data.cameras.new("CARS_Cam")
    cam = bpy.data.objects.new("CARS_Cam", cam_data)
    pcol.objects.link(cam)
    cam_data.clip_start, cam_data.clip_end = 0.03, 600
    sun_data = bpy.data.lights.get("CARS_Sun") or bpy.data.lights.new("CARS_Sun", "SUN")
    sun = bpy.data.objects.new("CARS_Sun", sun_data)
    pcol.objects.link(sun)
    sun_data.energy, sun_data.color, sun_data.angle = 3.2, (1.0, 0.80, 0.58), math.radians(3.0)
    sun.rotation_euler = (-Vector(TO_SUN).normalized()).to_track_quat("-Z", "Y").to_euler()
    lm = bpy.data.images.load(LIGHTMAP, check_existing=True)
    lm.reload()
    lm.colorspace_settings.name = "sRGB"
    atlas = bpy.data.images.load(ATLAS, check_existing=True)
    atlas.colorspace_settings.name = "sRGB"
    box(pcol, "CARS_Ground", (0, 150, -0.05), (400, 700, 0.1), lit("CARS_GroundMat", (0.28, 0.23, 0.17)))
    seatbox = box(pcol, "CARS_SeatBox", (0, 0.20, 0.17), (0.50, 0.42, 0.34), lit("CARS_BoxMat", (0.30, 0.22, 0.15)))
    seatbox.location = FAR
    pmat = lit("CARS_People", (1, 1, 1), 0.85, atlas)

    roots = [bpy.data.objects[n] for n in NODES] + [bpy.data.objects[n + "_lo"] for n in NODES]
    vobjs = roots + [o for n in NODES for o in vehicle_objects(n)[1:]]
    scale = float(roots[0].get("lightmap_scale", 1.0))
    originals = {o.name: list(o.data.materials) for o in vobjs}
    pmats = {}
    saved = dict(camera=scene.camera, engine=scene.render.engine, vt=scene.view_settings.view_transform,
                 look=scene.view_settings.look, rx=scene.render.resolution_x, ry=scene.render.resolution_y,
                 pct=scene.render.resolution_percentage, fmt=scene.render.image_settings.file_format,
                 q=scene.render.image_settings.quality, frame=scene.frame_current, fp=scene.render.filepath)
    eevee = scene.eevee
    saved_rt = getattr(eevee, "use_raytracing", None)
    render_state = {c.name: c.hide_render for c in bpy.data.collections}
    loose_state = {o.name: o.hide_render for o in scene.collection.objects}
    for c in bpy.data.collections:
        c.hide_render = c.name not in ("vehicles", PC)
    for o in scene.collection.objects:
        o.hide_render = True
    for o in vobjs:
        o.hide_render = False
        o.hide_viewport = False
        for i, m in enumerate(originals[o.name]):
            if m.name not in pmats:
                pmats[m.name] = vehicle_material(m, lm, scale)
            o.data.materials[i] = pmats[m.name]
    world = scene.world
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    saved_bg = (tuple(bg.inputs[0].default_value), bg.inputs[1].default_value)
    bg.inputs[0].default_value = (0.42, 0.55, 0.78, 1)
    bg.inputs[1].default_value = 0.9
    scene.camera = cam
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            pass
    if saved_rt is not None:
        eevee.use_raytracing = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 90
    scene.render.resolution_percentage = 100

    kits = {"man": Kit("man", ("motorist", "clerk"), pcol, pmat), "woman": Kit("woman", ("navy",), pcol, pmat),
            "boy": Kit("boy", ("knickers",), pcol, pmat)}
    written = []

    def clear():
        for r in roots:
            r.location = FAR
            r.rotation_euler = (0, 0, 0)
        for k in kits.values():
            k.park()
        seatbox.location = FAR

    def put(name, pos=(0, 0, 0), yaw=0.0):
        r = bpy.data.objects[name]
        r.location = pos
        r.rotation_euler = (0, 0, yaw)
        return r

    def shot(name, eye, target, lens, res=(W_PX, 800), frame=0, tmp=False):
        cam.location = eye
        cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        cam_data.lens = lens
        scene.render.resolution_x, scene.render.resolution_y = res
        scene.frame_set(frame)
        path = PREV + name + ".jpg"
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        if not tmp:
            written.append(path)
        return path

    def stitch(name, files, cols):
        ims = []
        for f in files:
            im = bpy.data.images.load(f, check_existing=False)
            a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
            im.pixels.foreach_get(a)
            ims.append(a.reshape(im.size[1], im.size[0], 4))
            bpy.data.images.remove(im)
        h, w = ims[0].shape[:2]
        rows = (len(ims) + cols - 1) // cols
        out = np.zeros((rows * h, cols * w, 4), np.float32)
        out[..., 3] = 1
        for i, a in enumerate(ims):
            r, c = divmod(i, cols)
            out[(rows - 1 - r) * h:(rows - r) * h, c * w:(c + 1) * w] = a
            out[(rows - 1 - r) * h:(rows - r) * h, c * w:c * w + 2, :3] = 1.0          # divider
        im = bpy.data.images.new("CARS_stitch", out.shape[1], out.shape[0], alpha=False)
        im.pixels.foreach_set(out.ravel())
        path = PREV + name + ".jpg"
        # through the render pipeline settings: sRGB file, same JPEG quality
        im.filepath_raw = path
        im.file_format = "JPEG"
        im.save()
        bpy.data.images.remove(im)
        for f in files:
            os.remove(f)
        written.append(path)

    def riders(name, pos, who):
        """who: [(seat name, kit, outfit, clip)]"""
        seats = {s[0]: s for s in SEATS[name]}
        out = []
        for seat, kit, outfit, clip in who:
            _n, kind, _k, p, *drop = seats[seat]
            q = seat_point(kind if clip != "Drive" else "drive", kit, p, *drop)
            kits[kit].pose(outfit, clip, Vector(pos) + Vector(q))
            out.append((seat, kits[kit], p, q))
        return out

    try:
        # ---- numbers first: the kits' Sit measurements (vehicles.py KIT_SIT must match)
        scene.frame_set(0)
        meas = {"man": kits["man"].sit_numbers("motorist"), "woman": kits["woman"].sit_numbers("navy"),
                "boy": kits["boy"].sit_numbers("knickers")}
        for k, v in meas.items():
            ok = abs(v["seat"] - KIT_SIT[k]["seat"]) < 0.006 and abs(v["back"] - KIT_SIT[k]["back"]) < 0.006
            print("KIT_SIT measured", k, v, "| vehicles.py", KIT_SIT[k], "OK" if ok else "<-- UPDATE vehicles.py")

        # ---- A / B: each new car alone
        for node, short, L in (("model-t-coupe", "coupe", 3.6), ("dodge-touring", "dodge", 4.3)):
            clear()
            put(node)
            k = L / 3.6
            shot("cars-%s-front34" % short, (-4.4 * k, -5.2 * k, 1.65), (0, 0.0, 0.85), 40)
            shot("cars-%s-side" % short, (-9.0 * k, 0.05, 1.05), (0, 0.05, 0.92), 42)
            shot("cars-%s-rear34" % short, (-4.3 * k, 4.9 * k, 1.75), (0, 0.1, 0.85), 40)
            shot("cars-%s-front" % short, (0.0, -6.8 * k, 1.6), (0, 0, 0.9), 42)
        clear()
        put("dodge-touring")
        shot("cars-dodge-above", (-2.6, 3.4, 3.3), (0, 0.6, 0.95), 35)
        shot("cars-dodge-wheel", (-2.1, -2.05, 0.68), (-0.72, -1.45, 0.45), 50)

        # ---- C: the Dodge with the family (T4 riders; the boy on the right rear seat)
        clear()
        put("dodge-touring")
        fam = riders("dodge-touring", (0, 0, 0), [("driver", "man", "motorist", "Drive"), ("front", "woman", "navy", "Sit"),
                                                  ("rear-r", "boy", "knickers", "Sit")])
        scene.frame_set(0)
        bpy.context.view_layer.update()
        W_in, belt = DG["W"] - 0.061, DG["belt"]
        for seat, K, p, q in fam:
            co = K.verts()
            low = co[(co[:, 1] > K.bone("pelvis").y - 0.05) & (co[:, 2] < K.bone("pelvis").z + 0.05)][:, 2].min()
            cz = (DG["floor"] + 0.255) if seat == "driver" else p[2]
            below = co[co[:, 2] < belt - 0.02]
            print("CHECK dodge %-7s %s origin %s: seat of the clothes %.3f vs cushion top %.3f (%+.1f cm); head top %.3f; "
                  "widest point below the door top |x| %.3f (inner wall %.3f, outer %.3f); lowest point %.3f (floor %.2f, sill 0.47)"
                  % (seat, K.kit, tuple(round(v, 3) for v in q), low, cz, (low - cz) * 100, co[:, 2].max(),
                     np.abs(below[:, 0]).max(), W_in, DG["W"], co[:, 2].min(), DG["floor"]))
        man = kits["man"]
        rim_c = Vector((DG["driver"][0], DG["driver"][1] - 0.226, DG["floor"] + 0.629))
        ax = Vector((0.0, 0.40, 0.34)).normalized()
        for sd in ("l", "r"):
            best = 9.0
            for b in ("middle_01_" + sd, "index_01_" + sd, "ring_01_" + sd, "hand_" + sd):
                if b in man.arm.pose.bones:
                    d = man.bone(b) - rim_c
                    h = d.dot(ax)
                    rho = (d - ax * h).length
                    best = min(best, math.hypot(rho - 0.19, h))
            print("CHECK dodge driver hand_%s: knuckles %.1f cm from the rim centre line (rim tube radius 1.4 cm)" % (sd, best * 100))
        shot("cars-dodge-family-front34", (-4.3, -5.0, 1.75), (0, 0.3, 0.95), 40)
        shot("cars-dodge-family-side", (-9.5, 0.3, 1.25), (0, 0.3, 1.0), 42)
        shot("cars-dodge-family-side-left", (9.5, 0.3, 1.25), (0, 0.3, 1.0), 42)
        shot("cars-dodge-family-above", (-2.3, 3.2, 3.2), (0, 0.6, 1.0), 35)
        shot("cars-dodge-family-driver", (1.9, -1.7, 1.75), (0.15, 0.2, 1.15), 45)
        shot("cars-dodge-family-rear34", (-4.0, 5.2, 1.8), (0, 0.4, 0.95), 40)
        shot("cars-dodge-family-eye-level", (-3.2, -1.2, 1.6), (0, 0.5, 1.05), 35)

        # ---- the touring Model T with driver and front passenger (T4: man/clerk `Sit` on half the passes)
        clear()
        put("model-t")
        tr = riders("model-t", (0, 0, 0), [("driver", "man", "motorist", "Drive")])
        shot("cars-model-t-driver", (-4.2, -4.6, 1.7), (0, 0.2, 1.05), 45)
        clear()
        put("model-t")
        tr = riders("model-t", (0, 0, 0), [("front", "man", "clerk", "Sit")])
        scene.frame_set(0)
        bpy.context.view_layer.update()
        seat, K, p, q = tr[0]
        co = K.verts()
        roof = min(t_zr(y) for y in (0.0, 0.3)) + 0.032 * (1 - (0.27 / T_HW) ** 2) - 0.018 - 0.003
        below = co[co[:, 2] < 1.02]
        print("CHECK model-t front (man Sit) origin %s: head top %.3f vs roof underside about %.3f (%+.1f cm); "
              "widest |x| below the door top %.3f (inner wall 0.496, outer 0.56); lowest point %.3f (floor 0.64, body bottom 0.585)"
              % (tuple(round(v, 3) for v in q), co[:, 2].max(), roof, (roof - co[:, 2].max()) * 100, np.abs(below[:, 0]).max(),
                 co[:, 2].min()))
        shot("cars-model-t-passenger", (-4.2, -4.6, 1.7), (0, 0.2, 1.05), 45)
        shot("cars-model-t-passenger-side", (-8.0, 0.2, 1.2), (0, 0.2, 1.05), 45)

        # ---- D / E: scale line-ups
        clear()
        put("model-t", (1.45, 0, 0))
        put("model-t-coupe", (-1.45, 0, 0))
        kits["man"].pose("clerk", "Idle", (0.0, -2.3, 0.0))
        shot("cars-coupe-vs-model-t", (-5.2, -7.4, 1.65), (0, -0.2, 0.95), 42)
        shot("cars-coupe-vs-model-t-front", (0.0, -9.0, 1.6), (0, 0, 0.95), 42)
        clear()
        put("model-t", (0, -4.6, 0))
        put("model-t-coupe", (0, 0, 0))
        put("dodge-touring", (0, 5.2, 0))
        kits["man"].pose("clerk", "Idle", (-1.3, 2.5, 0.0), yaw=math.radians(-90))
        shot("cars-lineup-side", (-24.0, 0.3, 1.2), (0, 0.3, 0.95), 50, res=(W_PX, 380))
        clear()
        put("model-t", (-2.8, 0, 0))
        put("model-t-coupe", (0, 0, 0))
        put("dodge-touring", (2.9, 0.2, 0))
        shot("cars-lineup", (-6.0, -11.5, 2.6), (0.1, 0.0, 0.8), 40, res=(W_PX, 720))
        shot("cars-lineup-rear", (-6.0, 11.5, 2.6), (0.1, 0.2, 0.8), 40, res=(W_PX, 720))

        # ---- F: near against far at the swap distance (20 m), magnified about 2.3 x a Quest 2 pixel
        allf = []
        for node, short in (("model-t", "model-t"), ("model-t-coupe", "coupe"), ("dodge-touring", "dodge"), ("buggy", "buggy"),
                            ("delivery-wagon", "wagon")):
            dy = -0.7 if node in ("buggy", "delivery-wagon") else 0.0
            pair = []
            for eye, tag in (((-13.0, -15.2 + dy, 1.6), "a"), ((-20.0, dy, 1.6), "b")):
                for which in (node, node + "_lo"):
                    clear()
                    put(which)
                    pair.append(shot("cars-tmp-%s-%s-%s" % (short, tag, which[-2:]), eye, (0, dy, 0.9), 150, res=(640, 360), tmp=True))
            allf += pair[:2]
            stitch("cars-lo-%s" % short, pair, 2)
        # all five in one sheet (three-quarter view only)
        again = []
        for node, short in (("model-t", "model-t"), ("model-t-coupe", "coupe"), ("dodge-touring", "dodge"), ("buggy", "buggy"),
                            ("delivery-wagon", "wagon")):
            dy = -0.7 if node in ("buggy", "delivery-wagon") else 0.0
            for which in (node, node + "_lo"):
                clear()
                put(which)
                again.append(shot("cars-tmp2-%s-%s" % (short, which[-2:]), (-13.0, -15.2 + dy, 1.6), (0, dy, 0.9), 150, res=(640, 300), tmp=True))
        stitch("cars-lo-compare", again, 2)
        # the same pairs at about the size a Quest 2 shows them at 20 m (20 px per degree)
        small = []
        for node in NODES:
            dy = -0.7 if node in ("buggy", "delivery-wagon") else 0.0
            for which in (node, node + "_lo"):
                clear()
                put(which)
                small.append(shot("cars-tmp3-%s" % which, (-13.0, -15.2 + dy, 1.6), (0, dy, 0.9), 64, res=(640, 200), tmp=True))
        stitch("cars-lo-compare-quest-size", small, 2)

        # ---- G: the woman's Sit alone (on a plain box of her seat height)
        clear()
        wk = kits["woman"]
        wk.pose("navy", "Sit", (0, 0, 0))
        seatbox.location = (0, 0, 0)
        seatbox.scale = (1, 1, meas["woman"]["seat"] / 0.34)
        shot("cars-woman-sit-front", (0.0, -3.3, 1.0), (0.0, 0.1, 0.68), 50, res=(W_PX, 1100))
        shot("cars-woman-sit-side", (-3.3, 0.1, 1.0), (0.0, 0.1, 0.68), 50, res=(W_PX, 1100), frame=48)
        shot("cars-woman-sit-three-quarter", (-2.2, -2.5, 1.35), (0.0, 0.1, 0.68), 50, res=(W_PX, 1100), frame=24)

        # ---- H: the coupe from about the viewpoint of the Muirhead Union Hotel card (the camera is
        # across the street, the car nose to the right (south), seen from its off side)
        clear()
        put("model-t-coupe")
        shot("cars-coupe-match-muirhead", (-16.0, -2.5, 2.3), (0, 0.1, 0.95), 110, res=(W_PX, 800))
    finally:
        clear()
        for r in roots:
            r.location = (0, 0, 0)
        for o in vobjs:
            for i, m in enumerate(originals[o.name]):
                o.data.materials[i] = m
        for m in pmats.values():
            bpy.data.materials.remove(m)
        for k in kits.values():
            for o in k.objs:
                bpy.data.objects.remove(o, do_unlink=True)
            for act in k.actions.values():
                bpy.data.actions.remove(act)
        for o in list(pcol.objects):
            o.hide_render = True
        for blk in (bpy.data.meshes, bpy.data.armatures, bpy.data.actions):
            for d in list(blk):
                if d.users == 0:
                    blk.remove(d)
        for name, state in render_state.items():
            if bpy.data.collections.get(name):
                bpy.data.collections[name].hide_render = state
        for name, state in loose_state.items():
            if bpy.data.objects.get(name):
                bpy.data.objects[name].hide_render = state
        pcol.hide_render = True
        pcol.hide_viewport = True
        bg.inputs[0].default_value, bg.inputs[1].default_value = saved_bg
        scene.camera = saved["camera"] if saved["camera"] and saved["camera"].name in bpy.data.objects else cam
        scene.render.engine = saved["engine"]
        if saved_rt is not None:
            eevee.use_raytracing = saved_rt
        scene.view_settings.view_transform = saved["vt"]
        scene.view_settings.look = saved["look"]
        scene.render.resolution_x, scene.render.resolution_y = saved["rx"], saved["ry"]
        scene.render.resolution_percentage = saved["pct"]
        scene.render.image_settings.file_format = saved["fmt"]
        scene.render.image_settings.quality = saved["q"]
        scene.render.filepath = saved["fp"]
        scene.frame_set(saved["frame"])
        for f in glob.glob(PREV + "cars-tmp*.jpg"):
            os.remove(f)
    print("previews written:", *[os.path.basename(p) for p in written], sep="\n  ")
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if not globals().get("CARS_PREVIEW_LIB_ONLY"):
    run()
