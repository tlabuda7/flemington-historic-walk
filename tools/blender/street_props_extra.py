"""
Street props kit - two small extra props, ADDED to the baked kit without touching the 12 props
that are already in the scene (kit fix round 2026-12-01, fix-list item 8):

    marbles           7 glass marbles (16 mm; one 22 mm shooter) scattered inside a faint chalk ring
                      0.5 m across, drawn on the paving. For the boys crouching at marbles.
    apple_crate_open  one open wooden crate (the kit's crate, 0.60 x 0.40 x 0.35 m) filled with red
                      and yellow apples. For the boy sorting apples in front of the shop goods.

Run in Blender (it opens assets/models/source/street-props.blend itself: the BAKED kit, as
street_props_bake.py left it; after a full rebuild of the kit with street_props.py +
street_props_bake.py, run this script again):
    exec(open(r"<project>/tools/blender/street_props_extra.py").read())

Why not a full re-bake: street_props_bake.py packs every prop into the atlas afresh, which would
move the UVs and texels of all 12 live props. Here nothing old changes:
  * the crate's wood reuses the texels of the kit's top shop-goods crate (each new face takes the
    UV mapping of the matching face of that crate: same wood, same baked shading);
  * the apples, the marble colours and the chalk are PAINTED (numpy, fixed random seed) into a
    rectangle of the atlas that no UV island uses (EXTRA_RECT, checked against every UV polygon
    with a 12 px guard); the atlas is saved again as JPEG q85 only if that rectangle is not
    painted yet (so running the script twice does not re-compress it twice);
  * same material M_StreetProps, same UV map "UVMap", same export call as the bake.
Conventions as the kit: Z up, metres, front faces -Y, origin at the centre of the footprint on the
ground. Budget: each prop <= 150 triangles.
"""
import bpy, bmesh, os, math, random
import numpy as np
from mathutils import Vector, Matrix

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
BLEND = os.path.join(ROOT, r"assets\models\source\street-props.blend")
ATLAS_PATH = os.path.join(ROOT, r"assets\textures\street-props-atlas.jpg")
GLB_PATH = os.path.join(ROOT, r"assets\models\street-props.glb")
COLL = "street_props"
SIZE = 2048
EXTRA_RECT = (952, 1960, 470, 78)          # x, y from the TOP of the image, width, height (px): unused atlas area
APPLES_PX = (120, 78)                      # the apple texture: 6 x 4 apples, top left of EXTRA_RECT
PATCH = 12                                 # colour patches (marbles, chalk) to the right of the apples
CRATE = (0.60, 0.40, 0.35)
WALL = 0.014
NX, NY = 6, 4                              # apples
EXTRA = ("marbles", "apple_crate_open")

# marble colours (sRGB): glass green, blue, amber, pale clear green, red, and the cream shooter
MARBLES = [("3E8E4E", 0.008), ("2F62AE", 0.008), ("C98A2C", 0.008), ("A9CDB6", 0.008), ("A42A20", 0.008),
           ("2F62AE", 0.008), ("E6DCC0", 0.011)]
CHALK = "C8C4B8"


def hexrgb(h):
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def patch_rect(i):
    """Pixel rect (x, y_top, w, h) of colour patch i (0..6 marbles, 7 chalk)."""
    x0, y0, _w, _h = EXTRA_RECT
    return (x0 + APPLES_PX[0] + 16 + i * (PATCH + 8), y0 + 8, PATCH, PATCH)


def px_to_uv(x, y_top):
    return (x / SIZE, 1.0 - y_top / SIZE)


# ----------------------------------------------------------------------------------------------
# atlas: paint the unused rectangle
# ----------------------------------------------------------------------------------------------
def paint_extra(a):
    """a = atlas pixels (rows from the TOP, RGB float 0..1). Returns the painted copy."""
    rng = random.Random(1920)
    x0, y0, w, h = EXTRA_RECT
    out = a.copy()
    # apples: one shaded disc per cell on a dark gap colour
    aw, ah = APPLES_PX
    cw, ch = aw / NX, ah / NY
    tile = np.empty((ah, aw, 3), np.float32); tile[:] = hexrgb("241A12")
    yy, xx = np.mgrid[0:ah, 0:aw].astype(np.float32) + 0.5
    reds = ["8E1F1A", "A8281E", "B6352A", "7E1A1C", "9C2A1E"]
    yellows = ["C9B33E", "D2A83A", "B9C04A", "D8B24A"]
    for j in range(NY):
        for i in range(NX):
            cx, cy = (i + 0.5) * cw, (j + 0.5) * ch
            base = hexrgb(rng.choice(reds if rng.random() < 0.62 else yellows))
            blush = hexrgb(rng.choice(reds if rng.random() < 0.5 else yellows))
            ang = rng.uniform(0, 2 * math.pi)
            r = np.hypot(xx - cx, yy - cy) / (0.5 * min(cw, ch))
            side = 0.5 + 0.5 * ((xx - cx) * math.cos(ang) + (yy - cy) * math.sin(ang)) / (0.5 * cw)
            col = base[None, None, :] * (1 - 0.45 * np.clip(side, 0, 1)[..., None]) + \
                blush[None, None, :] * (0.45 * np.clip(side, 0, 1)[..., None])
            shade = np.clip(1.08 - 0.55 * r ** 2.2, 0.0, 1.1)                 # darker toward the edge
            hl = np.exp(-(((xx - cx + 0.22 * cw) ** 2 + (yy - cy + 0.22 * ch) ** 2) / (0.10 * cw) ** 2))
            stem = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (0.07 * cw) ** 2))
            col = col * shade[..., None] + 0.22 * hl[..., None]
            col = col * (1 - 0.6 * stem[..., None]) + hexrgb("2A1C10")[None, None, :] * (0.6 * stem[..., None])
            m = r < 1.0
            tile[m] = np.clip(col, 0, 1)[m]
    out[y0:y0 + ah, x0:x0 + aw] = tile
    # colour patches: a vertical gradient (dark underside -> light top) the marble's height maps onto
    for k, (hx, _r) in enumerate(MARBLES):
        px, py, pw, ph = patch_rect(k)
        g = np.linspace(1.25, 0.55, ph + 8)[:, None, None]                     # top row = lightest
        out[py - 4:py + ph + 4, px - 4:px + pw + 4] = np.clip(hexrgb(hx)[None, None, :] * g, 0, 1)
    px, py, pw, ph = patch_rect(len(MARBLES))
    n = np.array([[rng.uniform(0.94, 1.0) for _x in range(pw + 8)] for _y in range(ph + 8)], np.float32)
    out[py - 4:py + ph + 4, px - 4:px + pw + 4] = hexrgb(CHALK)[None, None, :] * n[..., None]
    return out


def update_atlas():
    im = bpy.data.images.get("street-props-atlas") or bpy.data.images.load(ATLAS_PATH)
    im.reload()
    buf = np.empty(SIZE * SIZE * 4, np.float32); im.pixels.foreach_get(buf)
    a = buf.reshape(SIZE, SIZE, 4)[::-1, :, :3].copy()                         # rows from the top
    x0, y0, w, h = EXTRA_RECT
    painted = paint_extra(a)
    d = np.abs(painted[y0:y0 + h, x0:x0 + w] - a[y0:y0 + h, x0:x0 + w]).mean(2) * 255
    hh, ww = (h // 6) * 6, (w // 6) * 6
    diff = float(d[:hh, :ww].reshape(hh // 6, 6, ww // 6, 6).mean((1, 3)).max())      # worst 6 x 6 px tile
    if diff < 25.0:          # JPEG noise on the apples reaches about 12
        print("ATLAS already painted (worst 6 px tile of the extra rectangle differs %.1f / 255): not saved again" % diff)
        return im
    out = np.ones((SIZE, SIZE, 4), np.float32)
    out[..., :3] = painted
    tmp = bpy.data.images.new("SP_atlas_extra", SIZE, SIZE, alpha=False)
    tmp.pixels.foreach_set(out[::-1].ravel())
    tmp.filepath_raw = ATLAS_PATH
    tmp.file_format = "JPEG"
    try:
        tmp.save(filepath=ATLAS_PATH, quality=85)
    except TypeError:
        tmp.save()
    bpy.data.images.remove(tmp)
    im.reload()
    print("ATLAS", ATLAS_PATH, os.path.getsize(ATLAS_PATH), "bytes; extra rectangle painted (difference %.1f / 255)" % diff)
    return im


# ----------------------------------------------------------------------------------------------
# geometry
# ----------------------------------------------------------------------------------------------
def crate_source_maps():
    """UV mappings of the kit's top shop-goods crate, by face: {(axis, sign, plane offset mm):
    3 x 2 matrix [a, b, 1] -> uv}. The crate was built by street_props.add_crate at M3."""
    M3 = Matrix.Translation((-0.27, 0.0, 0.35)) @ Matrix.Rotation(math.radians(5), 4, "Z") @ \
        Matrix.Rotation(math.radians(2.0), 4, "Y")
    Mi = M3.inverted()
    sg = bpy.data.objects["shop_goods"]
    uv = sg.data.uv_layers["UVMap"].data
    sx, sy, sz = CRATE
    maps = {}
    for p in sg.data.polygons:
        c = Mi @ p.center
        n = (Mi.to_3x3() @ p.normal).normalized()
        if not (-0.33 < c.x < 0.33 and -0.21 < c.y < 0.21 and -0.001 < c.z < sz + 0.001):
            continue
        ax = max(range(3), key=lambda k: abs(n[k]))
        if abs(n[ax]) < 0.99:
            continue
        loc = [Mi @ sg.data.vertices[v].co for v in p.vertices]
        if max(abs(q[ax] - loc[0][ax]) for q in loc) > 1e-4:
            continue
        ia, ib = [k for k in range(3) if k != ax]
        A = np.array([[q[ia], q[ib], 1.0] for q in loc])
        U = np.array([uv[l].uv[:] for l in p.loop_indices])
        X, *_ = np.linalg.lstsq(A, U, rcond=None)
        maps[(ax, 1 if n[ax] > 0 else -1, int(round(loc[0][ax] * 1000)))] = X
    return maps


def new_object(name, bm):
    old = bpy.data.objects.get(name)
    if old:
        me_old = old.data
        bpy.data.objects.remove(old)
        if me_old.users == 0:
            bpy.data.meshes.remove(me_old)
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me); bm.free()
    me.materials.append(bpy.data.materials["M_StreetProps"])
    ob = bpy.data.objects.new(name, me)
    bpy.data.collections[COLL].objects.link(ob)
    return ob


def build_apple_crate():
    maps = crate_source_maps()
    sx, sy, sz = CRATE
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(7)

    def face(pts, key=None, uvs=None, smooth=False):
        f = bm.faces.new([bm.verts.new(Vector(p)) for p in pts])
        f.smooth = smooth
        if key is not None:
            X = maps[key]
            ax = key[0]
            ia, ib = [k for k in range(3) if k != ax]
            for lp in f.loops:
                u = np.array([lp.vert.co[ia], lp.vert.co[ib], 1.0]) @ X
                lp[uvl].uv = (float(u[0]), float(u[1]))
        else:
            for lp, u in zip(f.loops, uvs):
                lp[uvl].uv = u
        return f

    hx, hy = sx / 2, sy / 2
    # outer sides (counter-clockwise seen from outside)
    face([(-hx, -hy, 0), (hx, -hy, 0), (hx, -hy, sz), (-hx, -hy, sz)], (1, -1, int(round(-hy * 1000))))
    face([(hx, hy, 0), (-hx, hy, 0), (-hx, hy, sz), (hx, hy, sz)], (1, 1, int(round(hy * 1000))))
    face([(-hx, hy, 0), (-hx, -hy, 0), (-hx, -hy, sz), (-hx, hy, sz)], (0, -1, int(round(-hx * 1000))))
    face([(hx, -hy, 0), (hx, hy, 0), (hx, hy, sz), (hx, -hy, sz)], (0, 1, int(round(hx * 1000))))
    # end cleats (as street_props.add_crate: 16 mm boards on the two ends)
    for ex in (-1, 1):
        x0, x1 = ex * hx, ex * (hx + 0.016)
        y0, y1 = -(hy - 0.01), hy - 0.01
        z0, z1 = 0.005, sz - 0.005
        kx = int(round(x1 * 1000))
        outer = [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]
        face(outer if ex > 0 else outer[::-1], (0, ex, kx))
        # the cleat's four 16 mm edges: in the kit's atlas they are 2 px wide islands (some baked
        # almost black); here they take the wood along the matching edge of the cleat's own face
        Xo = maps[(0, ex, kx)]
        edge = lambda q: tuple(np.array([min(max(q[1], y0 + 0.004), y1 - 0.004),
                                         min(max(q[2], z0 + 0.004), z1 - 0.004), 1.0]) @ Xo)
        top = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        bot = [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)]
        fr = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]
        bk = [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)]
        for pts in (top, bot, fr, bk):
            pts = pts if ex > 0 else pts[::-1]
            face(pts, None, uvs=[edge(q) for q in pts])
    # rim (top of the four boards) and the inner faces down to the apples
    ix, iy = hx - WALL, hy - WALL
    zt, za = sz, sz - 0.038
    topk = (2, 1, int(round(sz * 1000)))
    O = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    I = [(-ix, -iy), (ix, -iy), (ix, iy), (-ix, iy)]
    side_keys = [(1, -1, int(round(-hy * 1000))), (0, 1, int(round(hx * 1000))),
                 (1, 1, int(round(hy * 1000))), (0, -1, int(round(-hx * 1000)))]
    for k in range(4):
        k2 = (k + 1) % 4
        face([(*O[k], zt), (*O[k2], zt), (*I[k2], zt), (*I[k], zt)], topk)
        face([(*I[k2], zt), (*I[k2], za), (*I[k], za), (*I[k], zt)], None,
             uvs=[tuple(np.array([q[0] if side_keys[k][0] == 1 else q[1], q[2], 1.0]) @ maps[side_keys[k]])
                  for q in ((*I[k2], zt), (*I[k2], za), (*I[k], za), (*I[k], zt))])
    # apples: one low mound per texture cell (4 triangles), a little uneven, level with the rim
    x0p, y0p, _w, _h = EXTRA_RECT
    aw, ah = APPLES_PX

    def auv(fx, fy):                       # fx, fy in 0..1 across the interior (fy = 0 at the front, -Y)
        return px_to_uv(x0p + 1.5 + fx * (aw - 3), y0p + ah - 1.5 - fy * (ah - 3))
    corner = {}
    for j in range(NY + 1):
        for i in range(NX + 1):
            corner[(i, j)] = bm.verts.new(Vector((-ix + 2 * ix * i / NX, -iy + 2 * iy * j / NY, za)))
    for j in range(NY):
        for i in range(NX):
            cx = -ix + 2 * ix * (i + 0.5 + rng.uniform(-0.08, 0.08)) / NX
            cy = -iy + 2 * iy * (j + 0.5 + rng.uniform(-0.08, 0.08)) / NY
            cv = bm.verts.new(Vector((cx, cy, za + 0.028 + rng.uniform(-0.006, 0.008))))
            ring = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            for k in range(4):
                a_, b_ = ring[k], ring[(k + 1) % 4]
                f = bm.faces.new((corner[a_], corner[b_], cv))
                f.smooth = True
                for lp, u in zip(f.loops, (auv(a_[0] / NX, a_[1] / NY), auv(b_[0] / NX, b_[1] / NY),
                                           auv((i + 0.5) / NX, (j + 0.5) / NY))):
                    lp[uvl].uv = u
    return new_object("apple_crate_open", bm)


def build_marbles():
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(13)
    # positions: scattered inside a 0.35 m circle, no two touching, the shooter near the edge
    pos = []
    while len(pos) < len(MARBLES):
        k = len(pos)
        r = rng.uniform(0.02, 0.165) if k < len(MARBLES) - 1 else 0.16
        a = rng.uniform(0, 2 * math.pi)
        p = Vector((r * math.cos(a), r * math.sin(a), 0.0))
        if all((p - q).length > 0.045 for q in pos):
            pos.append(p)
    for k, ((hx, rad), p) in enumerate(zip(MARBLES, pos)):
        px, py, pw, ph = patch_rect(k)

        def muv(z, k_=0.0, px=px, py=py, pw=pw, ph=ph, rad=rad):       # height on the marble -> the patch gradient
            t = (z / rad + 1.0) / 2.0                                    # 0 underside .. 1 top
            return px_to_uv(px + pw * (0.3 + 0.4 * k_), py + ph - 0.5 - t * (ph - 1.0))
        c = p + Vector((0, 0, rad))
        ph0 = rng.uniform(0, math.pi / 2)
        lo = [bm.verts.new(c + Vector((0.866 * rad * math.cos(ph0 + j * math.pi / 2),
                                       0.866 * rad * math.sin(ph0 + j * math.pi / 2), -0.5 * rad))) for j in range(4)]
        hi = [bm.verts.new(c + Vector((0.866 * rad * math.cos(ph0 + (j + 0.5) * math.pi / 2),
                                       0.866 * rad * math.sin(ph0 + (j + 0.5) * math.pi / 2), 0.5 * rad))) for j in range(4)]
        bot = bm.verts.new(c - Vector((0, 0, rad))); top = bm.verts.new(c + Vector((0, 0, rad)))
        tris = []
        for j in range(4):
            j2 = (j + 1) % 4
            tris += [(bot, lo[j2], lo[j]), (lo[j], lo[j2], hi[j]), (lo[j2], hi[j2], hi[j]), (hi[j], hi[j2], top)]
        for vs in tris:
            f = bm.faces.new(vs); f.smooth = True
            for lp in f.loops:
                lp[uvl].uv = muv(lp.vert.co.z - c.z, 0.5)
    # the chalk ring: 0.5 m across, a wobbly hand-drawn line 14 mm wide, 3 mm above the paving
    n = 16
    px, py, pw, ph = patch_rect(len(MARBLES))
    inner, outer = [], []
    for j in range(n):
        a = 2 * math.pi * j / n
        R = 0.25 + rng.uniform(-0.006, 0.006)
        w = 0.007 + rng.uniform(-0.0015, 0.0015)
        inner.append(bm.verts.new(Vector(((R - w) * math.cos(a), (R - w) * math.sin(a), 0.003))))
        outer.append(bm.verts.new(Vector(((R + w) * math.cos(a), (R + w) * math.sin(a), 0.003))))
    for j in range(n):
        j2 = (j + 1) % n
        f = bm.faces.new((inner[j], outer[j], outer[j2], inner[j2])); f.smooth = False
        for lp, (du, dv) in zip(f.loops, ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))):
            lp[uvl].uv = px_to_uv(px + pw * du, py + ph * dv)
    return new_object("marbles", bm)


# ----------------------------------------------------------------------------------------------
# export (the bake's call, all nodes of the collection)
# ----------------------------------------------------------------------------------------------
def export():
    P = list(bpy.data.collections[COLL].objects)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in P:
        o.hide_set(False); o.select_set(True); o.location = (0, 0, 0)
    bpy.context.view_layer.objects.active = P[0]
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_texcoords=True, export_normals=True, export_tangents=False, export_attributes=False,
        export_vertex_color="NONE", export_materials="EXPORT", export_image_format="AUTO",
        export_animations=False, export_skins=False, export_morph=False)
    tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in P}
    print("GLB", GLB_PATH, os.path.getsize(GLB_PATH), "bytes;", len(P), "nodes")
    print("TRIS extra", {k: tris[k] for k in EXTRA}, "kit total", sum(tris.values()))
    return tris


def run():
    if os.path.normcase(bpy.data.filepath) != os.path.normcase(BLEND):
        bpy.ops.wm.open_mainfile(filepath=BLEND)
    assert "M_StreetProps" in bpy.data.materials and "UVMap" in bpy.data.objects["shop_goods"].data.uv_layers, \
        "street-props.blend is not in its baked state: run street_props.py + street_props_bake.py first"
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=win, screen=win.screen, area=area):
        update_atlas()
        build_apple_crate()
        build_marbles()
        tris = export()
        bpy.ops.wm.save_mainfile()
    return tris


if not globals().get("STREET_PROPS_EXTRA_LIB_ONLY"):
    run()
