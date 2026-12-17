"""Identity check of P14 session 1 (outside Blender): the installed kits / atlases against the safety copies."""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_compare as gc
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); S = os.path.join(R, "assets", "models", "source"); T = "-before-p14s1-20261216"
for kit in ("man", "woman", "boy"):
    n, o = gc.Glb(os.path.join(R, "assets", "models", "extras-%s.glb" % kit)), gc.Glb(os.path.join(S, "extras-%s%s.glb" % (kit, T)))
    nn, on = n.mesh_nodes(), o.mesh_nodes()
    assert list(nn) == list(on)
    ch = []
    for k in on:
        a, b = n.mesh_data(nn[k]), o.mesh_data(on[k])
        if set(a) != set(b) or any(not np.array_equal(a[q], b[q]) for q in b):
            ch.append("%s %d->%d" % (k, o.tris(on[k]), n.tris(nn[k])))
    nc, oc = n.clips(), o.clips()
    clips = list(nc) == list(oc) and all(set(nc[c][1]) == set(oc[c][1]) and all(np.array_equal(x, y) for q in oc[c][1] for x, y in zip(nc[c][1][q], oc[c][1][q])) for c in oc)
    sn, so = n.j["skins"][0], o.j["skins"][0]
    nm = lambda g, s: [g.j["nodes"][i] for i in s["joints"]]
    rest = all(a.get(q) == b.get(q) for a, b in zip(nm(n, sn), nm(o, so)) for q in ("name", "translation", "rotation", "scale"))
    ib = np.array_equal(n.acc(sn["inverseBindMatrices"]), o.acc(so["inverseBindMatrices"]))
    print(kit, n.size, "B (was %d); meshes %d, changed:" % (o.size, len(on)), ch, "| clips identical", clips, "| joints + rest", rest, "| inverse binds", ib)
for g in ("man", "wc"):
    a, b = (np.asarray(Image.open(p).convert("RGB")).astype(int) for p in (os.path.join(R, "assets", "textures", "extras-atlas-%s.jpg" % g), os.path.join(S, "extras-atlas-%s%s.jpg" % (g, T))))
    d = np.abs(a - b).max(2)
    print("atlas", g, "512 px blocks with any change (col, row: max):", {(c, r): int(d[r * 512:r * 512 + 512, c * 512:c * 512 + 512].max()) for r in range(4) for c in range(4) if d[r * 512:r * 512 + 512, c * 512:c * 512 + 512].any()})
