"""
People, round 3, stage B: PARTS KITS - preview renders (assets/models/previews/people-b-*.jpg).

Run in Blender with assets/models/source/extras-parts-<kit>.blend open (the state after
extras_parts.py + extras_parts_bake.py) and the atlas written by extras_parts_merge.py:
    PARTS_KIT = "man"
    exec(open(r"<project>/tools/blender/extras_parts_preview.py").read())
    preview_all()

EEVEE, view transform Standard (restored afterwards). The preview material shows the atlas colour
with a plain half-lambert light (no lightmap: people are lit by the scene) and does what the
scene's shader will do with `_SLOT`: slot 4 hair, 3 hat, 6 accent, 1 top, 2 bottom take the
figure's colours at the texel's own lightness (object properties hair / hat / accent / top /
bottom = RGB, -1 = leave as painted), whites protected as in js/people.js.
Figures are assembled from parts on a copy of the rig (one rig copy per figure, own clip).
"""
import bpy, os, math, json
import numpy as np
from mathutils import Vector, Matrix

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
SRC = os.path.join(ROOT, "assets", "models", "source")
PWORK = os.path.join(SRC, "extras-parts-work")
PREV = os.path.join(ROOT, "assets", "models", "previews")
KIT = globals().get("PARTS_KIT", "man")
GROUPS = {"man": "man", "woman": "wc", "boy": "wc"}
RIGS = {"man": "ExtrasMan_Rig", "woman": "ExtrasWoman_Rig", "boy": "ExtrasBoy_Rig"}
SKIN_SHIFT = {"man": (0.5, 0.0), "woman": (0.0, 0.25)}       # UV shift of slot-5 body vertices for the dark-skinned head
DARK_HEADS = ("H5", "W4")
PV = "PV_parts"
HAIR = dict(black=(0.016, 0.014, 0.013), dark=(0.045, 0.028, 0.018), brown=(0.105, 0.062, 0.035), fair=(0.42, 0.30, 0.16),
            grey=(0.30, 0.30, 0.30), white=(0.72, 0.72, 0.70))
PARTS_INFO = json.load(open(os.path.join(PWORK, KIT + "-info.json")))
BODY_KINDS = ("head", "hair", "bun", "hairvol", "hat", "moustache")


def atlas_image():
    path = os.path.join(PWORK, "extras-atlas-%s.jpg" % GROUPS[KIT])
    name = "PV_atlas_" + GROUPS[KIT]
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.load(path)
        img.name = name
    else:
        img.filepath = path
        img.reload()
    return img


def preview_material():
    name = "PV_extras_" + GROUPS[KIT]
    mat = bpy.data.materials.get(name)
    if mat:
        bpy.data.materials.remove(mat)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    N = nt.nodes.new
    L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    em = N("ShaderNodeEmission")
    tex = N("ShaderNodeTexImage"); tex.image = atlas_image(); tex.interpolation = "Linear"
    slot = N("ShaderNodeAttribute"); slot.attribute_name = "_SLOT"

    def math_(op, a, b=None, c=None):
        m = N("ShaderNodeMath"); m.operation = op
        for k, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[k].default_value = v
            else:
                L(v, m.inputs[k])
        return m.outputs[0]

    def mix(fac, a, b):
        m = N("ShaderNodeMix"); m.data_type = "RGBA"
        L(fac, m.inputs[0]) if not isinstance(fac, (int, float)) else setattr(m.inputs[0], "default_value", fac)
        L(a, m.inputs[6]); L(b, m.inputs[7])
        return m.outputs[2]
    col = tex.outputs["Color"]
    lum = N("ShaderNodeRGBToBW"); L(col, lum.inputs[0])
    sep = N("ShaderNodeSeparateColor"); L(col, sep.inputs[0])
    hi = math_("MAXIMUM", sep.outputs[0], math_("MAXIMUM", sep.outputs[1], sep.outputs[2]))
    for sid, prop in ((4, "hair"), (3, "hat"), (6, "accent"), (1, "top"), (2, "bottom"), (7, "legs")):
        at = N("ShaderNodeAttribute"); at.attribute_type = "OBJECT"; at.attribute_name = prop
        on = math_("GREATER_THAN", N_sep(nt, at.outputs["Color"]), -0.5)
        is_slot = math_("COMPARE", slot.outputs["Fac"], float(sid), 0.25)
        if sid == 4:                                       # P14: the scene works the tint out per vertex, so it fades over a moustache's rim
            f4 = N("ShaderNodeAttribute"); f4.attribute_name = "pv_s4"
            is_slot = math_("MAXIMUM", is_slot, f4.outputs["Fac"])
        # whites protection as js/people.js: smoothstep(0.45, 0.70) of the brightest channel (hair / hats: none)
        if sid in (1, 2, 6):
            mr = N("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
            mr.inputs[1].default_value = 0.45; mr.inputs[2].default_value = 0.70
            mr.inputs[3].default_value = 1.0; mr.inputs[4].default_value = 0.0
            L(hi, mr.inputs[0])
            w = math_("MULTIPLY", math_("MULTIPLY", on, is_slot), mr.outputs[0])
        else:
            w = math_("MULTIPLY", on, is_slot)
        gain = N("ShaderNodeAttribute"); gain.attribute_type = "OBJECT"; gain.attribute_name = prop + "_gain"
        vm = N("ShaderNodeVectorMath"); vm.operation = "SCALE"
        L(at.outputs["Color"], vm.inputs[0]); L(math_("MULTIPLY", lum.outputs[0], gain.outputs["Fac"]), vm.inputs[3])
        col = mix(w, col, vm.outputs[0])
    geo = N("ShaderNodeNewGeometry")
    dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    L(geo.outputs["Normal"], dot.inputs[0]); dot.inputs[1].default_value = Vector((-0.35, -0.75, 0.55)).normalized()
    bf = math_("MULTIPLY", dot.outputs["Value"], math_("SUBTRACT", 1.0, math_("MULTIPLY", geo.outputs["Backfacing"], 2.0)))
    light = math_("ADD", 0.62, math_("MULTIPLY", math_("MAXIMUM", bf, -0.4), 0.42))
    sh = N("ShaderNodeVectorMath"); sh.operation = "SCALE"
    L(col, sh.inputs[0]); L(light, sh.inputs[3])
    if globals().get("SCENE_SUN"):                         # P14: index.html's two lights (hemisphere 1.3, sun 1.8), sun from SCENE_SUN
        dot.inputs[1].default_value = Vector(SCENE_SUN).normalized()
        up = N("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], up.inputs[0])
        side = math_("SUBTRACT", 1.0, math_("MULTIPLY", geo.outputs["Backfacing"], 2.0))
        h = math_("ADD", 0.5, math_("MULTIPLY", math_("MULTIPLY", up.outputs[2], side), 0.5))
        sun = math_("MAXIMUM", bf, 0.0)
        lin = lambda x: tuple(((int(x[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (0, 2, 4))
        sky, gnd, sn = lin("fff0d4"), lin("7a5f45"), lin("ffd9a3")
        cc = N("ShaderNodeCombineColor")
        for k in range(3):
            L(math_("ADD", math_("ADD", 1.3 * gnd[k], math_("MULTIPLY", h, 1.3 * (sky[k] - gnd[k]))), math_("MULTIPLY", sun, 1.8 * sn[k])), cc.inputs[k])
        sh.operation = "MULTIPLY"
        L(cc.outputs[0], sh.inputs[1])
    L(sh.outputs[0], em.inputs[0]); L(em.outputs[0], out.inputs[0])
    return mat


def N_sep(nt, colour_socket):
    s = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(colour_socket, s.inputs[0])
    return s.outputs[0]


def pv_coll():
    c = bpy.data.collections.get(PV)
    if c is None:
        c = bpy.data.collections.new(PV)
        bpy.context.scene.collection.children.link(c)
    return c


def clear_pv():
    c = pv_coll()
    for o in list(c.objects):
        d = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if d is not None and d.users == 0 and isinstance(d, bpy.types.Mesh):
            bpy.data.meshes.remove(d)
    for cc in bpy.data.collections:
        if cc.name != PV:
            cc.hide_render = True
            cc.hide_viewport = True
    c.hide_render = False
    c.hide_viewport = False


def body_object(outfit):
    """The outfit without head / hair / hat / moustache (what the merge script exports as body_<outfit>)."""
    name = "PVB_body_" + outfit
    ob = bpy.data.objects.get(name)
    if ob is not None:
        return ob
    src = bpy.data.objects[outfit]
    P = globals().get("CFG") or {}
    ids = {i for i, n in P["parts"].items() if n in BODY_KINDS}
    import bmesh
    ob = src.copy(); ob.data = src.data.copy(); ob.name = ob.data.name = name
    bm = bmesh.new(); bm.from_mesh(ob.data)
    lay = bm.faces.layers.int["r2part"]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[lay] in ids], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(ob.data); bm.free()
    slot, _k = body_slots(src)
    # body_slots is per vertex of the SOURCE; carry over through positions (vertex order is kept by the delete)
    keep = sorted({v for p in src.data.polygons if int(face_parts(src.data)[p.index]) not in ids for v in p.vertices})
    set_point_attr(ob.data, "_SLOT", slot[keep])
    return ob


def set_props(ob, cols):
    for prop in ("hair", "hat", "accent", "top", "bottom", "legs"):
        v = cols.get(prop)
        if v is None:
            ob[prop] = (-1.0, -1.0, -1.0)
            ob[prop + "_gain"] = 1.0
        else:
            c, gain = (v, None) if len(v) == 3 else (v[:3], v[3])
            ob[prop] = tuple(float(x) for x in c)
            ob[prop + "_gain"] = float(gain) if gain is not None else 1.0 / REF_LUM[prop]


REF_LUM = dict(hair=0.07, hat=0.17, accent=0.03, top=0.2, bottom=0.2, legs=0.50)   # painted luminance the colour replaces


def figure(parts, x=0.0, yaw=0.0, clip=None, frame=0, cols=None, lo=False, rest=False, y=0.0, z=0.0):
    """Assemble one figure from part names (a name starting with 'body:' = the outfit's body) on
    its own copy of the rig. Returns the rig copy."""
    cols = cols or {}
    mat = bpy.data.materials.get("PV_extras_" + GROUPS[KIT]) or preview_material()
    c = pv_coll()
    src_rig = bpy.data.objects[RIGS[KIT]]
    rg = src_rig.copy()
    rg.name = "PV_rig"
    rg.animation_data_clear()
    c.objects.link(rg)
    rg.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
    dark = any(p.replace("head_", "") in DARK_HEADS for p in parts)
    for p in parts:
        if p.startswith("body:"):
            src = body_object(p[5:] + ("_lo" if lo else ""))
        elif p.startswith("outfit:"):                      # today's joined outfit, for comparison
            src = bpy.data.objects[p[7:] + ("_lo" if lo else "")]
        else:
            src = bpy.data.objects[p + ("_lo" if lo else "")]
        ob = src.copy()
        ob.name = "PV_" + src.name
        if dark and p.startswith("body:"):
            ob.data = src.data.copy()
            sl = np.zeros(len(ob.data.vertices), np.float32); ob.data.attributes["_SLOT"].data.foreach_get("value", sl)
            lv = np.empty(len(ob.data.loops), np.int32); ob.data.loops.foreach_get("vertex_index", lv)
            uv = np.empty(len(ob.data.loops) * 2); ob.data.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
            uv[sl[lv] == 5] += np.array((SKIN_SHIFT[KIT][0], -SKIN_SHIFT[KIT][1]))
            ob.data.uv_layers[0].data.foreach_set("uv", uv.ravel())
        c.objects.link(ob)
        ob.parent = rg
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = Matrix.Identity(4)
        for m in ob.modifiers:
            if m.type == "ARMATURE":
                m.object = rg
        if not any(m.type == "ARMATURE" for m in ob.modifiers):
            ob.modifiers.new("Armature", "ARMATURE").object = rg
        if p.startswith("moust_"):
            ob.data = src.data.copy()
            set_point_attr(ob.data, "pv_s4", (get_point_attr(ob.data, "_SLOT") == 4).astype(np.float32))
        me = ob.data if ob.data.users == 1 else None
        ob.active_material_index = 0
        if not ob.material_slots:
            ob.data.materials.append(mat)
        ob.material_slots[0].link = "OBJECT"
        ob.material_slots[0].material = mat
        set_props(ob, cols)
    if clip and not rest:
        rg.animation_data_create()
        act = bpy.data.actions[clip]
        rg.animation_data.action = act
        if hasattr(rg.animation_data, "action_slot") and len(getattr(act, "slots", [])):
            rg.animation_data.action_slot = act.slots[0]
        rg["pv_frame"] = int(act.frame_range[0]) + frame
    else:
        rg.data.pose_position = "POSE"
        for pb in rg.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
    return rg


def camera(target, dist, lens=50.0, az=0.0, el=3.0, res=(1280, 720), ortho=None):
    cd = bpy.data.cameras.get("PV_cam") or bpy.data.cameras.new("PV_cam")
    co = bpy.data.objects.get("PV_camo")
    if co is None:
        co = bpy.data.objects.new("PV_camo", cd)
        bpy.context.scene.collection.objects.link(co)
    cd.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cd.ortho_scale = ortho
    cd.lens = lens
    cd.sensor_width = 36.0
    cd.clip_start = 0.05
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    t = Vector(target)
    co.location = t + d * dist
    co.rotation_euler = (t - co.location).to_track_quat("-Z", "Y").to_euler()
    sc = bpy.context.scene
    sc.camera = co
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100


def render(name, frame=None, bg=(0.33, 0.35, 0.37)):
    sc = bpy.context.scene
    old = (sc.view_settings.view_transform, sc.view_settings.look, sc.render.engine, sc.render.filepath,
           sc.render.image_settings.file_format, sc.render.film_transparent)
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "Standard"
    try:
        sc.view_settings.look = "None"
    except TypeError:
        pass
    w = sc.world or bpy.data.worlds.new("PV_world")
    sc.world = w
    w.use_nodes = True
    bgn = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
    old_bg = None
    if bgn:
        old_bg = (tuple(bgn.inputs[0].default_value), bgn.inputs[1].default_value, [l.from_socket for l in bgn.inputs[0].links])
        for l in list(bgn.inputs[0].links):
            w.node_tree.links.remove(l)
        bgn.inputs[0].default_value = (*bg, 1.0); bgn.inputs[1].default_value = 1.0
    for rg in [o for o in pv_coll().objects if o.type == "ARMATURE"]:
        if rg.animation_data and rg.animation_data.action and "pv_frame" in rg:
            pass
    # every rig copy shows its own frame: bake the pose by setting the scene frame per rig is not
    # possible in one render, so rigs with a clip are evaluated at their frame and frozen.
    for rg in [o for o in pv_coll().objects if o.type == "ARMATURE" and "pv_frame" in o and o.animation_data and o.animation_data.action]:
        sc.frame_set(int(rg["pv_frame"]))
        bpy.context.view_layer.update()
        mats = {pb.name: pb.matrix_basis.copy() for pb in rg.pose.bones}
        rg.animation_data.action = None
        for pb in rg.pose.bones:
            pb.matrix_basis = mats[pb.name]
        del rg["pv_frame"]
    bpy.context.view_layer.update()
    path = os.path.join(PREV, name)
    sc.render.filepath = path
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 92
    sc.render.film_transparent = False
    bpy.ops.render.render(write_still=True)
    (sc.view_settings.view_transform, sc.view_settings.look, sc.render.engine, sc.render.filepath,
     sc.render.image_settings.file_format, sc.render.film_transparent) = old
    if bgn and old_bg:
        bgn.inputs[0].default_value = old_bg[0]; bgn.inputs[1].default_value = old_bg[1]
        for s in old_bg[2]:
            w.node_tree.links.new(s, bgn.inputs[0])
    print("PREVIEW", path)
    return path


# ---------------------------------------------------------------------------------------------
# compositions
# ---------------------------------------------------------------------------------------------
def shot(name, figs, dx=0.46, dist=2.0, lens=27.0, res=(1280, 420), z=1.56, yaw=0.0, clip="Idle", frame=0, lo=False, az=0.0, el=3.0, ortho=None):
    """One row of figures. figs: [(parts, colours[, overrides dict: yaw / clip / frame / lo / rest / z])]."""
    clear_pv()
    preview_material()
    n = len(figs)
    for i, f in enumerate(figs):
        o = dict(yaw=yaw, clip=clip, frame=frame, lo=lo)
        if len(f) > 2:
            o.update(f[2])
        figure(f[0], x=o.pop("x", (i - (n - 1) / 2) * dx), cols=f[1], **o)
    camera((0, 0, z), dist, lens=lens, res=res, az=az, el=el, ortho=ortho)
    return render(name)


def two_rows(name, figs, dx=0.36, dist=2.0, lens=40.0, res=(1280, 640), z=1.64, drop=0.42, yaws=(0.0, -90.0)):
    """The same heads twice: upper row front, lower row from the side (rest pose)."""
    clear_pv()
    preview_material()
    n = len(figs)
    for row, yw in enumerate(yaws):
        for i, f in enumerate(figs):
            figure(f[0], x=(i - (n - 1) / 2) * dx, yaw=yw, cols=f[1], rest=True, z=-row * drop)
    camera((0, 0, z - drop / 2), dist, lens=lens, res=res, el=0.0)
    return render(name)


FELT = dict(grey=dict(hat=(0.16, 0.15, 0.14), accent=(0.02, 0.02, 0.02)), brown=dict(hat=(0.20, 0.13, 0.08), accent=(0.05, 0.03, 0.02)),
            black=dict(hat=(0.03, 0.03, 0.03), accent=(0.02, 0.02, 0.02)))


def preview_man():
    H = HAIR
    men = [(["body:sweeper", "head_H1", "hair_short"], dict(hair=H["brown"])),
           (["body:derby", "head_H2", "hair_short_hat", "hat_softfelt", "moust_H2"], dict(hair=H["dark"], **FELT["grey"])),
           (["body:boater", "head_H3", "hair_balding"], dict(hair=H["grey"])),
           (["body:derby", "head_H4", "hair_balding", "moust_H4"], dict(hair=H["white"])),
           (["body:cap", "head_H5", "hair_short"], dict(hair=H["black"]))]
    out = [shot("people-b-man-faces-front.jpg", men),
           shot("people-b-man-faces-34.jpg", men, yaw=-35),
           # the same five heads with the SAME hair and no hat, close: is it five different men?
           shot("people-b-man-faces-bare-close.jpg", [(["head_H%d" % k, "hair_short"], dict(hair=H["brown"]), dict(rest=True)) for k in (1, 2, 3, 4, 5)],
                dx=0.27, dist=1.2, lens=32, res=(1280, 400), z=1.61)]
    out.append(two_rows("people-b-man-hat-softfelt.jpg", [
        (["head_H2", "hair_short_hat", "hat_softfelt", "moust_H2"], dict(hair=H["dark"], **FELT["grey"])),
        (["head_H4", "hair_balding_hat", "hat_softfelt", "moust_H4"], dict(hair=H["white"], **FELT["brown"])),
        (["head_H5", "hair_short_hat", "hat_softfelt"], dict(hair=H["black"], **FELT["black"])),
        (["head_H3", "hair_balding_hat", "hat_softfelt"], dict(hair=H["grey"], **FELT["grey"]))]))
    out.append(two_rows("people-b-man-hats-recut.jpg", [
        (["head_H3", "hair_balding_hat", "hat_derby"], dict(hair=H["grey"])),
        (["head_H1", "hair_short_hat", "hat_boater"], dict(hair=H["brown"])),
        (["head_H2", "hair_short_hat", "hat_flatcap", "moust_H2"], dict(hair=H["black"])),
        (["head_H5", "hair_short_hat", "hat_motorcap"], dict(hair=H["black"]))]))
    out.append(two_rows("people-b-man-hair.jpg", [(["head_H1", "hair_short"], dict(hair=H[c])) for c in ("black", "dark", "brown", "fair", "grey", "white")]
                        + [(["head_H3", "hair_balding"], dict(hair=H["grey"])), (["head_H4", "hair_balding", "moust_H4"], dict(hair=H["white"]))],
                        dx=0.27, lens=34, yaws=(0.0, -130.0)))
    old = (["body:derby", "head_H4", "hair_balding_hat", "hat_softfelt", "moust_H4"], dict(hair=H["white"], **FELT["grey"]))
    blk = (["body:cap", "head_H5", "hair_short_hat", "hat_flatcap"], dict(hair=H["black"]))
    poses = [dict(clip="Idle", frame=0), dict(clip="Talk", frame=12), dict(clip="Talk", frame=36), dict(clip="Talk", frame=58)]
    out.append(shot("people-b-man-assembled-idle-talk.jpg", [(old[0], old[1], p) for p in poses] + [(blk[0], blk[1], p) for p in poses[:3]],
                    dx=0.62, dist=4.2, lens=38, res=(1280, 640), z=0.92))
    out.append(shot("people-b-man-assembled-neck.jpg", [(old[0], old[1], dict(p, yaw=y)) for p, y in zip(poses, (150, 150, -150, 60))]
                    + [(blk[0], blk[1], dict(poses[1], yaw=150)), (blk[0], blk[1], dict(poses[2], yaw=-60))],
                    dx=0.46, dist=1.6, lens=30, res=(1280, 420), z=1.50))
    trio = [men[1], men[3], blk]
    out.append(shot("people-b-man-near-vs-lo.jpg", [(f[0], f[1], dict(lo=False)) for f in trio] + [(f[0], f[1], dict(lo=True)) for f in trio],
                    dx=0.60, dist=4.0, lens=36, res=(1280, 640), z=0.92))
    out.append(shot("people-b-man-assembled-vs-old.jpg", [
        (["outfit:derby"], {}), (["body:derby", "head_H1", "hair_short_hat", "hat_derby", "moust_H1"], dict(hair=(0.33, 0.32, 0.30))),
        (["outfit:sweeper"], {}), (["body:sweeper", "head_H1", "hair_short"], dict(hair=H["brown"]))],
        dx=0.62, dist=3.6, lens=40, res=(1280, 640), z=0.92))
    return out


def preview_woman():
    H = HAIR
    rib = dict(accent=(0.05, 0.07, 0.16))
    women = [(["body:shirtwaist", "head_W1", "hair_lowbun"], dict(hair=H["brown"])),
             (["body:navy", "head_W2", "hair_highbun"], dict(hair=H["fair"])),
             (["body:basket", "head_W3", "hair_lowbun"], dict(hair=H["grey"])),
             (["body:shirtwaist", "head_W4", "hair_highbun"], dict(hair=H["black"])),
             (["body:navy", "head_W2", "hair_lowbun_hat", "hat_flowerstraw"], dict(hair=H["dark"], **rib))]
    kw = dict(z=1.46, dx=0.46)
    out = [shot("people-b-woman-faces-front.jpg", women, **kw),
           shot("people-b-woman-faces-34.jpg", women, yaw=-35, **kw),
           shot("people-b-woman-faces-bare-close.jpg", [(["head_W%d" % k, "hair_lowbun"], dict(hair=H["brown"]), dict(rest=True)) for k in (1, 2, 3, 4)],
                dx=0.27, dist=1.2, lens=32, res=(1280, 400), z=1.515)]
    out.append(two_rows("people-b-woman-hat-flowerstraw.jpg", [
        (["head_W2", "hair_lowbun_hat", "hat_flowerstraw"], dict(hair=H["fair"], **rib)),
        (["head_W4", "hair_lowbun_hat", "hat_flowerstraw"], dict(hair=H["black"], accent=(0.25, 0.04, 0.05))),
        (["head_W3", "hair_highbun_hat", "hat_flowerstraw"], dict(hair=H["grey"], hat=(0.10, 0.08, 0.06), accent=(0.02, 0.02, 0.02))),
        (["head_W1", "hair_lowbun_hat", "hat_widestraw"], dict(hair=H["brown"])),
        (["head_W3", "hair_lowbun_cloche", "hat_closestraw"], dict(hair=H["white"]))], z=1.56, dx=0.44, lens=32, drop=0.44))
    out.append(two_rows("people-b-woman-hair.jpg", [(["head_W1", "hair_lowbun"], dict(hair=H[c])) for c in ("black", "dark", "brown")]
                        + [(["head_W2", "hair_highbun"], dict(hair=H[c])) for c in ("fair", "grey", "white")],
                        dx=0.30, lens=38, yaws=(0.0, -120.0), z=1.54))
    a = (["body:navy", "head_W3", "hair_lowbun_hat", "hat_flowerstraw"], dict(hair=H["grey"], **rib))
    b = (["body:shirtwaist", "head_W4", "hair_highbun"], dict(hair=H["black"]))
    poses = [dict(clip="Idle", frame=0), dict(clip="Talk", frame=12), dict(clip="Talk", frame=36), dict(clip="Talk", frame=58)]
    out.append(shot("people-b-woman-assembled-idle-talk.jpg", [(a[0], a[1], p) for p in poses] + [(b[0], b[1], p) for p in poses[:3]],
                    dx=0.62, dist=4.2, lens=38, res=(1280, 640), z=0.86))
    out.append(shot("people-b-woman-assembled-neck.jpg", [(b[0], b[1], dict(p, yaw=y)) for p, y in zip(poses, (150, 150, -150, 60))]
                    + [(a[0], a[1], dict(poses[1], yaw=150)), (a[0], a[1], dict(poses[2], yaw=-60))],
                    dx=0.46, dist=1.6, lens=30, res=(1280, 420), z=1.40))
    trio = [women[1], a, b]
    out.append(shot("people-b-woman-near-vs-lo.jpg", [(f[0], f[1], dict(lo=False)) for f in trio] + [(f[0], f[1], dict(lo=True)) for f in trio],
                    dx=0.60, dist=4.0, lens=36, res=(1280, 640), z=0.86))
    out.append(shot("people-b-woman-assembled-vs-old.jpg", [
        (["outfit:basket"], {}), (["body:basket", "head_W1", "hair_lowbun_hat", "hat_widestraw"], dict(hair=(0.30, 0.29, 0.28))),
        (["outfit:shirtwaist"], {}), (["body:shirtwaist", "head_W1", "hair_lowbun_cloche", "hat_closestraw"], dict(hair=H["dark"]))],
        dx=0.62, dist=3.6, lens=40, res=(1280, 640), z=0.86))
    return out


def preview_boy():
    H = HAIR
    boys = [(["body:knickers", "head_B1", "hair_boy"], dict(hair=H["brown"])),
            (["body:shirtboy", "head_B2", "hair_boy"], dict(hair=(0.36, 0.14, 0.05))),
            (["body:shoeshine", "head_B1", "hair_boy_hat", "hat_cap_dark"], dict(hair=H["dark"])),
            (["body:knickers", "head_B2", "hair_boy_hat", "hat_cap_grey"], dict(hair=H["fair"]))]
    kw = dict(z=1.30, dx=0.50)
    out = [shot("people-b-boy-faces-front.jpg", boys, **kw),
           shot("people-b-boy-faces-34.jpg", boys, yaw=-35, **kw),
           shot("people-b-boy-faces-bare-close.jpg", [(["head_B1", "hair_boy"], dict(hair=H["brown"]), dict(rest=True)),
                                                       (["head_B2", "hair_boy"], dict(hair=H["brown"]), dict(rest=True)),
                                                       (["head_B1", "hair_boy"], dict(hair=H["brown"]), dict(rest=True, yaw=-40)),
                                                       (["head_B2", "hair_boy"], dict(hair=H["brown"]), dict(rest=True, yaw=-40))],
                dx=0.27, dist=1.2, lens=32, res=(1280, 400), z=1.385)]
    out.append(two_rows("people-b-boy-hair-caps.jpg", [(["head_B1", "hair_boy"], dict(hair=H[c])) for c in ("black", "brown", "fair")]
                        + [(["head_B2", "hair_boy"], dict(hair=(0.36, 0.14, 0.05))), (["head_B2", "hair_boy_hat", "hat_cap_grey"], dict(hair=H["fair"])),
                           (["head_B1", "hair_boy_hat", "hat_cap_dark"], dict(hair=H["dark"]))],
                        dx=0.30, lens=38, yaws=(0.0, -110.0), z=1.42))
    a = (["body:shirtboy", "head_B2", "hair_boy"], dict(hair=(0.36, 0.14, 0.05)))
    b = (["body:knickers", "head_B2", "hair_boy_hat", "hat_cap_grey"], dict(hair=H["fair"]))
    poses = [dict(clip="Idle", frame=0), dict(clip="Walk", frame=8), dict(clip="Crouch", frame=20), dict(clip="Sit", frame=10)]
    out.append(shot("people-b-boy-assembled-idle-walk.jpg", [(a[0], a[1], p) for p in poses] + [(b[0], b[1], p) for p in poses[:3]],
                    dx=0.62, dist=4.2, lens=38, res=(1280, 640), z=0.78))
    out.append(shot("people-b-boy-assembled-neck.jpg", [(a[0], a[1], dict(p, yaw=y)) for p, y in zip(poses, (150, 150, -150, 60))]
                    + [(b[0], b[1], dict(poses[1], yaw=150)), (b[0], b[1], dict(poses[0], yaw=-60))],
                    dx=0.46, dist=1.6, lens=30, res=(1280, 420), z=1.26))
    out.append(shot("people-b-boy-near-vs-lo.jpg", [(f[0], f[1], dict(lo=False)) for f in (a, b)] + [(f[0], f[1], dict(lo=True)) for f in (a, b)],
                    dx=0.60, dist=3.6, lens=36, res=(1280, 640), z=0.78))
    out.append(shot("people-b-boy-assembled-vs-old.jpg", [
        (["outfit:knickers"], {}), (["body:knickers", "head_B1", "hair_boy_hat", "hat_cap_grey"], dict(hair=H["brown"])),
        (["outfit:shoeshine"], {}), (["body:shoeshine", "head_B1", "hair_boy_hat", "hat_cap_dark"], dict(hair=H["dark"]))],
        dx=0.62, dist=3.4, lens=40, res=(1280, 640), z=0.78))
    return out


PREVIEWS = {"man": preview_man, "woman": preview_woman, "boy": preview_boy}


def preview_all():
    return PREVIEWS[KIT]()


def preview_fix():
    """Review round 1 sheets. Eyes: heads as large on the picture as on a Quest 2 at 1 m (184 px per
    head) and at 2 m (92 px); today's head (H1 / W1 / B1) is the first one."""
    H = HAIR
    hd = {"man": (["H1", "H2", "H3", "H4", "H5"], "hair_short", 1.62), "woman": (["W1", "W2", "W3", "W4"], "lowbun_", 1.515),
          "boy": (["B1", "B2"], "hair_boy", 1.385)}[KIT]
    hair = {"man": "hair_short", "woman": "hair_lowbun", "boy": "hair_boy"}[KIT]
    figs = [(["head_" + h, hair], dict(hair=H["brown"] if h not in DARK_HEADS else H["black"]), dict(rest=True)) for h in hd[0]]
    figs += [(f[0], f[1], dict(rest=True, yaw=-30)) for f in figs]
    n = len(figs)
    out = [shot("people-b-%s-eyes-1m.jpg" % KIT, figs, dx=0.25, dist=3.0, res=(int(184 * n * 0.25 / 0.16), 330), z=hd[2], ortho=n * 0.25, el=0.0),
           shot("people-b-%s-eyes-2m.jpg" % KIT, figs, dx=0.25, dist=3.0, res=(int(92 * n * 0.25 / 0.16), 165), z=hd[2], ortho=n * 0.25, el=0.0)]
    if KIT == "man":
        m = (["head_H4", "hair_balding", "moust_H4"], dict(hair=H["white"]))
        out.append(shot("people-b-man-moustache-h4.jpg", [(m[0], m[1], dict(rest=True, yaw=y)) for y in (0, -45, -90)]
                        + [(m[0], dict(hair=H["grey"]), dict(rest=True, yaw=y)) for y in (0, -90)],
                        dx=0.27, dist=3.0, res=(1280, 400), z=1.60, ortho=1.45, el=0.0))
    if KIT == "woman":
        w4 = ["body:shirtwaist", "head_W4", "hair_lowbun_cloche", "hat_closestraw"]
        dark = dict(hair=H["black"], legs=(0.030, 0.026, 0.024))
        out.append(shot("people-b-woman-w4-shirtwaist.jpg", [(w4, dark, dict(clip="Idle", frame=0)), (w4, dark, dict(clip="Walk", frame=8)),
                                                             (["body:shirtwaist", "head_W4", "hair_highbun"], dark, dict(clip="Talk", frame=20)),
                                                             (w4, dict(hair=H["black"]), dict(clip="Idle", frame=0))],
                        dx=0.70, dist=4.0, lens=40, res=(1280, 640), z=0.86))
        b = [(["head_W2", "hair_lowbun"], dict(hair=H["brown"])), (["head_W3", "hair_highbun"], dict(hair=H["grey"])),
             (["head_W4", "hair_highbun"], dict(hair=H["black"])), (["head_W2", "hair_highbun"], dict(hair=H["fair"]))]
        clear_pv()
        preview_material()
        for row, yw in enumerate((0.0, -90.0, 180.0)):
            for i, f in enumerate(b):
                figure(f[0], x=(i - 1.5) * 0.34, yaw=yw, cols=f[1], rest=True, z=-row * 0.40)
        camera((0, 0, 1.54 - 0.40), 3.0, res=(1100, 960), el=0.0, ortho=1.5)
        out.append(render("people-b-woman-bare-hair.jpg"))
    return out


def eyes_compare(tmp, heads=(("man", "head_H2", "hair_short"), ("woman", "head_W2", "hair_lowbun"), ("woman", "head_W3", "hair_lowbun"), ("boy", "head_B2", "hair_boy")),
                 yaws=(0.0, -35.0), el=0.0, px_per_m=1150, tag="1m"):
    """Eye round 2026-12-16: heads of all three kits in one picture, same light, eyes level (run it with any
    parts file open; the missing heads are appended from the other kit files, do NOT save afterwards).
    px_per_m 1150 = as large as on a Quest 2 at 1 m, 575 = at 2 m. Writes <tmp>/eyes-<tag>.jpg."""
    global KIT, PREV
    clear_pv()
    c, keep, n = pv_coll(), (KIT, PREV), len(heads) * len(yaws)
    for i in range(n):
        kit, head, hair = heads[i % len(heads)]
        info = json.load(open(os.path.join(PWORK, kit + "-info.json")))
        KIT = kit
        mat = bpy.data.materials.get("PV_extras_" + GROUPS[kit]) or preview_material()
        for nm in (head, hair):
            if bpy.data.objects.get(nm) is None:
                with bpy.data.libraries.load(os.path.join(SRC, "extras-parts-%s.blend" % kit)) as (src, dst):
                    dst.objects = [nm]
            ob = bpy.data.objects[nm].copy()
            ob.modifiers.clear()
            ob.parent = None
            c.objects.link(ob)
            ob.matrix_world = Matrix.Translation(((i - (n - 1) / 2) * 0.25, 0, -info["eye_z"])) @ Matrix.Rotation(math.radians(yaws[i // len(heads)]), 4, "Z")
            ob.hide_render = False
            ob.material_slots[0].link = "OBJECT"
            ob.material_slots[0].material = mat
            set_props(ob, dict(hair=HAIR["brown"]))
    KIT, PREV = keep[0], tmp
    camera((0, 0, -0.005), 3.0, res=(int(px_per_m * n * 0.25), int(px_per_m * 0.27)), ortho=n * 0.25, el=el)
    out = render("eyes-%s.jpg" % tag)
    PREV = keep[1]
    return out


# ---------------------------------------------------------------------------------------------
# P14 session 1: bare hair and moustaches in the scene's tints and lights (EXTRAS.tints of js/people.js)
# ---------------------------------------------------------------------------------------------
JS_HAIR = {"black": ("1C1A18", 0.16), "darkbrown": ("3A281C", 0.36), "brown": ("6B4A30", 0.8), "auburn": ("6E4430", 0.62),
           "fair": ("B8995F", 2.6), "grey": ("8E8A84", 2.8), "white": ("DCD8CE", 7.5), "h5brown": ("3E2A1E", 0.5)}


def js_tint(name):
    hx, gain = JS_HAIR[name]
    c = [((int(hx[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (0, 2, 4)]
    return (*c, gain / (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]))


def p14_sheet(name, columns, yaws, dx, drop, z, px_per_m, lo=False, el=0.0, sun=(0.45, -0.75, 0.55)):
    """columns = [(parts, tint name)]; one row per yaw; orthographic at px_per_m (1150 = 1 m away on a Quest 2)."""
    global SCENE_SUN
    SCENE_SUN = sun
    clear_pv()
    preview_material()
    n, m = len(columns), len(yaws)
    for r, yw in enumerate(yaws):
        for i, (parts, tint) in enumerate(columns):
            figure(parts, x=(i - (n - 1) / 2) * dx, yaw=yw, cols=dict(hair=js_tint(tint)), rest=True, z=-r * drop, lo=lo)
    camera((0, 0, z - (m - 1) * drop / 2), 4.0, res=(int(n * dx * px_per_m), int(m * drop * px_per_m)), ortho=max(n * dx, m * drop), el=el)
    out = render(name)
    SCENE_SUN = None
    preview_material()
    return out


P14_WOMEN = [(["head_W2", "hair_lowbun"], "auburn"), (["head_W3", "hair_lowbun"], "grey"), (["head_W4", "hair_lowbun"], "black"),
             (["head_W2", "hair_highbun"], "fair"), (["head_W3", "hair_highbun"], "white"), (["head_W4", "hair_highbun"], "black")]
P14_MEN = [(["head_H1", "hair_short", "moust_H1"], "brown"), (["head_H2", "hair_short", "moust_H2"], "darkbrown"), (["head_H2", "hair_short", "moust_H2"], "black"),
           (["head_H4", "hair_balding", "moust_H4"], "white"), (["head_H5", "hair_short", "moust_H5"], "h5brown")]
