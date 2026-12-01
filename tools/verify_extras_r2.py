"""
Street crowd round 2: compare the extras kits with their safety copies.

    python tools/verify_extras_r2.py [new_dir]

new_dir = folder holding extras-{man,woman,boy}.glb + extras-atlas.jpg to test (default: the live
assets/ paths). The references are assets/models/source/extras-*-before-r2.glb / -atlas-before-r2.jpg.

For every mesh of the old GLB: vertex count, POSITION, NORMAL, TEXCOORD_0, JOINTS_0, WEIGHTS_0 and
the indices must be identical in the new one (max abs difference printed). For every old clip:
same channels, key times and values (max abs difference). Joints: same names in the same order.
Then lists the new GLB's meshes (triangles, vertices, attributes) and clips (duration), and the
atlas difference per 512 px block (mean / max of |new - old| over RGB, 0..255).
"""
import json, struct, sys, os
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
BLOCKS = {(0, 0): "skin_man", (1, 0): "skin_woman", (2, 0): "skin_boy", (3, 0): "props",
          (0, 1): "sweeper", (1, 1): "derby", (2, 1): "cap", (3, 1): "delivery",
          (0, 2): "knickers", (1, 2): "basket", (2, 2): "shirtwaist", (3, 2): "shoeshine",
          (0, 3): "motorist", (1, 3): "boater", (2, 3): "boyprops", (3, 3): "(spare/girl)"}


class Glb:
    def __init__(self, path):
        d = open(path, "rb").read()
        assert d[:4] == b"glTF"
        n = struct.unpack_from("<I", d, 12)[0]
        self.j = json.loads(d[20:20 + n])
        self.bin = d[20 + n + 8:]
        self.size = len(d)

    def acc(self, i):
        a = self.j["accessors"][i]
        bv = self.j["bufferViews"][a["bufferView"]]
        dt = np.dtype(CT[a["componentType"]]); nc = NC[a["type"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        st = bv.get("byteStride")
        if st and st != dt.itemsize * nc:
            raw = np.frombuffer(self.bin, np.uint8, st * a["count"], off).reshape(a["count"], st)[:, :dt.itemsize * nc]
            return np.ascontiguousarray(raw).view(dt).reshape(a["count"], nc)
        return np.frombuffer(self.bin, dt, a["count"] * nc, off).reshape(a["count"], nc)

    def meshes(self):
        out = {}
        for m in self.j["meshes"]:
            p = m["primitives"][0]
            assert len(m["primitives"]) == 1
            d = {k: self.acc(v) for k, v in p["attributes"].items()}
            d["indices"] = self.acc(p["indices"])
            d["_material"] = self.j["materials"][p["material"]]["name"] if "material" in p else None
            out[m["name"]] = d
        return out

    def joints(self):
        sk = self.j["skins"][0]
        return [self.j["nodes"][i]["name"] for i in sk["joints"]]

    def clips(self):
        out = {}
        for a in self.j.get("animations", []):
            ch = {}
            for c in a["channels"]:
                s = a["samplers"][c["sampler"]]
                key = (self.j["nodes"][c["target"]["node"]]["name"], c["target"]["path"])
                ch[key] = (self.acc(s["input"]), self.acc(s["output"]))
            out[a["name"]] = ch
        return out


def cmp_kit(kit, new_dir):
    old = Glb(os.path.join(ROOT, "assets", "models", "source", f"extras-{kit}-before-r2.glb"))
    newp = os.path.join(new_dir, f"extras-{kit}.glb") if new_dir else os.path.join(ROOT, "assets", "models", f"extras-{kit}.glb")
    new = Glb(newp)
    ok = True
    print(f"== {kit}: {newp}  {new.size} B ({new.size / 1048576:.2f} MB; before {old.size} B)")
    print("   images", len(new.j.get("images", [])), "| materials", [m["name"] for m in new.j["materials"]],
          "| joints", len(new.joints()), "same as before:", new.joints() == old.joints())
    ok &= new.joints() == old.joints() and not new.j.get("images")
    mo, mn = old.meshes(), new.meshes()
    for name, a in mo.items():
        b = mn.get(name)
        if b is None:
            print("   MISSING mesh", name); ok = False; continue
        res = []
        for k in ("POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0", "indices"):
            if a[k].shape != b[k].shape:
                res.append(f"{k} SHAPE {a[k].shape}->{b[k].shape}"); ok = False
            else:
                d = float(np.abs(a[k].astype(np.float64) - b[k].astype(np.float64)).max())
                res.append(f"{k} {d:g}")
                ok &= d == 0.0
        print(f"   old mesh {name}: verts {len(a['POSITION'])} | max diff " + ", ".join(res))
    co, cn = old.clips(), new.clips()
    for name, a in co.items():
        b = cn.get(name)
        if b is None:
            print("   MISSING clip", name); ok = False; continue
        dmax = 0.0; bad = 0
        if set(a) != set(b):
            bad += len(set(a) ^ set(b))
        for key in set(a) & set(b):
            (ta, va), (tb, vb) = a[key], b[key]
            if ta.shape != tb.shape or va.shape != vb.shape:
                bad += 1; continue
            dmax = max(dmax, float(np.abs(ta - tb).max()), float(np.abs(va - vb).max()))
        ok &= bad == 0 and dmax <= 1e-6
        print(f"   old clip {name}: channels {len(a)} | differing channel layouts {bad} | max key diff {dmax:.2e}")
    print("   meshes now:")
    tot = 0
    for name, b in mn.items():
        tri = len(b["indices"]) // 3
        tot += tri
        w = b["WEIGHTS_0"].astype(np.float64)
        if b["WEIGHTS_0"].dtype != np.float32:
            w = w / np.iinfo(b["WEIGHTS_0"].dtype).max
        extra = [k for k in b if k not in ("POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0", "indices", "_material")]
        uv = b["TEXCOORD_0"]
        blocks = sorted({BLOCKS[(int(u), int(v))] for u, v in np.unique(np.floor(np.clip(uv, 0, 0.9999) * 4), axis=0)})
        tint = b.get("_TINT")
        ts = "none" if tint is None else f"{int((tint > 0.5).sum())} of {len(tint)} verts = 1 (values {sorted(set(np.round(tint.ravel(), 3).tolist()))[:4]})"
        print(f"     {name:14s} {tri:5d} tris {len(b['POSITION']):5d} verts | material {b['_material']} | weights sum "
              f"{w.sum(1).min():.4f}..{w.sum(1).max():.4f} | extra attrs {extra} | _TINT {ts} | blocks {blocks}"
              f" | {'NEW' if name not in mo else 'old'}")
        if not name.endswith("_lo") and name + "_lo" not in mn:
            print("       (no _lo)"); ok = False
        if name.endswith("_lo") and tri > 1400:
            ok = False
    print("   clips now:", ", ".join(f"{n} {max(float(t.max()) for t, _v in c.values()):.3f} s{'' if n in co else ' (NEW)'}"
                                     for n, c in cn.items()))
    for name, c in cn.items():
        seam = max(float(np.abs(v[0] - v[-1]).max()) for _t, v in c.values())
        tr = [k for k in c if k[1] == "translation" and k[0] == "root"]
        rootmove = max((float(np.ptp(c[k][1], axis=0).max()) for k in tr), default=0.0)
        if name not in co:
            print(f"     new clip {name}: first key vs last key max diff {seam:.2e}; root translation range {rootmove:.2e} m")
    return ok


def cmp_atlas(new_dir):
    from PIL import Image
    a = np.asarray(Image.open(os.path.join(ROOT, "assets", "models", "source", "extras-atlas-before-r2.jpg")).convert("RGB"), np.int16)
    p = os.path.join(new_dir, "extras-atlas.jpg") if new_dir else os.path.join(ROOT, "assets", "textures", "extras-atlas.jpg")
    b = np.asarray(Image.open(p).convert("RGB"), np.int16)
    print(f"== atlas: {p}  {os.path.getsize(p)} B, {b.shape[1]} x {b.shape[0]}")
    d = np.abs(a - b)
    changed = []
    for (c, r), name in sorted(BLOCKS.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        blk = d[r * 512:(r + 1) * 512, c * 512:(c + 1) * 512]
        flag = "CHANGED" if blk.mean() > 0.5 else "same"
        if blk.mean() > 0.5:
            changed.append(name)
        print(f"   block ({c},{r}) {name:13s} mean {blk.mean():.3f} max {int(blk.max()):3d}  {flag}")
    print("   changed blocks:", changed)
    return changed


if __name__ == "__main__":
    nd = sys.argv[1] if len(sys.argv) > 1 else None
    res = {}
    for kit in ("man", "woman", "boy"):
        p = os.path.join(nd, f"extras-{kit}.glb") if nd else os.path.join(ROOT, "assets", "models", f"extras-{kit}.glb")
        if os.path.exists(p):
            res[kit] = cmp_kit(kit, nd)
    ch = cmp_atlas(nd)
    print("RESULT", {k: ("PASS" if v else "FAIL") for k, v in res.items()}, "| atlas blocks changed:", ch)
