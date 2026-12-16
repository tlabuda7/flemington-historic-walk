"""
People, round 3, stage B: PARTS KITS - merge (plain Python + numpy + Pillow, OUTSIDE Blender).

    python tools/blender/extras_parts_merge.py man [woman] [boy]      build + check the temp files
    python tools/blender/extras_parts_merge.py --install man [...]    copy the checked temp files live

Per kit it takes
  * the kit GLB as it was before stage B (assets/models/source/extras-<kit>-before-faces-20261202.glb,
    = the output of the kit's own bake script),
  * extras-parts-work/<kit>-parts.glb + <kit>-partmap.npz + <kit>-block-*.npy
    (tools/blender/extras_parts.py + extras_parts_bake.py),
and writes extras-parts-work/extras-<kit>.glb:
  * every byte of the old binary chunk is kept and only appended to: the outfit meshes, the skin
    and every clip stay bit-identical (checked below with glb_compare);
  * the parts (heads, hair, hats, moustaches + `_lo`) become new skinned mesh nodes beside the
    outfits (joint indices re-mapped by bone name; inverse bind matrices compared);
  * `body_<outfit>` (+ `_lo`) = the outfit's own vertex buffers with a second index list (the
    triangles that are not head / hair / hat / moustache): no vertex is stored twice;
  * `_SLOT` (float per vertex) on the bodies AND on the old outfit meshes (same accessor);
  * woman / boy: the bones prop_R and prop_L (children of root, at the end of the joint list).
Atlases: assets/textures/extras-atlas-man.jpg (man kit) and extras-atlas-wc.jpg (woman + boy):
today's atlas with the other group's blocks greyed out and the new blocks pasted in, saved with
today's JPEG quantisation tables (unchanged blocks are re-encoded almost without loss).
"""
import json
import os
import shutil
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "assets", "models", "source")
PWORK = os.path.join(SRC, "extras-parts-work")
TAG = "-before-faces-20261202"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_compare  # noqa: E402

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
CTR = {np.dtype(v): k for k, v in CT.items()}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
GROUP = {"man": "man", "woman": "wc", "boy": "wc"}
PROP_BONES = {"woman": ("prop_R", "prop_L"), "boy": ("prop_R", "prop_L")}
KINDS = ("body", "head", "hair", "hat", "moust")
# the woman and boy kits share the faces block (0, 0) of the wc atlas: which 256 px cells are whose
OWN_CELLS = {"woman": {(0, 0): ((0, 0), (1, 0), (1, 1))}, "boy": {(0, 0): ((0, 1),)}}


class Out:
    """The old GLB, appended to."""

    def __init__(self, path):
        g = glb_compare.Glb(path)
        self.g = g
        self.j = g.j
        self.bin = bytearray(g.bin)
        self.old_len = len(g.bin)
        self.seen = {}                # (bytes, type) of what was appended -> accessor (identical arrays are stored once)

    def add(self, arr, type_, target=None, minmax=False):
        arr = np.ascontiguousarray(arr)
        key = (arr.tobytes(), arr.dtype.str, type_, target)
        if key in self.seen:
            return self.seen[key]
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += arr.tobytes()
        bv = {"buffer": 0, "byteOffset": off, "byteLength": arr.nbytes}
        if target:
            bv["target"] = target
        self.j["bufferViews"].append(bv)
        a = {"bufferView": len(self.j["bufferViews"]) - 1, "componentType": CTR[arr.dtype], "count": int(arr.shape[0]), "type": type_}
        if minmax:
            a["min"] = [float(x) for x in arr.reshape(arr.shape[0], -1).min(0)]
            a["max"] = [float(x) for x in arr.reshape(arr.shape[0], -1).max(0)]
        self.j["accessors"].append(a)
        self.seen[key] = len(self.j["accessors"]) - 1
        return self.seen[key]

    def write(self, path):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.j["buffers"][0]["byteLength"] = len(self.bin)
        js = json.dumps(self.j, separators=(",", ":")).encode("utf-8")
        js += b" " * ((4 - len(js) % 4) % 4)
        with open(path, "wb") as f:
            f.write(b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(self.bin)))
            f.write(struct.pack("<I", len(js)) + b"JSON" + js)
            f.write(struct.pack("<I", len(self.bin)) + b"BIN\0" + bytes(self.bin))


def node_index(j, name):
    return next(i for i, n in enumerate(j["nodes"]) if n.get("name") == name)


def world_matrix(j, idx, par):
    def local(n):
        if "matrix" in n:
            return np.array(n["matrix"], float).reshape(4, 4).T
        t = n.get("translation", [0, 0, 0]); q = n.get("rotation", [0, 0, 0, 1]); s = n.get("scale", [1, 1, 1])
        x, y, z, w = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4); M[:3, :3] = R * np.array(s); M[:3, 3] = t
        return M
    M = np.eye(4)
    while idx is not None:
        M = local(j["nodes"][idx]) @ M
        idx = par.get(idx)
    return M


def match_loops(pos, uv, lp, luv):
    """Index of the partmap loop nearest to every GLB vertex (position in metres + UV)."""
    out = np.zeros(len(pos), np.int64)
    worst = 0.0
    A = np.concatenate([lp, luv * 0.5], 1).astype(np.float32)
    B = np.concatenate([pos, uv * 0.5], 1).astype(np.float32)
    for s in range(0, len(B), 512):
        d = ((B[s:s + 512, None, :] - A[None, :, :]) ** 2).sum(2)
        k = d.argmin(1)
        out[s:s + 512] = k
        worst = max(worst, float(np.sqrt(d[np.arange(len(k)), k].max())))
    return out, worst


def merge(kit):
    old_path = os.path.join(SRC, "extras-%s%s.glb" % (kit, TAG))
    o = Out(old_path)
    j = o.j
    g = o.g
    P = glb_compare.Glb(os.path.join(PWORK, kit + "-parts.glb"))
    pm = np.load(os.path.join(PWORK, kit + "-partmap.npz"))
    skin = j["skins"][0]
    jn = [j["nodes"][k]["name"] for k in skin["joints"]]
    ibm_all = g.acc(skin["inverseBindMatrices"]).reshape(-1, 16).astype(np.float32).copy()
    # ---- prop bones (woman, boy): children of root, identity rest pose under root
    par = g.parents()
    added_bones = []
    for b in PROP_BONES.get(kit, ()):
        if b in jn:
            continue
        root = node_index(j, "root")
        j["nodes"].append({"name": b})
        bi = len(j["nodes"]) - 1
        j["nodes"][root].setdefault("children", []).append(bi)
        par[bi] = root
        skin["joints"].append(bi)
        jn.append(b)
        added_bones.append(b)
    if added_bones:
        ibm = ibm_all
        new = [np.linalg.inv(world_matrix(j, node_index(j, b), par)).T.reshape(16) for b in added_bones]
        # relative to the skeleton root node's parent chain the old IBMs use: compare root's own
        rootM = np.linalg.inv(world_matrix(j, node_index(j, "root"), par)).T.reshape(16)
        d = float(np.abs(rootM - ibm[jn.index("root")]).max())
        assert d < 1e-4, "root inverse bind differs from its node matrix by %g" % d
        ibm = np.concatenate([ibm, np.array(new, np.float32)], 0)
        ibm_all = ibm
        skin["inverseBindMatrices"] = o.add(ibm.reshape(-1, 16), "MAT4")
        print("  bones added:", added_bones, "(joints now %d)" % len(jn))
    # ---- parts: joints re-mapped by name
    ps = P.j["skins"][0]
    pjn = [P.j["nodes"][k]["name"] for k in ps["joints"]]
    remap = np.array([jn.index(n) for n in pjn], np.int64)
    d = np.abs(P.acc(ps["inverseBindMatrices"]) - ibm_all[remap]).max()
    assert d < 2e-5, "parts rig differs from the kit rig: inverse bind max diff %g" % d
    outfit_nodes = {n["name"]: n for n in j["nodes"] if "mesh" in n}
    any_node = next(iter(outfit_nodes.values()))
    rig_idx = next(i for i, n in enumerate(j["nodes"]) if node_index(j, any_node["name"]) in n.get("children", []))
    mat = j["meshes"][any_node["mesh"]]["primitives"][0].get("material", 0)
    old_prim = j["meshes"][any_node["mesh"]]["primitives"][0]
    jt = CT[j["accessors"][old_prim["attributes"]["JOINTS_0"]]["componentType"]]
    it = CT[j["accessors"][old_prim["indices"]]["componentType"]]
    report = {}

    def add_node(name, prim):
        j["meshes"].append({"name": name, "primitives": [prim]})
        j["nodes"].append({"name": name, "mesh": len(j["meshes"]) - 1, "skin": 0})
        j["nodes"][rig_idx]["children"].append(len(j["nodes"]) - 1)

    for name, node in sorted(P.mesh_nodes().items()):
        assert name not in outfit_nodes, name
        pr = P.j["meshes"][node["mesh"]]["primitives"]
        assert len(pr) == 1, name
        a = pr[0]["attributes"]
        for need in ("POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0", "_TINT", "_SLOT"):
            assert need in a, "%s has no %s" % (name, need)
        pos = P.acc(a["POSITION"]).astype(np.float32)
        nrm = P.acc(a["NORMAL"]).astype(np.float32)
        uv = P.acc(a["TEXCOORD_0"]).astype(np.float32)
        jo = remap[P.acc(a["JOINTS_0"]).astype(np.int64)]
        we = P.acc(a["WEIGHTS_0"]).astype(np.float32)
        jo[we == 0] = 0
        idx = P.acc(pr[0]["indices"]).reshape(-1)
        assert idx.max() < np.iinfo(it).max
        assert uv.min() >= 0 and uv.max() <= 1, name
        prim = {"attributes": {
            "POSITION": o.add(pos, "VEC3", 34962, minmax=True), "NORMAL": o.add(nrm, "VEC3", 34962),
            "TEXCOORD_0": o.add(uv, "VEC2", 34962), "JOINTS_0": o.add(jo.astype(jt), "VEC4", 34962),
            "WEIGHTS_0": o.add(we, "VEC4", 34962),
            "_TINT": o.add(P.acc(a["_TINT"]).astype(np.float32).reshape(-1), "SCALAR", 34962),
            "_SLOT": o.add(np.round(P.acc(a["_SLOT"])).astype(np.float32).reshape(-1), "SCALAR", 34962)},
            "indices": o.add(idx.astype(it), "SCALAR", 34963), "material": mat}
        add_node(name, prim)
        report[name] = (len(idx) // 3, len(pos))
    # ---- bodies: a second index list over the outfit's own buffers; _SLOT for outfit and body
    for name, node in sorted(outfit_nodes.items()):
        prim = j["meshes"][node["mesh"]]["primitives"][0]
        pos = g.acc(prim["attributes"]["POSITION"]).astype(np.float64)
        uv = g.acc(prim["attributes"]["TEXCOORD_0"]).astype(np.float64)
        lp = pm[name + ".pos"].astype(np.float64)
        lp = np.stack([lp[:, 0], lp[:, 2], -lp[:, 1]], 1)                  # Blender -> glTF axes
        luv = pm[name + ".uv"].astype(np.float64)
        luv = np.stack([luv[:, 0], 1.0 - luv[:, 1]], 1)
        k, worst = match_loops(pos, uv, lp, luv)
        assert worst < 2e-4, "%s: a GLB vertex is %g from every loop of the kit file" % (name, worst)
        kind = pm[name + ".kind"][k]
        slot = pm[name + ".slot"][k].astype(np.float32)
        idx = g.acc(prim["indices"]).reshape(-1, 3)
        tk = kind[idx]
        assert (tk[:, 0] == tk[:, 1]).all() and (tk[:, 0] == tk[:, 2]).all(), name + ": a triangle spans two parts"
        body = idx[tk[:, 0] == 0]
        sa = o.add(slot, "SCALAR", 34962)
        prim["attributes"]["_SLOT"] = sa
        bprim = {"attributes": dict(prim["attributes"]), "indices": o.add(body.astype(it).reshape(-1), "SCALAR", 34963),
                 "material": mat}
        bname = "body_" + name
        add_node(bname, bprim)
        mixed = int((slot[body].max(1) != slot[body].min(1)).sum())
        report[bname] = (len(body), len(np.unique(body)))
        print("  %-22s %5d tris (of %5d), uses %5d of %5d vertices; by kind %s; triangles with two slots %d"
              % (bname, len(body), len(idx), len(np.unique(body)), len(pos),
                 {KINDS[v]: int((tk[:, 0] == v).sum()) for v in range(5) if (tk[:, 0] == v).any()}, mixed))
    tmp = os.path.join(PWORK, "extras-%s.glb" % kit)
    o.write(tmp)
    # ---- checks
    new = glb_compare.Glb(tmp)
    g = glb_compare.Glb(old_path)                      # a fresh copy of the old file (o.j was edited in place)
    assert bytes(new.bin[:o.old_len]) == bytes(g.bin), "the old binary chunk changed"
    print("  old binary chunk: first %d bytes identical; new file %d bytes (old %d)" % (o.old_len, new.size, g.size))
    oc, nc = g.clips(), new.clips()
    assert list(oc) == list(nc)
    for cn in oc:
        assert set(oc[cn][1]) == set(nc[cn][1])
        for ch in oc[cn][1]:
            assert np.array_equal(oc[cn][1][ch][0], nc[cn][1][ch][0]) and np.array_equal(oc[cn][1][ch][1], nc[cn][1][ch][1]), cn
    print("  clips identical:", ", ".join(oc))
    on, nn = g.mesh_nodes(), new.mesh_nodes()
    for name in on:
        da, db = new.mesh_data(nn[name]), g.mesh_data(on[name])
        for key in db:
            assert np.array_equal(da[key], db[key]), (name, key)
    print("  old meshes identical (every attribute + indices; `_SLOT` added):", ", ".join(sorted(on)))
    oj = [g.j["nodes"][k]["name"] for k in g.j["skins"][0]["joints"]]
    nj = [new.j["nodes"][k]["name"] for k in new.j["skins"][0]["joints"]]
    assert nj[:len(oj)] == oj
    assert np.array_equal(new.acc(new.j["skins"][0]["inverseBindMatrices"])[:len(oj)], g.acc(g.j["skins"][0]["inverseBindMatrices"]))
    for a_, b_ in zip(g.j["nodes"], new.j["nodes"]):
        for key in ("translation", "rotation", "scale", "name"):
            assert a_.get(key) == b_.get(key), (a_.get("name"), key)
    print("  skeleton: %d old joints same names, order, rest pose and inverse bind%s"
          % (len(oj), "; new at the end: %s" % nj[len(oj):] if len(nj) > len(oj) else ""))
    for name, node in new.mesh_nodes().items():
        pr = new.j["meshes"][node["mesh"]]["primitives"][0]["attributes"]
        assert {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0", "_TINT", "_SLOT"} <= set(pr), name
        w = new.acc(pr["WEIGHTS_0"])
        assert abs(w.sum(1) - 1).max() < 1e-3, name
    json.dump({k: {"tris": v[0], "verts": v[1]} for k, v in report.items()},
              open(os.path.join(PWORK, kit + "-report.json"), "w"), indent=1)
    return tmp, report


def blocks_used(path):
    g = glb_compare.Glb(path)
    used = set()
    for n in g.mesh_nodes().values():
        pr = g.j["meshes"][n["mesh"]]["primitives"][0]
        uv = g.acc(pr["attributes"]["TEXCOORD_0"])
        idx = np.unique(g.acc(pr["indices"]))
        c = np.clip((uv[idx] * 4).astype(int), 0, 3)
        used |= {(int(a), int(b)) for a, b in np.unique(c, axis=0)}
    return used


CHIN_B1 = (1158, 214, 1204, 238)      # wc atlas px (x0, y0, x1, y1): the dark mark on the boy's chin (head_B1)


def clean_chin(im):
    """Fill the dark texels of CHIN_B1 (a fault of the kit's first bake) from the skin round them."""
    from PIL import Image
    x0, y0, x1, y1 = CHIN_B1
    a = np.asarray(im.crop(CHIN_B1)).astype(np.float64)
    lum = a.mean(2)
    m = lum < 0.90 * np.median(lum)
    for _ in range(2):
        g = m.copy()
        for ax in (0, 1):
            for sh in (1, -1):
                r = np.roll(m, sh, ax)
                g |= r
        m = g
    m[0] = m[-1] = False
    m[:, 0] = m[:, -1] = False
    a[m] = np.median(a[~m], axis=0)
    for _ in range(600):
        n = (np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1)) / 4.0
        a[m] = n[m]
    im.paste(Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8)), (x0, y0))
    print("  boy's chin mark: %d texels filled" % int(m.sum()))


def atlas(group, kits_done):
    """extras-atlas-<group>.jpg into the work folder (kits of the group not built yet keep today's blocks)."""
    from PIL import Image, JpegImagePlugin
    old = Image.open(os.path.join(SRC, "extras-atlas%s.jpg" % TAG))
    qt, ss = old.quantization, JpegImagePlugin.get_sampling(old)
    im = old.convert("RGB")
    keep = set()
    for kit, grp in GROUP.items():
        if grp == group:
            keep |= blocks_used(os.path.join(SRC, "extras-%s%s.glb" % (kit, TAG)))
    grey = Image.new("RGB", (512, 512), (128, 128, 128))
    for c in range(4):
        for r in range(4):
            if (c, r) not in keep:
                im.paste(grey, (c * 512, r * 512))
    new = []
    for kit in kits_done:
        if GROUP[kit] != group:
            continue
        for f in sorted(os.listdir(PWORK)):
            if f.startswith(kit + "-block-") and f.endswith(".npy"):
                c, r = (int(x) for x in f[:-4].split("-")[-2:])
                assert (c, r) not in keep, "block %s of %s is in use" % ((c, r), kit)
                blk = Image.fromarray(np.load(os.path.join(PWORK, f)))
                cells = OWN_CELLS.get(kit, {}).get((c, r))
                if cells is None:
                    im.paste(blk, (c * 512, r * 512))
                else:                              # a block shared by two kits: each pastes only its own 256 px cells
                    for cx, cy in cells:
                        box = (cx * 256, cy * 256, cx * 256 + 256, cy * 256 + 256)
                        im.paste(blk.crop(box), (c * 512 + cx * 256, r * 512 + cy * 256))
                new.append((kit, c, r))
    if group == "wc":
        clean_chin(im)
    patched = []                                   # the eyes of head_H1 / W1 / B1: room no old outfit uses
    for kit in kits_done:
        f = os.path.join(PWORK, kit + "-eyepatch.npz")
        if GROUP[kit] == group and os.path.exists(f):
            z = np.load(f)
            for k in (0, 1):
                px, (x, y) = z["px%d" % k], (int(v) for v in z["at%d" % k])
                im.paste(Image.fromarray(px), (x, y))
                patched.append((x // 16 * 16 - 1, y // 16 * 16 - 1, -(-(x + px.shape[1]) // 16) * 16 + 1, -(-(y + px.shape[0]) // 16) * 16 + 1))
    path = os.path.join(PWORK, "extras-atlas-%s.jpg" % group)
    im.save(path, "JPEG", qtables=qt, subsampling=ss, optimize=True)
    back = np.asarray(Image.open(path).convert("RGB")).astype(int)
    ref = np.asarray(old.convert("RGB")).astype(int).copy()
    if group == "wc":                              # the cleaned chin is meant to differ (+ its 16 px JPEG blocks)
        x0, y0, x1, y1 = (CHIN_B1[0] // 16 * 16, CHIN_B1[1] // 16 * 16, -(-CHIN_B1[2] // 16) * 16, -(-CHIN_B1[3] // 16) * 16)
        ref[y0:y1, x0:x1] = back[y0:y1, x0:x1]
    for x0, y0, x1, y1 in patched:
        ref[max(0, y0):y1, max(0, x0):x1] = back[max(0, y0):y1, max(0, x0):x1]
    worst = max(int(np.abs(back[r * 512:(r + 1) * 512, c * 512:(c + 1) * 512] - ref[r * 512:(r + 1) * 512, c * 512:(c + 1) * 512]).max())
                for c, r in keep)
    free = sorted({(c, r) for c in range(4) for r in range(4)} - keep - {(c, r) for _k, c, r in new})
    print("ATLAS %s: %d bytes; kept blocks %s (largest pixel difference from today's atlas %d of 255); new %s; free %s"
          % (os.path.basename(path), os.path.getsize(path), sorted(keep), worst, new, free))
    return path


def main(argv):
    install = "--install" in argv
    kits = [a for a in argv if a in GROUP]
    if install:
        for kit in kits:
            shutil.copyfile(os.path.join(PWORK, "extras-%s.glb" % kit), os.path.join(ROOT, "assets", "models", "extras-%s.glb" % kit))
            print("installed assets/models/extras-%s.glb" % kit)
        for grp in sorted({GROUP[k] for k in kits}):
            shutil.copyfile(os.path.join(PWORK, "extras-atlas-%s.jpg" % grp), os.path.join(ROOT, "assets", "textures", "extras-atlas-%s.jpg" % grp))
            print("installed assets/textures/extras-atlas-%s.jpg" % grp)
        return
    for kit in kits:
        print("KIT", kit)
        merge(kit)
    done = [k for k in GROUP if os.path.exists(os.path.join(PWORK, "extras-%s.glb" % k))]
    for grp in sorted({GROUP[k] for k in kits}):
        atlas(grp, done)


if __name__ == "__main__":
    main(sys.argv[1:])
