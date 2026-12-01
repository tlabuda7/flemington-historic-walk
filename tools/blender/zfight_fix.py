"""
zfight_fix.py - find and fix z-fighting in a joined building mesh (QA sweep 2026-11-30).

A pair "fights" when two faces point the same way (normals within ~2.5 deg), lie in the same plane
(within PLANE_TOL = 2 mm) and overlap by more than MIN_AREA = 10 cm2. The browser cannot tell which
is in front, so they flicker from a distance.

Fix (look unchanged): the face that belongs to the smaller connected part (the trim, frame, strip
or post standing on the wall) is pushed PUSH = 6 mm out along its normal, so it is proud of the
wall behind it. If both faces are in the same part, the smaller face is pushed. Vertices shared by
several pushed faces move once per distinct direction.

Usage in a bake script, on the joined object, before the Lightmap unwrap:
    exec(open(r"<project>/tools/blender/zfight_fix.py", encoding="utf8").read())
    zfight_fix(obj)                 # prints pairs found / fixed, re-checks
    zfight_report(obj)              # report only
"""
import bmesh
import numpy as np
from mathutils import Vector

ZF_PLANE_TOL = 0.002
ZF_NEAR_TOL = 0.0055        # also: nearly coplanar (2-5.5 mm apart) still flickers far away
ZF_MIN_AREA = 0.001          # 10 cm2
ZF_NDOT = 0.999
ZF_PUSH = 0.006


def _zf_clip(subject, clip):
    """Sutherland-Hodgman: convex polygon `subject` clipped by convex CCW polygon `clip` (2D)."""
    out = subject
    n = len(clip)
    for i in range(n):
        if not out:
            break
        a, b = clip[i], clip[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        inp, out = out, []
        side = lambda p: ex * (p[1] - a[1]) - ey * (p[0] - a[0])
        for j in range(len(inp)):
            p, q = inp[j], inp[(j + 1) % len(inp)]
            sp, sq = side(p), side(q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _zf_area(poly):
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        s += x0 * y1 - x1 * y0
    return 0.5 * s


def _zf_ccw(t):
    return t if _zf_area(t) >= 0 else t[::-1]


def zfight_pairs(obj, plane_tol=ZF_PLANE_TOL, min_area=ZF_MIN_AREA, skip_mats=()):
    me = obj.data
    mw = obj.matrix_world
    me.calc_loop_triangles()
    co = np.array([mw @ v.co for v in me.vertices])
    polys = me.polygons
    mats = [m.name if m else "" for m in me.materials]
    nrm = np.array([(mw.to_3x3() @ p.normal).normalized()[:] for p in polys])
    cen = np.array([(mw @ p.center)[:] for p in polys])
    d = (nrm * cen).sum(1)
    tris = {}
    for t in me.loop_triangles:
        tris.setdefault(t.polygon_index, []).append(t.vertices[:])
    keys = np.round(nrm * 50).astype(int)          # coarse normal bins (~1.1 deg)
    groups = {}
    for i in range(len(polys)):
        if mats and mats[polys[i].material_index] in skip_mats:
            continue
        groups.setdefault(tuple(keys[i]), []).append(i)
    pairs = []
    seen = set()
    for key, idx in groups.items():
        # neighbouring normal bins too (faces near a bin edge)
        cand = list(idx)
        for dk in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            k2 = (key[0] + dk[0], key[1] + dk[1], key[2] + dk[2])
            if k2 in groups and k2 > key:
                cand += groups[k2]
        if len(cand) < 2:
            continue
        cand = np.array(cand)
        order = cand[np.argsort(d[cand])]
        dd = d[order]
        # bounding boxes
        bb = {}
        for i in order:
            vs = co[list(polys[i].vertices)]
            bb[i] = (vs.min(0), vs.max(0))
        for a in range(len(order)):
            i = order[a]
            b = a + 1
            while b < len(order) and dd[b] - dd[a] < plane_tol:
                j = order[b]
                b += 1
                if (min(i, j), max(i, j)) in seen:
                    continue
                seen.add((min(i, j), max(i, j)))
                if float(nrm[i] @ nrm[j]) < ZF_NDOT:
                    continue
                (ilo, ihi), (jlo, jhi) = bb[i], bb[j]
                if np.any(ilo > jhi + 1e-4) or np.any(jlo > ihi + 1e-4):
                    continue
                # 2D frame in the plane of i
                n = Vector(nrm[i])
                u = n.orthogonal().normalized()
                v = n.cross(u)
                P = lambda k: (float(co[k] @ np.array(u)), float(co[k] @ np.array(v)))
                area = 0.0
                for ta in tris[i]:
                    A = _zf_ccw([P(k) for k in ta])
                    for tb in tris[j]:
                        B = _zf_ccw([P(k) for k in tb])
                        c = _zf_clip(A, B)
                        if len(c) >= 3:
                            area += abs(_zf_area(c))
                if area > min_area:
                    pairs.append((int(i), int(j), area))
    return pairs


def _zf_islands(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    isl = [-1] * len(bm.faces)
    sizes = []
    for f0 in bm.faces:
        if isl[f0.index] >= 0:
            continue
        k = len(sizes)
        stack = [f0]
        isl[f0.index] = k
        area = 0.0
        while stack:
            f = stack.pop()
            area += f.calc_area()
            for e in f.edges:
                for g in e.link_faces:
                    if isl[g.index] < 0:
                        isl[g.index] = k
                        stack.append(g)
        sizes.append(area)
    bm.free()
    return isl, sizes


def zfight_report(obj, pairs=None, show=12):
    pairs = zfight_pairs(obj) if pairs is None else pairs
    me = obj.data
    mats = [m.name if m else "" for m in me.materials]
    isl, sizes = _zf_islands(me)
    print("z-fight pairs: %d (total overlap %.2f m2)" % (len(pairs), sum(p[2] for p in pairs)))
    for i, j, a in sorted(pairs, key=lambda p: -p[2])[:show]:
        pi, pj = me.polygons[i], me.polygons[j]
        print("  %6.0f cm2  %s/%s  isl %.1f/%.1f m2  at %s  n %s" % (
            a * 1e4, mats[pi.material_index], mats[pj.material_index], sizes[isl[i]], sizes[isl[j]],
            tuple(round(c, 2) for c in (obj.matrix_world @ pi.center)), tuple(round(c, 2) for c in pi.normal)))
    return pairs


def _zf_push(obj, pairs, push):
    me = obj.data
    isl, sizes = _zf_islands(me)
    pushed = {}
    for i, j, a in pairs:
        pi, pj = me.polygons[i], me.polygons[j]
        if isl[i] != isl[j]:
            k = i if sizes[isl[i]] < sizes[isl[j]] else j
        else:
            k = i if pi.area < pj.area else j
        o = j if k == i else i
        n = me.polygons[k].normal
        gap = n.dot(me.polygons[k].center) - n.dot(me.polygons[o].center)
        sgn = -1.0 if gap < -ZF_PLANE_TOL else 1.0     # behind the other face: move it further back
        pushed[k] = tuple(round(c * sgn, 3) for c in n)
    moves = {}
    for k, n in pushed.items():
        for vi in me.polygons[k].vertices:
            moves.setdefault(vi, set()).add(n)
    for vi, ns in moves.items():
        off = Vector((0, 0, 0))
        for n in ns:
            off += Vector(n).normalized() * push
        me.vertices[vi].co += off
    me.update()
    return len(pushed), len(moves)


def zfight_fix(obj, push=ZF_PUSH, skip_mats=(), passes=4, tol=ZF_NEAR_TOL):
    """Push the smaller part of every fighting pair; repeat for stacks (trim on trim on wall).
    Pairs 2-5.5 mm apart: the smaller part moves away from the other (front stays front)."""
    pairs = zfight_pairs(obj, plane_tol=tol, skip_mats=skip_mats)
    zfight_report(obj, pairs)
    found, left = len(pairs), pairs
    for k in range(passes):
        if not left:
            break
        nf, nv = _zf_push(obj, left, push)
        print("z-fight pass %d: %d pairs, %d faces pushed %.0f mm, %d vertices moved" % (k + 1, len(left), nf, push * 1000, nv))
        left = zfight_pairs(obj, plane_tol=tol, skip_mats=skip_mats)
    print("z-fight fix: %d pairs found, %d left" % (found, len(left)))
    if left:
        zfight_report(obj, left)
    return found, len(left)
