"""
ground_match.py - make baked ground (road, walks, lawns) in a backdrop model look like the scene's
own lit ground (js/ground.js), so the joins at the street ends do not show (QA sweep 2026-11-30).

js/ground.js draws Main St's road and walks with a lit MeshStandardMaterial: no cast shadows, an
up-facing surface gets  texture x K  (linear), K = the hemisphere + sun light of index.html.
K was measured from the QA sweep screenshots (road_oiled_earth.jpg and sidewalk_concrete.jpg,
z -160 / -170, fog removed): K = (2.03, 1.53, 0.97).
A baked model is drawn  texture x Tint x lightmap x LIGHTMAP_SCALE  (unlit), so:
  road tops   lightmap = K x Tint   (the Tint keeps the damp strips along the curbs)
  walk tops   lightmap = K          (concrete with n.z > 0.9 and below 0.3 m)
  lawns       baked shade kept, per-channel factor so the typical level (55th percentile; tree shade is common) gives
              the scene lawn's colour: grass_lawn.jpg mean x K
LIGHTMAP_SCALE must then be at least max(K) (the bake script takes the max).

Usage, in a bake script after `combined` (N*N x 3, linear, before the scale) is made:
    exec(open(r"<project>/tools/blender/ground_match.py", encoding="utf8").read())
    combined, baked = match_ground(mesh, combined, baked, LIGHTMAP_SIZE, road_mats, conc_mats,
                                   grass_mats, tex_means)
"""
import numpy as np

GM_K = np.array([2.03, 1.53, 0.97])
GM_SCENE_GRASS = np.array([0.04819, 0.09762, 0.02642]) * GM_K   # grass_lawn.jpg mean (linear) x K


def gm_face_index(mesh, size, uv_name="Lightmap", want=None):
    """int32 image (size*size): index of the polygon whose Lightmap triangle covers the pixel
    centre (as Cycles bakes with margin 0), -1 elsewhere. want(poly) -> bool limits the faces."""
    idx = np.full((size, size), -1, dtype=np.int32)
    uvl = mesh.uv_layers[uv_name].data
    mesh.calc_loop_triangles()
    for t in mesh.loop_triangles:
        if want is not None and not want(t.polygon_index):
            continue
        p = np.array([uvl[li].uv[:] for li in t.loops]) * size - 0.5   # pixel-centre space
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, size - 1), min(y1, size - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        (ax, ay), (bx, by), (cx, cy) = p
        d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(d) < 1e-12:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / d
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / d
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (1 - l1 - l2 >= -1e-6)
        idx[ys[inside], xs[inside]] = t.polygon_index
    return idx.ravel()


def match_ground(mesh, combined, baked, size, road_mats, conc_mats, grass_mats, tex_means,
                 tint_name="Tint"):
    """tex_means: material name -> linear mean colour of its colour map (for the lawn factor)."""
    names = [m.name for m in mesh.materials]
    polys = mesh.polygons
    kind = {}
    for p in polys:
        m = names[p.material_index]
        if p.normal.z <= 0.9:
            continue
        if m in road_mats:
            kind[p.index] = "road"
        elif m in conc_mats and p.center.z < 0.3:
            kind[p.index] = "walk"
        elif m in grass_mats:
            kind[p.index] = "grass"
    idx = gm_face_index(mesh, size, want=lambda i: i in kind)
    # per-face Tint (corner colour of the first loop)
    tint = np.ones((len(polys), 3))
    attr = mesh.color_attributes.get(tint_name)
    if attr:
        col = np.empty(len(mesh.loops) * 4, dtype=np.float32)
        attr.data.foreach_get("color", col)
        col = col.reshape(-1, 4)[:, :3]
        first = np.array([p.loop_start for p in polys])
        tint = col[first]
    kinds = np.array(["" for _ in range(len(polys))], dtype=object)
    for i, k in kind.items():
        kinds[i] = k
    has = idx >= 0
    pix_kind = np.full(idx.shape, "", dtype=object)
    pix_kind[has] = kinds[idx[has]]
    road = pix_kind == "road"
    walk = pix_kind == "walk"
    grass = pix_kind == "grass"
    combined = combined.copy()
    combined[road] = GM_K[None, :] * tint[idx[road]]
    combined[walk] = GM_K[None, :]
    if grass.any():
        gmat = names[polys[int(idx[grass][0])].material_index]
        tm = np.array(tex_means[gmat])
        cur = combined[grass] * tint[idx[grass]]                       # tint x lightmap
        lit = np.percentile(cur, 55, axis=0)   # many lawns lie in tree shade: 55th, not 75th
        f = GM_SCENE_GRASS / (tm * lit)
        combined[grass] = combined[grass] * f[None, :]
        print("ground_match: lawn factor", np.round(f, 3))
    baked = baked | road | walk | grass
    print("ground_match: road px %d, walk px %d, lawn px %d" % (road.sum(), walk.sum(), grass.sum()))
    return combined, baked


# ---------------------------------------------------------------------------------------------
# Curb faces (QA follow-up 2026-11-30). The vertical "Curb" faces (walk top down to the road) were
# left with their Cycles bake and read near-black beside the matched walk tops. js/ground.js draws
# its curb face with curb_stone.jpg, lit by index.html's lights; for a face with scene normal n
# that is  R(n) x K  with
#   R(n) = (1.3 x (sky + ground) / 2 + 1.8 x sun x max(0, n.L)) / (1.3 x sky + 1.8 x sun x L.y)
# (hemisphere #fff0d4 / #7a5f45, sun #ffd9a3 from (-40, 35, 25); the divisor is the up-facing
# surface that K was measured on). The models draw the face with the concrete map, so
#   lightmap = K x R(n) x mean(curb_stone) / mean(sidewalk_concrete)
# scaled down (all channels alike) where needed so that it stays under GM_CURB_CAP x K: the face
# never comes out brighter than the walk top above it. A little of the baked shade is kept
# (each face's own bake, relative to its 75th percentile, limited to GM_CURB_SHADE .. 1).
GM_SKY = np.array([1.0, 0.8714, 0.6584])        # #fff0d4, linear
GM_GROUND = np.array([0.1946, 0.1144, 0.0595])  # #7a5f45
GM_SUN = np.array([1.0, 0.6939, 0.3663])        # #ffd9a3
GM_SUN_DIR = np.array([-40.0, 35.0, 25.0]) / np.linalg.norm([-40.0, 35.0, 25.0])   # scene x, y, z
GM_CURB_STONE = np.array([0.2659, 0.2611, 0.2409])   # ground/curb_stone.jpg, linear mean
GM_CONCRETE = np.array([0.1647, 0.1628, 0.1479])     # polyhaven/sidewalk_concrete.jpg, linear mean
GM_CURB_CAP = 0.95
GM_CURB_SHADE = 0.78


def gm_curb_light(n_scene):
    """lightmap value (linear, before the scale) of a curb face with this scene normal"""
    up = 1.3 * GM_SKY + 1.8 * GM_SUN * GM_SUN_DIR[1]
    side = 1.3 * (GM_SKY * (0.5 + 0.5 * n_scene[1]) + GM_GROUND * (0.5 - 0.5 * n_scene[1])) \
        + 1.8 * GM_SUN * max(0.0, float(np.dot(n_scene, GM_SUN_DIR)))
    v = GM_K * side / up * GM_CURB_STONE / GM_CONCRETE
    return v * min(1.0, float((GM_CURB_CAP * GM_K / v).min()))


def match_curbs(mesh, combined, baked, size, conc_mats, curb_tint=(1.0, 0.98, 0.95), top=0.2,
                tint_name="Tint", to_scene=lambda n: (n.x, n.z, -n.y)):
    """Curb faces = the 'Curb' part: concrete, upright, wholly below `top` m, Tint = curb_tint.
    to_scene: Blender normal -> scene normal (the backdrop models are built in scene axes)."""
    names = [m.name for m in mesh.materials]
    polys = mesh.polygons
    attr = mesh.color_attributes.get(tint_name)
    col = np.empty(len(mesh.loops) * 4, dtype=np.float32)
    attr.data.foreach_get("color", col)
    col = col.reshape(-1, 4)[:, :3]
    target = {}
    for p in polys:
        if names[p.material_index] not in conc_mats or abs(p.normal.z) > 0.3:
            continue
        if max(mesh.vertices[v].co.z for v in p.vertices) > top:
            continue
        if np.abs(col[p.loop_start] - np.array(curb_tint)).max() > 0.01:
            continue
        target[p.index] = gm_curb_light(np.array(to_scene(p.normal)))
    idx = gm_face_index(mesh, size, want=lambda i: i in target)
    combined = combined.copy()
    lum = combined.mean(axis=1)
    n_px = 0
    for i, t in target.items():
        px = np.nonzero(idx == i)[0]
        if not len(px):
            continue
        ref = np.percentile(lum[px], 75)
        shade = np.clip(lum[px] / ref, GM_CURB_SHADE, 1.0) if ref > 1e-6 else np.ones(len(px))
        combined[px] = t[None, :] * shade[:, None]
        n_px += len(px)
    baked = baked | (idx >= 0)
    print("ground_match: curb faces %d, px %d" % (len(target), n_px))
    return combined, baked
