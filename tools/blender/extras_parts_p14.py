"""
People, round 3, P14 session 1 (PLAN.md P14.7): LOOK FIXES of the parts kits.
  * woman: bare hair `hair_lowbun`, `hair_highbun` (+ `_lo`): side parting on her left, waves, hair
    over the upper half of the ears, hairline lying on the skin, a real bun.
  * man: `moust_H1`, `moust_H2`, `moust_H4`, `moust_H5` (+ `_lo`): small, above the lip, soft edge
    (the rim vertices are slot 0 with the head's own skin painted under them, the middle is slot 4:
    the scene's tint is worked out per vertex, so it fades out over the rim).

Used in two ways:
  1. full rebuild: extras_parts.py (build_woman / build_man) and extras_parts_bake.py (bake_*) exec
     this file and call p14_build() / p14_paint();
  2. only these parts, on the finished parts file (nothing else re-made, so nothing else can move):
        1st execute: bpy.ops.wm.open_mainfile(filepath=".../source/extras-parts-<kit>.blend")
        2nd execute: PARTS_KIT = "woman"   # or "man"
                     exec(open(r"<project>/tools/blender/extras_parts_p14.py").read()); p14_only()
     then extras_parts_merge.py <kit> outside Blender.
New texels: one free atlas block per kit (wc (2, 1), man (1, 2)): no old texel changes. The boy's bare
hair and `moust_H3` keep using the old swatches.
"""
import os, math

if "build_woman" not in globals():
    KIT = PARTS_KIT = globals().get("PARTS_KIT", "woman")
    _R = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk\tools\blender"
    exec(open(os.path.join(_R, "extras_parts.py"), encoding="utf-8").read())
    exec(open(os.path.join(_R, "extras_parts_bake.py"), encoding="utf-8").read())

P14_BLOCK = {"woman": (2, 1), "man": (1, 2)}
LUM0 = 0.0715                          # mean luminance of the painted hair: the scene's hair tints are tuned to it


def p14_rect(x0, y0, x1, y1):
    """Pixel rect (y down) in the kit's P14 block -> Blender UV rect."""
    b = P14_BLOCK[KIT]
    return ((b[0] * 512 + x0) / 2048.0, 1 - (b[1] * 512 + y1) / 2048.0, (b[0] * 512 + x1) / 2048.0, 1 - (b[1] * 512 + y0) / 2048.0)


# ---------------------------------------------------------------------------------------------
# 1. the woman's bare hair
# ---------------------------------------------------------------------------------------------
PART_AZ = 22.0                         # the parting, degrees to her left of the front
SEAM_AZ = 188.0                        # texture seam: down the back, behind the bun
POLE = (160.0, 70.0)                   # where all columns meet (the back end of the parting), az / el
# lower edge of the hair: azimuth (+ = her left) -> elevation. Highest at the parting; on her right the hair sweeps
# lower over the corner of the forehead and the temple, on her left it goes back more steeply.
RIM_EL = ((-180, -58), (-150, -55), (-140, -50), (-131, -39), (-122, -33), (-108, -31), (-98, -30), (-88, -27), (-79, -21), (-60, 2),
          (-41, 17.5), (-23, 25.5), (-4, 31.5), (15, 35.5), (22, 36), (30, 33), (45, 25), (62, 6), (71, -7), (80, -19), (88, -26), (98, -30), (108, -31),
          (122, -33), (131, -39), (140, -50), (150, -55), (180, -58))
COLS = (22, 30, 45, 62, 80, 98, 118, 142, 166, 190, 214, 240, 262, 281, 300, 319, 337, 356, 374)
ROWS = (0.0, 0.06, 0.20, 0.40, 0.62, 0.84)
COLS_LO = (22, 47, 72, 98, 142, 188, 236, 262, 290, 312, 336, 359)
ROWS_LO = (0.0, 0.14, 0.50)
HAIRDO = {"hair_lowbun": dict(y=28, bun=(180.0, -16.0), bun_r=(0.046, 0.040), bun_h=0.036, bun_x=28, full=0.015, waves=5.0, crimp=0.0, ridge=0.0024),
          "hair_highbun": dict(y=196, bun=(180.0, 46.0), bun_r=(0.043, 0.041), bun_h=0.038, bun_x=160, full=0.016, waves=7.0, crimp=1.0, ridge=0.0013)}


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def side_a(az):
    """0 at the parting .. 1 at the middle of the back, over either side (arrays)."""
    d = _wrap(np.asarray(az, float) - PART_AZ)
    return np.where(d >= 0, d / (180.0 - PART_AZ), -d / (180.0 + PART_AZ))


def wave_phase(a, t, n):
    return 2 * math.pi * (a * n + 0.9 * t)


def skull_r(C, az, el):
    """Skull radius seen from C (degrees), without the ear."""
    r = (skull_point(C, math.radians(az), math.radians(el), 0.0) - C).length
    if 58 < abs(_wrap(az)) < 122 and el < 12:
        r = min(r, 0.078)
    return r


def bun_t(cfg):
    """Where (t on the back column) the bun sits: the strands run there."""
    lo, hi = -58.0, 180.0 - POLE[1]                    # over the crown from the nape
    return (cfg["bun"][1] - lo) / (hi - lo)


def build_bun_hair(name, lo=False):
    cfg = HAIRDO[name]
    C = Vector((0.0, head_axis_y(), CFG["eye_z"] + 0.005))
    R = Rings()
    sh = p14_rect(28, cfg["y"], 484, cfg["y"] + 156)
    azs = COLS_LO if lo else COLS
    k0 = next(i for i, a in enumerate(azs) if a >= SEAM_AZ)       # unroll from the seam
    azs = [a - 360.0 for a in azs[k0:]] + list(azs[:k0])
    rows = ROWS_LO if lo else ROWS
    pd = _dir(math.radians(POLE[0]), math.radians(POLE[1]))
    rx, ry = zip(*RIM_EL)

    def uv(az, t):
        u = (az - (azs[0])) / 360.0
        return (sh[0] + (sh[2] - sh[0]) * u, sh[1] + (sh[3] - sh[1]) * t)

    def surf(az, t):
        d0 = _dir(math.radians(az), math.radians(float(np.interp(_wrap(az), rx, ry))))
        ang = d0.angle(pd)
        d = (d0 * math.sin((1 - t) * ang) + pd * math.sin(t * ang)) / math.sin(ang)
        el = math.degrees(math.asin(max(-1, min(1, d.z))))
        a2 = math.degrees(math.atan2(d.x, -d.y))
        r = skull_r(C, a2, el)
        if t <= 0:
            return C + d * (r + (0.0030 * (1 - smooth01((abs(_wrap(az)) - 50.0) / 25.0)) if lo else 0.0) - 0.0010 + 0.0025 * smooth01((abs(_wrap(az)) - 125.0) / 20.0)
                            + 0.0016 * (1 - smooth01((abs(_wrap(az)) - 30.0) / 30.0)))
        off = float(np.interp(t, (0.0, 0.06, 0.2, 0.4, 0.62, 0.84, 1.0), (0.0, 0.0055, 0.0090, 0.0115, 0.0120, 0.0105, 0.0095)))
        off += 0.0025 if lo else 0.0                           # far: the flat sides between few corners cut in
        off += cfg["full"] * math.exp(-((abs(_wrap(a2)) - 92.0) / 30.0) ** 2 - ((el + 14.0) / 32.0) ** 2) * min(1.0, t / 0.06 if not lo else 1.0)
        a = float(side_a(az))
        fade = smooth01((t - 0.04) / 0.14) * smooth01(a / 0.10) * smooth01((1.0 - a) / 0.2)
        off += cfg["ridge"] * fade * math.sin(float(wave_phase(a, t, cfg["waves"])))
        if abs(_wrap(az - PART_AZ)) < 1.0 and t < 0.9:
            off -= 0.0035 * smooth01(t / 0.05)                 # the parting's groove
        return C + d * (r + off)
    rings = []
    for t in rows:
        pts = [surf(az, t) for az in azs]
        rings.append(R.ring(pts, [uv(az, t) for az in azs] + [uv(azs[0] + 360.0, t)], SLOT["hair"]))
    for a, b in zip(rings[:-1], rings[1:]):
        R.strip(a, b)
    pole = C + pd * (skull_r(C, *POLE) + 0.0095)
    ip, u0 = len(R.v), rings[-1]
    R.v.append(tuple(pole)); R.slot.append(SLOT["hair"])
    for k in range(len(azs)):
        R.f.append((u0[0] + k, u0[0] + (k + 1) % len(azs), ip))
        um = (u0[1][k][0] + u0[1][k + 1][0]) / 2
        R.uv.append([u0[1][k], u0[1][k + 1], (um, sh[3])])
    nshell = len(R.f)
    # ---- the bun: a soft flattened knot standing on the hair
    br = p14_rect(cfg["bun_x"], 364, cfg["bun_x"] + 120, 484)
    ax = _dir(math.radians(cfg["bun"][0]), math.radians(cfg["bun"][1]))
    if name == "hair_lowbun":
        ax = (ax + Vector((0, 0, 0.12))).normalized()
    d = _dir(math.radians(cfg["bun"][0]), math.radians(cfg["bun"][1]))
    base = C + d * (skull_r(C, *cfg["bun"]) + 0.008)
    ex = Vector((1, 0, 0)); ez = ax.cross(ex).normalized()
    ez = ez if ez.z > 0 else -ez
    S = 8 if not lo else 6
    prof = ((0.86, -0.006), (1.0, 0.45), (0.66, 0.90)) if not lo else ((0.80, -0.022), (0.95, 0.66))
    prof = [(r, (h * cfg["bun_h"] if h > 0 else h)) for r, h in prof]
    rr = (1.0, 0.80, 0.42) if not lo else (1.0, 0.55)

    def buv(q, th):
        return ((br[0] + br[2]) / 2 + (br[2] - br[0]) * 0.47 * q * math.cos(th), (br[1] + br[3]) / 2 + (br[3] - br[1]) * 0.47 * q * math.sin(th))
    brs = []
    for (r, h), q in zip(prof, rr):
        ths = [2 * math.pi * (k + 0.5) / S for k in range(S)]
        pts = [base + ax * h + ex * (cfg["bun_r"][0] * r * math.cos(th)) + ez * (cfg["bun_r"][1] * r * math.sin(th)) for th in ths]
        brs.append(R.ring(pts, [buv(q, th) for th in ths], SLOT["hair"]))
    for a, b in zip(brs[:-1], brs[1:]):
        R.strip(a, b, wrap_uv=False)
    R.fan(brs[-1], base + ax * cfg["bun_h"], buv(0, 0), SLOT["hair"])

    def orient(i0, i1, centre):
        s = 0.0
        for f in R.f[i0:i1]:
            p = [Vector(R.v[v]) for v in f]
            s += (p[1] - p[0]).cross(p[2] - p[0]).dot(sum(p, Vector()) / len(p) - centre)
        if s < 0:
            for k in range(i0, i1):
                R.f[k] = tuple(reversed(R.f[k])); R.uv[k] = list(reversed(R.uv[k]))
    orient(0, nshell, C)
    orient(nshell, len(R.f), base + ax * cfg["bun_h"] * 0.4)
    ob = new_rigid(name + ("_lo" if lo else ""), R.v, R.f, R.uv, R.slot)
    print("HAIR", ob.name, "tris", tris_of(ob.data), "bun %.0f x %.0f mm, proud %.0f mm" % (cfg["bun_r"][0] * 2000, cfg["bun_r"][1] * 2000, cfg["bun_h"] * 1000))
    return ob


def _noise1(x, seed):
    """Smooth 1-D value noise 0..1 (any array)."""
    i = np.floor(x); f = x - i; f = f * f * (3 - 2 * f)
    h = lambda k: np.modf(np.abs(np.sin((k + seed * 17.3) * 127.1) * 43758.5453))[0]
    return h(i) * (1 - f) + h(i + 1) * f


def paint_bun_hair(name):
    cfg = HAIRDO[name]
    azs0 = [a for a in COLS if a >= SEAM_AZ][0] - 360.0
    tb = bun_t(cfg)
    store = {}

    def shell(u, v):
        az = azs0 + 360.0 * u
        t = np.clip(v, 0, 1)
        a = np.clip(side_a(az), 0, 1)
        left = _wrap(az - PART_AZ) >= 0
        ph = wave_phase(a, t, cfg["waves"])
        # strands leave the parting at height t0 and gather at the bun
        sid = tb + (t - tb) / (1.0 - 0.62 * a ** 1.5) + 0.022 * np.sin(ph + 1.2) * np.clip(a / 0.1, 0, 1) + np.where(left, 3.7, 0.0)
        n = 0.0
        for f, amp, st in ((9, 0.12, 1.5), (26, 0.12, 3.0), (60, 0.09, 5.0)):
            n = n + amp * (_noise1(sid * f + 0.35 * np.sin(a * st), f) - 0.5) * 2
        if cfg["crimp"]:                                   # fine close waves: a softer, fuller texture
            n = n + 0.05 * np.sin(a * 2 * math.pi * 21 + 1.6 * np.sin(sid * 9)) * np.clip(a / 0.08, 0, 1)
        n = n * (1 - 0.75 * np.clip((a - 0.80) / 0.15, 0, 1))          # the two sides meet quietly at the back
        fade = np.clip((t - 0.05) / 0.12, 0, 1) * np.clip(a / 0.10, 0, 1) * np.clip((1 - a) / 0.25, 0, 1)
        w = np.sin(ph) + 0.35 * np.sin(2 * ph + 0.6)
        lum = (1.0 + n) * (1.0 + 0.26 * w * fade)
        # the parting: a thin light line between two darker roots
        dpx = np.abs(_wrap(az - PART_AZ)) * (1.0 - 0.75 * t)                # degrees, narrowing to the crown
        on = np.clip((0.93 - t) / 0.08, 0, 1)
        lum = lum * (1 - 0.28 * np.exp(-((dpx - 4.0) / 2.6) ** 2) * on)
        line = np.exp(-(dpx / 0.85) ** 2) * on * (0.55 + 0.45 * _noise1(t * 40, 8))
        lum = lum * (1 - line) + 1.55 * line
        # the hairline: thin single strands with light between them, over the ears a dark underside
        z = np.abs(_wrap(az))
        ear = np.clip((z - 62) / 10, 0, 1) * np.clip((128 - z) / 10, 0, 1)
        thin = np.clip(1 - t / (0.045 + 0.035 * _noise1(az * 0.9, 5)), 0, 1) * (1 - ear)
        lum = lum * (1 - thin) + thin * (1.15 + 1.5 * _noise1(az * 2.1, 9))
        lum = lum * (1 - 0.45 * ear * np.clip(1 - t / 0.05, 0, 1))
        # shade round the foot of the bun
        dq = np.hypot(_wrap(az - 180.0) / (30.0 if tb < 0.5 else 60.0), (t - tb) / 0.20)
        lum = lum * (1 - 0.38 * np.exp(-((dq - 0.9) / 0.35) ** 2))
        store["m"] = float(lum.mean())
        return np.clip(lum / store["m"], 0.30, 2.4)[:, :, None] * np.array(HAIR_LIN, np.float32)

    def bun(u, v):
        x, y = (u - 0.5) / 0.47, (v - 0.5) / 0.47
        q, th = np.clip(np.hypot(x, y), 0, 1.05), np.arctan2(y, x)
        sp = q * 2.1 - th / (2 * math.pi)                   # one strand of hair wound round
        sw = sp - np.floor(sp)
        coil = 0.62 + 0.50 * np.sin(math.pi * np.clip(sw, 0, 1)) ** 0.7
        n = 0.22 * (_noise1(sw * 9 + np.floor(sp) * 11, 3) - 0.5) * 2 + 0.14 * (_noise1(sw * 24 + np.floor(sp) * 31, 4) - 0.5) * 2
        if cfg["crimp"]:
            n = n + 0.08 * np.sin(th * 16 + 6 * sw)
        lum = coil * (1 + n) * (1 - 0.42 * np.clip((q - 0.72) / 0.28, 0, 1))
        return np.clip(1.02 * lum / float(lum[q < 1].mean()) * 0.97, 0.30, 2.0)[:, :, None] * np.array(HAIR_LIN, np.float32)
    paint_rect(P14_BLOCK["woman"], p14_rect(28, cfg["y"], 484, cfg["y"] + 156), shell)
    paint_rect(P14_BLOCK["woman"], p14_rect(cfg["bun_x"], 364, cfg["bun_x"] + 120, 484), bun)


# ---------------------------------------------------------------------------------------------
# 2. moustaches
# ---------------------------------------------------------------------------------------------
# half width, lip line (where the lips meet, measured on the head mesh), height in the middle, thickness
MOUST = {"H1": dict(hw=0.0250, lip=1.5495, h=0.0105, th=0.0022, cell=(0, 0)),
         "H2": dict(hw=0.0245, lip=1.5450, h=0.0105, th=0.0024, cell=(1, 0)),
         "H4": dict(hw=0.0265, lip=1.5420, h=0.0115, th=0.0034, cell=(0, 1)),
         "H5": dict(hw=0.0255, lip=1.5490, h=0.0110, th=0.0022, cell=(1, 1))}
M_PAD = 0.0030                         # the skin rim round the hair (metres)


def m_rect(cell):
    return p14_rect(28 + cell[0] * 232, 28 + cell[1] * 120, 252 + cell[0] * 232, 136 + cell[1] * 120)


def m_outline(m, ax):
    """Bottom and top (z) of the hair at |x| / hw = ax (array or number)."""
    ax = np.clip(ax, 0, 1)
    bot = m["lip"] + 0.0036 + 0.0006 * ax ** 2
    top = m["lip"] + 0.0036 + m["h"] * (1 - 0.10 * np.exp(-(ax / 0.10) ** 2)) * (1 - 0.62 * ax ** 1.7)
    return bot, top


def build_small_moustache(h, lo=False):
    m = MOUST[h]
    name = "moust_" + h + ("_lo" if lo else "")
    tree = bvh_of(bpy.data.objects["head_" + h + ("_lo" if lo else "")])
    near = bvh_of(bpy.data.objects["head_" + h])
    xs = (-1, -0.80, -0.50, -0.2, 0.0, 0.2, 0.50, 0.80, 1) if not lo else (-1, -0.6, 0.0, 0.6, 1)
    X0, Z0 = m["hw"] + M_PAD, m["lip"] + 0.0036 - M_PAD
    W, H = 2 * X0, m["h"] + 2 * M_PAD
    r = m_rect(m["cell"])
    v, f, uv, sl = [], [], [], []
    rows = 4 if not lo else 3
    for i in range(rows):
        s = i / (rows - 1)
        for x in xs:
            ax = min(1.0, abs(x))
            b, t = m_outline(m, ax)
            rim = i in (0, rows - 1) or ax == 1
            if i == 0:
                z = b - M_PAD * 0.8
            elif i == rows - 1:
                z = min(t + M_PAD * 0.8, Z0 + H)
            else:
                g = (0.30, 0.80)[i - 1] if rows == 4 else 0.5
                z = b + (t - b) * g
            px = x * X0 if ax == 1 else x * m["hw"]
            hit = tree.ray_cast(Vector((px, -0.5, z)), Vector((0, 1, 0)), 0.7)
            n = (hit[1] + Vector((0, -0.8, 0))).normalized()
            off = 0.0005 if rim else 0.0008 + m["th"] * (1 - 0.6 * ax ** 2)
            if lo:
                off += 0.0004 if rim else 0.0022                   # few corners: stand clear of the flat far face
            v.append(tuple(hit[0] + n * off))
            sl.append(SLOT["none"] if rim else SLOT["hair"])
            uv.append((r[0] + (r[2] - r[0]) * (px + X0) / W, r[1] + (r[3] - r[1]) * min(1, max(0, (z - Z0) / H))))
    n = len(xs)
    F, U = [], []
    for i in range(rows - 1):
        for k in range(n - 1):
            q = (i * n + k, i * n + k + 1, (i + 1) * n + k + 1, (i + 1) * n + k)
            F.append(q); U.append([uv[c] for c in q])
    ob = new_rigid(name, v, F, U, np.array(sl, np.float32))
    nm = np.mean([p.normal.y for p in ob.data.polygons])
    if nm > 0:
        ob.data.flip_normals()
    ob.data.update()
    b, t = m_outline(m, np.linspace(0, 1, 50))
    print("MOUST", name, "tris", tris_of(ob.data), "hair %.0f x %.1f mm, lower edge %.1f mm above the lip line" % (m["hw"] * 2000, (t - b).max() * 1000, (b.min() - m["lip"]) * 1000))
    return ob


def paint_moustache(h):
    m = MOUST[h]
    tree_ob = bpy.data.objects["head_" + h]
    me = tree_ob.data
    me.calc_loop_triangles()
    tv = [tuple(t.vertices) for t in me.loop_triangles]
    tl = np.array([t.loops[:] for t in me.loop_triangles])
    co, luv = coords(me), loop_uvs(me)
    bvh = BVHTree.FromPolygons([tuple(c) for c in co], tv)
    atlas = load_lin(P14_ATLAS)
    X0, Z0 = m["hw"] + M_PAD, m["lip"] + 0.0036 - M_PAD
    W, H = 2 * X0, m["h"] + 2 * M_PAD

    def skin_at(x, z):
        hit = bvh.ray_cast(Vector((x, -0.5, z)), Vector((0, 1, 0)), 0.7)
        a, b, c = (Vector(co[k]) for k in tv[hit[2]])
        from mathutils.geometry import barycentric_transform
        q = [Vector((*luv[k], 0)) for k in tl[hit[2]]]
        p = barycentric_transform(hit[0], a, b, c, *q)
        return p.x, p.y

    def fn(u, v):
        x, z = u * W - X0, Z0 + v * H
        st = 4
        guv = np.array([[skin_at(float(np.clip(x[i, k], -X0, X0)), float(np.clip(z[i, k], Z0, Z0 + H))) for k in range(0, x.shape[1], st)] for i in range(0, x.shape[0], st)])
        # nearest of the coarse grid is enough for skin; read the head's own texels there
        ii, kk = np.minimum(np.arange(x.shape[0]) // st, guv.shape[0] - 1), np.minimum(np.arange(x.shape[1]) // st, guv.shape[1] - 1)
        sk = np.zeros((*guv.shape[:2], 3), np.float32)
        for i in range(guv.shape[0]):
            for k in range(guv.shape[1]):
                px, py = int(guv[i, k, 0] * 2048), int(guv[i, k, 1] * 2048)
                sk[i, k] = atlas[py - 1:py + 2, px - 1:px + 2].reshape(-1, 3).mean(0)
        skin = sk[ii][:, kk]
        for ax_ in (0, 1):
            for _ in range(4):
                skin = (np.roll(skin, 1, ax_) + 2 * skin + np.roll(skin, -1, ax_)) / 4 if True else skin
        ax = np.abs(x) / m["hw"]
        b, t = m_outline(m, ax)
        # strands fan out from under the nose to the ends
        ang = x / m["hw"] * (1.0 + 0.55 * np.clip((t - z) / m["h"], 0, 1))
        s1, s2 = _noise1(ang * 16 + 40, 2), _noise1(ang * 38 + 90, 6)
        e = 0.0023
        lowe = np.clip((z - (b - 0.0006 + 0.0008 * s2)) / e, 0, 1)
        tope = np.clip(((t + 0.0010 - 0.0008 * s1) - z) / e, 0, 1)
        ends = np.clip((1.02 - ax - 0.06 * s2) / 0.18, 0, 1)
        mask = (lowe * tope * ends)[:, :, None]
        mid = np.clip(np.minimum(z - b, t - z) / (0.35 * m["h"]), 0, 1) * np.clip((1 - ax) / 0.3, 0, 1)
        lum = (1.12 - 0.24 * mid) * (1 + 0.24 * (s1 - 0.5) * 2 + 0.18 * (s2 - 0.5) * 2) * (1 - 0.14 * np.exp(-(x / 0.0016) ** 2))
        w = mask[:, :, 0] > 0.9
        lum = np.clip(lum / lum[w].mean(), 0.66, 1.6)
        return (skin * (1 - mask) + lum[:, :, None] * np.array(HAIR_LIN, np.float32) * mask).astype(np.float32)
    paint_rect(P14_BLOCK["man"], m_rect(m["cell"]), fn, pad=3)


# ---------------------------------------------------------------------------------------------
P14_ATLAS = os.path.join(SRC, "extras-atlas-man-before-p14s1-20261216.jpg")       # the heads' skin is read from here
if not os.path.exists(P14_ATLAS):
    P14_ATLAS = os.path.join(ROOT, "assets", "textures", "extras-atlas-man.jpg")               # same skin cells


def p14_frame(px):
    """The outer 16 px of the block stay the grey of a free block: JPEG colour is shared by 16 px squares and
    smoothed over their edges, so the neighbouring blocks come out exactly as before."""
    px[:16] = px[-16:] = 128
    px[:, :16] = px[:, -16:] = 128
    return px


def p14_build():
    if KIT == "woman":
        for n in HAIRDO:
            for lo in (False, True):
                build_bun_hair(n, lo)
    if KIT == "man":
        for h in MOUST:
            for lo in (False, True):
                build_small_moustache(h, lo)


def p14_paint():
    for n in (HAIRDO if KIT == "woman" else ()):
        paint_bun_hair(n)
    for h in (MOUST if KIT == "man" else ()):
        paint_moustache(h)


def p14_only(save=True, export=True):
    """Only the P14 parts on the finished parts file; every other part, block and file stays as it is."""
    if KIT == "woman":
        fit_src(bpy.data.objects["head_W1"], bpy.data.objects["SRC_Body"])
        FIELDS["binder"] = HeadBinder(bpy.data.objects["SRC_Body"])
    p14_build()
    BLOCKS_OUT.clear()
    p14_paint()
    b = P14_BLOCK[KIT]
    img, mask = BLOCKS_OUT[b]
    im, mk = dilate(img, mask, 12)
    im[~mk] = np.array(HAIR_LIN, np.float32)
    out = (lin_to_srgb(im) * 255.0 + 0.5).astype(np.uint8)
    np.save(os.path.join(PWORK, "%s-block-%d-%d.npy" % (KIT, b[0], b[1])), p14_frame(out))
    if export:
        with kit_lib()["win_ctx"]():
            export_parts()
    if save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SRC, "extras-parts-%s.blend" % KIT), copy=False)
