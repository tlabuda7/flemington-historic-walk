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

Joins pass (2026-12-01, after the integrator looked at z -180 and z +80 in the scene):
  road tops   the Tint is read per corner and interpolated, so the damp strip is js/ground.js's
              own gradient (0.78 at the curb, 1 half a metre in) instead of a flat dark band
  flag walk   bluestone flags (walk_bluestone_flags.jpg) are walk tops: lightmap = K
  curb stone  curb_stone.jpg, as js/ground.js's curb(): top = K, face = K x R(n)   (match_curbs)
  earth lots  (untinted earth; flower beds keep their bake) K within 15 m of a join (the scene's
              lanes beside them are lit, unshaded),
              fading by 45 m to K x max(baked shade, GM_EARTH_FLOOR); their risers K x R
  low parts   porch skirts, steps, foundations (faces wholly below 1.6 m) never darker than the
              light the lit ground throws back at them                              (lift_low)

Usage, in a bake script after `combined` (N*N x 3, linear, before the scale) is made:
    exec(open(r"<project>/tools/blender/ground_match.py", encoding="utf8").read())
    combined, baked = match_ground(mesh, combined, baked, LIGHTMAP_SIZE, road_mats, conc_mats,
                                   grass_mats, tex_means)
"""
import numpy as np

GM_K = np.array([2.03, 1.53, 0.97])
GM_SCENE_GRASS = np.array([0.04819, 0.09762, 0.02642]) * GM_K   # grass_lawn.jpg mean (linear) x K


def gm_face_index(mesh, size, uv_name="Lightmap", want=None, corner=None):
    """int32 image (size*size): index of the polygon whose Lightmap triangle covers the pixel
    centre (as Cycles bakes with margin 0), -1 elsewhere. want(poly) -> bool limits the faces.
    corner: (loops x 3) array; then also returns its value interpolated over each triangle
    (size*size x 3)."""
    idx = np.full((size, size), -1, dtype=np.int32)
    val = np.ones((size, size, 3), dtype=np.float32) if corner is not None else None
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
        if corner is not None:
            ca, cb, cc = (corner[li] for li in t.loops)
            a1, a2 = l1[inside][:, None], l2[inside][:, None]
            val[ys[inside], xs[inside]] = np.clip(ca * a1 + cb * a2 + cc * (1 - a1 - a2), 0, None)
    if corner is not None:
        return idx.ravel(), val.reshape(-1, 3)
    return idx.ravel()


def gm_squash_long(mesh, mats, max_len=3.0, widen=4.0, uv_name="Lightmap"):
    """Lightmap UVs of the faces with these materials (the curb stones: up to 180 m long, 0.2 m
    wide, lit evenly along their length), each as its own rectangle no longer than max_len metres
    and `widen` times its width (a 0.2 m strip would get one or two texels). Call after the unwrap,
    before pack_islands: one such strip at full length is as long as the whole UV square and leaves
    the packer no room for anything else."""
    names = [m.name for m in mesh.materials]
    uvl = mesh.uv_layers[uv_name].data
    n = 0
    for p in mesh.polygons:
        if names[p.material_index] not in mats:
            continue
        cos = [mesh.vertices[v].co for v in p.vertices]
        lis = list(p.loop_indices)
        edges = [(cos[(i + 1) % len(cos)] - cos[i], i) for i in range(len(cos))]
        d, i0 = max(edges, key=lambda e: e[0].length)
        length = d.length
        if length < 1e-6:
            continue
        k = (uvl[lis[(i0 + 1) % len(lis)]].uv - uvl[lis[i0]].uv).length / length     # UV units per metre
        d = d.normalized()
        t = p.normal.cross(d)
        a = [(c - cos[0]).dot(d) for c in cos]
        b = [(c - cos[0]).dot(t) for c in cos]
        s = min(1.0, max_len / (max(a) - min(a)))
        for li, u, v in zip(lis, a, b):
            uvl[li].uv = ((u - min(a)) * s * k, (v - min(b)) * k * widen)
        n += 1
    print("ground_match: %d long faces squashed to <= %.1f m in the lightmap" % (n, max_len))


def gm_corner_tint(mesh, tint_name="Tint"):
    """(loops x 3) Tint colours, or None"""
    attr = mesh.color_attributes.get(tint_name)
    if not attr:
        return None
    col = np.empty(len(mesh.loops) * 4, dtype=np.float32)
    attr.data.foreach_get("color", col)
    return col.reshape(-1, 4)[:, :3].copy()


GM_JOINS = (-180.0, 80.0)      # scene z where js/ground.js's ground stops
GM_EARTH_NEAR, GM_EARTH_FAR = 15.0, 45.0
GM_EARTH_FLOOR = 0.70


def match_ground(mesh, combined, baked, size, road_mats, conc_mats, grass_mats, tex_means,
                 tint_name="Tint", flag_mats=(), curb_mats=(), earth_mats=()):
    """tex_means: material name -> linear mean colour of its colour map (for the lawn factor)."""
    names = [m.name for m in mesh.materials]
    polys = mesh.polygons
    corner = gm_corner_tint(mesh, tint_name)
    if corner is None:
        corner = np.ones((len(mesh.loops), 3), dtype=np.float32)
    kind = {}
    for p in polys:
        m = names[p.material_index]
        if p.normal.z <= 0.9:
            continue
        if m in road_mats:
            kind[p.index] = "road"
        elif (m in conc_mats or m in flag_mats or m in curb_mats) and p.center.z < 0.3:
            kind[p.index] = "walk"
        elif m in grass_mats:
            kind[p.index] = "grass"
        elif m in earth_mats and p.center.z < 0.3 and float(np.abs(corner[p.loop_start] - 1.0).max()) < 0.02:
            kind[p.index] = "earth"     # trodden lots; tinted earth (flower beds) keeps its bake
    idx, ptint = gm_face_index(mesh, size, want=lambda i: i in kind, corner=corner)
    # per-face Tint (corner colour of the first loop)
    first = np.array([p.loop_start for p in polys])
    tint = corner[first]
    kinds = np.array(["" for _ in range(len(polys))], dtype=object)
    for i, k in kind.items():
        kinds[i] = k
    has = idx >= 0
    pix_kind = np.full(idx.shape, "", dtype=object)
    pix_kind[has] = kinds[idx[has]]
    road = pix_kind == "road"
    walk = pix_kind == "walk"
    grass = pix_kind == "grass"
    earth = pix_kind == "earth"
    combined = combined.copy()
    combined[road] = GM_K[None, :] * ptint[road]          # Tint interpolated: the damp gradient
    combined[walk] = GM_K[None, :]
    if grass.any():
        gmat = names[polys[int(idx[grass][0])].material_index]
        tm = np.array(tex_means[gmat])
        cur = combined[grass] * tint[idx[grass]]                       # tint x lightmap
        lit = np.percentile(cur, 55, axis=0)   # many lawns lie in tree shade: 55th, not 75th
        f = GM_SCENE_GRASS / (tm * lit)
        # 2026-12-01: a bake script may pin the factor (GM_LAWN_FACTOR = (r, g, b) set after this file is
        # exec'd): new shadows on a lawn (the south-west houses on street-ends' LawnW) lower the 55th
        # percentile, and the unshaded lawn would come out brighter than the scene's at the joins
        if globals().get("GM_LAWN_FACTOR") is not None:
            print("ground_match: lawn factor measured", np.round(f, 3), "-> pinned")
            f = np.array(GM_LAWN_FACTOR, dtype=float)
        combined[grass] = combined[grass] * f[None, :]
        print("ground_match: lawn factor", np.round(f, 3))
    if earth.any():
        # combined = light x grime x Tint; shade = its level against the sunlit earth
        t = np.clip(tint[idx[earth]], 1e-3, None)
        lum = (combined[earth] / t).mean(axis=1)
        ref = np.percentile(lum, 85)
        shade = np.clip(lum / ref, GM_EARTH_FLOOR, 1.0) if ref > 1e-6 else np.ones(len(lum))
        zc = np.array([-p.center.y for p in polys])[idx[earth]]         # scene z of the face
        d = np.min(np.abs(zc[:, None] - np.array(GM_JOINS)[None, :]), axis=1)
        w = np.clip((GM_EARTH_FAR - d) / (GM_EARTH_FAR - GM_EARTH_NEAR), 0.0, 1.0)
        combined[earth] = GM_K[None, :] * t * (w + (1 - w) * shade)[:, None]
    baked = baked | road | walk | grass | earth
    print("ground_match: road px %d, walk px %d, lawn px %d, earth px %d"
          % (road.sum(), walk.sum(), grass.sum(), earth.sum()))
    return combined, baked


# ---------------------------------------------------------------------------------------------
# Curb faces. js/ground.js draws its curb (top strip and the face down to the road) with
# curb_stone.jpg, lit by index.html's lights; for a face with scene normal n that is  R(n) x K  with
#   R(n) = (1.3 x (sky + ground) / 2 + 1.8 x sun x max(0, n.L)) / (1.3 x sky + 1.8 x sun x L.y)
# (hemisphere #fff0d4 / #7a5f45, sun #ffd9a3 from (-40, 35, 25); the divisor is the up-facing
# surface that K was measured on). Since the joins pass (2026-12-01) the models draw their curbs
# with the same curb_stone.jpg and the scene's UVs, so  lightmap = K x R(n)  (R < 1 on every upright
# face: no cap needed); the top strip is a walk top (K, match_ground). The baked shade may be
# kept in part (each face's own bake, relative to its 75th percentile, limited to
# GM_CURB_SHADE .. 1); it is off (1.0) so that the faces meet the scene's unshaded curb evenly.
GM_SKY = np.array([1.0, 0.8714, 0.6584])        # #fff0d4, linear
GM_GROUND = np.array([0.1946, 0.1144, 0.0595])  # #7a5f45
GM_SUN = np.array([1.0, 0.6939, 0.3663])        # #ffd9a3
GM_SUN_DIR = np.array([-40.0, 35.0, 25.0]) / np.linalg.norm([-40.0, 35.0, 25.0])   # scene x, y, z
GM_CURB_SHADE = 1.0      # how dark the baked shade may make a curb face (1 = none kept: the scene's curb has no cast shadows)


def gm_side_light(n_scene):
    """K x R(n): js/ground.js's lit ground material on a face with this scene normal"""
    up = 1.3 * GM_SKY + 1.8 * GM_SUN * GM_SUN_DIR[1]
    side = 1.3 * (GM_SKY * (0.5 + 0.5 * n_scene[1]) + GM_GROUND * (0.5 - 0.5 * n_scene[1])) \
        + 1.8 * GM_SUN * max(0.0, float(np.dot(n_scene, GM_SUN_DIR)))
    return GM_K * side / up


def match_curbs(mesh, combined, baked, size, curb_mats, riser_mats=(), top=0.2, tint_name="Tint",
                to_scene=lambda n: (n.x, n.z, -n.y)):
    """Upright faces wholly below `top` m.
    curb_mats (curb_stone.jpg, as the scene's curb): lightmap = K x R(n) (x the baked shade
      limited to GM_CURB_SHADE .. 1, off by default).
    riser_mats (earth lots: the small steps down to the scene's lanes; drawn two-sided):
      lightmap = K x Tint x the brighter of R(n), R(-n).
    to_scene: Blender normal -> scene normal (the backdrop models are built in scene axes)."""
    names = [m.name for m in mesh.materials]
    polys = mesh.polygons
    corner = gm_corner_tint(mesh, tint_name)
    target, flat = {}, set()
    for p in polys:
        m = names[p.material_index]
        if (m not in curb_mats and m not in riser_mats) or abs(p.normal.z) > 0.3:
            continue
        if max(mesh.vertices[v].co.z for v in p.vertices) > top:
            continue
        n = np.array(to_scene(p.normal))
        if m in curb_mats:
            target[p.index] = gm_side_light(n)
        else:
            a, b = gm_side_light(n), gm_side_light(-n)
            t = corner[p.loop_start] if corner is not None else 1.0
            target[p.index] = (a if a.sum() > b.sum() else b) * t
            flat.add(p.index)
    idx = gm_face_index(mesh, size, want=lambda i: i in target)
    combined = combined.copy()
    lum = combined.mean(axis=1)
    n_px = 0
    for i, t in target.items():
        px = np.nonzero(idx == i)[0]
        if not len(px):
            continue
        ref = np.percentile(lum[px], 75)
        shade = np.clip(lum[px] / ref, GM_CURB_SHADE, 1.0) if ref > 1e-6 and i not in flat else np.ones(len(px))
        combined[px] = t[None, :] * shade[:, None]
        n_px += len(px)
    baked = baked | (idx >= 0)
    print("ground_match: curb faces %d, risers %d, px %d" % (len(target) - len(flat), len(flat), n_px))
    return combined, baked


# ---------------------------------------------------------------------------------------------
# Low parts (joins pass 2026-12-01). The matched ground is lit as if nothing shaded it (K, about
# twice a baked sunlit wall), so a porch skirt or a step in a deep baked shadow (under 0.1) stood
# near-black on a bright yard. The lit ground throws light back at whatever stands on it:
#   upright or covered faces   brightness at least GM_LOW_SIDE x mean(K) x Tint, the baked colour kept
#                              (a skirt in cool shade stays cool: it is only kept from going black)
#   open, up-facing faces      at least GM_LOW_TOP x K x Tint   (a step: a little under the walk)
# for faces wholly below GM_LOW_MAX m that are not ground themselves. Only ever raises a texel.
GM_LOW_MAX = 1.6
GM_LOW_SIDE = 0.07      # x mean(K) = 0.106: under the usual baked shade (median about 0.1 - 0.17)
GM_LOW_TOP = 0.55


def lift_low(mesh, combined, baked, size, skip_mats, tint_name="Tint"):
    """skip_mats: the ground materials (road, grass, earth, flags, curb). Walk tops are K
    already, above any floor here."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    names = [m.name for m in mesh.materials]
    polys = mesh.polygons
    verts = mesh.vertices
    bvh = BVHTree.FromPolygons([v.co for v in verts], [list(p.vertices) for p in polys])
    corner = gm_corner_tint(mesh, tint_name)
    floor, is_top = {}, np.zeros(len(polys), dtype=bool)
    for p in polys:
        if names[p.material_index] in skip_mats:
            continue
        if max(verts[v].co.z for v in p.vertices) > GM_LOW_MAX:
            continue
        t = np.array(corner[p.loop_start]) if corner is not None else np.ones(3)
        v = np.full(3, GM_LOW_SIDE * GM_K.mean() * t.mean())     # a brightness, not a colour
        if p.normal.z > 0.9:
            hit = bvh.ray_cast(p.center + Vector((0, 0, 0.02)), Vector((0, 0, 1)), 12.0)
            if hit[0] is None:
                v = GM_K * GM_LOW_TOP * t
                is_top[p.index] = True
        elif p.normal.z < -0.3:
            continue
        floor[p.index] = v
    idx = gm_face_index(mesh, size, want=lambda i: i in floor)
    has = np.nonzero(idx >= 0)[0]
    table = np.zeros((len(polys), 3))
    for i, v in floor.items():
        table[i] = v
    combined = combined.copy()
    old = combined[has]
    fl = table[idx[has]]
    top = is_top[idx[has]]
    lum = old.mean(axis=1)
    gain = np.maximum(1.0, fl[:, 0] / np.maximum(lum, 1e-4))
    side = np.where((lum > 1e-3)[:, None], old * gain[:, None], fl)
    new = np.where(top[:, None], np.maximum(old, fl), side)
    raised = int((new > old + 1e-6).any(axis=1).sum())
    combined[has] = new
    print("ground_match: low faces %d, px %d, raised %d" % (len(floor), len(has), raised))
    return combined, baked
