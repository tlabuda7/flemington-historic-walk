"""Near and far (`_lo`) versions of the five talking townspeople side by side, from the candidate GLBs (P14 session 1).
Run in an empty Blender file: exec(open(r"<project>/tools/blender/npc_lo_preview.py").read()); sheets(out_dir)
Lights = index.html's hemisphere 1.3 and sun 1.8 as an emission shader, view transform Standard. Saves nothing else."""
import bpy, os, math
from mathutils import Vector

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
NPCS = ("pickell", "rittenhouse", "shopper", "grocer-boy", "williamson")
SUN = (0.45, -0.75, 0.55)


def light_material(mat):
    nt = mat.node_tree
    img = next(n.image for n in nt.nodes if n.type == "TEX_IMAGE")
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    tex = N("ShaderNodeTexImage"); tex.image = img
    geo = N("ShaderNodeNewGeometry")
    lin = lambda x: tuple(((int(x[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (0, 2, 4))
    sky, gnd, sn = lin("fff0d4"), lin("7a5f45"), lin("ffd9a3")

    def m(op, a, b):
        x = N("ShaderNodeMath"); x.operation = op
        for k, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                x.inputs[k].default_value = v
            else:
                L(v, x.inputs[k])
        return x.outputs[0]
    dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    L(geo.outputs["Normal"], dot.inputs[0]); dot.inputs[1].default_value = Vector(SUN).normalized()      # Blender's normal already faces the viewer
    sun = m("MAXIMUM", dot.outputs["Value"], 0.0)
    xyz = N("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], xyz.inputs[0])
    h = m("ADD", m("MULTIPLY", xyz.outputs[2], 0.5), 0.5)
    cc = N("ShaderNodeCombineColor")
    for k in range(3):
        L(m("ADD", m("ADD", m("MULTIPLY", h, 1.3 * (sky[k] - gnd[k])), 1.3 * gnd[k]), m("MULTIPLY", sun, 1.8 * sn[k])), cc.inputs[k])
    mul = N("ShaderNodeVectorMath"); mul.operation = "MULTIPLY"
    L(tex.outputs[0], mul.inputs[0]); L(cc.outputs[0], mul.inputs[1])
    em = N("ShaderNodeEmission"); out = N("ShaderNodeOutputMaterial")
    L(mul.outputs[0], em.inputs[0]); L(em.outputs[0], out.inputs[0])


def load():
    R = {}
    for x in NPCS:
        before, acts = set(bpy.data.objects), set(bpy.data.actions)
        bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "assets", "models", "source", "npc-%s-lo-candidate.glb" % x))
        new = [o for o in bpy.data.objects if o not in before]
        arm = next(o for o in new if o.type == "ARMATURE")
        ms = [o for o in new if o.type == "MESH" and any(q.type == "ARMATURE" for q in o.modifiers)]
        for o in new:
            if o is not arm and o not in ms:
                o.hide_render = True
        lo = next(o for o in ms if "_lo" in o.name); near = next(o for o in ms if o is not lo)
        for mt in {s.material for o in ms for s in o.material_slots}:
            if any(n.type == "TEX_IMAGE" for n in mt.node_tree.nodes) and not any(n.type == "EMISSION" for n in mt.node_tree.nodes):
                light_material(mt)
        R[x] = (arm, near, lo, {a.name.split("_")[0].split(".")[0]: a for a in bpy.data.actions if a not in acts})
        print(x, arm.name, near.name, lo.name, list(R[x][3]))
    return R


def freeze(arm, act, frame):
    ad = arm.animation_data or arm.animation_data_create()
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = act
    if len(act.slots):
        ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(int(act.frame_range[0]) + frame)
    bpy.context.view_layer.update()


def shoot(path, w, h, ppm, z, yaw=0.0):
    sc = bpy.context.scene
    cam = bpy.data.objects.get("NLcam") or bpy.data.objects.new("NLcam", bpy.data.cameras.new("NLcam"))
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"; cam.data.ortho_scale = max(w, h) / ppm
    cam.location = (0, -6, z); cam.rotation_euler = (math.pi / 2, 0, 0)
    sc.camera = cam; sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "Standard"
    if sc.world is None:
        sc.world = bpy.data.worlds.new("NL")
    sc.world.use_nodes = True
    bg = next((n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = sc.world.node_tree.nodes.new("ShaderNodeBackground"); o = sc.world.node_tree.nodes.new("ShaderNodeOutputWorld")
        sc.world.node_tree.links.new(bg.outputs[0], o.inputs[0])
    bg.inputs[0].default_value = (0.33, 0.35, 0.37, 1)
    sc.render.image_settings.file_format = "PNG"; sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def sheets(out, only=None):
    """<out>/<npc>-<clip>-<view>-<near|lo>-<big|far|face>.png"""
    R = load()
    for x, (arm, near, lo, acts) in R.items():
        for o in (q for v in R.values() for q in v[1:3]):
            o.hide_render = True
        for clip, fr in (("Idle", 20), ("Talk", 40)) + ((("Walk", 8),) if "Walk" in acts else ()):
            freeze(arm, acts[clip], fr)
            for view, yaw in (("front", 0.0), ("34", math.radians(-40)), ("back", math.radians(150))):
                arm.rotation_mode = "XYZ"; arm.rotation_euler = (0, 0, yaw) if arm.parent is None else arm.rotation_euler
                for tag, o in (("near", near), ("lo", lo)):
                    o.hide_render = False
                    b = os.path.join(out, "%s-%s-%s-%s-" % (x, clip, view, tag))
                    shoot(b + "big.png", 360, 640, 340, 0.90)
                    shoot(b + "far.png", 76, 136, 72, 0.90)
                    o.hide_render = True


VIEWS = (("front", 0.0), ("34", -40.0), ("side", -90.0), ("back", 180.0))


def outlines(names=("pickell", "rittenhouse"), tag="-lo-candidate", ppm=72, tmp=None):
    """Outline of near against far at 16 m size (72 px per metre): pixels that differ (in one outline only), whole figure and
    the zone 0.35-0.95 m (coat tails, crotch, thighs). Also at 4 x that size, as a share of the near outline."""
    import numpy as np, tempfile
    sc = bpy.context.scene
    tmp = tmp or tempfile.gettempdir()
    for x in names:
        before, acts = set(bpy.data.objects), set(bpy.data.actions)
        bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "assets", "models", "source", "npc-%s%s.glb" % (x, tag)))
        new = [o for o in bpy.data.objects if o not in before]
        arm = next(o for o in new if o.type == "ARMATURE")
        ms = [o for o in new if o.type == "MESH" and any(q.type == "ARMATURE" for q in o.modifiers)]
        A = {a.name.split("_")[0].split(".")[0]: a for a in bpy.data.actions if a not in acts}
        for o in bpy.data.objects:
            if o.type == "MESH":
                o.hide_render = True
        lo = next(o for o in ms if "_lo" in o.name); near = next(o for o in ms if o is not lo)
        sc.render.film_transparent = True
        arm.rotation_mode = "XYZ"; tot = [0, 0, 0]
        for clip, frs in (("Idle", (20, 60)), ("Talk", (40, 90)), ("Walk", (2, 8, 16))):
            if clip not in A:
                continue
            for v, deg in VIEWS:
                r = []
                for fr in frs:
                    fr = min(fr, int(A[clip].frame_range[1] - A[clip].frame_range[0]))
                    freeze(arm, A[clip], fr); arm.rotation_euler = (0, 0, math.radians(deg))
                    for k in (1, 4):
                        m = []
                        for o in (near, lo):
                            o.hide_render = False
                            p = os.path.join(tmp, "nl_outline.png"); shoot(p, 76 * k, 136 * k, ppm * k, 0.90)
                            o.hide_render = True
                            im = bpy.data.images.load(p); a = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(a)
                            m.append(a.reshape(im.size[1], im.size[0], 4)[:, :, 3] > 0.5); bpy.data.images.remove(im)
                        d = m[0] ^ m[1]; c = 136 * k / 2; z0, z1 = (int(c + (z - 0.90) * ppm * k) for z in (0.35, 0.95))
                        g0, g1 = (int(c + (z - 0.90) * ppm * k) for z in (0.40, 0.85)); h0, h1 = int((38 - 0.10 * ppm) * k), int((38 + 0.10 * ppm) * k)
                        r.append((int(d.sum()), int(d[z0:z1].sum()), int(m[0].sum()), int(d[g0:g1, h0:h1].sum())))
                r1, r4 = np.array(r[0::2]), np.array(r[1::2]); w = r1[:, 0].argmax()
                tot[0] += r1[:, 0].mean(); tot[1] += r1[:, 1].mean(); tot[2] += r4[:, 3].mean() / 16
                print("%-12s %-4s %-5s px differing at 16 m: mean %.0f worst %d of %d; tails+thighs mean %.0f worst %d; between the legs (20 cm wide, 0.40-0.85 m; measured at 4x) %.1f; at 4x: %.1f %%"
                      % (x, clip, v, r1[:, 0].mean(), r1[w, 0], r1[w, 2], r1[:, 1].mean(), r1[:, 1].max(), r4[:, 3].mean() / 16, 100 * r4[:, 0].sum() / r4[:, 2].sum()))
        print("%-12s SUM of means: whole %.0f, tails+thighs %.0f, between the legs %.1f" % (x, *tot))
        sc.render.film_transparent = False
