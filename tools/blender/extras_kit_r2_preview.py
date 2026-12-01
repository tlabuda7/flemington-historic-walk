"""
Round-2 previews of the background-extras kits (street crowd, 2026-12-01): walk strips, far-mesh
comparison, the new outfits and a line-up. ONE script for the three kits; each kit lives in its
own .blend, so run it once per kit right after that kit's bake, with the kit named first:

    EXTRAS_R2_KIT = "man"      # or "woman" / "boy"
    exec(open(r"<project>/tools/blender/extras_kit_r2_preview.py").read())

Per kit it writes (assets/models/previews/, EEVEE, view transform "Standard", lit as the other
extras previews):
    extras-walk-<kit>-strip.png       8 frames of the Walk cycle, side-on (he walks to the left)
    extras-<new outfit>-front.png     boater + clerk (man), navy (woman), shirtboy (boy)
    extras-boater-three-quarter.png, -closeup.png (man); extras-walk-woman-skirt.png (the walking
    skirt, front and back); extras-crouch-boys.png (two boys in the Crouch clip)
and two strips in the system temp folder (extras_r2_tiles/):
    lod-<kit>.png      every outfit full (left) and `_lo` (right) from a camera 15 m away
    lineup-<kit>.png   every outfit side by side, orthographic, 180 px per metre
After the LAST kit (or with EXTRAS_R2_STITCH = True) the strips of all three kits are stacked into
    extras-lod-compare.png   and   extras-lineup-r2.png
The scene settings are restored and the .blend is saved.
"""
import bpy, os, math
import numpy as np
from mathutils import Vector

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
_kit = globals().get("EXTRAS_R2_KIT", "man")
_stitch = globals().get("EXTRAS_R2_STITCH")
EXTRAS_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\extras_kit_preview.py"), encoding="utf-8").read())
EXTRAS_LIB_ONLY = False

import tempfile
TILES = os.path.join(tempfile.gettempdir(), "extras_r2_tiles")       # per-kit strips, stacked by stitch_all
KITS = {
    "man": dict(rig="ExtrasMan_Rig", blend="extras-kit.blend", h=1.74, walk="boater",
                fronts=(("boater", "Talk", 30), ("clerk", "Idle", 40)),
                line=(("sweeper", "Sweep", 10), ("clerk", "Talk", 30), ("derby", "Idle", 20), ("cap", "Idle", 60),
                      ("motorist", "IdleHandsBack", 60), ("delivery", "Idle", 30), ("boater", "Walk", 8))),
    "woman": dict(rig="ExtrasWoman_Rig", blend="extras-kit-woman.blend", h=1.62, walk="shirtwaist",
                  fronts=(("navy", "Idle", 40),),
                  line=(("basket", "IdleBasket", 40), ("navy", "Walk", 8), ("shirtwaist", "Walk", 24))),
    "boy": dict(rig="ExtrasBoy_Rig", blend="extras-kit-boy.blend", h=1.48, walk="shirtboy",
                fronts=(("shirtboy", "Idle", 40),),
                line=(("knickers", "Idle", 40), ("shirtboy", "Walk", 8), ("shoeshine", "Idle", 20))),
}
K = KITS[_kit]
RIG = K["rig"]
BLEND = os.path.join(ROOT, "assets", "models", "source", K["blend"])


def shot(path, cam, eye, target, res, lens=None, ortho=None):
    sc = bpy.context.scene
    if ortho:
        cam.data.type = "ORTHO"; cam.data.ortho_scale = ortho
    else:
        cam.data.type = "PERSP"; cam.data.lens = lens
    look_from(cam, eye, target)
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("PREVIEW", path)


def set_clip(arm, clip, frame):
    act = bpy.data.actions[clip] if clip else None
    arm.animation_data.action = act
    if act and hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]
    bpy.context.scene.frame_set(frame)


def load_px(path):
    im = bpy.data.images.load(path, check_existing=False)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)


def save_px(a, path):
    h, w = a.shape[:2]
    im = bpy.data.images.new("EX_stitch", w, h, alpha=False)
    im.pixels.foreach_set(np.ascontiguousarray(a, np.float32).ravel())
    im.filepath_raw = path; im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    print("PREVIEW", path, w, "x", h)


def hstack(paths, out):
    save_px(np.concatenate([load_px(p) for p in paths], axis=1), out)


def vstack(paths, out, width=1280):
    """Rows top to bottom, each centred on a mid-grey strip of the common width."""
    rows = []
    for p in paths:
        a = load_px(p)
        h, w = a.shape[:2]
        W = max(width, w)
        row = np.full((h, W, 4), 0.25, np.float32); row[..., 3] = 1.0
        x0 = (W - w) // 2
        row[:, x0:x0 + w] = a
        rows.append(row)
    W = max(r.shape[1] for r in rows)
    rows = [r if r.shape[1] == W else np.pad(r, ((0, 0), (0, W - r.shape[1]), (0, 0)), constant_values=0.25) for r in rows]
    save_px(np.concatenate(rows[::-1], axis=0), out)          # Blender pixel rows run bottom-up


def twin_r2(c, arm, outfit, x, yaw, clip):
    a2 = arm.copy(); a2.animation_data_clear(); c.objects.link(a2)
    b2 = bpy.data.objects[outfit].copy(); c.objects.link(b2)
    b2.hide_render = False
    b2.parent = a2
    for m in b2.modifiers:
        if m.type == "ARMATURE":
            m.object = a2
    a2.location = (x, 0.0, 0.0); a2.rotation_mode = "XYZ"; a2.rotation_euler = (0, 0, math.radians(yaw))
    a2.animation_data_create()
    act = bpy.data.actions[clip]
    a2.animation_data.action = act
    if hasattr(a2.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        a2.animation_data.action_slot = act.slots[0]
    return [a2, b2]


def run_r2():
    os.makedirs(TILES, exist_ok=True)
    saved, c, cam = setup()
    sc = bpy.context.scene
    arm = bpy.data.objects[RIG]
    hidden = []
    for o in bpy.data.objects:
        if o.type == "MESH" and not o.name.startswith("EX_") and not o.hide_render:
            o.hide_render = True; hidden.append(o)
    h = K["h"]
    bpy.data.objects["EX_Ground"].scale = (6, 6, 1)          # the far-mesh row is 12 m wide
    outfits = [o.name for o in bpy.data.objects
               if o.type == "MESH" and o.name + "_lo" in bpy.data.objects and not o.name.startswith("EX_")]
    order = [n for n, _c, _f in K["line"]] + [n for n in outfits if n not in [l[0] for l in K["line"]]]

    # ---- walk strip: 8 frames of the cycle, side-on (camera on his right: he walks to the left)
    if "Walk" in bpy.data.actions:
        ob = bpy.data.objects[K["walk"]]
        ob.hide_render = False
        a = bpy.data.actions["Walk"]
        n = int(a.frame_range[1] - a.frame_range[0])
        tiles = []
        for i in range(8):
            set_clip(arm, "Walk", int(round(i * n / 8)))
            p = os.path.join(TILES, f"walk-{_kit}-{i}.png")
            shot(p, cam, (-9.0, -0.02, 0.96), (0.0, -0.02, 0.96), (240, 400), ortho=2.0)     # 200 px per metre
            tiles.append(p)
        hstack(tiles, os.path.join(OUT, f"extras-walk-{_kit}-strip.png"))
        ob.hide_render = True

    # ---- new outfits, front
    for outfit, clip, fr in K["fronts"]:
        ob = bpy.data.objects[outfit]
        ob.hide_render = False
        set_clip(arm, clip, fr)
        shot(os.path.join(OUT, f"extras-{outfit}-front.png"), cam, (0.0, -4.0, h * 0.6), (0.0, 0.0, h * 0.51),
             (1280, 1600), lens=50 * 1.74 / h)
        ob.hide_render = True
    if _kit == "man":          # the boater from the side and close, for the reviewer
        ob = bpy.data.objects["boater"]; ob.hide_render = False
        set_clip(arm, "Talk", 30)
        shot(os.path.join(OUT, "extras-boater-three-quarter.png"), cam, (2.5, -3.2, 1.3), (0.0, 0.0, 0.88), (1280, 1600), lens=50)
        shot(os.path.join(OUT, "extras-boater-closeup.png"), cam, (0.45, -1.45, 1.55), (0.0, 0.0, 1.40), (1280, 1024), lens=60)
        ob.hide_render = True

    if _kit == "boy" and "Crouch" in bpy.data.actions:      # two boys at marbles (X13 / X14), 1.06 m apart
        set_clip(arm, None, 0)
        tmp = twin_r2(c, arm, "knickers", -0.53, 90, "Crouch") + twin_r2(c, arm, "shirtboy", 0.53, -90, "Crouch")
        for fr_, nm in ((10, "extras-crouch-boys.png"),):
            sc.frame_set(fr_)
            shot(os.path.join(OUT, nm), cam, (0.9, -3.4, 1.15), (0.0, 0.0, 0.55), (1280, 960), lens=50)
        for o in tmp:
            bpy.data.objects.remove(o)
    if _kit == "woman" and "Walk" in bpy.data.actions:      # the walking skirt from the front and behind
        ob = bpy.data.objects["navy"]; ob.hide_render = False
        tiles = []
        for i, (fr_, eye) in enumerate(((4, (1.6, -3.4, 1.0)), (12, (1.6, -3.4, 1.0)), (4, (-1.8, 3.3, 1.0)), (12, (-1.8, 3.3, 1.0)))):
            set_clip(arm, "Walk", fr_)
            pth = os.path.join(TILES, f"walk-woman-q{i}.png")
            shot(pth, cam, eye, (0.0, 0.0, 0.80), (320, 640), lens=50)
            tiles.append(pth)
        hstack(tiles, os.path.join(OUT, "extras-walk-woman-skirt.png"))
        ob.hide_render = True

    # ---- far meshes: full | _lo pairs from 15 m (about twice the size they have in the headset)
    set_clip(arm, None, 0)
    tmp = []
    step, gap = 0.75, 0.35
    x = 0.0
    for name in order:
        clip = "Idle"
        tmp += twin_r2(c, arm, name, x, 0, clip) + twin_r2(c, arm, name + "_lo", x + step, 0, clip)
        x += 2 * step + gap
    width = x - gap - step + 1.0
    cx = (x - gap - step) / 2
    sc.frame_set(20)
    px_m = 1280 / max(width, 6.4)
    res = (int(round(width * px_m)) // 2 * 2, int(round(2.1 * px_m)) // 2 * 2)
    lens = 36.0 * 15.0 / (res[0] / px_m)                    # sensor 36 mm: frame width at 15 m = width
    shot(os.path.join(TILES, f"lod-{_kit}.png"), cam, (cx, -15.0, 1.6), (cx, 0.0, 0.92), res, lens=lens)
    for o in tmp:
        bpy.data.objects.remove(o)

    # ---- line-up (orthographic, 180 px per metre: the three kits stack at one scale)
    tmp = []
    x = 0.0
    for name, clip, fr in K["line"]:
        tmp += twin_r2(c, arm, name, x, 0, clip)
        x += 0.85
    sc.frame_set(8)
    width = x - 0.85 + 1.1
    cx = (x - 0.85) / 2
    ppm = 180
    shot(os.path.join(TILES, f"lineup-{_kit}.png"), cam, (cx, -9.0, 0.95), (cx, 0.0, 0.95),
         (int(width * ppm) // 2 * 2, int(2.0 * ppm)), ortho=width)
    for o in tmp:
        bpy.data.objects.remove(o)

    # ---- restore
    cam.data.type = "PERSP"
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
    # a bake into EXTRAS_OUT_DIR leaves the material's image pointing at the temporary atlas: the
    # saved .blend refers to the live one (same pixels once the temporary files are copied in)
    im = bpy.data.images.get("extras-atlas")
    live = os.path.join(ROOT, "assets", "textures", "extras-atlas.jpg")
    if im and os.path.normcase(bpy.path.abspath(im.filepath)) != os.path.normcase(live):
        im.filepath = live
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


def stitch_all():
    for kind, out in (("lod", "extras-lod-compare.png"), ("lineup", "extras-lineup-r2.png")):
        ps = [os.path.join(TILES, f"{kind}-{k}.png") for k in ("man", "woman", "boy")]
        ps = [p for p in ps if os.path.exists(p)]
        if ps:
            vstack(ps, os.path.join(OUT, out))


if not globals().get("EXTRAS_R2_LIB_ONLY"):
    _w = bpy.context.window_manager.windows[0]
    _a = next(a for a in _w.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=_w, screen=_w.screen, area=_a):
        run_r2()
        if _stitch or _kit == "boy":
            stitch_all()
