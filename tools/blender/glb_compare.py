"""
glb_compare.py - parse one GLB, or compare two, outside Blender (plain Python + numpy).

    python tools/blender/glb_compare.py <new.glb>                 summary
    python tools/blender/glb_compare.py <new.glb> <old.glb>       summary + what differs

Summary: nodes (name, parent, translation), triangles per mesh node, materials, images, skins,
animation clips (name, duration, channels). Compare: for every mesh / clip present in both files
the largest absolute difference of each vertex attribute, of the indices and of the animation
samplers; skins' inverse bind matrices; meshes / clips that exist in only one file.
Written for "Street traffic, round 2", stage B (the woman kit's new `Sit` must leave everything
else as it was; vehicles.glb node / wheel-pivot check).
"""
import json
import struct
import sys

import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Glb:
    def __init__(self, path):
        raw = open(path, "rb").read()
        self.size = len(raw)
        assert raw[:4] == b"glTF"
        n = struct.unpack_from("<I", raw, 12)[0]
        self.j = json.loads(raw[20:20 + n])
        o = 20 + n
        self.bin = raw[o + 8:o + 8 + struct.unpack_from("<I", raw, o)[0]] if o < len(raw) else b""

    def acc(self, i):
        a = self.j["accessors"][i]
        bv = self.j["bufferViews"][a["bufferView"]]
        dt = np.dtype(CT[a["componentType"]])
        nc = NC[a["type"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride", 0)
        if stride and stride != dt.itemsize * nc:
            rows = [np.frombuffer(self.bin, dt, nc, off + k * stride) for k in range(a["count"])]
            return np.array(rows)
        return np.frombuffer(self.bin, dt, a["count"] * nc, off).reshape(a["count"], nc)

    def parents(self):
        par = {}
        for i, n in enumerate(self.j.get("nodes", [])):
            for c in n.get("children", []):
                par[c] = i
        return par

    def mesh_nodes(self):
        return {n["name"]: n for n in self.j.get("nodes", []) if "mesh" in n}

    def tris(self, node):
        m = self.j["meshes"][node["mesh"]]
        return sum(self.j["accessors"][p["indices"]]["count"] // 3 for p in m["primitives"])

    def mesh_data(self, node):
        m = self.j["meshes"][node["mesh"]]
        out = {}
        for k, p in enumerate(m["primitives"]):
            mat = self.j["materials"][p["material"]]["name"] if "material" in p else "-"
            out[(k, mat, "indices")] = self.acc(p["indices"])
            for an, ai in p["attributes"].items():
                out[(k, mat, an)] = self.acc(ai)
        return out

    def clips(self):
        out = {}
        for a in self.j.get("animations", []):
            d = {}
            dur = 0.0
            for ch in a["channels"]:
                s = a["samplers"][ch["sampler"]]
                t = self.acc(s["input"])
                dur = max(dur, float(t.max()))
                node = self.j["nodes"][ch["target"]["node"]]["name"]
                d[(node, ch["target"]["path"])] = (t, self.acc(s["output"]))
            out[a["name"]] = (dur, d)
        return out

    def summary(self):
        j = self.j
        par = self.parents()
        print("size %d bytes; nodes %d, meshes %d, materials %d, images %d, textures %d, skins %d, animations %d"
              % (self.size, len(j.get("nodes", [])), len(j.get("meshes", [])), len(j.get("materials", [])),
                 len(j.get("images", [])), len(j.get("textures", [])), len(j.get("skins", [])), len(j.get("animations", []))))
        print("materials:", [(m["name"], "double" if m.get("doubleSided") else "single", m.get("alphaMode", "OPAQUE"))
                             for m in j.get("materials", [])])
        print("images:", [i.get("name") or i.get("uri") for i in j.get("images", [])])
        total = 0
        for i, n in enumerate(j.get("nodes", [])):
            if "mesh" not in n:
                continue
            m = j["meshes"][n["mesh"]]
            attrs = sorted(m["primitives"][0]["attributes"])
            t = self.tris(n)
            total += t
            print("  mesh node %-26s parent %-16s translation %-26s tris %6d prims %d %s%s"
                  % (n["name"], j["nodes"][par[i]]["name"] if i in par else "-",
                     str([round(v, 4) for v in n.get("translation", [0, 0, 0])]), t, len(m["primitives"]), attrs,
                     " skin" if "skin" in n else ""))
        print("  triangles in all mesh nodes:", total)
        for s in j.get("skins", []):
            print("  skin", s.get("name"), "joints", len(s["joints"]))
        for name, (dur, d) in self.clips().items():
            print("  clip %-14s %.3f s, %d channels" % (name, dur, len(d)))


def compare(new, old):
    a, b = new.mesh_nodes(), old.mesh_nodes()
    print("meshes only in new:", sorted(set(a) - set(b)), "| only in old:", sorted(set(b) - set(a)))
    worst = 0.0
    for name in sorted(set(a) & set(b)):
        da, db = new.mesh_data(a[name]), old.mesh_data(b[name])
        diffs = {}
        for k in sorted(set(da) | set(db), key=str):
            if k not in da or k not in db:
                diffs[k] = "missing in " + ("new" if k not in da else "old")
            elif da[k].shape != db[k].shape:
                diffs[k] = "shape %s vs %s" % (da[k].shape, db[k].shape)
            else:
                d = float(np.abs(da[k].astype(np.float64) - db[k].astype(np.float64)).max()) if da[k].size else 0.0
                worst = max(worst, d)
                if d > 0:
                    diffs[k] = "max diff %.3g" % d
        print("  mesh %-16s tris %d / %d: %s" % (name, new.tris(a[name]), old.tris(b[name]), diffs or "IDENTICAL (every attribute and the indices)"))
    for i, (sa, sb) in enumerate(zip(new.j.get("skins", []), old.j.get("skins", []))):
        ja = [new.j["nodes"][k]["name"] for k in sa["joints"]]
        jb = [old.j["nodes"][k]["name"] for k in sb["joints"]]
        d = float(np.abs(new.acc(sa["inverseBindMatrices"]) - old.acc(sb["inverseBindMatrices"])).max()) if ja == jb else float("nan")
        print("  skin %d: joints %s, inverse bind max diff %.3g" % (i, "same names and order" if ja == jb else "DIFFER", d))
    na = {n["name"]: n for n in new.j["nodes"]}
    nb = {n["name"]: n for n in old.j["nodes"]}
    dn = 0.0
    for k in set(na) & set(nb):
        for key, dflt in (("translation", [0, 0, 0]), ("rotation", [0, 0, 0, 1]), ("scale", [1, 1, 1])):
            dn = max(dn, float(np.abs(np.array(na[k].get(key, dflt)) - np.array(nb[k].get(key, dflt))).max()))
    print("  nodes only in new:", sorted(set(na) - set(nb)), "| only in old:", sorted(set(nb) - set(na)),
          "| rest transforms max diff %.3g" % dn)
    ca, cb = new.clips(), old.clips()
    print("clips only in new:", sorted(set(ca) - set(cb)), "| only in old:", sorted(set(cb) - set(ca)))
    for name in sorted(set(ca) & set(cb)):
        (du, x), (dv, y) = ca[name], cb[name]
        d = 0.0
        note = ""
        if set(x) != set(y):
            note = " channels differ: %d vs %d" % (len(x), len(y))
        for k in set(x) & set(y):
            if x[k][0].shape != y[k][0].shape or x[k][1].shape != y[k][1].shape:
                note = " key counts differ"
                continue
            d = max(d, float(np.abs(x[k][0] - y[k][0]).max()), float(np.abs(x[k][1] - y[k][1]).max()))
        print("  clip %-12s %.3f s / %.3f s, %d channels: %s%s" % (name, du, dv, len(x), "IDENTICAL" if d == 0 and not note else "max diff %.3g" % d, note))
    return worst


if __name__ == "__main__":
    g = Glb(sys.argv[1])
    g.summary()
    if len(sys.argv) > 2:
        print("--- compared with", sys.argv[2])
        compare(g, Glb(sys.argv[2]))
