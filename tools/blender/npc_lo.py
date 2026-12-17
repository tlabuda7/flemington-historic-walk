"""
P14 session 1 (PLAN.md P14.2 S1): far versions `<Name>_lo` (<= 1,500 triangles) of the five talking townspeople.

1. In Blender (any file open; works in a temporary collection and removes it again):
       exec(open(r"<project>/tools/blender/npc_lo.py").read()); run()
   Reads assets/models/npc-<x>.glb directly (no importer), drops what cannot be seen from outside and tiny
   buttons, decimates head / hands / rest to their own budgets (UVs and weights carried along) and writes
   <temp>/npc-lo-work/<x>.npz.
2. Outside Blender:
       python tools/blender/npc_lo.py
   appends the mesh to a copy of the GLB: assets/models/source/npc-<x>-lo-candidate.glb (same skin, material,
   texture; every old byte of the binary chunk kept) and checks that everything else is identical.
Run 1 again only from the live GLBs WITHOUT `_lo` (afterwards: the *-before-p14s1-20261216.glb copies).
"""
import os, sys, math, tempfile
import numpy as np

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
SRC = os.path.join(ROOT, "assets", "models", "source")
WORK = os.path.join(tempfile.gettempdir(), "npc-lo-work")
NPCS = ("pickell", "rittenhouse", "shopper", "grocer-boy", "williamson")
# fix round 1b: trouser legs rebuilt from chosen rings of the near leg (16 sides x 19 rings, hem = 0): collapsing
# had flattened the full inner thighs, so the legs parted too high
LEG_RINGS = {"pickell": (1, 4, 8, 10, 12, 14, 18), "rittenhouse": (1, 4, 8, 10, 12, 14, 18)}
LEG_SIDES = 8
ARMS = ("williamson",)                 # elbow rings, all finger faces and both trouser legs level: better on him, worse on the others
TAG = "-before-p14s1-20261216"
BUDGET = dict(head=440, hands=120, rest=930)
LAYER = 0.0035                         # metres a far part stands clear of each part below it (flaps, sash, hat band)
KEEP = 36                              # pieces with at most this many triangles (flaps, lapels, ties) keep them all
if os.path.join(ROOT, "tools", "blender") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools", "blender"))


def source(x):
    p = os.path.join(SRC, "npc-%s%s.glb" % (x, TAG))
    return p if os.path.exists(p) else os.path.join(ROOT, "assets", "models", "npc-%s.glb" % x)


def leg_tube(VP, F, rings, seam):
    """Every other side and the chosen rings of one near trouser leg -> near vertex ids (rings, sides), quads -> triangles."""
    edge, adj = {}, {}
    for t in F:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            a, b = int(t[a]), int(t[b])
            edge[(min(a, b), max(a, b))] = edge.get((min(a, b), max(a, b)), 0) + 1
            adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    ring = {v for e, c in edge.items() if c == 1 for v in e if VP[v][1] < 0.3}
    seen, R = set(ring), []
    while ring:
        R.append(ring); ring = {b for a in ring for b in adj[a]} - seen; seen |= ring
    assert [len(q) for q in R] == [16] * 19, [len(q) for q in R]

    def walk(q, start, second):
        out = [start, second]
        while len(out) < 16:
            out.append(next(b for b in adj[out[-1]] if b in q and b not in out))
        return out
    s0 = min(R[0], key=lambda v: VP[v][2])
    loops = [walk(R[0], s0, next(b for b in adj[s0] if b in R[0]))]
    quad = lambda a, b: {tuple(sorted(int(v) for v in t)) for t in F if a in t and b in t}
    for q in R[1:]:                                        # the vertex straight above: the shortest rise in this grid
        prev = loops[-1]
        up = [[b for b in adj[a] if b in q] for a in prev]
        best = None
        for st in up[0]:
            for nx in [b for b in adj[st] if b in q]:
                w = walk(q, st, nx)
                if all(w[k] in up[k] for k in range(16)):
                    L = sum(np.linalg.norm(VP[w[k]] - VP[prev[k]]) for k in range(16))
                    best = (L, w) if best is None or L < best[0] else best
        loops.append(best[1])
    g = np.array([loops[k] for k in rings])
    g = g[:, max((0, 1), key=lambda o: sum(int(v) in seam for v in g[:, o::2].ravel()))::16 // LEG_SIDES]       # the sides with the texture seams
    tri = []
    for i in range(len(g) - 1):
        for k in range(LEG_SIDES):
            a, b, c, d = g[i, k], g[i, (k + 1) % LEG_SIDES], g[i + 1, (k + 1) % LEG_SIDES], g[i + 1, k]
            tri += [(a, b, c), (a, c, d)]
    tri = np.array(tri)
    co = VP.copy()
    for q in g:                                            # 8 sides hold 92 % of the area of 16: widen to match
        m = VP[q].mean(0); co[q] = m + (VP[q] - m) * 1.015
    n = np.cross(VP[tri[:, 1]] - VP[tri[:, 0]], VP[tri[:, 2]] - VP[tri[:, 0]]); n0 = np.cross(VP[F[:, 1]] - VP[F[:, 0]], VP[F[:, 2]] - VP[F[:, 0]])
    c = VP[F.ravel()].mean(0)
    side = lambda t, nn: np.sign((((VP[t].mean(1) - c) * nn)[:, [0, 2]]).sum())
    return (tri if side(tri, n) == side(F, n0) else tri[:, ::-1]), co


def make(x):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    import glb_compare as gc
    g = gc.Glb(source(x))
    name, node = next((k, v) for k, v in g.mesh_nodes().items() if not k.endswith("_lo"))
    d = {k[2]: v for k, v in g.mesh_data(node).items()}
    P, UV, J, W = d["POSITION"].astype(float), d["TEXCOORD_0"].astype(float), d["JOINTS_0"].astype(int), d["WEIGHTS_0"].astype(float)
    I = d["indices"].reshape(-1, 3).astype(int)
    jn = [g.j["nodes"][k]["name"] for k in g.j["skins"][0]["joints"]]
    DW = np.zeros((len(P), len(jn)))
    for k in range(4):
        np.add.at(DW, (np.arange(len(P)), J[:, k]), W[:, k])
    key = np.round(np.concatenate([P * 1e5, DW * 1e3], 1)).astype(np.int64)      # weld only what moves together
    _u, first, w = np.unique(key, axis=0, return_index=True, return_inverse=True)
    w = w.ravel(); T = w[I]; VP, VW = P[first], DW[first]
    ok = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])
    T, LI = T[ok], I[ok]
    # islands
    par = np.arange(len(VP))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for t in T:
        a = f(t[0]); par[f(t[1])] = a; par[f(t[2])] = a
    isl = np.array([f(t[0]) for t in T])
    # what can be seen from outside (rest pose, both sides of every face)
    bvh = BVHTree.FromPolygons([tuple(p) for p in VP], [tuple(int(v) for v in t) for t in T])
    n = 96
    k = np.arange(n) + 0.5
    ph, th = np.arccos(1 - 2 * k / n), math.pi * (1 + 5 ** 0.5) * k
    dirs = [Vector(v) for v in np.stack([np.cos(th) * np.sin(ph), np.cos(ph), np.sin(th) * np.sin(ph)], 1)]
    seen = np.zeros(len(T), bool)
    for i, t in enumerate(T):
        c = Vector(VP[t].mean(0))
        seen[i] = any(bvh.ray_cast(c + v * 4e-4, v, 3.0)[0] is None for v in dirs)
    legs = [i for i, b in enumerate(jn) if any(q in b.lower() for q in ("thigh", "calf"))]
    seen |= VW[T].mean(1)[:, legs].sum(1) > 0.4                  # the thighs touch in the rest pose but part in the clips
    fing = [i for i, b in enumerate(jn) if any(q in b.lower() for q in ("hand", "thumb", "index", "middle", "ring", "pinky"))]
    if x in ARMS:
        seen |= VW[T].mean(1)[:, fing].sum(1) > 0.8                  # fingers close and open too
    legisl = {u for u in np.unique(isl) if VW[T[isl == u].ravel()][:, legs].sum(1).mean() > 0.5} if x in ARMS or x in LEG_RINGS else set()
    up, dn = [i for i, b in enumerate(jn) if "upperarm" in b.lower()], [i for i, b in enumerate(jn) if "lowerarm" in b.lower()]
    elbow = np.minimum(VW[:, up].sum(1), VW[:, dn].sum(1)) > (0.12 if x in ARMS or x in LEG_RINGS else 9)       # keep the rings there: the arms bend
    # which piece lies on which: depth 0 = lowest
    fnm = np.cross(VP[T[:, 1]] - VP[T[:, 0]], VP[T[:, 2]] - VP[T[:, 0]]); fnm /= np.maximum(1e-12, np.linalg.norm(fnm, axis=1, keepdims=True))
    over = {}
    for i in np.nonzero(seen)[0]:
        c, nn = Vector(VP[T[i]].mean(0)), Vector(fnm[i])
        o = c - nn * 3e-4
        for _ in range(4):
            hit = bvh.ray_cast(o, -nn, 0.014)
            if hit[0] is None:
                break
            if isl[hit[2]] != isl[i] and seen[hit[2]] and not (isl[hit[2]] in legisl and isl[i] in legisl):
                over.setdefault(isl[i], []).append(isl[hit[2]]); break
            o = hit[0] - nn * 3e-4
    depth = {u: 0 for u in np.unique(isl)}
    edges = []
    for u, L in over.items():
        q, c = np.unique(L, return_counts=True)
        edges += [(u, b) for b, k2 in zip(q, c) if k2 > 0.30 * (isl[seen] == u).sum()]
    for _ in range(3):
        for a, b in edges:
            if (b, a) not in edges:
                depth[a] = min(3, max(depth[a], depth[b] + 1))
    # texture charts (pieces of the atlas): no far triangle may reach from one into another
    uvk = np.round(np.concatenate([P * 1e5, UV * 65536], 1)).astype(np.int64)
    _c, cw = np.unique(uvk, axis=0, return_inverse=True); cw = cw.ravel()
    par = np.arange(cw.max() + 1)
    for t in cw[LI]:
        a = f(t[0]); par[f(t[1])] = a; par[f(t[2])] = a
    chart = np.array([f(t[0]) for t in cw[LI]])
    headj = jn.index(next(b for b in jn if b.lower() == "head"))
    groups = {"head": [], "hands": [], "rest": []}
    for u in np.unique(isl):
        fs = np.nonzero(isl == u)[0]
        q = VP[T[fs].ravel()]
        size = (q.max(0) - q.min(0))
        hidden = int((~seen[fs]).sum())
        if size.max() < 0.026 and len(fs) <= 40 and VW[T[fs].ravel()][:, headj].mean() < 0.5:
            continue                                              # a button
        fs = fs[seen[fs]]
        if not len(fs):
            continue
        mw = VW[T[fs].ravel()].mean(0)
        hand = sum(mw[i] for i, b in enumerate(jn) if any(s in b.lower() for s in ("hand", "thumb", "index", "middle", "ring", "pinky")))
        grp = "head" if mw[headj] > 0.45 else "hands" if hand > 0.8 and size.max() < 0.28 and len(fs) > 200 else "rest"
        groups[grp].append(fs)
    tubes = None
    if x in LEG_RINGS:
        L = [u for u in legisl if (isl == u).sum() == 576]
        assert len(L) == 2
        cs = {}
        for t, c in zip(T, chart):
            for v in t:
                cs.setdefault(int(v), set()).add(c)
        seam = {v for v, c in cs.items() if len(c) > 1}
        tubes = [leg_tube(VP, T[isl == u], LEG_RINGS[x], seam) + (u,) for u in L]
        groups["rest"] = [q for q in groups["rest"] if isl[q[0]] not in L]
        groups["legs"] = [np.nonzero(np.isin(isl, L))[0]]
    out = dict(pos=[], nrm=[], uv=[], jo=[], we=[], idx=[]); base = 0; rep = {}
    col = bpy.context.scene.collection
    for grp, L in groups.items():
        fs = np.concatenate(L)
        used, inv = np.unique(T[fs].ravel(), return_inverse=True)
        me = bpy.data.meshes.new("NL_" + grp)
        me.from_pydata([tuple(p) for p in VP[used]], [], [tuple(int(v) for v in t) for t in inv.reshape(-1, 3)])
        lay = me.uv_layers.new(name="UVMap")
        assert len(me.polygons) == len(fs)
        lay.data.foreach_set("uv", UV[LI[fs].ravel()].ravel())
        ob = bpy.data.objects.new("NL_" + grp, me); col.objects.link(ob)
        for b in range(len(jn)):
            m = np.nonzero(VW[used][:, b] > 0)[0]
            vg = ob.vertex_groups.new(name=str(b))
            for v in m:
                vg.add([int(v)], float(VW[used][v, b]), "REPLACE")
        nleg = sum(len(t[0]) for t in tubes) if tubes else 0
        target = nleg if grp == "legs" else BUDGET[grp] - (nleg if grp == "rest" else 0)
        vd = ob.vertex_groups.new(name="depth"); vk = ob.vertex_groups.new(name="dec"); vs = ob.vertex_groups.new(name="isl")
        uis = list(np.unique(isl[fs]))
        small = {u for u in np.unique(isl[fs]) if (isl[fs] == u).sum() <= KEEP} if grp == "rest" else set()
        vi_isl = {}
        for t, u in zip(inv.reshape(-1, 3), isl[fs]):
            for v in t:
                vi_isl[int(v)] = u
        for v, u in vi_isl.items():
            vd.add([v], depth[u] / 4.0, "REPLACE"); vs.add([v], (uis.index(u) + 1) / (len(uis) + 1), "REPLACE"); vk.add([v], 0.0 if u in small else 0.35 if elbow[used[v]] else 1.0, "REPLACE")
        ratio = min(1.0, target / len(fs))
        for _ in range(12):
            m = ob.modifiers.new("D", "DECIMATE"); m.ratio = ratio; m.use_collapse_triangulate = True
            if small:
                m.vertex_group = "dec"; m.vertex_group_factor = 1.0
            ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            em = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=bpy.context.evaluated_depsgraph_get())
            ob.modifiers.clear()
            if len(em.polygons) <= target:
                break
            ratio *= target / len(em.polygons) * 0.995
            bpy.data.meshes.remove(em)
        if grp == "legs":
            bpy.data.meshes.remove(em); em = bpy.data.meshes.new("NL_tube")
            ft = np.concatenate([t[0] for t in tubes]); lid, li = np.unique(ft, return_inverse=True)
            pos = np.array(VP)
            for t, c, _u in tubes:
                q = np.unique(t); pos[q] = c[q]
            em.from_pydata([tuple(p) for p in pos[lid]], [], [tuple(int(v) for v in t) for t in li.reshape(-1, 3)])
            em.uv_layers.new(name="UVMap")
        for p in em.polygons:
            p.use_smooth = True
        em.calc_loop_triangles()
        tri = np.array([t.vertices[:] for t in em.loop_triangles]); tl = np.array([t.loops[:] for t in em.loop_triangles])
        co = np.array([v.co[:] for v in em.vertices]); luv = np.array([l.uv[:] for l in em.uv_layers[0].data])
        ww = np.zeros((len(co), len(jn) + 3))
        for v in em.vertices:
            for e in v.groups:
                ww[v.index, e.group] = e.weight
        if grp == "legs":
            of = {int(v): u for t, _c, u in tubes for v in np.unique(t)}
            ww[:, :len(jn)] = VW[lid]; ww[:, len(jn)] = 0
            ww[:, len(jn) + 2] = [(uis.index(of[int(v)]) + 1) / (len(uis) + 1) for v in lid]
        dep = ww[:, len(jn)] * 4.0; vu = np.array(uis)[np.clip(np.round(ww[:, len(jn) + 2] * (len(uis) + 1)).astype(int) - 1, 0, len(uis) - 1)]; ww = ww[:, :len(jn)]
        # normals from the near mesh: its nearest face that looks the same way
        ln = d["NORMAL"].astype(float)
        kd = BVHTree.FromPolygons([tuple(p) for p in VP], [tuple(int(v) for v in T[i]) for i in fs])
        gn = np.zeros_like(co); lf = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
        for k3 in range(3):
            np.add.at(gn, tri[:, k3], lf)
        gn /= np.maximum(1e-12, np.linalg.norm(gn, axis=1, keepdims=True))
        for i, c in enumerate(co):
            best = None
            for loc, _n, fi, dist in kd.find_nearest_range(Vector(c), 0.012):
                q = ln[LI[fs[fi]]].mean(0)
                if isl[fs[fi]] == vu[i] and q @ gn[i] > 0.35 and (best is None or dist < best[0]):
                    best = (dist, q)
            if best is not None:
                v = 0.5 * best[1] / np.linalg.norm(best[1]) + 0.5 * gn[i]
                gn[i] = v / np.linalg.norm(v)
        # UVs read again from the near mesh, each triangle inside ONE chart
        byc = {}

        def chart_bvh(c):
            if c not in byc:
                q = fs[chart[fs] == c]
                byc[c] = (q, BVHTree.FromPolygons([tuple(p) for p in VP], [tuple(int(v) for v in T[i]) for i in q]))
            return byc[c]
        kd2 = kd; nomatch = 0
        for a in range(len(tri)):
            pc = co[tri[a]]; nn = np.cross(pc[1] - pc[0], pc[2] - pc[0]); nn /= max(1e-12, np.linalg.norm(nn))
            score = {}
            for bc in ((1 / 3, 1 / 3, 1 / 3), (0.6, 0.2, 0.2), (0.2, 0.6, 0.2), (0.2, 0.2, 0.6)):
                q = Vector(np.array(bc) @ pc); best = None
                for loc, _n, fi, dist in kd2.find_nearest_range(q, 0.03):
                    if isl[fs[fi]] == vu[tri[a][0]] and fnm[fs[fi]] @ nn > 0.2 and (best is None or dist < best[0]):
                        best = (dist, chart[fs[fi]])
                if best is not None:
                    score[best[1]] = score.get(best[1], 0.0) + (2.0 if bc[0] == bc[1] else 1.0) - 20 * best[0]
            if grp == "legs":                              # a chart that all three (near) corners belong to
                both = set.intersection(*(cs[int(lid[v])] for v in tri[a]))
                if both:
                    score = {c: score.get(c, 0.0) for c in both}
                else:
                    nomatch += 1
            if not score:
                continue
            faces, tr = chart_bvh(max(score, key=score.get))
            for c3 in range(3):
                loc, _n, fi, _d = tr.find_nearest(Vector(pc[c3]))
                A, B, Cc = VP[T[faces[fi]]]; v0, v1, v2 = B - A, Cc - A, np.array(loc) - A
                d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
                den = d00 * d11 - d01 * d01
                if den > 1e-20:
                    b1, b2 = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
                    w3 = np.clip((1 - b1 - b2, b1, b2), 0, 1); w3 /= w3.sum()
                    luv[tl[a, c3]] = w3 @ UV[LI[faces[fi]]]
        if nomatch:
            print("  leg triangles across a texture seam:", nomatch)
        co = co + gn * (dep * LAYER)[:, None]
        # split per (vertex, uv)
        kk = np.concatenate([tri.reshape(-1, 1), np.round(luv[tl.ravel()] * 16384)], 1).astype(np.int64)
        _q, fi, iv = np.unique(kk, axis=0, return_index=True, return_inverse=True)
        vi = tri.ravel()[fi]
        top = np.argsort(-ww, axis=1)[:, :4]; tw = np.take_along_axis(ww, top, 1)
        tw[tw < 0.004] = 0; tw /= tw.sum(1, keepdims=True); top[tw == 0] = 0
        out["pos"].append(co[vi]); out["nrm"].append(gn[vi]); out["uv"].append(np.clip(luv[tl.ravel()][fi], 0, 1))
        out["jo"].append(top[vi]); out["we"].append(tw[vi]); out["idx"].append(iv.ravel() + base); base += len(vi)
        rep[grp] = (len(fs), len(tri))
        bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); bpy.data.meshes.remove(em)
    os.makedirs(WORK, exist_ok=True)
    np.savez(os.path.join(WORK, x + ".npz"), name=name, **{k: np.concatenate(v) for k, v in out.items()})
    print("NPC LO", x, name, "of", len(I), "tris: visible -> far", rep, "total", sum(v[1] for v in rep.values()), "verts", base)


def run(names=NPCS):
    for x in names:
        make(x)


def append(x):
    import glb_compare as gc
    import extras_parts_merge as mg
    z = np.load(os.path.join(WORK, x + ".npz"))
    name = str(z["name"]) + "_lo"
    o = mg.Out(source(x)); j = o.j
    ni = next(i for i, n in enumerate(j["nodes"]) if n.get("name") == name[:-3] and "mesh" in n)
    near = j["meshes"][j["nodes"][ni]["mesh"]]["primitives"][0]
    F = np.float32
    prim = {"attributes": {"POSITION": o.add(z["pos"].astype(F), "VEC3", 34962, minmax=True), "NORMAL": o.add(z["nrm"].astype(F), "VEC3", 34962),
                           "TEXCOORD_0": o.add(z["uv"].astype(F), "VEC2", 34962), "JOINTS_0": o.add(z["jo"].astype(np.uint8), "VEC4", 34962),
                           "WEIGHTS_0": o.add(z["we"].astype(F), "VEC4", 34962)},
            "indices": o.add(z["idx"].astype(np.uint16), "SCALAR", 34963), "material": near["material"]}
    j["meshes"].append({"name": name, "primitives": [prim]})
    j["nodes"].append({"name": name, "mesh": len(j["meshes"]) - 1, "skin": j["nodes"][ni]["skin"]})
    li = len(j["nodes"]) - 1
    par = [n for n in j["nodes"] if ni in n.get("children", [])]
    (par[0]["children"] if par else j["scenes"][j.get("scene", 0)]["nodes"]).append(li)
    path = os.path.join(SRC, "npc-%s-lo-candidate.glb" % x)
    o.write(path)
    # ---- checks against the live file
    live = os.path.join(ROOT, "assets", "models", "npc-%s.glb" % x)
    n, g = gc.Glb(path), gc.Glb(live)
    assert bytes(n.bin[:len(g.bin)]) == bytes(g.bin)
    for key in ("accessors", "bufferViews", "meshes", "materials", "textures", "images", "samplers", "skins", "animations"):
        a, b = n.j.get(key, []), g.j.get(key, [])
        assert a[:len(b)] == b and (key in ("accessors", "bufferViews", "meshes") or len(a) == len(b)), key
    for a, b in zip(n.j["nodes"], g.j["nodes"]):
        assert {k: v for k, v in a.items() if k != "children"} == {k: v for k, v in b.items() if k != "children"}
        assert a.get("children", [])[:len(b.get("children", []))] == b.get("children", [])
    q = n.mesh_data(n.mesh_nodes()[name]); q = {k[2]: v for k, v in q.items()}
    assert abs(q["WEIGHTS_0"].sum(1) - 1).max() < 1e-5 and len(q["indices"]) // 3 <= 1500 and q["indices"].max() < len(q["POSITION"])
    print("%s: %d bytes (live %d); near %s %d tris, far %s %d tris / %d vertices; everything else identical to the live file"
          % (os.path.basename(path), n.size, g.size, name[:-3], n.tris(n.mesh_nodes()[name[:-3]]), name, len(q["indices"]) // 3, len(q["POSITION"])))


if __name__ == "__main__" and "bpy" not in sys.modules:
    for x in NPCS:
        append(x)
