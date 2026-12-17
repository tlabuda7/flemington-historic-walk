"""
People, round 3, stage B: PARTS KITS - textures of the new parts + the temporary parts GLB.

Run in Blender in the SAME session, right after tools/blender/extras_parts.py (it uses that
script's globals: the parts, the kit config, the MakeHuman sources left in the kit file):
    exec(open(r"<project>/tools/blender/extras_parts_bake.py").read())

No Cycles bake: the new texels are painted with numpy.
  * Faces: every texel of a head's UVs -> its place on today's head (same topology) -> the closest
    point of the kit's full-resolution MakeHuman head (HI_head) -> the MakeHuman UV there -> the
    MakeHuman CC0 skin of that person (young / middle-aged / old, light or dark). Today's baked
    face supplies what the skin photo does not have: the painted eyes, the brows and the baked
    shading (today's texel divided by today's skin = a shading / brow factor, used on the new skin).
  * The dark-skinned head has its own copy of the kit's skin block (face + hands + forearms at
    today's texel density): the scene moves the UVs of the body's skin vertices (slot 5) there.
  * Hair swatch (neutral brown strands; slot 4 gives the colour), scalp swatch, the new hats.
Output: assets/models/source/extras-parts-work/<kit>-block-<col>-<row>.npy (512 x 512 x 3 uint8,
row 0 = top) for tools/blender/extras_parts_merge.py, and <kit>-parts.glb (rig + parts, no clips).
"""
import bpy, os, math, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

def mh_skin_dir():
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    return os.path.join(LocationService.get_user_data(), "skins")


def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


_IMG = {}


def load_lin(path):
    """Image file -> linear RGB float array (rows bottom-up, as Blender UV v)."""
    if path not in _IMG:
        img = bpy.data.images.load(path, check_existing=False)
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        _IMG[path] = srgb_to_lin(px.reshape(h, w, 4)[:, :, :3])
    return _IMG[path]


def sample(img, uv):
    """Bilinear sample at Blender UVs (n, 2) -> (n, 3)."""
    h, w = img.shape[:2]
    x = np.clip(uv[:, 0] * w - 0.5, 0, w - 1.001)
    y = np.clip(uv[:, 1] * h - 0.5, 0, h - 1.001)
    x0 = x.astype(int); y0 = y.astype(int)
    fx = (x - x0)[:, None]; fy = (y - y0)[:, None]
    return ((img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx) * (1 - fy)
            + (img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx) * fy)


class Surf:
    """A triangulated source mesh (unscaled MakeHuman metres) with its UVs and one point attribute."""

    def __init__(self, ob, attr=None):
        me = ob.data
        me.calc_loop_triangles()
        self.co = coords(me)
        self.tri = np.array([t.vertices[:] for t in me.loop_triangles], np.int64)
        self.tl = np.array([t.loops[:] for t in me.loop_triangles], np.int64)
        self.uv = loop_uvs(me, me.uv_layers.find("UVMap") if "UVMap" in me.uv_layers else 0)
        self.attr = get_point_attr(me, attr) if attr else None
        self.bvh = BVHTree.FromPolygons([tuple(c) for c in self.co], [tuple(t) for t in self.tri])

    def nearest(self, pts):
        """-> (uv (n, 2), attr (n,), distance (n,))."""
        n = len(pts)
        loc = np.zeros((n, 3)); fi = np.zeros(n, np.int64); dist = np.zeros(n)
        for k in range(n):
            h = self.bvh.find_nearest(Vector(pts[k]))
            loc[k] = h[0]; fi[k] = h[2]; dist[k] = h[3]
        t = self.tri[fi]
        A, B, C = self.co[t[:, 0]], self.co[t[:, 1]], self.co[t[:, 2]]
        v0, v1, v2 = B - A, C - A, loc - A
        d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1)
        d20 = (v2 * v0).sum(1); d21 = (v2 * v1).sum(1)
        den = np.where(np.abs(d00 * d11 - d01 * d01) < 1e-20, 1e-20, d00 * d11 - d01 * d01)
        v = (d11 * d20 - d01 * d21) / den
        u = (d00 * d21 - d01 * d20) / den
        bw = np.clip(np.stack([1 - u - v, v, u], 1), 0, 1)
        bw /= bw.sum(1, keepdims=True)
        l = self.tl[fi]
        uv = (self.uv[l] * bw[:, :, None]).sum(1)
        at = (self.attr[t] * bw).sum(1) if self.attr is not None else np.zeros(n)
        return uv, at, dist


def raster(me, rect_px, size):
    """Texels of a size x size block covered by the mesh's UV triangles.
    rect_px = (x0, y0) of the block in atlas pixels (y down). -> ys, xs (block pixels, y down),
    tri (loop-triangle index), bary (n, 3)."""
    me.calc_loop_triangles()
    uv = loop_uvs(me)
    tl = np.array([t.loops[:] for t in me.loop_triangles], np.int64)
    P = uv[tl]                                            # (T, 3, 2)
    X = P[:, :, 0] * 2048.0 - rect_px[0]
    Y = (1.0 - P[:, :, 1]) * 2048.0 - rect_px[1]
    tri_id = -np.ones((size, size), np.int64)
    bary = np.zeros((size, size, 3), np.float32)
    for t in range(len(tl)):
        x, y = X[t], Y[t]
        x0 = max(0, int(math.floor(x.min() - 1))); x1 = min(size - 1, int(math.ceil(x.max() + 1)))
        y0 = max(0, int(math.floor(y.min() - 1))); y1 = min(size - 1, int(math.ceil(y.max() + 1)))
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(den) < 1e-12:
            continue
        a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
        b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
        c = 1 - a - b
        e = 0.6 / max(1.0, math.sqrt(abs(den)))           # about half a texel of overscan
        m = (a >= -e) & (b >= -e) & (c >= -e)
        sub = tri_id[y0:y1 + 1, x0:x1 + 1]
        sb = bary[y0:y1 + 1, x0:x1 + 1]
        inside = (a >= 0) & (b >= 0) & (c >= 0)
        take = m & ((sub < 0) | inside)
        sub[take] = t
        sb[take] = np.stack([a, b, c], -1)[take]
    ys, xs = np.nonzero(tri_id >= 0)
    return ys, xs, tri_id[ys, xs], bary[ys, xs].astype(np.float64)


def dilate(img, mask, passes=12):
    """Spread the painted texels outward into the unpainted ones (mip / filter bleed)."""
    img = img.copy(); mask = mask.copy()
    for _ in range(passes):
        acc = np.zeros_like(img); cnt = np.zeros(mask.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            sm = np.roll(np.roll(mask, dy, 0), dx, 1)
            si = np.roll(np.roll(img, dy, 0), dx, 1)
            acc += si * sm[:, :, None]; cnt += sm
        new = (~mask) & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]
        mask = mask | new
    return img, mask


def hash01(p, seed=0.0):
    """Cheap repeatable noise 0..1 from 3D points (n, 3)."""
    v = np.sin(p[:, 0] * 12.9898 * 97 + p[:, 1] * 78.233 * 89 + p[:, 2] * 37.719 * 113 + seed * 7.13) * 43758.5453
    return v - np.floor(v)


def vnoise(p, scale, seed=0.0):
    """Smooth value noise 0..1 (trilinear over a hashed lattice)."""
    q = p * scale
    i = np.floor(q); f = q - i
    f = f * f * (3 - 2 * f)
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out = out + w * hash01((i + np.array([dx, dy, dz])) * 0.01, seed)
    return out


# ---------------------------------------------------------------------------------------------
# faces
# ---------------------------------------------------------------------------------------------
BLOCKS_OUT = {}                       # (col, row) -> (512, 512, 3) linear float, row 0 = top; mask


def block_buf(block):
    if block not in BLOCKS_OUT:
        img, mask = np.zeros((512, 512, 3), np.float32), np.zeros((512, 512), bool)
        sh = CFG.get("shared")
        if sh and tuple(block) == tuple(CFG["faces_block"]):
            # the woman and boy kits share the faces block: keep the other kit's cells as they are
            other = os.path.join(PWORK, "%s-block-%d-%d.npy" % (sh["from_kit"], block[0], block[1]))
            if os.path.exists(other):
                o = srgb_to_lin(np.load(other).astype(np.float32) / 255.0)
                for cx, cy in sh["cells"]:
                    img[cy * 256:cy * 256 + 256, cx * 256:cx * 256 + 256] = o[cy * 256:cy * 256 + 256, cx * 256:cx * 256 + 256]
                    mask[cy * 256:cy * 256 + 256, cx * 256:cx * 256 + 256] = True
        BLOCKS_OUT[block] = [img, mask]
    return BLOCKS_OUT[block]


def atlas_lin():
    return load_lin(os.path.join(ROOT, "assets", "textures", "extras-atlas.jpg") if not CFG.get("atlas_src")
                    else CFG["atlas_src"])


def skin_path(rel):
    return os.path.join(mh_skin_dir(), rel.replace("/", os.sep))


def paint_skin(part, canon, hi, block, look, eyes=None, size=512, rect_px=None, buf=None):
    """Paint the texels of `part` (its UVs) into the block buffer.
    canon: mesh with the same loops whose vertices are today's (H1) positions and whose UVs are
    today's atlas UVs; hi: Surf of the full-resolution MakeHuman mesh; look: dict(skin=path,
    tan=(r, g, b), base=(young skin path, tan), hairzone=(strength, (r, g, b)) | None,
    brow=None | (r, g, b) grey brows, shadow=beard shadow strength, extra=fn(P, col) -> col)."""
    me = part.data
    x0y0 = rect_px if rect_px is not None else (block[0] * 512, block[1] * 512)
    ys, xs, tri, bw = raster(me, x0y0, size)
    cm = canon.data
    cm.calc_loop_triangles()
    tv = np.array([t.vertices[:] for t in cm.loop_triangles], np.int64)
    tl = np.array([t.loops[:] for t in cm.loop_triangles], np.int64)
    cco = coords(cm); cuv = loop_uvs(cm)
    P = (cco[tv[tri]] * bw[:, :, None]).sum(1)             # today's rest position (kit metres)
    uv1 = (cuv[tl[tri]] * bw[:, :, None]).sum(1)           # today's atlas UV
    look = dict(look, eye_px=float(part.get("eye_px", EYE_PX)))
    if eyes is not None and look.get("eye_tex"):           # eye patches: every texel = what is seen there from the front
        ys, xs, tri, P, uv1 = eye_patch_texels(part, cco, cuv, tv, tl, ys, xs, tri, P, uv1)
    A1 = sample(atlas_lin(), uv1)
    mh_uv, hz, _d = hi.nearest(to_src(P))
    base_skin, base_tan = look["base"]
    Y = sample(load_lin(base_skin), mh_uv) * np.array(base_tan, np.float32)
    S = sample(load_lin(look["skin"]), mh_uv) * np.array(look.get("tan", (1, 1, 1)), np.float32)
    hz = np.clip(hz, 0, 1)
    R = np.clip(A1 / np.maximum(Y, 1e-3), 0.25, 1.25)      # shading x brows (x hair paint, undone below)
    qs = to_src(P)
    eye_d = np.min([np.linalg.norm(qs - c, axis=1) for c in EYE_C], axis=0) if EYE_C else np.full(len(P), 1.0)
    if look.get("iris") is not None:                       # review round 1: no dark sockets, no ticks at the eye corners
        we = (1.0 - np.clip((eye_d - 0.020) / 0.008, 0, 1))[:, None]
        R = R * (1 - we) + np.maximum(R, look.get("socket", 0.80)) * we
    if look.get("chin_floor"):                             # the dark mark on the boy's chin (today's texel fault)
        wc = np.clip((-0.066 - (P[:, 2] - CFG["eye_z"])) / 0.008, 0, 1)[:, None]
        R = R * (1 - wc) + np.maximum(R, look["chin_floor"]) * wc
    hzw = np.clip(hz * 0.92, 0, 1)[:, None]
    hu = np.clip(hz * 6.0, 0, 1)[:, None]                  # under / near the painted hair: no shading known
    R = R * (1 - hu) + np.maximum(R, 0.95) * hu
    if look.get("hair_bvh") is not None:                   # today's shading under the hair is the hair's shadow: not on a bare head
        dh = np.array([look["hair_bvh"].find_nearest(Vector(p))[3] for p in P])
        wh = 1.0 - np.clip((dh - 0.004) / 0.012, 0, 1)
        R = R * (1 - wh[:, None]) + np.maximum(R, 0.92) * wh[:, None]
    ob_ = look.get("own_brows")
    if ob_:                                                # no inherited shading above the eyes (today's brows, lashes, low hairline)
        zr = P[:, 2] - CFG["eye_z"]
        wu = np.array([smooth01(t) for t in (zr - ob_.get("clear", (0.008, 0.010))[0]) / ob_.get("clear", (0.008, 0.010))[1]])[:, None]
        R = R * (1 - wu) + np.maximum(R, 0.97) * wu
    if look.get("shade_floor"):                            # W3: no hollow temples and cheeks from today's baked shading
        wf = (np.clip((-0.004 - (P[:, 2] - CFG["eye_z"])) / 0.006, 0, 1) * np.clip((P[:, 2] - (CFG["eye_z"] - 0.112)) / 0.012, 0, 1) * (np.hypot(P[:, 0] / 1.4, P[:, 2] - (CFG["eye_z"] - 0.072)) > 0.016))[:, None]
        R = R * (1 - wf) + np.maximum(R, look["shade_floor"]) * wf
    Rl = R.mean(1, keepdims=True)
    col = S * Rl
    if ob_:                                                # painted brows: a thin arch over each eye
        ax = np.abs(P[:, 0])
        x0, x1 = ob_.get("x", (0.009, 0.045))
        t = np.clip((ax - x0) / (x1 - x0), 0, 1)
        zc = ob_.get("z", 0.017) + ob_.get("arch", 0.004) * np.sin(math.pi * t * 0.85) - 0.004 * t ** 3
        sig = ob_.get("w", 0.0026) * (1.0 - 0.45 * t)
        m = np.exp(-((zr - zc) / sig) ** 2) * (ax > x0 - 0.002) * (ax < x1 + 0.002) * (P[:, 1] < CFG["axis_y"] - 0.05)
        m = (m * ob_.get("a", 0.8))[:, None]
        col = col * (1 - m) + np.array(ob_["col"], np.float32) * m
    brow = look.get("brow")
    if brow is not None:                                   # grey brows: lighten instead of darken
        zrel = P[:, 2] - CFG["eye_z"]
        z0, z1 = look.get("brow_z", (0.006, 0.040))
        inb = (zrel > z0) & (zrel < z1) & (np.abs(P[:, 0]) < 0.060) & (P[:, 1] < CFG["axis_y"] - 0.035) & (hz < 0.02)
        d = np.clip((1.0 - Rl[:, 0]) * 1.6, 0, 1) * inb
        col = np.where(inb[:, None], S * (1 - d[:, None]) + np.array(brow, np.float32) * d[:, None], col)
    hzl = look.get("hairzone")
    if hzl is not None:
        col = col * (1 - hzw * hzl[0]) + np.array(hzl[1], np.float32) * hzw * hzl[0]
    sh = look.get("shadow", 0.0)
    if sh:
        m = (np.clip((CFG["eye_z"] - 0.045 - P[:, 2]) / 0.02, 0, 1) * np.clip((-0.035 - P[:, 1]) / 0.03, 0, 1)
             * np.clip((P[:, 2] - (CFG["eye_z"] - 0.135)) / 0.02, 0, 1))
        col = col * (1 - sh * m[:, None]) + np.array((0.10, 0.10, 0.11), np.float32) * sh * m[:, None]
    if look.get("pre"):
        col, look["skin_ref"] = look["pre"](P, col)
    if eyes is not None and look.get("eye_tex"):
        col = paint_eyes_tex(col, S, qs, look)
    elif eyes is not None and look.get("iris") is not None:
        forced = np.zeros(len(P), bool)
        ep = list(part.get("eye_patches", []))
        for k4 in range(0, len(ep), 4):                    # the re-mapped eye faces (extras_parts.eye_uv_fix): all eye
            forced |= (xs >= ep[k4]) & (xs < ep[k4] + ep[k4 + 2]) & (ys >= ep[k4 + 1]) & (ys < ep[k4 + 1] + ep[k4 + 3])
        col = paint_eyes(col, S, A1, qs, tri, eyes, look, _d, forced)
    if eyes is not None and look.get("iris") is None:      # (not used any more: today's eye texels copied)
        _u, _a, de = eyes.nearest(to_src(P))
        r0, r1 = look.get("eye_r", (0.0030, 0.0012))
        ew = np.clip((r0 - de) / r1, 0, 1)
        if look.get("eye_notskin"):                        # dark skin: only the white and the iris, not today's light lids
            mx, mn = A1.max(1), A1.min(1)
            sat = (mx - mn) / np.maximum(mx, 1e-4)
            lum = A1 @ np.array((0.2126, 0.7152, 0.0722), np.float32)
            ew = ew * np.maximum(np.clip((0.52 - sat) / 0.14, 0, 1), np.clip((0.085 - lum) / 0.04, 0, 1))
        ew = ew[:, None]
        col = col * (1 - ew) + A1 * ew * np.array(look.get("eye_gain", (1, 1, 1)), np.float32)
    if look.get("extra"):
        col = look["extra"](P, col, S)
    b = buf if buf is not None else block_buf(block)
    b[0][ys, xs] = col
    b[1][ys, xs] = True
    if eyes is not None and look.get("eye_tex"):
        # the eye faces' old texels: a few lid faces of the far head still look there: lid skin, not a stray colour
        e2 = dup(part, "TMP_eye_old")
        u2 = cuv.copy()
        near_ = [p.index for p in cm.polygons if np.min([np.linalg.norm(qc - c) for qc in to_src(cco[list(p.vertices)]) for c in EYE_C]) < 0.024]
        a_ = loop_uvs(me); n_ = [i for i in range(len(a_)) if i not in {l for p in near_ for l in cm.polygons[p].loop_indices}]
        M_ = [np.polyfit(cuv[n_, j], a_[n_, j], 1) for j in (0, 1)]        # the cell's affine map, from the faces that kept their UVs
        set_loop_uvs(e2.data, np.stack([np.polyval(M_[j], u2[:, j]) for j in (0, 1)], 1))
        y2, x2, t2, _b2 = raster(e2.data, x0y0, size)
        dd_ = np.array([np.min([np.linalg.norm(qc - c) for qc in to_src(cco[tv[t]]) for c in EYE_C]) for t in range(len(tv))])
        m2 = (dd_[t2] < 0.024) & ~b[1][y2, x2]
        ref = np.median(S[(eye_d > 0.03) & (eye_d < 0.05)], axis=0)
        b[0][y2[m2], x2[m2]] = ref * 0.80
        b[1][y2[m2], x2[m2]] = True
        remove_ob("TMP_eye_old")
    if eyes is not None and look.get("flat_eye") is not None:
        stamp_flat_eyes(me, cm, b, x0y0, size, look)
    return P, ys, xs, col, b


def sphere_centre(p):
    """Least-squares sphere through the eye proxy's vertices (the proxy is only the front of the ball)."""
    A = np.concatenate([2 * p, np.ones((len(p), 1))], 1)
    sol = np.linalg.lstsq(A, (p ** 2).sum(1), rcond=None)[0]
    c = sol[:3]
    r = math.sqrt(max(1e-12, sol[3] + (c ** 2).sum()))
    print("   eyeball: centre", np.round(c, 4), "radius %.1f mm, proxy mean is %.1f mm in front of it" % (r * 1000, (c[1] - p[:, 1].mean()) * 1000))
    return c, r


EYE_R = []
EYE_C = []                            # the two eyeball centres (MakeHuman source frame), set by paint_heads
SCLERA = (0.46, 0.43, 0.40)


def paint_eyes(col, S, A1, qs, tri, eyes, look, dh, forced):
    """Review round 1: the new faces get painted eyes instead of a shrunk copy of today's eye texels
    (which are a dark iris with almost no white). The eye is drawn by position in front of the
    eyeball centre: an almond opening (white, shaded under the upper lid), iris with a darker rim,
    pupil, a small highlight, a lash line along the upper lid. Sizes in mm of a 15.6 mm eyeball."""
    _u, _a, de = eyes.nearest(qs)
    dd = np.stack([np.linalg.norm(qs - c, axis=1) for c in EYE_C], 1)
    k = dd.argmin(1)
    d = qs - np.array(EYE_C)[k]
    sc = np.array(EYE_R)[k] / 0.0156
    ex = d[:, 0] / sc
    ez = d[:, 2] / sc - look.get("eye_dz", 0.0004)
    hw = look.get("eye_w", 0.0132)
    u = np.clip(np.abs(ex) / hw, 0, 1)
    up = look.get("eye_up", 0.0046) * (1 - u ** 2) ** 0.75
    lw = -look.get("eye_lo", 0.0036) * (1 - u ** 2) ** 0.9
    rn = look.get("eye_near", 0.023)                       # W2, W3, B2: wider (their opening faces sit further from the ball)
    near = ((dd.min(1) < rn * sc) & (d[:, 1] < (0.0 if rn < 0.03 else 0.012))) | forced   # in front of the eyeball, or a re-mapped eye face
    win = (np.abs(ex) < 0.0125) & (np.abs(ez) < 0.004)
    print("   eye window texels: %d, of them near %d, forced %d; distance to the ball centre %.1f..%.1f mm, depth %.1f..%.1f mm"
          % (int(win.sum()), int((win & near).sum()), int((win & forced).sum()), dd.min(1)[win].min() * 1000, dd.min(1)[win & (dd.min(1) < 0.05)].max() * 1000,
             d[win & (dd.min(1) < 0.05), 1].min() * 1000, d[win & (dd.min(1) < 0.05), 1].max() * 1000))
    inside = near & (np.abs(ex) < hw) & (ez < up) & (ez > lw)
    g = np.array(look.get("eye_gain", (1, 1, 1)), np.float32)
    shade = (0.74 + 0.26 * np.clip((up - ez) / 0.0035, 0, 1)) * (1.0 - 0.22 * u ** 3)
    rr_ = np.hypot(ex, ez)
    ir = look.get("iris_r", 0.0066)
    iris = np.array(look["iris"], np.float32)[None, :] * (1.05 - 0.60 * np.clip((rr_ - 0.60 * ir) / (0.40 * ir), 0, 1))[:, None]
    iris = np.where((rr_ < 0.45 * ir)[:, None], np.array((0.012, 0.011, 0.010), np.float32)[None, :], iris)
    wi = np.clip((ir - rr_) / 0.0009, 0, 1)[:, None]
    ec = (np.array(SCLERA, np.float32)[None, :] * g * (1 - wi) + iris * wi) * shade[:, None]
    hl = np.hypot(ex + 0.0016 * np.where(k == 0, 1, 1), ez - 0.0018) < 0.0009
    ec = np.where(hl[:, None], np.array((0.75, 0.75, 0.75), np.float32)[None, :], ec)
    # the triangles that fill the eye openings (closer to the eyeball than to the skin): all eye, never skin
    nt = int(tri.max()) + 1
    frac = np.bincount(tri, weights=((de < dh) & (de < 0.012) & near).astype(float), minlength=nt) / np.maximum(np.bincount(tri, minlength=nt), 1)
    fill = (frac > 0.5)[tri] | forced
    rim = np.array(SCLERA, np.float32)[None, :] * g * (0.62 * (1.0 - 0.25 * u ** 3))[:, None]
    col = np.where((fill & ~inside)[:, None], rim * (1 - wi) + iris * wi * 0.8, col)
    # re-mapped eye faces: what lies outside the drawn opening is eyelid (the iris sits under the upper lid: no stare)
    skin_ref = np.median(S[(dd.min(1) > 0.03) & (dd.min(1) < 0.05)], axis=0)
    col = np.where((forced & ~inside)[:, None], skin_ref[None, :] * look.get("lid", 0.85), col)
    col = np.where(inside[:, None], ec, col)
    # what is left round the opening and still shows the MakeHuman skin's red inner-eye texels: lid skin
    zone = near & ~inside & ~fill & (np.abs(ex) < hw + 0.003) & (ez > -0.008) & (ez < 0.009)
    wide = (dd.min(1) < 0.030 * sc) & ~inside & (np.abs(ex) < hw + 0.007) & (ez > -0.012) & (ez < 0.012)
    junk = (zone & (col[:, 0] > 1.9 * col[:, 1])) | (wide & (col[:, 0] > 2.3 * col[:, 1]))
    col = np.where(junk[:, None], skin_ref[None, :] * look.get("lid", 0.85), col)
    lash = near & (~fill | forced) & (np.abs(ex) < hw + 0.0010) & (ez >= up) & (ez < up + 0.0013)
    col = np.where(lash[:, None], col * look.get("lash", 0.35), col)
    low = near & (~fill | forced) & (np.abs(ex) < hw) & (ez <= lw) & (ez > lw - 0.0008)
    col = np.where(low[:, None], col * 0.80, col)
    print("   eyes: %d texels in the openings, %d in the eye-fill triangles, %d lash texels" % (int(inside.sum()), int(fill.sum()), int(lash.sum())), "| red texels made lid skin", int(junk.sum()))
    return col


def eye_patch_texels(part, cco, cuv, tv, tl, ys, xs, tri, P, uv1):
    """Replace the rastered texels of the eye patches (extras_parts.eye_uv_fix) by a full grid: each
    texel looks at today's head straight from the front and takes the first surface it meets."""
    ep = list(part["eye_patches"])
    keep = np.ones(len(ys), bool)
    bvh = BVHTree.FromPolygons([tuple(c) for c in cco], [tuple(t) for t in tv])
    wx, _z0, z1 = CFG.get("eye_win", EYE_WIN)
    dens = float(part["eye_px"])
    add = []
    for k in (0, 1):
        x0, y0, w, h = ep[k * 4:k * 4 + 4]
        keep &= ~((xs >= x0) & (xs < x0 + w) & (ys >= y0) & (ys < y0 + h))
        for iy in range(h):
            for ix in range(w):
                q = EYE_C[k] + np.array(((ix - 0.5) / dens - wx, 0.0, z1 - (iy - 0.5) / dens))
                o = from_src(q)
                hit = bvh.ray_cast(Vector((o[0], -0.5, o[2])), Vector((0, 1, 0)))
                t = hit[2]
                A, B, C = cco[tv[t]]
                bw = np.linalg.lstsq(np.stack([np.append(A, 1), np.append(B, 1), np.append(C, 1)], 1), np.append(np.array(hit[0]), 1), rcond=None)[0]
                add.append((y0 + iy, x0 + ix, t, np.array(hit[0]), (cuv[tl[t]] * bw[:, None]).sum(0)))
    f = lambda i: np.array([a[i] for a in add])
    return (np.concatenate([ys[keep], f(0)]), np.concatenate([xs[keep], f(1)]), np.concatenate([tri[keep], f(2)]),
            np.concatenate([P[keep], f(3)]), np.concatenate([uv1[keep], f(4)]))


def paint_eyes_tex(col, S, qs, look):
    """All new heads (2026-12-16): the eye is the MakeHuman CC0 eye texture (look["eye_tex"], 1024 px,
    ball centre at (722, 305), iris radius 117 px) seen from the front, centred in the lid opening of the kit's
    head (CFG["eye_open"]), with iris and white scaled to the values of head_H2; round it one lash line along the
    upper lid, a soft lower lid edge and lid skin. By position only, 5 x 5 samples per texel."""
    o = CFG["eye_open"]                                    # mm from the eyeball centre, x outward
    tex = load_lin(os.path.join(os.path.dirname(mh_skin_dir()), "eyes", "materials", look["eye_tex"]))[::-1]
    yy, xx = np.mgrid[0:1024, 0:1024]
    r = np.hypot(xx - 722, yy - 305)
    gi = np.array(look["iris"], np.float32) / tex[(r > 45) & (r < 105)].mean(0)
    gw = np.array(look.get("white", (0.42, 0.39, 0.36)), np.float32) / tex[(r > 135) & (r < 220)].mean(0)
    dd = np.stack([np.linalg.norm(qs - c, axis=1) for c in EYE_C], 1)
    k = dd.argmin(1)
    d = (qs - np.array(EYE_C)[k]) * 1000.0
    sgn = np.where(k == 0, 1.0, -1.0)
    use = np.nonzero((np.abs(d[:, 0]) < 24) & (np.abs(d[:, 2]) < 18) & (dd.min(1) < 0.034))[0]
    skin_ref = look["skin_ref"] if "skin_ref" in look else np.median(S[(dd.min(1) > 0.03) & (dd.min(1) < 0.05)], axis=0)

    def curves(x):                                         # upper and lower lid edge at x
        t = np.clip((x - o["x0"]) / (o["x1"] - o["x0"]), 0, 1)
        base = o["z0"] + (o["z1"] - o["z0"]) * t
        mid = 0.5 * (o["z0"] + o["z1"])
        return base + (o["top"] - mid) * np.sin(math.pi * t ** 0.90) ** 0.72, base + (o["bot"] - mid) * np.sin(math.pi * t ** 1.10) ** 0.85
    tt = np.linspace(o["x0"], o["x1"], 60)
    cu, cl = curves(tt)
    edge = np.concatenate([np.stack([tt, cu], 1), np.stack([tt, cl], 1)])
    out = col.copy()
    acc = np.zeros((len(use), 3), np.float32)
    h = 0.5 / (look["eye_px"] / 1000.0)
    sub = (np.arange(5) - 2) * 0.4 * h
    c0 = col[use]
    if look.get("no_ticks"):                               # man kit: the dark ticks of today's bake under the lower lids
        lum_ = np.array((0.2126, 0.7152, 0.0722), np.float32)
        ra = (c0 @ lum_) / (skin_ref @ lum_)
        wt = np.clip((-5.0 - d[use, 2]) / 1.0, 0, 1) * np.clip((18.0 - np.abs(d[use, 0])) / 3.0, 0, 1) * np.clip((0.70 - ra) / 0.08, 0, 1)
        c0 = c0 * (1 - wt)[:, None] + skin_ref[None, :] * 0.74 * wt[:, None]
        # the same lid clean-up as paint_eyes (review round 1), so the brows stay as they were judged
        ea, ez_, dn = np.abs(d[use, 0]), d[use, 2] - 0.4, dd.min(1)[use]
        rg = c0[:, 0] / np.maximum(c0[:, 1], 1e-5)
        junk = (((dn < 0.023) & (d[use, 1] < 0) & (ea < 16.2) & (ez_ > -8) & (ez_ < 9) & (rg > 1.9))
                | ((dn < 0.030) & (ea < 20.2) & (ez_ > -12) & (ez_ < 12) & (rg > 2.3)))
        c0 = np.where(junk[:, None], skin_ref[None, :] * 0.85, c0)
    # the MakeHuman skin's red inner-eye texels end up under the decimated lower lid: skin hue, same lightness
    red = c0[:, 0] / np.maximum(c0[:, 1], 1e-4) / (skin_ref[0] / skin_ref[1])
    wr = (np.clip((red - 1.04) / 0.10, 0, 1) * np.clip((17.0 - np.hypot(d[use, 0], d[use, 2] * 1.3)) / 3.0, 0, 1))[:, None]
    lw_ = np.array((0.2126, 0.7152, 0.0722), np.float32)
    c0 = c0 * (1 - wr) + skin_ref[None, :] * np.maximum((c0 @ lw_) / (skin_ref @ lw_), 0.72)[:, None] * wr
    seamless = look.get("seamless")                       # head_H1 / W1 / B1: the lids are already filled in from the face round them
    if seamless:
        c0 = col[use]
    for ox in sub:
        for oz in sub:
            x = d[use, 0] * sgn[use] + ox
            z = d[use, 2] + oz
            up, lo = curves(x)
            in_x = (x > o["x0"]) & (x < o["x1"])
            inside = in_x & (z < up) & (z > lo)
            t = np.clip((x - o["x0"]) / (o["x1"] - o["x0"]), 0, 1)
            dist = np.sqrt(((x[:, None] - edge[None, :, 0]) ** 2 + (z[:, None] - edge[None, :, 1]) ** 2).min(1))
            # lid skin: clean skin at the edge of the opening, the painted face again 5 mm away
            w = (1 - np.clip((dist - 2.0) / 3.5, 0, 1))[:, None] * (0.0 if seamless else 1.0)
            c = c0 * (1 - w) + skin_ref[None, :] * np.where(z > 0.5 * (up + lo), look.get("lid", 0.70), 0.84)[:, None] * w
            crease = np.exp(-((z - up - 3.0) / 0.7) ** 2) * in_x * np.sin(math.pi * t)
            c = c * (1 - (0.10 if seamless else 0.22) * crease)[:, None]
            lowedge = np.exp(-((z - lo + 0.2) / 0.6) ** 2) * in_x * np.sin(math.pi * np.clip(t, 0, 1)) ** 0.5
            c = c * (1 - 0.28 * lowedge)[:, None]
            # the ball
            ir = look.get("iris_r", 5.6)
            ix, iz = x - o["ix"], z - o["iz"]
            u = np.clip(722 + ix * sgn[use] * 117.0 / ir, 0, 1023).astype(int)
            v = np.clip(305 - iz * 117.0 / ir, 0, 1023).astype(int)
            rr = np.hypot(ix, iz) / ir
            wi = np.clip((1.06 - rr) / 0.10, 0, 1)[:, None]
            e = tex[v, u] * (gw * (1 - wi) + gi * wi)
            e = e * ((0.62 + 0.38 * np.clip((up - z) / 3.2, 0, 1)) * (1 - 0.30 * np.abs(2 * t - 1) ** 3))[:, None]
            hl = np.hypot(ix * sgn[use] + 1.7, iz - 1.7) < 0.85          # one highlight, same side in both eyes
            e = np.where(hl[:, None], np.array((0.42, 0.42, 0.42), np.float32), e)
            c = np.where(inside[:, None], e, c)
            # upper lash line: continuous, a little thicker outwards, over the edge of the ball
            th = look.get("lash_w", 1.8) * (0.45 + 0.75 * t) * np.where(in_x, 1, 0)
            la = np.clip(1.4 - np.abs(z - up - 0.15 * th) / np.maximum(th, 1e-3) * 1.4, 0, 1) * look.get("lash", 0.95) * in_x
            c = c * (1 - la)[:, None] + np.array(look.get("lash_col", (0.030, 0.020, 0.015)), np.float32) * la[:, None]
            acc += c / 25.0
    out[use] = acc
    print("   eye texture", look["eye_tex"], "on", len(use), "texels; iris gain", np.round(gi, 2), "white gain", np.round(gw, 2))
    return out


def stamp_flat_eyes(me, cm, b, x0y0, size, look):
    """Review round 2 (W2, W3, B2). In the woman and boy kits the big faces that fill the middle of
    each eye opening have almost no UV area (about 2 px2 for 130 mm2): the middle of the eye shows
    ONE texel, whatever is painted round it. That texel gets the iris colour (flat_eye x iris), so
    the eye has a dark iris in the middle and the drawn whites at the corners (the smaller faces
    round it have real UVs)."""
    uv = loop_uvs(me)
    co = to_src(coords(cm))
    colr = np.array(look["iris"], np.float32) * look["flat_eye"]
    n = 0
    for p in cm.polygons:
        li = list(p.loop_indices)
        x = uv[li, 0] * 2048.0 - x0y0[0]
        y = (1.0 - uv[li, 1]) * 2048.0 - x0y0[1]
        a2 = 0.5 * abs(sum(x[i] * y[(i + 1) % len(x)] - x[(i + 1) % len(x)] * y[i] for i in range(len(x))))
        cc = co[list(p.vertices)].mean(0)
        dd = [np.linalg.norm(cc - c) for c in EYE_C]
        k = int(np.argmin(dd))
        d = (cc - EYE_C[k]) / (EYE_R[k] / 0.0156)
        if a2 < 6.0 and p.area > 4.0e-5 and abs(d[0]) < 0.0115 and abs(d[2]) < 0.006 and d[1] < 0 and dd[k] < 0.024:
            cx, cy = x.mean(), y.mean()
            rad = look.get("flat_r", 1.6)
            for iy in range(int(cy - rad - 1), int(cy + rad + 2)):
                for ix in range(int(cx - rad - 1), int(cx + rad + 2)):
                    if 0 <= ix < size and 0 <= iy < size and math.hypot(ix + 0.5 - cx, iy + 0.5 - cy) <= rad:
                        b[0][iy, ix] = colr
                        b[1][iy, ix] = True
            n += 1
    print("   flat eye faces stamped:", n)


def write_blocks():
    for f in os.listdir(PWORK):                            # no stale blocks of an earlier layout
        if f.startswith(KIT + "-block-") and f.endswith(".npy"):
            os.remove(os.path.join(PWORK, f))
    for block, (img, mask) in BLOCKS_OUT.items():
        im, _m = dilate(img, mask, 16)
        if not _m.all():                                   # never painted: a quiet mid tone of the block
            mean = img[mask].mean(0) if mask.any() else np.array((0.2, 0.2, 0.2))
            im[~_m] = mean
        out = (lin_to_srgb(im) * 255.0 + 0.5).astype(np.uint8)
        if tuple(block) == globals().get("P14_BLOCK", {}).get(KIT):
            out = p14_frame(out)
        np.save(os.path.join(PWORK, "%s-block-%d-%d.npy" % (KIT, block[0], block[1])), out)
        print("BLOCK", KIT, block, "painted texels %d %%" % (100 * mask.mean()))


def cell_buf(block, cell):
    """A 256 px cell of a block as (img view, mask view, rect_px)."""
    img, mask = block_buf(block)
    x, y = cell[0] * 256, cell[1] * 256
    return [img[y:y + 256, x:x + 256], mask[y:y + 256, x:x + 256]], (block[0] * 512 + x, block[1] * 512 + y)


def paint_heads(looks):
    """looks: head name -> look dict (see paint_skin)."""
    hi = Surf(bpy.data.objects[CFG.get("hi_head", "HI_head")], attr="hairzone")
    eyes = Surf(bpy.data.objects[CFG.get("hi_eyes", "HI_eyes")])
    fits = [sphere_centre(eyes.co[eyes.co[:, 0] > 0]), sphere_centre(eyes.co[eyes.co[:, 0] < 0])]
    EYE_C[:] = [f[0] for f in fits]
    EYE_R[:] = [f[1] for f in fits]
    canon = bpy.data.objects["TMP_canon"]                  # today's head as cut (extras_parts.today_eyes)
    out = {}
    hb = bvh_of(sub_object(bpy.data.objects[CFG["hair_bare_from"]], ids_of(*CFG["hair_names"]), "TMP_hair_bare"))
    remove_ob("TMP_hair_bare")
    for hname, (_m, _r, _t, cell) in CFG["heads"].items():
        ob = bpy.data.objects["head_" + hname]
        looks[hname] = dict(looks[hname], hair_bvh=hb)
        if cell is None:
            P, ys, xs, col, b = paint_skin(ob, canon, hi, CFG["dark_block"], looks[hname], eyes)
        else:
            buf, rect = cell_buf(CFG["faces_block"], cell)
            P, ys, xs, col, b = paint_skin(ob, canon, hi, None, looks[hname], eyes, size=256, rect_px=rect, buf=buf)
        out[hname] = (P, col, ys, xs, b)
        print("FACE", hname, "texels", len(P), "mean sRGB", np.round(lin_to_srgb(col.mean(0)) * 255))
    return out


def paint_today_eyes():
    """The eye patches of head_H1 / W1 / B1: today's own face texels with the MakeHuman eye in the opening.
    Saved apart (<kit>-eyepatch.npz, atlas px): the merge pastes them into unused room of today's skin block."""
    ob, cm = bpy.data.objects["head_" + CFG["h1"]], bpy.data.objects["TMP_canon"].data
    cm.calc_loop_triangles()
    tv = np.array([t.vertices[:] for t in cm.loop_triangles], np.int64)
    tl = np.array([t.loops[:] for t in cm.loop_triangles], np.int64)
    cco, cuv = coords(cm), loop_uvs(cm)
    X0, Y0 = (int(v) for v in ob["eye_block"])
    bvh = BVHTree.FromPolygons([tuple(c) for c in cco], [tuple(t) for t in tv])
    cheek = []                                             # what is seen from the front 20-40 mm below the eyes
    for k in (0, 1):
        for dx in np.linspace(-0.012, 0.012, 9):
            for dz in np.linspace(-0.036, -0.020, 7):
                o = from_src(EYE_C[k] + np.array((dx, 0.0, dz)))
                hit = bvh.ray_cast(Vector((o[0], -0.5, o[2])), Vector((0, 1, 0)))
                A, B, C = cco[tv[hit[2]]]
                bw = np.linalg.lstsq(np.stack([np.append(A, 1), np.append(B, 1), np.append(C, 1)], 1), np.append(np.array(hit[0]), 1), rcond=None)[0]
                cheek.append((cuv[tl[hit[2]]] * bw[:, None]).sum(0))
    Aa = sample(atlas_lin(), np.array(cheek))
    e0, e3, e2 = np.zeros(0, np.int64), np.zeros((0, 3)), np.zeros((0, 2))
    ys, xs, _t, P, uv1 = eye_patch_texels(ob, cco, cuv, tv, tl, e0, e0, e0, e3, e2)
    col = sample(atlas_lin(), uv1).astype(np.float32)
    ref = np.median(Aa, axis=0)
    look = dict(CFG["today_eye"], skin_ref=ref, eye_px=float(ob["eye_px"]), seamless=True)
    # lids: filled in smoothly from today's texels just outside the opening, so no edge shows there
    ep, uo, lw = [int(v) for v in ob["eye_patches"]], loop_uvs(ob.data), np.array((0.2126, 0.7152, 0.0722), np.float32)
    tp = np.array([t.polygon_index for t in cm.loop_triangles])
    mid = np.array([uo[list(pl.loop_indices)].mean(0) for pl in ob.data.polygons])
    mx, my = mid[:, 0] * 2048 - X0, (1 - mid[:, 1]) * 2048 - Y0
    for k in (0, 1):
        x, y, w, h = ep[k * 4:k * 4 + 4]
        eyef = (mx > x) & (mx < x + w) & (my > y) & (my < y + h)
        here = np.nonzero((xs >= x) & (xs < x + w) & (ys >= y) & (ys < y + h))[0]
        g, hole = np.zeros((h, w, 3)), np.zeros((h, w), bool)
        g[ys[here] - y, xs[here] - x] = col[here]
        hole[ys[here] - y, xs[here] - x] = eyef[tp[_t[here]]]
        g *= np.maximum(1.0, 0.60 * (ref @ lw) / np.maximum(g @ lw, 1e-4))[:, :, None]      # no lash texel smeared over the lid
        g[hole] = ref
        for _ in range(3000):
            q = np.pad(g, ((1, 1), (1, 1), (0, 0)), mode="edge")
            g[hole] = (0.25 * (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]))[hole]
        col[here] = g[ys[here] - y, xs[here] - x]
    col = paint_eyes_tex(col, col, to_src(P), look)
    img = np.zeros((512, 512, 3), np.float32)
    img[ys, xs] = lin_to_srgb(col)
    out = {}
    ep = [int(v) for v in ob["eye_patches"]]
    for k in (0, 1):
        x, y, w, h = ep[k * 4:k * 4 + 4]
        px = np.pad(img[y:y + h, x:x + w], ((2, 2), (2, 2), (0, 0)), mode="edge")
        out["px%d" % k] = (px * 255.0 + 0.5).astype(np.uint8)
        out["at%d" % k] = np.array((X0 + x - 2, Y0 + y - 2))
    np.savez(os.path.join(PWORK, KIT + "-eyepatch.npz"), **out)
    print("TODAY EYES", ob.name, "patches at atlas px", out["at0"], out["at1"], "cheek sRGB", np.round(lin_to_srgb(look["skin_ref"]) * 255))


def scalp_colour(faces, from_heads, blend_heads):
    """The scalp swatch colour = the upper forehead of the heads that can be bald; the top of the
    forehead of `blend_heads` is graded into it, so the bare crown joins without a line."""
    cols = []
    for h in from_heads:
        P, col = faces[h][:2]
        m = (P[:, 2] > CFG["eye_z"] + 0.045) & (P[:, 1] < -0.06) & (np.abs(P[:, 0]) < 0.04)
        cols.append(col[m].mean(0))
    scalp = np.mean(cols, 0)
    for h in blend_heads:
        P, col, ys, xs, b = faces[h]
        w = np.array([smooth01(t) for t in (P[:, 2] - (CFG["eye_z"] + 0.038)) / 0.034]) * (P[:, 1] < -0.02)
        b[0][ys, xs] = col * (1 - 0.85 * w[:, None]) + scalp * 0.85 * w[:, None]
    print("SCALP sRGB", np.round(lin_to_srgb(scalp) * 255))
    return scalp


def paint_dark_hands(look, src_outfit):
    """The hands + forearms of the kit in the dark skin block (same layout as today's skin block)."""
    hands = sub_object(bpy.data.objects[src_outfit], ids_of("hands"), "TMP_hands")
    canon = dup(hands, "TMP_hands_canon")
    o0, o1 = block_origin_uv(CFG["skin_block"]), block_origin_uv(CFG["dark_block"])
    set_loop_uvs(hands.data, loop_uvs(hands.data) + (o1 - o0))
    hi = Surf(bpy.data.objects[CFG.get("hi_hands", "HI_hands")])
    lk = dict(look); lk["hairzone"] = None; lk["shadow"] = 0.0; lk["brow"] = None; lk["extra"] = None; lk["hair_bvh"] = None
    P, ys, xs, col, _b = paint_skin(hands, canon, hi, CFG["dark_block"], lk)
    print("HANDS dark: texels", len(P))
    remove_ob("TMP_hands"); remove_ob("TMP_hands_canon")


# ---------------------------------------------------------------------------------------------
# hair swatch, scalp swatch, hats
# ---------------------------------------------------------------------------------------------
HAIR_LIN = (0.105, 0.066, 0.040)      # neutral brown; slot 4 recolours it at its own lightness


def rect_px_of(r):
    """Blender UV rect -> atlas pixel rect (x0, y0, x1, y1), y down."""
    return (int(round(r[0] * 2048)), int(round((1 - r[3]) * 2048)), int(round(r[2] * 2048)), int(round((1 - r[1]) * 2048)))


def paint_rect(block, r_uv, fn, pad=4):
    """fn(u01, v01 (v up)) -> (h, w, 3) linear; painted `pad` px beyond the rect."""
    x0, y0, x1, y1 = rect_px_of(r_uv)
    bx, by = block[0] * 512, block[1] * 512
    xa, ya, xb, yb = max(bx, x0 - pad), max(by, y0 - pad), min(bx + 512, x1 + pad), min(by + 512, y1 + pad)
    gx, gy = np.meshgrid(np.arange(xa, xb) + 0.5, np.arange(ya, yb) + 0.5)
    u = (gx - x0) / max(1, x1 - x0); v = 1.0 - (gy - y0) / max(1, y1 - y0)
    img, mask = block_buf(block)
    img[ya - by:yb - by, xa - bx:xb - bx] = fn(u, v)
    mask[ya - by:yb - by, xa - bx:xb - bx] = True


def paint_hair_swatch(scalp_lin):
    sw = swatch_rects()
    rng = np.random.default_rng(7)

    def strands(u, v):
        w = u.shape[1]
        col = np.zeros(w)
        for f, a in ((3, 0.10), (9, 0.10), (27, 0.09), (70, 0.08)):
            k = rng.random(f + 2)
            x = np.linspace(0, f, w)
            i = x.astype(int); t = x - i
            col += a * ((k[i] * (1 - t) + k[i + 1] * t) - 0.5) * 2
        lum = 1.0 + col[None, :] + 0.05 * (rng.random(u.shape) - 0.5)
        lum = lum * (0.86 + 0.20 * np.clip(v, 0, 1))                 # roots a little darker
        return np.clip(lum, 0.5, 1.5)[:, :, None] * np.array(HAIR_LIN, np.float32)

    def scalp(u, v):
        n = 1.0 + 0.04 * (rng.random(u.shape) - 0.5)
        shine = 1.0 + 0.06 * np.exp(-(((u - 0.5) / 0.3) ** 2 + ((v - 0.45) / 0.3) ** 2))
        return (n * shine)[:, :, None] * np.array(scalp_lin, np.float32)
    paint_rect(CFG["faces_block"], sw["hair"], strands)
    paint_rect(CFG["faces_block"], sw["scalp"], scalp if scalp_lin is not None else strands)
    if CFG.get("dome_swatch"):
        def dome(u, v):
            """Bare-head hair (hair_dome UVs: u = 0 front centre .. 1 back centre, v high = hairline, low = crown):
            a centre parting, hair combed from it to the sides in soft waves, a darker soft hairline."""
            t = np.clip((0.95 - v) / 0.86, 0, 1)                       # 0 hairline .. 1 crown
            w = u.shape[1]
            streak = np.zeros(u.shape)
            for f, a in ((5, 0.08), (17, 0.08), (47, 0.06)):          # strands run across u (from the parting sideways)
                kk = rng.random(f + 2)
                yy = np.clip(t, 0, 1) * (f - 1)
                i = yy.astype(int); tt = yy - i
                streak += a * ((kk[i] * (1 - tt) + kk[i + 1] * tt) - 0.5) * 2
            wave = 0.10 * np.sin((u * 2.6 + t * 0.9) * 2 * math.pi)     # soft marcel waves
            part = 1.0 - 0.45 * np.exp(-(np.minimum(u, 1 - u) / 0.035) ** 2) * np.clip((t - 0.10) / 0.2, 0, 1)
            edge = 1.0 - 0.30 * np.exp(-(t / 0.10) ** 2)                # the hairline: darker, soft
            crown = 1.0 + 0.10 * np.clip((t - 0.5) / 0.5, 0, 1)
            lum = (1.0 + streak + wave) * part * edge * crown + 0.04 * (rng.random(u.shape) - 0.5)
            return np.clip(lum, 0.4, 1.6)[:, :, None] * np.array(HAIR_LIN, np.float32)
        paint_rect(CFG["faces_block"], sw["dome"], dome)
    else:
        def moust(u, v):
            """Moustache patch (u across the lip, v up): strands falling from under the nose, a parting
            in the middle, darker toward the lower edge."""
            w = u.shape[1]
            kk = rng.random(40)
            xx = np.clip(u, 0, 1) * 38
            i = xx.astype(int); tt = xx - i
            streak = 0.22 * ((kk[i] * (1 - tt) + kk[np.minimum(i + 1, 39)] * tt) - 0.5) * 2
            part = 1.0 - 0.40 * np.exp(-((u - 0.5) / 0.035) ** 2)
            fall = 0.72 + 0.36 * np.clip(v, 0, 1)
            ends = 1.0 - 0.18 * np.clip((np.abs(u - 0.5) - 0.32) / 0.18, 0, 1)
            return np.clip((1.0 + streak) * part * fall * ends, 0.4, 1.5)[:, :, None] * np.array(HAIR_LIN, np.float32)
        paint_rect(CFG["faces_block"], sw["spare"], moust)


def paint_mesh(ob, block, fn):
    """fn(P (n, 3) rest positions, N (n, 3) normals, slot (n,)) -> (n, 3) linear colours."""
    me = ob.data
    ys, xs, tri, bw = raster(me, (block[0] * 512, block[1] * 512), 512)
    me.calc_loop_triangles()
    tv = np.array([t.vertices[:] for t in me.loop_triangles], np.int64)
    co = coords(me)
    nr = np.array([v.normal[:] for v in me.vertices])
    sl = get_point_attr(me, "_SLOT")
    P = (co[tv[tri]] * bw[:, :, None]).sum(1)
    N = (nr[tv[tri]] * bw[:, :, None]).sum(1)
    N /= np.maximum(1e-9, np.linalg.norm(N, axis=1, keepdims=True))
    S = sl[tv[tri]].max(1)
    img, mask = block_buf(block)
    img[ys, xs] = fn(P, N, S)
    mask[ys, xs] = True


FELT_LIN = srgb_to_lin(np.array((0.47, 0.455, 0.43)))
RIBBON_LIN = srgb_to_lin(np.array((0.17, 0.16, 0.155)))


def felt_colour(P, N, S):
    ay = head_axis_y()
    zb = band_z(0.0)
    h = P[:, 2] - zb
    r = np.hypot(P[:, 0], P[:, 1] - ay)
    grain = 0.94 + 0.12 * vnoise(P, 900.0, 3.0)
    blot = 0.95 + 0.10 * vnoise(P, 60.0, 5.0)
    light = 0.80 + 0.20 * np.clip(N[:, 2] * 0.6 + 0.6, 0, 1)
    under = 1.0 - 0.22 * np.exp(-np.clip(h - SOFTFELT["band"], 0, 1) / 0.012) * (h > 0.005)    # shade just above the band
    crease = 1.0 - 0.30 * np.exp(-(P[:, 0] / 0.016) ** 2) * np.clip((h - SOFTFELT["crown"] + 0.03) / 0.02, 0, 1) * (r < 0.06)
    brim = 1.0 - 0.18 * np.exp(-np.clip(r - 0.10, 0, 1) / 0.010) * (h < 0.01)                      # shade where brim meets crown
    edge = 1.0 - 0.15 * np.clip((r - 0.150) / 0.012, 0, 1) * (h < 0.02)
    col = (grain * blot * light * under * crease * brim * edge)[:, None] * FELT_LIN[None, :]
    rib = S > 5.5
    sheen = 0.9 + 0.25 * np.clip(np.sin(h * 2 * math.pi / 0.004), -1, 1) * 0.3 + 0.1 * vnoise(P, 400.0, 9.0)
    az = np.arctan2(P[:, 0], -(P[:, 1] - ay))
    bow = np.exp(-((az - math.radians(100)) / 0.10) ** 2)                                           # flat bow on his left
    rc = (sheen * (1.0 + 0.5 * bow))[:, None] * RIBBON_LIN[None, :]
    return np.where(rib[:, None], rc, col).astype(np.float32)


# ---------------------------------------------------------------------------------------------
# kits
# ---------------------------------------------------------------------------------------------
TAN = (1.05, 0.93, 0.85)              # the kits' "outdoor work" tan on the MakeHuman skin (extras_kit_bake)


def bake_man():
    base = (skin_path("young_caucasian_male/young_lightskinned_male_diffuse.png"), TAN)
    looks = {
        "H2": dict(no_ticks=True, eye_tex="brownlight_eye.png", iris=(0.055, 0.028, 0.014), skin=skin_path("middleage_caucasian_male/middleage_lightskinned_male_diffuse.png"), tan=(1.06, 0.90, 0.79),
                   base=base, hairzone=(0.45, (0.06, 0.05, 0.045)), shadow=0.20),
        "H3": dict(no_ticks=True, eye_tex="blue_eye.png", iris=(0.034, 0.052, 0.068), skin=skin_path("middleage_caucasian_male/middleage_lightskinned_male_diffuse.png"), tan=(1.10, 0.90, 0.84),
                   base=base, hairzone=(0.0, (0.3, 0.25, 0.2)), extra=ruddy),
        "H4": dict(no_ticks=True, eye_tex="blue_eye.png", iris=(0.034, 0.052, 0.068), skin=skin_path("old_caucasian_male/old_lightskinned_male_diffuse.png"), tan=(1.03, 0.95, 0.90),
                   base=base, hairzone=(0.0, (0.3, 0.25, 0.2)), brow=(0.62, 0.61, 0.58)),
        "H5": dict(no_ticks=True, eye_tex="brownlight_eye.png", white=(0.32, 0.29, 0.255), lid=0.82, lash_col=(0.014, 0.010, 0.008), iris=(0.036, 0.020, 0.012), skin=skin_path("middleage_african_male/middleage_darkskinned_male_diffuse.png"), tan=(1.0, 1.0, 1.0),
                   base=base, hairzone=(0.55, (0.012, 0.010, 0.009)), eye_r=(0.0034, 0.0012), eye_notskin=True, eye_gain=(0.92, 0.90, 0.86)),
    }
    faces = paint_heads(looks)
    paint_dark_hands(looks["H5"], "sweeper")
    # the scalp swatch = the upper forehead of the two men who can be bald
    scalp = scalp_colour(faces, ("H3", "H4"), ("H2", "H3", "H4"))
    paint_hair_swatch(scalp)
    paint_mesh(bpy.data.objects["hat_softfelt"], CFG["hats_block"], felt_colour)
    p14()["p14_paint"]()
    write_blocks()


def ruddy(P, col, S):
    """Stout man: red cheeks and nose."""
    m = np.exp(-(((np.abs(P[:, 0]) - 0.040) / 0.022) ** 2 + ((P[:, 2] - (CFG["eye_z"] - 0.045)) / 0.022) ** 2)) * (P[:, 1] < -0.05)
    m = np.maximum(m, 0.8 * np.exp(-((P[:, 0] / 0.014) ** 2 + ((P[:, 2] - (CFG["eye_z"] - 0.040)) / 0.016) ** 2)) * (P[:, 1] < -0.09))
    return col * (1 - 0.30 * m[:, None]) + col * np.array((1.25, 0.72, 0.70), np.float32) * 0.30 * m[:, None]


STRAW_LIN = srgb_to_lin(np.array((0.80, 0.69, 0.46)))
PETALS = [srgb_to_lin(np.array(c)) for c in ((0.80, 0.42, 0.50), (0.93, 0.88, 0.74), (0.33, 0.45, 0.22), (0.72, 0.20, 0.22),
                                              (0.90, 0.80, 0.52), (0.30, 0.42, 0.20), (0.82, 0.50, 0.58))]


def straw_colour_fn(ob):
    fl = np.array(ob["flowers"]).reshape(-1, 3)
    n_fl = len(fl)

    def fn(P, N, S):
        ay = head_axis_y()
        zb = band_z(0.0)
        h = P[:, 2] - zb
        r = np.hypot(P[:, 0], P[:, 1] - ay)
        az = np.arctan2(P[:, 0], -(P[:, 1] - ay))
        flat = np.abs(N[:, 2]) > 0.6
        weave = np.where(flat, np.sin(r * 2 * math.pi / 0.0065), np.sin(h * 2 * math.pi / 0.0065))
        cross = np.sin(az * 46.0)
        tex = 0.93 + 0.07 * weave + 0.035 * cross + 0.05 * (vnoise(P, 500.0, 2.0) - 0.5)
        blot = 0.94 + 0.12 * vnoise(P, 45.0, 4.0)
        light = 0.84 + 0.16 * np.clip(N[:, 2] * 0.6 + 0.6, 0, 1)
        under = 1.0 - 0.20 * np.exp(-np.clip(h - FLOWERHAT["band"], 0, 1) / 0.010) * (h > 0.004)
        brim = 1.0 - 0.20 * np.exp(-np.clip(r - r[flat].min() if flat.any() else r, 0, 1) / 0.012) * (h < 0.006)
        col = (tex * blot * light * under * brim)[:, None] * STRAW_LIN[None, :]
        rib = S > 5.5
        rc = (0.9 + 0.1 * np.sin(h * 2 * math.pi / 0.004) + 0.1 * vnoise(P, 400.0, 9.0))[:, None] * srgb_to_lin(np.array((0.20, 0.24, 0.36)))[None, :]
        col = np.where(rib[:, None], rc, col)
        flw = S < 0.5
        if flw.any():
            d = np.linalg.norm(P[:, None, :] - fl[None, :, :], axis=2)
            k = d.argmin(1)
            dd = d[np.arange(len(P)), k] / FLOWERHAT["flower_r"]
            pal = np.array(PETALS)[k % len(PETALS)]
            green = np.isin(k % len(PETALS), (2, 5))
            ang = np.arctan2(P[:, 2] - fl[k, 2], (P[:, 0] - fl[k, 0]))
            petal = 0.82 + 0.18 * np.cos(ang * 5.0) * np.clip(dd, 0, 1)
            shade = (0.70 + 0.40 * np.clip(1.0 - dd, 0, 1)) * petal
            fc = pal * shade[:, None]
            heart = (dd < 0.28) & ~green
            fc = np.where(heart[:, None], srgb_to_lin(np.array((0.85, 0.66, 0.20)))[None, :], fc)
            col = np.where(flw[:, None], fc, col)
        return col.astype(np.float32)
    return fn


def blush(P, col, S):
    m = np.exp(-(((np.abs(P[:, 0]) - 0.036) / 0.020) ** 2 + ((P[:, 2] - (CFG["eye_z"] - 0.042)) / 0.018) ** 2)) * (P[:, 1] < CFG["axis_y"] - 0.04)
    return col * (1 - 0.22 * m[:, None]) + col * np.array((1.22, 0.78, 0.80), np.float32) * 0.22 * m[:, None]


def unband(P, col):
    """W3: nothing left of the dark band (today's baked shading + the skin photo's brows and red lids) across
    eyes and temples. Every texel between the cheek and the forehead takes the colour interpolated between
    the VISIBLE skin just below and just above it in the same direction from the head axis, so the edges match
    in hue and brightness all the way round; the skin photo's fine grain stays. Hidden texels (inside of the
    mouth and the lids) are never sampled: they turned an earlier version red. -> (colour, lid skin)"""
    me = bpy.data.objects["TMP_canon"].data
    me.calc_loop_triangles()
    bvh = BVHTree.FromPolygons([tuple(v.co) for v in me.vertices], [tuple(t.vertices) for t in me.loop_triangles])
    zr, ay = P[:, 2] - CFG["eye_z"], CFG["axis_y"]
    phi = np.degrees(np.arctan2(P[:, 0], -(P[:, 1] - ay)))
    lw = np.array((0.2126, 0.7152, 0.0722), np.float32)
    zone = np.nonzero((np.abs(phi) < 84) & (zr > -0.040) & (zr < 0.048))[0]
    seen = np.zeros(len(P), bool)
    for i in zone:
        a = math.radians(phi[i])
        d = Vector((math.sin(a), -math.cos(a), 0.0))
        h = bvh.ray_cast(Vector(P[i]) + d * 0.15, -d, 0.2)
        seen[i] = h[0] is not None and (h[0] - Vector(P[i])).length < 0.0015
    grid = np.arange(-80, 81, 4.0)
    lo = seen & (zr > -0.034) & (zr < -0.022)
    up = seen & (zr > 0.030) & (zr < 0.042)

    def around(m):
        r = np.full((len(grid), 3), np.nan)
        for k, g in enumerate(grid):
            q = m & (np.abs(phi - g) < 9)
            if q.sum() >= 12:
                r[k] = np.median(col[q], axis=0)
        ok = ~np.isnan(r[:, 0])
        r = np.stack([np.interp(grid, grid[ok], r[ok, c]) for c in range(3)], 1)
        e = np.pad(r, ((2, 2), (0, 0)), mode="edge")
        return sum(w * e[2 + o:len(e) - 2 + o] for o, w in ((-2, 0.1), (-1, 0.2), (0, 0.4), (1, 0.2), (2, 0.1)))
    L, U = around(lo), around(up)
    at = lambda T: np.stack([np.interp(phi, grid, T[:, c]) for c in range(3)], 1)
    k = np.clip((zr + 0.028) / 0.064, 0, 1)
    k = (k * k * (3 - 2 * k))[:, None]
    ref = at(L) * (1 - k) + at(U) * k
    # fine grain: brightness against the mean of the 5 mm round it
    lum = col @ lw
    kd = KDTree(len(zone))
    for j, i in enumerate(zone):
        kd.insert(Vector(P[i]), j)
    kd.balance()
    grain = np.ones(len(P))
    zl = lum[zone]
    for i in zone:
        n = [t[1] for t in kd.find_range(Vector(P[i]), 0.005)]
        grain[i] = lum[i] / max(1e-4, zl[n].mean())
    grain = np.clip(1.0 + 0.5 * (grain - 1.0), 0.92, 1.08)
    sm = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))
    band = (sm((zr + 0.028) / 0.010) * sm((0.036 - zr) / 0.010) * sm((82 - np.abs(phi)) / 10))[:, None]
    new = ref * grain[:, None]
    ax = np.abs(P[:, 0])
    brow = 0.17 * np.exp(-((zr - 0.0095) / 0.0050) ** 2) * np.exp(-((ax - 0.027) / 0.016) ** 2)      # soft shade under the brow
    lid = 0.07 * np.exp(-((zr + 0.0110) / 0.0045) ** 2) * np.exp(-((ax - 0.030) / 0.014) ** 2)       # and under the eye
    new = new * (1 - (brow + lid)[:, None] * np.array((0.85, 1.0, 1.05)))
    print("UNBAND visible texels below / above:", int(lo.sum()), int(up.sum()), "sRGB",
          [tuple(np.round(lin_to_srgb(T[len(grid) // 2 + o]) * 255).astype(int)) for T in (L, U) for o in (-12, 0, 12)])
    return (col * (1 - band) + new * band).astype(np.float32), (at(L)[zone].mean(0) * 0.5 + at(U)[zone].mean(0) * 0.5).astype(np.float32)


def soften(P, col, S):
    """W3, the old woman: no dark brow band left from the skin photo, a little colour in cheeks and lips."""
    zr = P[:, 2] - CFG["eye_z"]
    lw = np.array((0.2126, 0.7152, 0.0722), np.float32)
    front = P[:, 1] < CFG["axis_y"] - 0.02
    fh = front & (zr > 0.026) & (zr < 0.045) & (np.abs(P[:, 0]) < 0.03)
    ref = np.median(col[fh], axis=0)
    ax = np.abs(P[:, 0])
    t = np.clip((ax - 0.010) / 0.033, 0, 1)
    zc = 0.0165 + 0.0048 * np.sin(math.pi * t * 0.85) - 0.004 * t ** 3
    br = (0.50 * np.exp(-((zr - zc) / (0.0017 * (1 - 0.4 * t))) ** 2) * (ax > 0.009) * (ax < 0.044) * front)[:, None]
    col = col * (1 - br) + np.array((0.24, 0.205, 0.175), np.float32) * br
    ck = 0.20 * np.exp(-(((ax - 0.036) / 0.020) ** 2 + ((zr + 0.042) / 0.016) ** 2)) * (P[:, 1] < CFG["axis_y"] - 0.04)
    col = col * (1 - ck[:, None]) + col * np.array((1.20, 0.80, 0.80), np.float32) * ck[:, None]
    rg = (S[:, 0] / np.maximum(S[:, 1], 1e-4)) / np.median(S[fh, 0] / S[fh, 1])
    lip = np.clip((rg - 1.12) / 0.15, 0, 1) * (ax < 0.028) * (zr < -0.052) * (zr > -0.085) * front * 0.55
    return (col * (1 - lip[:, None]) + col * np.array((1.12, 0.74, 0.76), np.float32) * lip[:, None]).astype(np.float32)


def bake_woman():
    base = (skin_path("young_caucasian_female/young_lightskinned_female_diffuse.png"), (1.03, 0.96, 0.92))
    looks = {
        "W2": dict(eye_tex="blue_eye.png", iris=(0.028, 0.038, 0.048), skin=skin_path("young_caucasian_female/young_lightskinned_female_diffuse.png"), tan=(1.03, 0.975, 0.95),
                   base=base, hairzone=(0.30, (0.06, 0.05, 0.045)), extra=blush, own_brows=dict(col=(0.11, 0.075, 0.05), a=0.7)),
        "W3": dict(eye_tex="brownlight_eye.png", iris=(0.055, 0.032, 0.014), skin=skin_path("old_caucasian_female/old_lightskinned_female_diffuse.png"), tan=(1.04, 0.95, 0.90),
                   base=base, hairzone=(0.0, (0.3, 0.25, 0.2)), own_brows=dict(col=(0.26, 0.235, 0.21), a=0.0, w=0.0017, z=0.0165, arch=0.0048, clear=(0.0045, 0.006)), shade_floor=0.86, pre=unband, extra=soften),
        "W4": dict(eye_tex="brownlight_eye.png", white=(0.32, 0.29, 0.255), lid=0.82, lash_col=(0.014, 0.010, 0.008), iris=(0.036, 0.020, 0.012), skin=skin_path("young_african_female/young_darkskinned_female_diffuse.png"), tan=(1.0, 1.0, 1.0),
                   base=base, hairzone=(0.55, (0.012, 0.010, 0.009)), eye_r=(0.0034, 0.0012), eye_notskin=True,
                   eye_gain=(0.92, 0.90, 0.86), own_brows=dict(col=(0.010, 0.008, 0.007), a=0.75)),
    }
    paint_heads(looks)
    paint_dark_hands(dict(looks["W4"], own_brows=None), "basket")
    paint_hair_swatch(None)
    hat = bpy.data.objects["hat_flowerstraw"]
    paint_mesh(hat, CFG["hats_block"], straw_colour_fn(hat))
    p14()["p14_paint"]()
    write_blocks()


def freckles(P, col, S):
    zr = P[:, 2] - CFG["eye_z"]
    region = (np.clip((zr + 0.060) / 0.012, 0, 1) * np.clip((0.004 - zr) / 0.010, 0, 1) * (np.abs(P[:, 0]) < 0.052)
              * (P[:, 1] < CFG["axis_y"] - 0.055))
    dots = np.clip((vnoise(P, 1500.0, 11.0) - 0.60) / 0.10, 0, 1) * np.clip((vnoise(P, 420.0, 5.0) - 0.30) / 0.2, 0, 1)
    m = (region * dots * 0.55)[:, None]
    return col * (1 - m) + col * np.array((0.78, 0.56, 0.42), np.float32) * m


def bake_boy():
    base = (skin_path("young_caucasian_male/young_lightskinned_male_diffuse.png"), (1.06, 0.96, 0.90))
    looks = {"B2": dict(eye_tex="brownlight_eye.png", iris=(0.055, 0.032, 0.014), chin_floor=0.85, skin=skin_path("young_caucasian_male/young_lightskinned_male_diffuse.png"), tan=(1.05, 0.975, 0.93),
                        base=base, hairzone=(0.30, (0.07, 0.05, 0.04)), extra=freckles)}
    paint_heads(looks)
    write_blocks()


BAKE = {"man": bake_man, "woman": bake_woman, "boy": bake_boy}


def export_parts():
    arm = rig()
    obs = part_objects()
    ad = arm.animation_data
    if ad:
        ad.action = None
        for tr in ad.nla_tracks:
            tr.mute = True
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0); pb.scale = (1, 1, 1)
    for c in (bpy.data.collections[PCOLL], bpy.data.collections[CFG["coll"]]):
        c.hide_viewport = False
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in obs + [arm]:
        o.hide_set(False); o.hide_viewport = False
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    path = os.path.join(PWORK, KIT + "-parts.glb")
    fmt = [i.identifier for i in bpy.ops.export_scene.gltf.get_rna_type().properties["export_image_format"].enum_items]
    import logging
    logging.disable(logging.INFO)                      # the exporter logs one line per mesh
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_texcoords=True, export_normals=True, export_tangents=False, export_attributes=True,
        export_vertex_color="NONE", export_materials="EXPORT",
        export_image_format="NONE" if "NONE" in fmt else "JPEG",
        export_skins=True, export_influence_nb=4, export_def_bones=False, export_leaf_bone=False,
        export_animations=False, export_morph=False, export_rest_position_armature=True)
    logging.disable(logging.NOTSET)
    print("PARTS GLB", path, os.path.getsize(path), "bytes;", len(obs), "parts")


def run_bake():
    BLOCKS_OUT.clear()
    BAKE[KIT]()
    paint_today_eyes()
    with kit_lib()["win_ctx"]():
        export_parts()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SRC, "extras-parts-%s.blend" % KIT), copy=False)
