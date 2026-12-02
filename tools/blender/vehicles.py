"""
Period vehicles (Main Street, Flemington, c. 1920) - geometry, version 3.
PLAN.md, Street details pass 2, filler objects F12-F14 and "C. Blender batch 2, vehicles"
(version 2, "less blocky"); "Street traffic, round 2": stage A (shafts raised to the horse) and
stage B, T4 (2026-12-02): Model T coupe, Dodge Brothers touring car, far versions, wheels as
separate parts, seat points.

Run in Blender (Z up, metres):
    exec(open(r"<project>/tools/blender/vehicles.py").read())

Builds five vehicles in the collection "vehicles", each at the file origin. Per vehicle:
    <node>            the full model (root object)
    <node>-wheels-f   front pair of wheels, a child of <node>, origin on the axle line (model-t,
    <node>-wheels-r   model-t-coupe, dodge-touring, buggy): spin them about their local X
    <node>_lo         far version (own root object, wheels included, nothing to spin)
build_all() prints the triangle counts, AXLE (pivot and wheel radius), HITCH and SEAT lines.


    model-t         Ford Model T touring car, 1917-20 form: black radiator shell with filler cap
                    and finned core, plain hood (no louvres before 1926), curved cowl, tub body
                    with rounded rear and door lines (no driver's door on the left), crowned
                    fenders with rolled edges, running boards on brackets, electric headlamps,
                    oil cowl lamps and tail lamp, two-piece windshield, one-man top up (header +
                    3 bows on one pivot a side, sag, rear curtain with a small back light),
                    pleated seats, steering column and wheel, transverse springs, front axle
                    with radius rods, fitted starting crank, 12-spoke artillery wheels with 30 x 3 / 30 x 3 1/2
                    clincher tyres on demountable-look rims (lugs).
    buggy           piano-box top buggy: moulded body, rolled cushion and pleated lazy back,
                    patent-leather dash, folding top with 4 bows, top joints and sag, transverse
                    elliptic springs, axles and beds, fifth wheel, reach and stays, step plates,
                    dished carriage wheels on steel tyres (14 / 16 spokes), shafts with
                    crossbar and singletree, raised to the horse (stage A, 2026-12-02).
    model-t-coupe   Ford Model T coupe, 1917-20 form: the touring car's chassis, hood, radiator,
                    fenders, head lamps and wheels; tall closed two-seat cab with a flat
                    leatherette roof, two doors with drop glass, quarter lights, two-piece
                    windshield, small back light, rounded rear deck. No oil side lamps.
    dodge-touring   Dodge Brothers touring car, 1919-20: 114 in wheelbase, tall flat-faced black
                    radiator shell with a plain round badge, louvred hood, crowned fenders, running
                    boards, four doors, two leather benches, raked two-piece windshield, top folded
                    down in its boot, 12-spoke wood wheels (0.84 m) and a spare tyre at the rear.
    delivery-wagon  open-box light delivery wagon: individual side, end, floor and tailgate
                    boards, iron stake straps, corner irons and top bands, tailgate chains,
                    sills and bolsters, front elliptic and rear side springs, footboard and dash,
                    seat on iron risers with back rail, dished wheels on steel tyres (12 / 14
                    spokes), shafts raised to the horse (stage A, 2026-12-02). Unlettered.

Frame: origin on the ground midway between the axles; FRONT towards -Y (glTF +Z after export),
width along X (+X = the vehicle's left), Z up.

Every face is smooth-shaded; sharp edges only above 52 degrees, then a Weighted Normal pass
(keep sharp) so flat panels stay flat and bevels / rolls catch the light. Every closed part has
its normals recalculated outward. "UVMap" (real-world metres; wood along the grain, each wagon
board on one plank of the texture) is written here; vehicles_bake.py adds "Lightmap", materials,
the bake and the export.
"""
import bpy, bmesh, math
from contextlib import contextmanager
from mathutils import Vector, Matrix

ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
COLL = "vehicles"

# material name -> viewport colour (sRGB hex). "enamel" and "glass" names are fixed (scene).
MATS = {
    "enamel": "0A0A0A", "satin_black": "1A1A1A", "leather": "1E1C1A", "top_fabric": "2A2826",
    "rubber": "2C2A28", "iron": "2E2D2B", "gear_paint": "3A2B26", "wagon_wood": "7E705E",
    "glass": "1A1916", "reflector": "A8A69E", "radiator_core": "1C1C1A",
}
MNAMES = list(MATS)
MI = {n: i for i, n in enumerate(MNAMES)}
TILE = {"wagon_wood": 1.0, "top_fabric": 0.15}
PLANK_U = [0.176, 0.292, 0.409, 0.522, 0.636, 0.752, 0.866, 0.068]   # plank starts in weathered_planks
SHARP_DEG = 52

ROT_Y90 = Matrix.Rotation(math.radians(90), 4, "Y")     # local Z -> +X
ROT_YM90 = Matrix.Rotation(math.radians(-90), 4, "Y")   # local Z -> -X
ROT_X90 = Matrix.Rotation(math.radians(90), 4, "X")     # local Z -> -Y (forward)
ROT_XM90 = Matrix.Rotation(math.radians(-90), 4, "X")   # local Z -> +Y


def T(x, y, z):
    return Matrix.Translation((x, y, z))


def RY(a):
    return Matrix.Rotation(a, 4, "Y")


def RX(a):
    return Matrix.Rotation(a, 4, "X")


def lerp(a, b, t):
    return a + (b - a) * t


def sstep(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def catmull(pts, sub=4):
    P = [Vector(p) for p in pts]
    out = []
    for i in range(len(P) - 1):
        p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
        for k in range(sub):
            t = k / sub
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-1].copy())
    return out


def resample(pts, n):
    P = [Vector(p) for p in pts]
    d = [0.0]
    for i in range(1, len(P)):
        d.append(d[-1] + (P[i] - P[i - 1]).length)
    out, j = [], 0
    for k in range(n):
        s = d[-1] * k / (n - 1)
        while j < len(P) - 2 and d[j + 1] < s:
            j += 1
        t = (s - d[j]) / max(d[j + 1] - d[j], 1e-9)
        out.append(P[j].lerp(P[j + 1], min(max(t, 0.0), 1.0)))
    return out


def smooth_path(pts, n, sub=6):
    return resample(catmull(pts, sub), n)


def frame_from(t, hint=(0, 0, 1)):
    """Matrix whose local Z is t and local Y is as close to hint as possible."""
    t = Vector(t).normalized()
    a = Vector(hint).cross(t)
    if a.length < 1e-6:
        a = Vector((1, 0, 0)).cross(t)
    a.normalize()
    b = t.cross(a)
    return Matrix((a, b, t)).transposed().to_4x4()


class Builder:
    def __init__(self):
        self.bm = bmesh.new()
        self.gl = self.bm.faces.layers.float_vector.new("grain")
        self.bl = self.bm.faces.layers.int.new("board")
        self.sl = self.bm.faces.layers.int.new("soft")
        self.soft = 0
        self.uvl = self.bm.loops.layers.uv.new("UVMap")
        self.depth = 0
        self.cur = []
        self.recalc = True
        self.grain = None
        self.board = -1

    # -- bookkeeping ---------------------------------------------------------------------
    @contextmanager
    def part(self, grain=None, board=None, recalc=True):
        if self.depth == 0:
            self.cur = []
            self.recalc = recalc
        old = (self.grain, self.board)
        if grain is not None:
            self.grain = Vector(grain).normalized()
        if board is not None:
            self.board = board
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1
            self.grain, self.board = old
            if self.depth == 0:
                fs = [f for f in self.cur if f.is_valid]
                if self.recalc and fs:
                    bmesh.ops.recalc_face_normals(self.bm, faces=fs)
                self.uv(fs)
                self.cur = []

    def uv(self, faces):
        for f in faces:
            mat = MNAMES[f.material_index]
            tile = TILE.get(mat, 1.0)
            g = Vector(f[self.gl])
            n = f.normal
            if g.length > 0.5:
                w = n.cross(g)
                if w.length > 0.3:
                    w.normalize()
                    us = [l.vert.co.dot(w) for l in f.loops]
                    u0 = min(us)
                    bi = f[self.bl]
                    for l, u in zip(f.loops, us):
                        if bi >= 0:
                            uu = PLANK_U[bi % len(PLANK_U)] + (u - u0) * 0.9 / tile
                            vv = l.vert.co.dot(g) / tile + 0.37 * bi
                        else:
                            uu, vv = u / tile, l.vert.co.dot(g) / tile
                        l[self.uvl].uv = (uu, vv)
                    continue
            ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                co = l.vert.co
                u, v = (co.x, co.y) if ax == 2 else (co.y, co.z) if ax == 0 else (co.x, co.z)
                l[self.uvl].uv = (u / tile, v / tile)

    def vert(self, co):
        return self.bm.verts.new(co)

    def face(self, vs, mat, d=None):
        u = []
        for v in vs:
            if not u or u[-1] is not v:
                u.append(v)
        if len(u) > 1 and u[0] is u[-1]:
            u.pop()
        if len(u) < 3:
            return None
        try:
            f = self.bm.faces.new(u)
        except ValueError:
            return None
        f.material_index = MI[mat]
        f.smooth = True
        if self.grain is not None:
            f[self.gl] = self.grain
        f[self.bl] = self.board
        f[self.sl] = self.soft
        if d is not None:
            f.normal_update()
            if f.normal.dot(Vector(d)) < 0:
                f.normal_flip()
        if self.depth == 0:          # stray face: orient now, UV now
            self.uv([f])
        else:
            self.cur.append(f)
        return f

    def grid(self, rows, mats, closed_v=False, closed_u=False, d=None):
        nr = len(rows)
        for i in range(nr if closed_u else nr - 1):
            A, Bv = rows[i], rows[(i + 1) % nr]
            nc = len(A)
            for j in range(nc if closed_v else nc - 1):
                j2 = (j + 1) % nc
                m = mats if isinstance(mats, str) else mats(i, j)
                dd = d(i, j) if callable(d) else d
                self.face((A[j], A[j2], Bv[j2], Bv[j]), m, dd)

    def ring_verts(self, pts):
        return [self.vert(p) for p in pts]

    # -- primitives -----------------------------------------------------------------------
    def lathe(self, prof, n, mats, M=Matrix(), phase=0.0, closed=False, cap0=None, cap1=None):
        with self.part():
            rings = []
            for r, z in prof:
                if r < 1e-7:
                    v = self.vert(M @ Vector((0, 0, z)))
                    rings.append([v] * n)
                else:
                    rings.append([self.vert(M @ Vector((r * math.cos(phase + 2 * math.pi * j / n),
                                                        r * math.sin(phase + 2 * math.pi * j / n), z)))
                                  for j in range(n)])
            mf = (lambda i, j: mats) if isinstance(mats, str) else (lambda i, j: mats[min(i, len(mats) - 1)])
            self.grid(rings, mf, closed_v=True, closed_u=closed)
            if cap0:
                self.face(rings[0], cap0)
            if cap1:
                self.face(rings[-1], cap1)
        return rings

    def sweep(self, pts, sec, mat, lat=None, nrm=None, closed=False, caps=True):
        """Sweep a closed section [(a, b), ...] (or sec(i) -> section) along pts. With lat: a is
        along the fixed lateral axis, b along lat x tangent. Else parallel transport from nrm:
        b along the normal N, a along tangent x N."""
        P = [Vector(p) for p in pts]
        cnt = len(P)
        tans = []
        for i in range(cnt):
            if closed:
                d = P[(i + 1) % cnt] - P[i - 1]
            else:
                d = P[min(i + 1, cnt - 1)] - P[max(i - 1, 0)]
            tans.append(d.normalized())
        N = None
        if lat is None:
            N = Vector(nrm) if nrm is not None else None
            if N is None or abs(N.dot(tans[0])) > 0.99:
                N = Vector((0, 0, 1)) if abs(tans[0].z) < 0.9 else Vector((1, 0, 0))
            N = (N - tans[0] * N.dot(tans[0])).normalized()
        else:
            L0 = Vector(lat).normalized()
        with self.part():
            rings = []
            for i in range(cnt):
                t = tans[i]
                if lat is None:
                    if i > 0:
                        N = (N - t * N.dot(t)).normalized()
                    A = t.cross(N)
                    Bn = N
                else:
                    A = (L0 - t * L0.dot(t)).normalized()
                    Bn = A.cross(t).normalized()
                S = sec(i) if callable(sec) else sec
                rings.append([self.vert(P[i] + a * A + b * Bn) for a, b in S])
            mf = mat if isinstance(mat, str) else (lambda i, j: mat[min(i, len(mat) - 1)])
            self.grid(rings, mf, closed_v=True, closed_u=closed)
            if caps and not closed:
                m0 = mat if isinstance(mat, str) else mat[0]
                self.face(rings[0], m0)
                self.face(rings[-1], m0 if isinstance(mat, str) else mat[-1])
        return rings

    def tube(self, pts, r, n, mat, closed=False, caps=True, nrm=None, phase=0.0):
        """r: radius, (ra, rb) ellipse (ra along the normal), or a list of either per point."""
        def rad(i):
            x = r[i] if isinstance(r, list) else r
            return (x, x) if isinstance(x, (int, float)) else x

        def sec(i):
            ra, rb = rad(i)
            return [(rb * math.cos(phase + 2 * math.pi * j / n), ra * math.sin(phase + 2 * math.pi * j / n))
                    for j in range(n)]
        self.soft = 1
        try:
            return self.sweep(pts, sec, mat, nrm=nrm, closed=closed, caps=caps)
        finally:
            self.soft = 0

    def ring(self, centre, R, r, nM, nm, mat, axis, ellipse=None):
        ax = Vector(axis).normalized()
        u = Vector((1, 0, 0)) if abs(ax.x) < 0.9 else Vector((0, 1, 0))
        u = (u - ax * u.dot(ax)).normalized()
        v = ax.cross(u)
        c = Vector(centre)
        pts = [c + R * (math.cos(2 * math.pi * i / nM) * u + math.sin(2 * math.pi * i / nM) * v) for i in range(nM)]
        return self.tube(pts, ellipse or r, nm, mat, closed=True, nrm=ax)

    def rbox(self, c, s, mat, M=Matrix(), bev=0.006, seg=1):
        hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
        with self.part():
            vs = [self.vert(M @ Vector((c[0] + (hx if i & 1 else -hx), c[1] + (hy if i & 2 else -hy),
                                        c[2] + (hz if i & 4 else -hz)))) for i in range(8)]
            F = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
            fs = [self.face([vs[i] for i in idx], mat) for idx in F]
            bev = min(bev, 0.45 * min(s))
            if bev > 1e-5:
                bmesh.ops.recalc_face_normals(self.bm, faces=[f for f in fs if f])
                edges = list({e for f in fs if f for e in f.edges})
                res = bmesh.ops.bevel(self.bm, geom=vs + edges, offset=bev, offset_type="OFFSET",
                                      segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
                for f in res["faces"]:
                    f.smooth = True
                    f.material_index = MI[mat]
                    if self.grain is not None:
                        f[self.gl] = self.grain
                    f[self.bl] = self.board
                    self.cur.append(f)

    def beam(self, p0, p1, w, h, mat, hint=(0, 0, 1), bev=0.004, seg=1):
        """Box from p0 to p1; h measured along hint, w across."""
        p0, p1 = Vector(p0), Vector(p1)
        M = frame_from(p1 - p0, hint)
        M.translation = p0
        self.rbox((0, 0, (p1 - p0).length / 2), (w, h, (p1 - p0).length), mat, M, bev, seg)

    def sheet(self, G, thick, mat, mat_back=None):
        """Closed thin shell from a grid of points (rows x cols)."""
        nr, nc = len(G), len(G[0])
        top, bot = [], []
        for i in range(nr):
            rt, rb = [], []
            for j in range(nc):
                du = G[min(i + 1, nr - 1)][j] - G[max(i - 1, 0)][j]
                dv = G[i][min(j + 1, nc - 1)] - G[i][max(j - 1, 0)]
                n = du.cross(dv)
                n = n.normalized() if n.length > 1e-9 else Vector((0, 0, 1))
                rt.append(self.vert(G[i][j] + n * thick / 2))
                rb.append(self.vert(G[i][j] - n * thick / 2))
            top.append(rt)
            bot.append(rb)
        with self.part():
            self.grid(top, mat)
            self.grid(bot, mat_back or mat)
            def perim(R):
                p = [R[0][j] for j in range(nc)] + [R[i][nc - 1] for i in range(1, nr)]
                p += [R[nr - 1][j] for j in range(nc - 2, -1, -1)] + [R[i][0] for i in range(nr - 2, 0, -1)]
                return p
            self.grid([perim(top), perim(bot)], mat, closed_v=True)

    def sheet_holed(self, G, thick, mat, skip=()):
        """Closed thin shell from a grid of points (rows x cols) with the cells in `skip`
        ((row, col) of the cell's lower-left corner) left open; walls round every opening."""
        nr, nc = len(G), len(G[0])
        top, bot = [], []
        for i in range(nr):
            rt, rb = [], []
            for j in range(nc):
                du = G[min(i + 1, nr - 1)][j] - G[max(i - 1, 0)][j]
                dv = G[i][min(j + 1, nc - 1)] - G[i][max(j - 1, 0)]
                n = du.cross(dv)
                n = n.normalized() if n.length > 1e-9 else Vector((0, 0, 1))
                rt.append(self.vert(G[i][j] + n * thick / 2))
                rb.append(self.vert(G[i][j] - n * thick / 2))
            top.append(rt)
            bot.append(rb)
        keep = {(i, j) for i in range(nr - 1) for j in range(nc - 1)} - set(skip)
        with self.part():
            for i, j in keep:
                q = ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))
                self.face([top[a][b] for a, b in q], mat)
                self.face([bot[a][b] for a, b in reversed(q)], mat)
                for (a, b), nb in ((((i, j), (i, j + 1)), (i - 1, j)), (((i + 1, j + 1), (i + 1, j)), (i + 1, j)),
                                   (((i, j + 1), (i + 1, j + 1)), (i, j + 1)), (((i + 1, j), (i, j)), (i, j - 1))):
                    if nb not in keep:
                        self.face([top[a[0]][a[1]], top[b[0]][b[1]], bot[b[0]][b[1]], bot[a[0]][a[1]]], mat)

    def loop_loft(self, loops, mat, closed=True, caps=False):
        with self.part():
            R = [self.ring_verts(l) for l in loops]
            self.grid(R, mat, closed_v=True, closed_u=closed)
            if caps and not closed:
                self.face(R[0], mat)
                self.face(R[-1], mat)
        return R


def rect_sec(w, t):
    return [(-w / 2, -t / 2), (w / 2, -t / 2), (w / 2, t / 2), (-w / 2, t / 2)]


def round_rect_sec(w, t, r=None, k=2):
    """Rectangle w x t with rounded corners (k points per corner)."""
    r = min(r if r is not None else min(w, t) * 0.3, w / 2 - 1e-4, t / 2 - 1e-4)
    out = []
    for cx, cy, a0 in ((w / 2 - r, -t / 2 + r, -90), (w / 2 - r, t / 2 - r, 0), (-w / 2 + r, t / 2 - r, 90),
                       (-w / 2 + r, -t / 2 + r, 180)):
        for i in range(k + 1):
            a = math.radians(a0 + 90 * i / k)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def ellipse_sec(a, b, n):
    return [(a * math.cos(2 * math.pi * j / n), b * math.sin(2 * math.pi * j / n)) for j in range(n)]


# ----------------------------------------------------------------------------------------------
# wheels
# ----------------------------------------------------------------------------------------------
def wheel_M(x, y, zc, side, tilt=0.0):
    return T(x, y, zc) @ RY(side * tilt) @ (ROT_Y90 if side > 0 else ROT_YM90)


def spokes(B, M, n, r0, r1, z0, z1, sec0, sec1, mat, phase=0.0, sides=6, mid=None):
    """n spokes from radius r0 (axial z0) to r1 (z1) in wheel-local coords. sec = (tangential half,
    axial half)."""
    nrm = (M.to_3x3() @ Vector((0, 0, 1))).normalized()
    for k in range(n):
        a = phase + 2 * math.pi * k / n
        d = Vector((math.cos(a), math.sin(a), 0))
        pts = [Vector((0, 0, z0)) + d * r0, Vector((0, 0, z1)) + d * r1]
        rads = [(sec0[1], sec0[0]), (sec1[1], sec1[0])]
        if mid:
            pts.insert(1, Vector((0, 0, lerp(z0, z1, mid[0]))) + d * lerp(r0, r1, mid[0]))
            rads.insert(1, (mid[2], mid[1]))
        B.tube([M @ p for p in pts], rads, sides, mat, nrm=nrm, caps=False)


def wheel_model_t(B, x, y, side, R, rear, camber=0.0, nseg=32, lugs=True, hub_seg=12, a=None, b=None,
                  hub_k=1.0, drop=0.006):
    """Wood artillery wheel, 12 spokes, clincher rim on the felloe (demountable lugs), tyre.
    camber: positive = top of the wheel leans outward. Since stage B the wheels are separate
    parts that turn about the axle line, so every wheel is built upright (camber 0: a cambered
    pair would wobble). nseg / lugs / hub_seg: lighter wheels (coupe, Dodge); a, b: tyre section
    half height / half width; hub_k: hub scale."""
    zc = R * math.cos(camber) - drop     # tyre slightly flattened under load
    M = wheel_M(x, y, zc, side, camber)
    a = a or (0.044 if rear else 0.039)  # tyre section half height (3 1/2 / 3 in)
    b = b or (0.045 if rear else 0.038)  # half width
    rc = R - a
    prof = []
    for k in range(7):
        p = math.radians(-125 + 250 * k / 6)
        prof.append((rc + a * math.cos(p), b * math.sin(p)))
    rs = rc - 0.574 * a                  # where the tyre meets the rim
    prof += [(rs - 0.003, b * 0.93), (rs - 0.014, 0.027), (rs - 0.064, 0.020),
             (rs - 0.064, -0.020), (rs - 0.014, -0.027), (rs - 0.003, -b * 0.93)]
    mats = ["rubber"] * 6 + ["rubber"] + ["enamel"] * 5 + ["rubber"]
    B.lathe(prof, nseg, mats, M, phase=math.pi / nseg, closed=True)
    # 12 spokes, wedge-shaped at the hub
    spokes(B, M, 12, 0.055 * hub_k, rs - 0.05, 0.0, 0.0, (0.0175 * hub_k, 0.024 * hub_k), (0.013 * hub_k, 0.016 * hub_k),
           "enamel", phase=math.pi / 12, sides=5)
    # hub: inner flange, spoke barrel, outer flange with bolt ring, hub cap
    hub = [(0.0, -0.06), (0.084, -0.05), (0.066, -0.030), (0.066, 0.030), (0.088, 0.042),
           (0.050, 0.056), (0.044, 0.092), (0.025, 0.112), (0.0, 0.117)] if rear else \
          [(0.0, -0.055), (0.078, -0.045), (0.064, -0.030), (0.064, 0.030), (0.082, 0.040),
           (0.046, 0.052), (0.040, 0.084), (0.022, 0.103), (0.0, 0.108)]
    if hub_k != 1.0:
        hub = [(r * hub_k, z * hub_k) for r, z in hub]
    B.lathe(hub, hub_seg, "enamel", M)
    # demountable rim lugs (6) on the outer felloe face
    for k in range(6 if lugs else 0):
        ang = 2 * math.pi * (k + 0.5) / 6
        L = M @ T(math.cos(ang) * (rs - 0.036), math.sin(ang) * (rs - 0.036), 0.026) @ \
            Matrix.Rotation(ang, 4, "Z")
        B.rbox((0, 0, 0), (0.026, 0.030, 0.014), "enamel", L, bev=0)


def wheel_carriage(B, x, y, side, R, nspk, tyre_w, felloe_d, felloe_w, hub_r, hub_len, dish,
                   gear="gear_paint", nseg=32, hub_seg=14, tilt=None):
    """Wood carriage wheel: steel tyre on a wood felloe, round tapered spokes, dish (hub inboard of
    the rim plane), wheel tilted so the lowest spoke stands plumb (tilt=None); tilt=0 for wheels
    that turn about the axle line (the buggy, stage B: a tilted pair would wobble)."""
    if tilt is None:
        tilt = math.atan(dish / (R - felloe_d))
    zc = R * math.cos(tilt) - 0.002
    M = wheel_M(x, y, zc, side, tilt)
    w = max(tyre_w, felloe_w) / 2
    prof = [(R, -w), (R, w), (R - 0.011, w), (R - felloe_d, w * 0.85), (R - felloe_d, -w * 0.85), (R - 0.011, -w)]
    mats = ["iron", "iron", gear, gear, gear, "iron"]
    B.lathe(prof, nseg, mats, M, phase=math.pi / nseg, closed=True)
    # spokes: from the hub (dished inboard) to the felloe, tapered oval
    spokes(B, M, nspk, hub_r * 0.85, R - felloe_d + 0.012, -dish, 0.0,
           (0.0115 if R > 0.5 else 0.011, 0.015), (0.009, 0.011), gear, phase=math.pi / nspk, sides=5)
    # hub (Sarven-type): barrel with bands and sand box, iron cap
    h = hub_len
    zc_h = -dish
    hub = [(0.0, zc_h - 0.55 * h), (hub_r * 0.80, zc_h - 0.50 * h), (hub_r * 1.18, zc_h - 0.06 * h),
           (hub_r * 1.18, zc_h + 0.06 * h), (hub_r * 0.66, zc_h + 0.40 * h), (hub_r * 0.56, zc_h + 0.60 * h),
           (0.0, zc_h + 0.64 * h)]
    mats = [gear] * 4 + ["iron"] * 2
    B.lathe(hub, hub_seg, mats, M)


# ----------------------------------------------------------------------------------------------
# shared pieces
# ----------------------------------------------------------------------------------------------
def leaf_spring(B, pts_fn, length, leaves, w, t, mat, lat):
    """Stacked leaves along an arc: pts_fn(u in -1..1, layer) -> point. Main leaf full length,
    each further leaf shorter and stacked on the concave side."""
    for k in range(leaves):
        frac = 1.0 - 0.28 * k
        n = 8 if k == 0 else 6
        pts = [pts_fn(-frac + 2 * frac * i / (n - 1), k) for i in range(n)]
        B.sweep(pts, rect_sec(w, t), mat, lat=lat)


def elliptic_spring(B, c, half_w, half_h, along, mat, w=0.038, t=0.008, leaves=2):
    """Full elliptic spring: upper and lower arcs joined by eyes at both ends."""
    c = Vector(c)
    u = Vector((1, 0, 0)) if along == "x" else Vector((0, 1, 0))
    lat = (0, 1, 0) if along == "x" else (1, 0, 0)
    for sgn in (1, -1):
        def f(s, k, sgn=sgn):
            h = half_h * (1 - abs(s) ** 2.2) ** 0.8
            return c + u * (s * half_w) + Vector((0, 0, sgn * (h - k * t * 0.95)))
        leaf_spring(B, f, half_w, leaves, w, t, mat, lat)
    for s in (-1, 1):
        B.lathe([(0.0, -w / 2 - 0.004), (0.011, -w / 2 - 0.004), (0.011, w / 2 + 0.004), (0.0, w / 2 + 0.004)],
                6, mat, T(*(c + u * s * half_w)) @ (ROT_XM90 if along == "x" else ROT_Y90))


# Stage A of "Street traffic, round 2" (2026-12-02): the buggy and the delivery wagon get a horse
# (tools/blender/horse_kit.py), so their shafts are RAISED to the harness. Everything the horse
# kit and the scene need to know is in HORSE / shaft_layout() and printed by build_all():
#   hitch     horse origin, metres in front of the vehicle origin (HITCH <node>)
#   scale     scale of the horse entity in the scene
#   z_tug     shaft height at the shaft tugs on the harness saddle (vehicle frame)
# Buggy top: height of the roof line at the front bow. Raised from 2.11 to 2.25 on 2026-12-02 (stage C
# review): at 2.11 the top was 0.86 m above the cushion and a seated man stood 11 cm through it.
# Only the roof, the bows, the top joints and the back curtain follow it.
BUGGY_TOP_Z = 2.25

#   rein_end  where the reins are tied (buggy: top of the dash rail; wagon: seat back rail)
HORSE = {
    "buggy": dict(hitch=2.45, scale=1.0, z_tug=1.00, rein_end=(0.0, -0.838, 1.376),
                  shaft=dict(fa=-0.80, attach_z=0.49, x_att=0.39, x_tip=0.33, length=2.40, heavy=1.0)),
    "delivery-wagon": dict(hitch=2.58, scale=1.04, z_tug=1.04, rein_end=(0.0, -0.60, 1.684),
                           shaft=dict(fa=-0.95, attach_z=0.45, x_att=0.42, x_tip=0.345, length=2.55, heavy=1.12)),
}


def shaft_layout(name):
    """Centre line of the raised shafts (+X side), crossbar and singletree of a horse-drawn vehicle."""
    h = HORSE[name]
    sh = h["shaft"]
    fa, z0, x_att, x_tip, length = sh["fa"], sh["attach_z"], sh["x_att"], sh["x_tip"], sh["length"]
    z_mid, z_tip = h["z_tug"] - 0.03, h["z_tug"] + 0.02
    x_mid = lerp(x_att, x_tip, 0.45)
    raw = [(x_att, fa + 0.06, z0), (x_att, fa - 0.10, z0 + 0.012),
           (lerp(x_att, x_mid, 0.30), fa - 0.30, z0 + 0.13), (lerp(x_att, x_mid, 0.55), fa - 0.50, lerp(z0, z_mid, 0.55)),
           (lerp(x_att, x_mid, 0.85), fa - 0.78, lerp(z0, z_mid, 0.86)), (x_mid, fa - 1.05, z_mid),
           (lerp(x_mid, x_tip, 0.5), (fa - 1.05 + fa - length) / 2, (z_mid + z_tip) / 2),
           (x_tip, fa - length + 0.12, lerp(z_mid, z_tip, 1 - 0.12 / (length - 1.05))), (x_tip, fa - length, z_tip)]
    pts = smooth_path(raw, 15)
    yb = fa - 0.42
    dense = smooth_path(raw, 200)
    near = min(dense, key=lambda q: abs(q.y - yb))
    zb = near.z
    return dict(raw=raw, pts=pts, mid=(x_mid, fa - 1.05, z_mid), tip=(x_tip, fa - length, z_tip), yb=yb, zb=zb,
                xb=near.x, singletree=(0.335, yb - 0.085, zb + 0.005), hitch=h["hitch"], scale=h["scale"],
                rein_end=h["rein_end"], heavy=sh["heavy"])


def shafts(B, name, mat):
    """Two shafts hinged at the front axle and raised to the horse's shaft tugs (S-bend up from
    the axle, then nearly level along the horse's sides); crossbar and a singletree in front of
    it, level with the traces."""
    L = shaft_layout(name)
    heavy = L["heavy"]
    sh = HORSE[name]["shaft"]
    fa, attach_z, x_att = sh["fa"], sh["attach_z"], sh["x_att"]
    n = len(L["pts"])
    for s in (1, -1):
        pts = [Vector((s * q.x, q.y, q.z)) for q in L["pts"]]
        rad = [(lerp(0.024, 0.016, i / (n - 1)) * heavy, lerp(0.020, 0.014, i / (n - 1)) * heavy) for i in range(n)]
        B.tube(pts, rad, 6, mat, nrm=(0, 0, 1))
        # iron tip ferrule and the shaft coupling at the axle
        B.lathe([(0.0, -0.004), (0.016 * heavy, -0.004), (0.016 * heavy, 0.05), (0.0, 0.056)], 6, "iron",
                T(*pts[-1]) @ frame_from(pts[-1] - pts[-3]))
        B.beam((s * x_att, fa + 0.10, attach_z), (s * x_att, fa - 0.04, attach_z), 0.05, 0.05, "iron", bev=0)
    yb, zb, xb = L["yb"], L["zb"], L["xb"]
    B.beam((-xb, yb, zb), (xb, yb, zb), 0.055 * heavy, 0.05 * heavy, mat, hint=(0, 0, 1), bev=0.01, seg=1)
    # singletree: tapered round bar on a clip in front of the crossbar, iron end hooks
    sx, sy_, sz = L["singletree"]
    st = [(-sx - 0.005, sy_, sz), (0.0, sy_, sz), (sx + 0.005, sy_, sz)]
    B.tube(st, [(0.016, 0.016), (0.026, 0.026), (0.016, 0.016)], 6, mat, nrm=(0, 1, 0))
    B.beam((0, yb - 0.02, zb), (0, sy_ - 0.01, sz), 0.03, 0.02, "iron", bev=0)
    for s in (1, -1):
        B.lathe([(0.0, -0.01), (0.019, -0.01), (0.019, 0.03), (0.0, 0.03)], 6, "iron",
                T(s * sx, sy_, sz) @ (ROT_Y90 if s > 0 else ROT_YM90))


def folding_top(B, hw_top, hw_bot, bows, zr, pivot, back_y, z_bot, rc_bot, fabric, bow_mat,
                valance=0.045, pads=None, sag=0.016, bow_size=(0.016, 0.009), front_valance=True,
                rows=12, corner=5, hood_ws=(0.0, 0.14, 0.32, 0.52, 0.72, 0.88, 0.97), hood_from=-1):
    """Roof sheet from the front bow to the rear bow (crown, pads, sag between bows, valance), a
    rear hood (back curtain + quarters) down to the body, bows whose legs pivot at `pivot`
    (y, z) on both sides, and a welt over the roof / hood seam."""
    yf, yr = bows[0] - 0.02, bows[-1] + 0.03
    crown = 0.032

    def sagf(y):
        for a, b in zip(bows, bows[1:]):
            if a <= y <= b:
                return sag * math.sin(math.pi * (y - a) / (b - a)) ** 1.5
        return 0.0

    lat = [(-hw_top, -valance, False), (-hw_top - 0.002, -0.014, False), (-hw_top + 0.014, 0.0, False)]
    if pads:
        lat += [(-pads - 0.03, None, True), (-pads, "pad", True), (-pads + 0.04, None, True)]
    else:
        lat += [(-hw_top * 0.75, None, True)]
    lat += [(-hw_top * 0.4, None, True), (0.0, None, True)]
    lat = lat + [(-l, n, s) for l, n, s in reversed(lat[:-1])]

    def roof_row(y, dz=0.0, dy=0.0):
        row = []
        for l, n, interior in lat:
            if n is None or n == "pad":
                nn = crown * (1 - (l / hw_top) ** 2) - sagf(y) * (1 - (l / hw_top) ** 2) ** 0.6
                if n == "pad":
                    nn += 0.006
            else:
                nn = n
            row.append(Vector((l, y + dy, zr(y) + nn + dz)))
        return row

    ys = sorted(set([round(yf + (yr - yf) * i / rows, 4) for i in range(rows + 1)] + list(bows)))
    ys = [y for i, y in enumerate(ys) if i == 0 or y - ys[i - 1] > 0.03 or y in bows]
    G = []
    if front_valance:
        G.append(roof_row(yf, -valance, 0.004))
        G.append(roof_row(yf, -0.014, 0.0))
    for y in ys:
        G.append(roof_row(y))
    B.sheet(G, 0.006, fabric)

    # rear hood: U-shaped plan loops from the rear-bow legs round the back, w = 0 (body) .. 1
    py, pz = pivot
    yrb = bows[-1]
    ztop = zr(yrb) - valance * 0.6
    loops = []
    for w in hood_ws:
        s = math.sin(w * math.pi / 2)
        yb = yrb + (back_y - yrb) * math.cos(w * math.pi / 2)
        zb = z_bot + (ztop - z_bot) * s
        yl = py + (bows[hood_from] - py) * s
        hw = lerp(hw_bot, hw_top, w)
        rc = min(lerp(rc_bot, 0.05, w), hw - 0.01, max(yb - yl - 0.002, 0.001))
        pts, nrm = [], []
        for k in range(3):                                 # left side, front to back
            yy = lerp(yl, yb - rc, k / 3)
            pts.append(Vector((hw, yy, zb)))
            nrm.append(Vector((1, 0, 0)))
        for k in range(corner + 1):                        # left rear corner
            a = math.radians(90 * k / corner)
            pts.append(Vector((hw - rc + rc * math.cos(a), yb - rc + rc * math.sin(a), zb)))
            nrm.append(Vector((math.cos(a), math.sin(a), 0)))
        for k in (1, 2):
            pts.append(Vector((lerp(hw - rc, -(hw - rc), k / 3), yb, zb)))
            nrm.append(Vector((0, 1, 0)))
        for k in range(corner + 1):
            a = math.radians(90 + 90 * k / corner)
            pts.append(Vector((-(hw - rc) + rc * math.cos(a), yb - rc + rc * math.sin(a), zb)))
            nrm.append(Vector((math.cos(a), math.sin(a), 0)))
        for k in range(1, 4):
            yy = lerp(yb - rc, yl, k / 3)
            pts.append(Vector((-hw, yy, zb)))
            nrm.append(Vector((-1, 0, 0)))
        sg = 0.014 * math.sin(math.pi * w)
        loops.append([p - n * sg for p, n in zip(pts, nrm)])
    B.sheet(loops, 0.006, fabric)

    # bows: legs from the pivots up to the roof edge, across under the fabric
    for yb_ in bows:
        top = []
        for l in (-hw_top + 0.012, -hw_top * 0.6, 0.0, hw_top * 0.6, hw_top - 0.012):
            n = crown * (1 - (l / hw_top) ** 2) - 0.012
            top.append(Vector((l, yb_, zr(yb_) + n)))
        pl = Vector((-hw_bot - 0.012, py, pz))
        pr = Vector((hw_bot + 0.012, py, pz))
        el = Vector((-hw_top + 0.004, yb_, zr(yb_) - valance + 0.006))
        er = Vector((hw_top - 0.004, yb_, zr(yb_) - valance + 0.006))
        pts = [pl, pl.lerp(el, 0.5), el] + top + [er, pr.lerp(er, 0.5), pr]
        pts = smooth_path(pts, 11, 4)
        B.tube(pts, bow_size, 4, bow_mat, nrm=(0, 1, 0), phase=math.pi / 4)
    # pivot sockets
    for s in (1, -1):
        B.lathe([(0.0, -0.02), (0.022, -0.02), (0.022, 0.02), (0.0, 0.02)], 10, "iron",
                T(s * (hw_bot + 0.012), py, pz) @ (ROT_Y90 if s > 0 else ROT_YM90))
    # welt over the roof / rear hood seam
    row = roof_row(yrb + 0.012)
    pts = [p + Vector((0, 0, 0.004)) for p in row[1:-1]]
    B.tube(smooth_path(pts, 13, 4), 0.0065, 4, fabric, nrm=(0, 1, 0))
    return lat


# ----------------------------------------------------------------------------------------------
# F12 Ford Model T touring car (1917-20)
# ----------------------------------------------------------------------------------------------
FA_T, RA_T, TR_T = -1.27, 1.27, 0.71           # 100 in wheelbase, 56 in tread
BODY_W = 0.56                                  # body half width
BODY_Y0, BODY_Y1, BODY_RC, BODY_CY = -0.45, 1.70, 0.42, 1.28


def t_plan(groove_ys):
    """Body plan path (x, y, nx, ny, groove) from the left front round the rear to the right front."""
    W, rc = BODY_W, BODY_RC
    pts = []

    def side(x, ys, sgn, grooves):
        out = []
        marks = sorted(ys)
        allys = set(marks)
        for g in grooves:
            allys |= {g - 0.006, g, g + 0.006}
        for y in sorted(allys, reverse=(sgn < 0)):
            out.append((x, y, sgn, 0.0, any(abs(y - g) < 1e-6 for g in grooves)))
        return out

    pts += side(W, [BODY_Y0, BODY_CY], 1, groove_ys["left"])
    cx = W - rc
    for k in range(1, 7):
        a = math.radians(90 * k / 6)
        pts.append((cx + rc * math.cos(a), BODY_CY + rc * math.sin(a), math.cos(a), math.sin(a), False))
    for k in (1,):
        pts.append((0.0, BODY_Y1, 0.0, 1.0, False))
    for k in range(0, 6):
        a = math.radians(90 + 90 * k / 6)
        pts.append((-cx + rc * math.cos(a), BODY_CY + rc * math.sin(a), math.cos(a), math.sin(a), False))
    pts += side(-W, [BODY_Y0, BODY_CY], -1, groove_ys["right"])
    return pts


def t_body(B):
    K = "enamel"
    # three opening doors (right front, both rear); on the driver's (left, +X) side the front "door"
    # is only a stamped outline, as on 1912-25 Ford open cars. No outside handles (latch inside).
    plan = t_plan({"left": [-0.38, 0.14, 0.60, 1.08], "right": [-0.38, 0.14, 0.60, 1.08]})
    prof = [(-0.015, 0.585), (0.0, 0.600), (0.003, 0.70), (0.003, 0.90), (-0.003, 0.985), (-0.014, 1.022),
            (-0.032, 1.041), (-0.051, 1.038), (-0.064, 1.020), (-0.066, 0.98), (-0.064, 0.625),
            (-0.042, 0.585)]
    rings = []
    for x, y, nx, ny, groove in plan:
        ring = []
        for k, (o, z) in enumerate(prof):
            oo = o
            if ny > 0.25 and z < 0.80:                      # rear of the tub curves under
                oo -= ny * 0.075 * ((0.80 - z) / 0.215) ** 2
            if groove and k < 9:
                oo -= 0.005
            ring.append(Vector((x + nx * oo, y + ny * oo, z)))
        rings.append(ring)
    B.loop_loft(rings, K, closed=False, caps=True)
    # floor (rubber mat) and the pleated seats
    B.rbox((0, 0.62, 0.63), (1.0, 2.12, 0.02), "rubber", bev=0)
    # front seat: base, rounded cushion, pleated back on a painted panel
    B.rbox((0, 0.10, 0.70), (1.06, 0.50, 0.14), K, bev=0)
    B.rbox((0, 0.10, 0.83), (1.02, 0.50, 0.13), "leather", bev=0.045, seg=2)
    pleated_back(B, -0.50, 0.50, 0.89, 1.29, 0.38, math.radians(12), 7, panel=K)
    # rear seat
    B.rbox((0, 1.28, 0.70), (1.0, 0.48, 0.14), K, bev=0)
    B.rbox((0, 1.27, 0.835), (0.98, 0.50, 0.14), "leather", bev=0.045, seg=2)
    pleated_back(B, -0.30, 0.30, 0.90, 1.035, 1.57, math.radians(16), 6, panel=None, depth=0.07)
    # rear seat end rolls (side upholstery against the tub corners)
    for s in (1, -1):
        B.tube([(s * 0.47, 0.98, 0.88), (s * 0.465, 1.28, 0.90), (s * 0.36, 1.46, 0.93)], 0.05, 6, "leather")


def pleated_back(B, x0, x1, z0, z1, y, lean, npleat, panel="enamel", depth=0.05):
    """Seat back facing -Y: vertical rolls (pleats) with a rolled top, leaning back by `lean`."""
    cols = npleat * 3 + 1
    rows = 4
    G = []
    for i in range(rows):
        t = i / (rows - 1)
        z = lerp(z0, z1, t)
        row = []
        for j in range(cols):
            u = j / (cols - 1)
            x = lerp(x0, x1, u)
            ph = (u * npleat) % 1.0
            d = 0.016 * math.sin(math.pi * ph) ** 0.6
            d *= math.sin(math.pi * min(t * 1.4 + 0.15, 1.0)) ** 0.3
            yy = y - d + (z - z0) * math.tan(lean)
            row.append(Vector((x, yy, z)))
        G.append(row)
    with B.part(recalc=False):
        R = [[B.vert(p) for p in row] for row in G]
        B.grid(R, "leather", d=(0, -1, 0.2))
    # rolled top
    zt = z1 + 0.012
    yt = y + (z1 - z0) * math.tan(lean) - 0.004
    B.tube([(x0 - 0.01, yt, zt), (x1 + 0.01, yt, zt)], 0.03, 8, "leather")
    if panel:
        M = T(0, y + 0.03 + (z1 - z0) / 2 * math.tan(lean), (z0 + z1) / 2) @ RX(-lean)
        B.rbox((0, 0, 0), (x1 - x0 + 0.04, 0.05, z1 - z0 + 0.04), panel, M, bev=0.012, seg=1)
    else:
        M = T(0, y + depth / 2 + (z1 - z0) / 2 * math.tan(lean), (z0 + z1) / 2) @ RX(-lean)
        B.rbox((0, 0, 0), (x1 - x0 + 0.02, depth, z1 - z0), "leather", M, bev=0)


def hood_section(y, hw, zb, zs, zt, n_exp, k=5):
    pts = [Vector((hw, y, zb)), Vector((hw, y, (zb + zs) / 2))]
    for i in range(k + 1):
        t = (math.pi / 2) * i / k
        pts.append(Vector((hw * math.cos(t) ** (2 / n_exp), y, zs + (zt - zs) * math.sin(t) ** (2 / n_exp))))
    for i in range(k - 1, -1, -1):
        t = (math.pi / 2) * i / k
        pts.append(Vector((-hw * math.cos(t) ** (2 / n_exp), y, zs + (zt - zs) * math.sin(t) ** (2 / n_exp))))
    pts += [Vector((-hw, y, (zb + zs) / 2)), Vector((-hw, y, zb))]
    return pts


def t_hood_cowl(B):
    secs = [hood_section(-1.535, 0.236, 0.64, 1.05, 1.135, 3.2),
            hood_section(-0.88, 0.252, 0.64, 1.07, 1.168, 3.2)]
    for i in range(1, 11):
        t = i / 10
        e = sstep(t)
        y = lerp(-0.88, BODY_Y0 + 0.004, t)
        secs.append(hood_section(y, lerp(0.252, BODY_W + 0.002, e), 0.60 + 0.04 * (1 - e),
                                 lerp(1.07, 1.035, e), lerp(1.168, 1.236, t ** 0.85), lerp(3.2, 3.0, t)))
    B.loop_loft(secs, "enamel", closed=False, caps=True)


def outline_offset(pts, d):
    """Offset a closed 2D outline (x, z) by d along its outward normals (counter-clockwise)."""
    out = []
    n = len(pts)
    for i in range(n):
        p, a, b = Vector(pts[i]), Vector(pts[i - 1]), Vector(pts[(i + 1) % n])
        e1 = (p - a).normalized()
        e2 = (b - p).normalized()
        n1 = Vector((e1.y, -e1.x))
        n2 = Vector((e2.y, -e2.x))
        bis = (n1 + n2).normalized()
        out.append(p + bis * d / max(0.4, bis.dot(n1)))
    return out


def radiator_outline(hx, z0, zs, zt, rc, k=5):
    """Counter-clockwise (seen from the front, x to the right = -X world... we use plain x) outline:
    flat bottom, straight sides, rounded shoulders, arched top."""
    pts = [(-hx, z0), (hx, z0)]
    for i in range(k + 1):
        a = math.radians(90 * i / k)
        pts.append((hx - rc + rc * math.cos(a), zs - rc + rc * math.sin(a)))
    # arch from (hx - rc, zs) to (-(hx - rc), zs), peak zt
    for i in range(1, 6):
        u = i / 6
        x = lerp(hx - rc, -(hx - rc), u)
        pts.append((x, zs + (zt - zs) * math.sin(math.pi * u)))
    for i in range(k + 1):
        a = math.radians(90 + 90 * i / k)
        pts.append((-(hx - rc) + rc * math.cos(a), zs - rc + rc * math.sin(a)))
    return pts


def t_radiator(B):
    yf, yb = -1.645, -1.53
    outer = radiator_outline(0.25, 0.60, 1.165, 1.212, 0.06)
    inner = radiator_outline(0.198, 0.665, 1.105, 1.135, 0.035)
    bev = 0.012

    def loop(pts2, y):
        return [Vector((p[0], y, p[1])) for p in pts2]
    o_in = outline_offset(outer, -bev)
    i_out = outline_offset(inner, 0.008)
    # outer and inner outlines must have the same point count for the loft
    loops = [loop(outer, yb), loop(outer, yf + bev), loop(o_in, yf), loop(i_out, yf), loop(inner, yf + 0.008),
             loop(inner, yb)]
    B.loop_loft(loops, "enamel", closed=True)
    # core: vertical tubes (zigzag), recessed
    n = 24
    with B.part(recalc=False):
        top = []
        bot = []
        for j in range(n * 2 + 1):
            x = lerp(-0.205, 0.205, j / (n * 2))
            y = -1.612 if j % 2 == 0 else -1.600
            top.append(B.vert((x, y, 1.15)))
            bot.append(B.vert((x, y, 0.655)))
        B.grid([bot, top], "radiator_core", d=(0, -1, 0))
        # horizontal fin bands
    for z in (0.72, 0.82, 0.92, 1.02):
        B.rbox((0, -1.613, z), (0.41, 0.004, 0.006), "radiator_core", bev=0)
    # filler neck and cap on the top tank
    B.lathe([(0.0, 0.0), (0.024, 0.0), (0.024, 0.022), (0.036, 0.026), (0.038, 0.040), (0.032, 0.050),
             (0.012, 0.054), (0.0, 0.055)], 10, "enamel", T(0, -1.588, 1.200))
    # radiator apron / splash below the shell and the front crossmember
    B.rbox((0, -1.585, 0.575), (0.56, 0.10, 0.05), "enamel", bev=0.012, seg=1)


def t_fender_paths():
    """(y, z) control points of the Model T front and rear fender centre lines."""
    zc = 0.375
    Rf = 0.455
    front = []
    for a in (168, 150, 130, 110, 90, 70, 52):
        front.append((FA_T + Rf * math.cos(math.radians(a)), zc + Rf * math.sin(math.radians(a))))
    front += [(-0.925, 0.665), (-0.865, 0.545), (-0.81, 0.462), (-0.74, 0.440), (-0.70, 0.438)]
    # front tip turns down a little (the "bill")
    front.insert(0, (FA_T + Rf * math.cos(math.radians(178)) - 0.01, zc + Rf * math.sin(math.radians(178)) - 0.03))
    rear = [(0.70, 0.438), (0.76, 0.442), (0.83, 0.475), (0.89, 0.55), (0.95, 0.65)]
    for a in (124, 105, 85, 65, 45, 25, 8):
        rear.append((RA_T + 0.47 * math.cos(math.radians(a)), 0.38 + 0.47 * math.sin(math.radians(a))))
    return front, rear


def t_fenders(B):
    K = "enamel"

    def fsec(hw, c=0.028):
        pts = []
        for i in range(5):
            l = -hw + 2 * hw * i / 4
            pts.append((l, c * (1 - (l / hw) ** 2)))
        pts += [(hw + 0.007, -0.009), (hw - 0.002, -0.018)]
        for l in (0.5 * hw, -0.5 * hw):
            pts.append((l, c * (1 - (l / hw) ** 2) * 0.95 - 0.0055))
        pts += [(-hw + 0.002, -0.018), (-hw - 0.007, -0.009)]
        return pts

    front, rear = t_fender_paths()
    for s in (1, -1):
        for path, hw, n in ((front, 0.112, 14), (rear, 0.122, 12)):
            pts = smooth_path([(s * (TR_T + 0.004), y, z) for y, z in path], n)
            B.sweep(pts, fsec(hw), K, lat=(1, 0, 0))     # same lateral axis both sides: crown up on both
    # running boards (linoleum-topped steel, rolled edge) on three brackets each, splash aprons
    for s in (1, -1):
        B.rbox((s * 0.705, -0.01, 0.428), (0.25, 1.55, 0.022), K, bev=0.008, seg=1)
        B.rbox((s * 0.705, -0.01, 0.4405), (0.225, 1.50, 0.004), "rubber", bev=0)
        B.rbox((s * 0.566, -0.01, 0.512), (0.008, 1.50, 0.15), K, bev=0)
        for y in (-0.55, 0.0, 0.55):
            B.beam((s * 0.37, y, 0.505), (s * 0.80, y, 0.405), 0.03, 0.008, "iron", hint=(0, 0, 1), bev=0)
            B.beam((s * 0.37, y, 0.505), (s * 0.40, y, 0.405), 0.03, 0.008, "iron", hint=(1, 0, 0), bev=0)
        # splash shelf between the hood and the front fender
        B.rbox((s * 0.43, -1.20, 0.625), (0.33, 0.66, 0.008), K, bev=0)


def t_lamps(B, side_lamps=True, seg=14, tail=(0.40, 1.80, 0.70)):
    """seg: sides of the head lamps (14 touring, 10 coupe); side_lamps: the oil cowl lamps (not on
    the electrically equipped coupe); tail: tail lamp centre."""
    K = "enamel"
    # electric headlamps on fork brackets from the frame horns
    for s in (1, -1):
        c = Vector((s * 0.385, -1.585, 0.985))
        M = T(*c) @ ROT_X90
        prof = [(0.0, -0.125), (0.062, -0.112), (0.096, -0.076), (0.107, -0.030), (0.107, 0.0),
                (0.115, 0.008), (0.113, 0.021), (0.099, 0.025), (0.095, 0.015),
                (0.050, -0.030), (0.0, -0.052)]
        mats = [K] * 8 + ["reflector"] * 3
        B.lathe(prof, seg, mats, M)
        with B.part(recalc=False):
            rings = []
            for r, z in ((0.098, 0.019), (0.055, 0.031), (0.0, 0.036)):
                if r == 0:
                    v = B.vert(M @ Vector((0, 0, z)))
                    rings.append([v] * seg)
                else:
                    rings.append([B.vert(M @ Vector((r * math.cos(2 * math.pi * j / seg), r * math.sin(2 * math.pi * j / seg), z)))
                                  for j in range(seg)])
            B.grid(rings, "glass", closed_v=True, d=(0, -1, 0))
        # fork bracket and stem down to the frame horn
        for d in (-1, 1):
            B.tube([c + Vector((d * 0.104, 0.0, 0.0)), c + Vector((d * 0.10, 0.0, -0.07)),
                    c + Vector((d * 0.006, 0.0, -0.125))], 0.008, 6, "iron")
        B.tube([c + Vector((0, 0, -0.115)), Vector((s * 0.372, -1.575, 0.70)), Vector((s * 0.36, -1.565, 0.54))],
               0.012, 6, "iron")
        if not side_lamps:
            continue
        # oil side lamps on the cowl
        cy, cz = -0.58, 1.00
        cx = s * 0.575
        B.rbox((cx, cy, cz), (0.085, 0.095, 0.14), K, bev=0.012, seg=1)
        B.lathe([(0.0, 0.0), (0.048, 0.0), (0.050, 0.012), (0.028, 0.03), (0.016, 0.07), (0.022, 0.08), (0.0, 0.085)],
                8, K, T(cx, cy, cz + 0.07))
        B.lathe([(0.0, 0.0), (0.036, 0.0), (0.040, 0.012), (0.0, 0.016)], 14, K, T(cx, cy - 0.047, cz) @ ROT_X90)
        with B.part(recalc=False):
            B.face([B.vert(T(cx, cy - 0.064, cz) @ ROT_X90 @ Vector((0.03 * math.cos(2 * math.pi * j / 14),
                                                                      0.03 * math.sin(2 * math.pi * j / 14), 0)))
                    for j in range(14)], "glass", d=(0, -1, 0))
        B.beam((cx, cy, cz - 0.02), (s * 0.475, cy, cz - 0.03), 0.02, 0.012, "iron", hint=(0, 0, 1))
    # tail lamp on a bracket at the left rear
    c = Vector(tail)
    dy_, dz_ = c.y - 1.80, c.z - 0.70
    M = T(*c) @ ROT_XM90
    B.lathe([(0.0, -0.05), (0.04, -0.05), (0.046, -0.03), (0.046, 0.03), (0.04, 0.04), (0.03, 0.042),
             (0.0, 0.04)], 12, K, M)
    with B.part(recalc=False):
        B.face([B.vert(M @ Vector((0.031 * math.cos(2 * math.pi * j / 12), 0.031 * math.sin(2 * math.pi * j / 12), 0.0425)))
                for j in range(12)], "glass", d=(0, 1, 0))
    B.lathe([(0.0, 0.0), (0.02, 0.0), (0.018, 0.05), (0.0, 0.055)], 8, K, T(*c) @ T(0, 0, 0.046))
    B.beam((c.x, 1.74 + dy_, 0.62 + dz_), (c.x, 1.80 + dy_, 0.655 + dz_), 0.03, 0.006, "iron", hint=(1, 0, 0))
    B.beam((c.x, 1.54 + dy_, 0.58), (c.x, 1.74 + dy_, 0.62 + dz_), 0.03, 0.006, "iron", hint=(1, 0, 0))


def t_windshield(B):
    K = "enamel"
    WY = -0.44
    zb, zm, zt = 1.236, 1.512, 1.792
    for s in (1, -1):
        B.beam((s * 0.548, WY, 1.00), (s * 0.548, WY, zt + 0.012), 0.026, 0.024, K, hint=(0, 1, 0), bev=0.006, seg=1)
        B.beam((s * 0.548, WY - 0.004, 1.02), (s * 0.535, WY - 0.08, 1.07), 0.03, 0.01, "iron", hint=(1, 0, 0))
    for z in (zb, zm - 0.008, zm + 0.008, zt):
        B.beam((-0.536, WY, z), (0.536, WY, z), 0.022, 0.026, K, hint=(0, 0, 1), bev=0.005, seg=1)
    for z0, z1 in ((zb + 0.008, zm - 0.016), (zm + 0.016, zt - 0.008)):
        B.rbox((0, WY, (z0 + z1) / 2), (1.07, 0.006, z1 - z0 + 0.01), "glass", bev=0)
    # two leather straps from the top's front bow down to the windshield frame (buckled round the
    # top rail beside the posts)
    for s in (1, -1):
        x = s * 0.47
        pts = [(x, WY - 0.006, zt - 0.012), (x, WY - 0.016, zt + 0.006), (x, WY + 0.0, zt + 0.022),
               (x, -0.405, 1.846), (x, T_HEADER + 0.004, 1.866)]
        B.sweep(smooth_path(pts, 7, 3), rect_sec(0.032, 0.004), "leather", lat=(1, 0, 0))
        B.rbox((x, WY - 0.016, zt + 0.004), (0.038, 0.006, 0.026), "iron", bev=0)      # buckle


def t_steering(B):
    K = "enamel"
    col0 = Vector((0.27, -0.56, 0.90))
    col1 = Vector((0.27, -0.16, 1.24))
    B.tube([col0, col1], 0.021, 10, K, nrm=(1, 0, 0))
    ax = (col1 - col0).normalized()
    hub = col1 + ax * 0.03
    B.ring(hub + ax * 0.015, 0.19, 0.013, 28, 4, K, ax, ellipse=(0.014, 0.012))
    u = ax.cross(Vector((1, 0, 0))).normalized()
    v = ax.cross(u)
    for k in range(4):
        a = 2 * math.pi * (k + 0.5) / 4
        d = math.cos(a) * u + math.sin(a) * v
        B.tube([hub, hub + ax * 0.012 + d * 0.18], [(0.006, 0.012), (0.005, 0.009)], 6, K, nrm=ax)
    B.lathe([(0.0, -0.03), (0.032, -0.03), (0.036, 0.0), (0.028, 0.025), (0.0, 0.03)], 12, K,
            T(*hub) @ frame_from(ax))
    # spark and throttle quadrant with the two levers under the wheel
    q = col1 - ax * 0.06
    B.lathe([(0.0, -0.006), (0.075, -0.006), (0.075, 0.006), (0.0, 0.006)], 14, "iron", T(*q) @ frame_from(ax))
    for k, a in enumerate((0.6, 2.4)):
        d = math.cos(a) * u + math.sin(a) * v
        B.tube([q + ax * 0.012, q + ax * 0.012 + d * 0.13], [0.005, 0.004], 5, "iron", nrm=ax)


def t_chassis(B, light=False):
    """light (coupe): without the muffler, exhaust and hangers, simpler crank boss."""
    K = "enamel"
    for s in (1, -1):                       # side rails, running forward to the frame horns
        B.rbox((s * 0.36, -0.0175, 0.525), (0.045, 3.185, 0.095), K, bev=0.006)
    # front cross-member between the horns, under the radiator apron
    B.beam((-0.38, -1.585, 0.515), (0.38, -1.585, 0.515), 0.05, 0.08, K, hint=(0, 0, 1), bev=0.008, seg=1)
    # front: I-beam axle, spindles, transverse spring, radius rods, crank
    zc = 0.375
    B.beam((-0.63, FA_T, zc - 0.012), (0.63, FA_T, zc - 0.012), 0.042, 0.06, K, hint=(0, 0, 1), bev=0.008, seg=1)
    for s in (1, -1):
        B.lathe([(0.0, -0.05), (0.03, -0.05), (0.03, 0.05), (0.0, 0.05)], 10, K, T(s * 0.645, FA_T, zc))
        # spindle stub from the king pin into the hub (front wheels have 3 deg positive camber)
        B.tube([(s * 0.64, FA_T, zc), (s * (TR_T - 0.02), FA_T, zc + 0.002)], 0.016, 6, "iron", nrm=(0, 0, 1))
        B.tube([(s * 0.62, FA_T + 0.02, zc - 0.01), (s * 0.30, -0.95, zc + 0.01), (0, -0.62, 0.40)], 0.013, 6, K)
    leaf_spring(B, lambda u, k: Vector((u * 0.56, FA_T, 0.445 + 0.11 * (1 - u * u) + k * 0.009)), 0.56, 2, 0.045,
                0.008, K, (0, 1, 0))
    for s in (1, -1):
        B.beam((s * 0.56, FA_T, 0.44), (s * 0.56, FA_T, zc + 0.01), 0.03, 0.03, "iron", hint=(1, 0, 0))
    B.rbox((0, FA_T, 0.575), (0.78, 0.07, 0.05), K, bev=0.01)
    # starting crank, permanently fitted: shaft from the crankcase nose through a bearing boss in the
    # front cross-member, arm hanging straight down at rest, grip pointing forward
    zk, yk = 0.505, -1.715
    B.tube([(0, -1.50, zk), (0, yk + 0.006, zk)], 0.012, 8, "iron", nrm=(0, 0, 1))
    B.lathe([(0.0, 0.0), (0.032, 0.0), (0.032, 0.035), (0.020, 0.05), (0.0, 0.05)], 12, "iron",
            T(0, -1.605, zk) @ ROT_X90)                          # bearing boss on the cross-member
    B.lathe([(0.0, -0.012), (0.019, -0.012), (0.019, 0.012), (0.0, 0.012)], 10, "iron", T(0, yk, zk) @ ROT_X90)
    B.beam((0, yk, zk), (0, yk, zk - 0.17), 0.028, 0.012, "iron", hint=(0, 1, 0), bev=0.003)
    B.lathe([(0.0, -0.01), (0.014, -0.01), (0.018, 0.02), (0.018, 0.085), (0.012, 0.10), (0.0, 0.10)], 8,
            "iron", T(0, yk + 0.004, zk - 0.165) @ ROT_X90)        # grip on its pin, pointing forward
    # engine, pan, transmission, torque tube, rear axle with the differential, rear spring, muffler
    B.rbox((0, -1.17, 0.70), (0.34, 0.62, 0.34), "iron", bev=0.03, seg=1)
    B.rbox((0, -1.0, 0.47), (0.30, 1.05, 0.14), "iron", bev=0.04, seg=1)
    B.tube([(0, -0.48, 0.47), (0, 0.2, 0.43), (0, RA_T - 0.10, 0.385)], [0.06, 0.04, 0.035], 8, "iron")
    rprof = [(0.0, -0.68), (0.042, -0.68), (0.035, -0.60), (0.035, -0.22), (0.07, -0.14),
             (0.112, 0.0), (0.07, 0.14), (0.035, 0.22), (0.035, 0.60), (0.042, 0.68), (0.0, 0.68)]
    B.lathe(rprof, 8, "iron", T(0, RA_T, 0.38) @ ROT_Y90)
    leaf_spring(B, lambda u, k: Vector((u * 0.56, RA_T + 0.02, 0.44 + 0.10 * (1 - u * u) + k * 0.009)), 0.56, 2,
                0.045, 0.008, K, (0, 1, 0))
    B.rbox((0, RA_T + 0.02, 0.565), (0.78, 0.07, 0.05), K, bev=0.01)
    if light:
        return
    B.tube([(-0.22, -0.70, 0.46), (-0.22, -0.40, 0.42), (-0.22, 0.25, 0.42)], 0.055, 6, "iron")
    B.tube([(-0.22, 0.25, 0.42), (-0.24, 0.70, 0.42)], 0.016, 6, "iron")
    # exhaust pipe from the manifold (engine side) and two hanger straps to the right frame rail
    B.tube(smooth_path([(-0.22, -0.66, 0.47), (-0.21, -0.92, 0.55), (-0.15, -1.12, 0.66)], 6, 3), 0.02, 6, "iron")
    for y in (-0.45, 0.12):
        B.beam((-0.22, y, 0.45), (-0.36, y, 0.505), 0.03, 0.006, "iron", hint=(0, 0, 1), bev=0)


T_HEADER = -0.385                              # front bow (header) of the Model T top
T_BOWS = [0.30, 0.90, 1.46]                    # bows hinged at the pivot, front to rear
T_PIVOT = (1.18, 1.052)                        # (y, z) on the body side behind the rear door
T_HW = 0.585                                   # half width of the roof


def t_zr(y):
    t = (y + 0.43) / 1.75
    return 1.862 + 0.022 * t + 0.012 * math.sin(math.pi * t)


def t_top(B):
    """1917-20 Ford 'one-man' touring top, up: fabric roof from the front bow (header) to the rear
    bow with a slight sag between the bows and a short valance, rear curtain with quarters down to
    the body behind the pivots and a small celluloid back light, open sides (no side curtains up).
    Three bows hinge on one iron pivot each side; the header rides on the side rails (top irons) and
    is strapped to the windshield (t_windshield)."""
    F, hw, val, crown = "top_fabric", T_HW, 0.045, 0.032
    zr = t_zr
    allb = [T_HEADER] + T_BOWS
    yf, yr = T_HEADER - 0.02, T_BOWS[-1] + 0.07

    def sagf(y):
        for a, b in zip(allb, allb[1:]):
            if a <= y <= b:
                return 0.018 * math.sin(math.pi * (y - a) / (b - a)) ** 1.5
        return 0.0
    pads = 0.49
    lat = [(-hw, -val, False), (-hw - 0.002, -0.014, False), (-hw + 0.014, 0.0, False),
           (-pads - 0.03, None, True), (-pads, "pad", True), (-pads + 0.04, None, True),
           (-hw * 0.4, None, True), (0.0, None, True)]
    lat = lat + [(-l, n, i) for l, n, i in reversed(lat[:-1])]

    def roof_z(l, y):
        return zr(y) + crown * (1 - (l / hw) ** 2) - sagf(y) * (1 - (l / hw) ** 2) ** 0.6

    def roof_row(y, dz=0.0, dy=0.0):
        row = []
        for l, n, _ in lat:
            if n is None or n == "pad":
                z = roof_z(l, y) + (0.006 if n == "pad" else 0.0)
            else:
                z = zr(y) + n
            row.append(Vector((l, y + dy, z + dz)))
        return row
    ys = sorted(set([round(yf + (yr - yf) * i / 7, 4) for i in range(8)] + allb))
    ys = [y for i, y in enumerate(ys) if i == 0 or y - ys[i - 1] > 0.03 or y in allb]
    G = [roof_row(yf, -val, 0.004), roof_row(yf, -0.014)] + [roof_row(y) for y in ys] +         [roof_row(yr, -0.014), roof_row(yr, -0.03, -0.004)]
    B.sheet(G, 0.006, F)

    # rear curtain + quarters: loft from the body rim (behind the pivots, round the back) up to the
    # roof's rear edge; columns: side 3, corner 5, back 3, corner 5, side 3
    def plan_loop(xs, y0, ycs, xc, rc, yb):
        pts = []
        for k in range(3):
            pts.append((Vector((xs, lerp(y0, ycs, k / 2), 0)), Vector((1, 0, 0))))
        for k in range(1, 6):
            a = math.radians(90 * k / 5)
            n = Vector((math.cos(a), math.sin(a), 0))
            pts.append((Vector((xc, ycs, 0)) + n * rc, n))
        for x in (0.16, 0.0, -0.16):
            pts.append((Vector((x, yb, 0)), Vector((0, 1, 0))))
        for k in range(0, 5):
            a = math.radians(90 + 90 * k / 5)
            n = Vector((math.cos(a), math.sin(a), 0))
            pts.append((Vector((-xc, ycs, 0)) + n * rc, n))
        for k in range(2, -1, -1):
            pts.append((Vector((-xs, lerp(y0, ycs, k / 2), 0)), Vector((-1, 0, 0))))
        return pts
    py, pz = T_PIVOT
    bot = plan_loop(0.545, py, 1.33, 0.205, 0.34, 1.67)
    yrb = T_BOWS[-1]
    top = plan_loop(hw - 0.004, yrb, yr - 0.046, hw - 0.044, 0.04, yr - 0.006)
    ws = (0.0, 0.25, 0.50, 0.72, 1.0)
    C = []
    for w in ws:
        row = []
        for (pb, nb), (pt, nt) in zip(bot, top):
            p = pb.lerp(pt, w)
            zt = roof_z(min(abs(pt.x), hw), pt.y) - 0.012
            p.z = lerp(1.040, zt, w)
            p -= nb * 0.012 * math.sin(math.pi * w)           # fabric sags in a little
            row.append(p)
        C.append(row)
    win = [(2, 8), (2, 9)]                                     # back light: rows 2-3, x -0.16..0.16
    B.sheet_holed(C, 0.006, F, skip=win)
    # back light: celluloid pane and its stitched binding
    corners = [C[2][8], C[2][9], C[2][10], C[3][10], C[3][9], C[3][8]]
    with B.part(recalc=False):
        B.face([B.vert(p) for p in corners], "glass", d=(0, 1, 0))
    B.tube(corners, 0.0055, 4, "leather", closed=True, nrm=(0, 1, 0))
    # welt over the roof / curtain seam and a binding along the curtain foot on the body rim
    B.tube(smooth_path([p + Vector((0, 0.004, 0.002)) for p in C[-1]], 21, 3), 0.006, 4, F, nrm=(0, 0, 1))
    B.tube(smooth_path([p + Vector((0, 0, 0.004)) for p in C[0]], 21, 3), 0.007, 4, "leather", nrm=(0, 0, 1))

    # bows: across under the fabric; the three hinged bows have legs down to the pivots
    for yb in allb:
        acr = [Vector((l, yb, roof_z(l, yb) - 0.013)) for l in (-hw + 0.012, -hw * 0.6, 0.0, hw * 0.6, hw - 0.012)]
        el = Vector((-hw + 0.004, yb, zr(yb) - val + 0.008))
        er = Vector((hw - 0.004, yb, zr(yb) - val + 0.008))
        if yb == T_HEADER:
            pts = [el] + acr + [er]
        else:
            pl, pr = Vector((-0.572, py, pz)), Vector((0.572, py, pz))
            pts = [pl, pl.lerp(el, 0.5), el] + acr + [er, pr.lerp(er, 0.5), pr]
        B.tube(smooth_path(pts, 13 if yb != T_HEADER else 7, 4), (0.017, 0.010), 4, "enamel",
               nrm=(0, 1, 0), phase=math.pi / 4)
    # side rails (top irons) under the roof edge from the header to the rear bow
    for s in (1, -1):
        B.tube([Vector((s * (hw - 0.016), y, zr(y) - 0.012)) for y in (T_HEADER, T_BOWS[0], T_BOWS[1], yrb)],
               0.008, 4, "enamel", nrm=(0, 0, 1))
        # pivot: iron plate on the body side with the hinge bolt
        B.rbox((s * 0.566, py, pz - 0.02), (0.014, 0.07, 0.08), "iron", bev=0.004)
        B.lathe([(0.0, -0.016), (0.026, -0.016), (0.026, 0.016), (0.012, 0.024), (0.0, 0.024)], 10, "iron",
                T(s * 0.578, py, pz) @ (ROT_Y90 if s > 0 else ROT_YM90))


def build_model_t():
    B = Builder()
    Wh = {}
    for key, y, rear in (("f", FA_T, False), ("r", RA_T, True)):
        Bw = Builder()
        for s in (1, -1):
            wheel_model_t(Bw, s * TR_T, y, s, 0.381, rear)       # upright: the pairs turn (stage B)
        Wh[key] = (Bw, (0.0, y, 0.375))
    t_chassis(B)
    t_body(B)
    t_hood_cowl(B)
    t_radiator(B)
    t_fenders(B)
    t_lamps(B)
    t_windshield(B)
    t_steering(B)
    t_top(B)
    return B, Wh


# ----------------------------------------------------------------------------------------------
# F13 piano-box top buggy, shafts raised to the horse (horse_kit.py)
# ----------------------------------------------------------------------------------------------
def box_body(B, hw, y0, y1, rc, prof, mat, ridges=(), closed_floor=None):
    """Closed plan loop (rounded rectangle) swept with a closed profile; vertical moulding ridges at
    the given y on both long sides."""
    plan = []

    def add_side(x, ya, yb, sgn):
        ys = {ya, yb}
        for r in ridges:
            ys |= {r - 0.008, r, r + 0.008}
        for y in sorted(ys, reverse=yb < ya):
            if min(ya, yb) <= y <= max(ya, yb):
                plan.append((x, y, sgn, 0.0, any(abs(y - r) < 1e-6 for r in ridges)))
    add_side(hw, y0 + rc, y1 - rc, 1)
    for k in range(1, 3):
        a = math.radians(90 * k / 3)
        plan.append((hw - rc + rc * math.cos(a), y1 - rc + rc * math.sin(a), math.cos(a), math.sin(a), False))
    plan.append((hw - rc, y1, 0, 1, False))
    plan.append((-(hw - rc), y1, 0, 1, False))
    for k in range(1, 3):
        a = math.radians(90 + 90 * k / 3)
        plan.append((-(hw - rc) + rc * math.cos(a), y1 - rc + rc * math.sin(a), math.cos(a), math.sin(a), False))
    add_side(-hw, y1 - rc, y0 + rc, -1)
    for k in range(1, 3):
        a = math.radians(180 + 90 * k / 3)
        plan.append((-(hw - rc) + rc * math.cos(a), y0 + rc + rc * math.sin(a), math.cos(a), math.sin(a), False))
    plan.append((-(hw - rc), y0, 0, -1, False))
    plan.append(((hw - rc), y0, 0, -1, False))
    for k in range(1, 3):
        a = math.radians(270 + 90 * k / 3)
        plan.append(((hw - rc) + rc * math.cos(a), y0 + rc + rc * math.sin(a), math.cos(a), math.sin(a), False))
    rings = []
    for x, y, nx, ny, ridge in plan:
        rings.append([Vector((x + nx * (o + (0.006 if ridge and o > -0.001 else 0)),
                              y + ny * (o + (0.006 if ridge and o > -0.001 else 0)), z)) for o, z in prof])
    B.loop_loft(rings, mat, closed=True)


def build_buggy():
    B = Builder()
    K, G = "satin_black", "gear_paint"
    FA, RA, RF, RR, TR = -0.80, 0.82, 0.49, 0.535, 0.69
    Wh = {}
    for key, y, R, n in (("f", FA, RF, 14), ("r", RA, RR, 16)):
        Bw = Builder()
        for s in (1, -1):
            wheel_carriage(Bw, s * TR, y, s, R, n, 0.024, 0.042, 0.030, 0.052, 0.20, 0.022, tilt=0.0)
        Wh[key] = (Bw, (0.0, y, R - 0.002))
    # axles (iron, in wood beds), beds, head block, fifth wheel, springs, reach and stays
    for y, R in ((FA, RF), (RA, RR)):
        B.beam((-0.60, y, R), (0.60, y, R), 0.032, 0.032, "iron", hint=(0, 0, 1), bev=0.005)
        B.beam((-0.58, y, R + 0.035), (0.58, y, R + 0.035), 0.05, 0.042, G, hint=(0, 0, 1), bev=0.008, seg=2)
    B.ring((0, FA, RF + 0.060), 0.16, 0.0, 18, 4, "iron", (0, 0, 1), ellipse=(0.008, 0.012))
    B.beam((-0.42, FA, RF + 0.095), (0.42, FA, RF + 0.095), 0.06, 0.045, G, hint=(0, 0, 1), bev=0.01, seg=2)
    elliptic_spring(B, (0, FA, (RF + 0.12 + 0.795) / 2), 0.30, (0.795 - RF - 0.12) / 2, "x", "iron", leaves=1, t=0.011)
    elliptic_spring(B, (0, RA, (RR + 0.06 + 0.795) / 2), 0.31, (0.795 - RR - 0.06) / 2, "x", "iron", leaves=1, t=0.011)
    for y in (FA, RA):
        B.beam((-0.33, y, 0.80), (0.33, y, 0.80), 0.05, 0.03, G, hint=(0, 0, 1), bev=0.008)   # spring bars
    reach = smooth_path([(0, RA + 0.05, RR + 0.01), (0, 0.1, RR + 0.045), (0, FA + 0.05, RF + 0.11)], 8)
    B.tube(reach, (0.022, 0.018), 6, G, nrm=(0, 0, 1))
    for s in (1, -1):
        B.tube([(s * 0.45, RA, RR + 0.005), (s * 0.12, RA - 0.45, RR + 0.03), (0, 0.0, RR + 0.04)], 0.009, 6, "iron")
    # piano-box body with moulding lines
    prof = [(-0.012, 0.795), (0.008, 0.805), (0.008, 0.826), (0.0, 0.836), (0.0, 1.000),
            (0.008, 1.012), (0.008, 1.036), (-0.004, 1.048), (-0.020, 1.044), (-0.022, 0.84)]
    box_body(B, 0.31, -0.72, 0.76, 0.025, prof, K, ridges=(-0.26, 0.30))
    B.rbox((0, 0.02, 0.845), (0.58, 1.44, 0.016), K, bev=0.003)
    B.rbox((0, 0.02, 0.81), (0.30, 1.70, 0.055), G, bev=0.006)       # body sills, resting on the spring bars
    # seat: panelled seat box, rolled cushion, pleated lazy back with roll, iron arm rails
    B.rbox((0, 0.42, 1.10), (0.68, 0.52, 0.10), K, bev=0.008, seg=1)
    B.rbox((0, 0.40, 1.185), (0.64, 0.46, 0.085), "leather", bev=0.035, seg=2)
    B.tube([(-0.31, 0.18, 1.19), (0.31, 0.18, 1.19)], 0.032, 8, "leather")
    pleated_back(B, -0.30, 0.30, 1.14, 1.50, 0.64, math.radians(10), 6, panel=K)
    for s in (1, -1):
        B.tube(smooth_path([(s * 0.335, 0.70, 1.46), (s * 0.345, 0.55, 1.36), (s * 0.34, 0.30, 1.29),
                            (s * 0.335, 0.18, 1.18)], 7), 0.008, 5, "iron")
    # dash: patent leather on an iron rod frame, curved, leaning forward
    G2 = []
    for i in range(5):
        t = i / 4
        y = lerp(-0.735, -0.86, t) - 0.012 * math.sin(math.pi * t)
        z = lerp(1.045, 1.36, t)
        G2.append([Vector((lerp(-0.30, 0.30, j / 6), y + 0.025 * (1 - (lerp(-1, 1, j / 6)) ** 2), z)) for j in range(7)])
    B.sheet(G2, 0.008, "leather")
    rim = [G2[0][0], G2[-1][0], G2[-1][3], G2[-1][6], G2[0][6]]
    B.tube(smooth_path([G2[i][0] for i in range(5)] + [G2[4][j] for j in range(1, 7)] + [G2[i][6] for i in range(3, -1, -1)], 24, 3),
           0.006, 5, "iron")
    for s in (1, -1):
        B.tube([(s * 0.30, -0.80, 1.20), (s * 0.31, -0.70, 1.05)], 0.006, 6, "iron")
    # step plates on iron shanks
    for s in (1, -1):
        B.tube([(s * 0.30, 0.10, 0.82), (s * 0.36, 0.07, 0.70), (s * 0.40, 0.06, 0.61)], 0.011, 6, "iron")
        B.lathe([(0.0, -0.006), (0.055, -0.006), (0.06, 0.0), (0.055, 0.006), (0.0, 0.006)], 14, "iron",
                T(s * 0.42, 0.06, 0.60))
    # folding top with bows, joints and the back curtain
    def zr(y):
        t = (y + 0.12) / 0.86
        return BUGGY_TOP_Z + 0.012 * t + 0.01 * math.sin(math.pi * t)
    folding_top(B, 0.40, 0.345, [-0.10, 0.17, 0.42, 0.64], zr, (0.46, 1.30), 0.78, 1.24, 0.08, "top_fabric",
                K, sag=0.014, bow_size=(0.014, 0.008), rows=8, corner=3, hood_ws=(0.0, 0.25, 0.5, 0.75, 0.97), hood_from=2)
    for s in (1, -1):        # top joints: jointed props from the front bow leg to the third bow leg
        def leg(yb, w):
            e = Vector((s * (0.40 - 0.004), yb, zr(yb) - 0.039))
            p = Vector((s * (0.345 + 0.012), 0.46, 1.30))
            return p.lerp(e, w)
        a = leg(-0.10, 0.42)
        b = leg(0.42, 0.40)
        k = (a + b) / 2 + Vector((s * 0.03, 0, -0.035))
        B.tube([a, k], 0.007, 6, "iron")
        B.tube([k, b], 0.007, 6, "iron")
        B.lathe([(0.0, -0.012), (0.014, -0.008), (0.014, 0.008), (0.0, 0.012)], 8, "iron",
                T(*k) @ (ROT_Y90 if s > 0 else ROT_YM90))
        for p in (a, b):
            B.lathe([(0.0, -0.008), (0.011, -0.008), (0.011, 0.012), (0.0, 0.012)], 8, "iron",
                    T(*p) @ (ROT_Y90 if s > 0 else ROT_YM90))
    for s in (1, -1):        # seat irons carrying the top pivots down to the seat box sides
        B.beam((s * 0.349, 0.46, 1.318), (s * 0.349, 0.46, 1.10), 0.03, 0.012, "iron", hint=(1, 0, 0), bev=0)
    shafts(B, "buggy", G)
    return B, Wh


# ----------------------------------------------------------------------------------------------
# F14 light delivery wagon, open plank box, shafts raised to the horse (horse_kit.py), unlettered
# ----------------------------------------------------------------------------------------------
def build_delivery_wagon():
    B = Builder()
    K, W, G = "satin_black", "wagon_wood", "gear_paint"
    FA, RA, RF, RR, TR = -0.95, 0.95, 0.45, 0.53, 0.73
    for y, R, n in ((FA, RF, 12), (RA, RR, 14)):
        for s in (1, -1):
            wheel_carriage(B, s * TR, y, s, R, n, 0.038, 0.05, 0.038, 0.06, 0.24, 0.026, nseg=32, hub_seg=12)
    # axles, sand board, fifth wheel, front cross spring, rear side springs, bolsters, reach
    for y, R in ((FA, RF), (RA, RR)):
        B.beam((-0.64, y, R), (0.64, y, R), 0.04, 0.04, "iron", hint=(0, 0, 1), bev=0.006)
        B.beam((-0.60, y, R + 0.045), (0.60, y, R + 0.045), 0.065, 0.05, G, hint=(0, 0, 1), bev=0.01)
    B.ring((0, FA, RF + 0.08), 0.20, 0.0, 16, 3, "iron", (0, 0, 1), ellipse=(0.009, 0.014))
    B.rbox((0, FA, RF + 0.085), (0.30, 0.07, 0.036), G, bev=0.006)          # head block under the spring
    for s in (1, -1):                                                         # rear spring seats on the bed
        B.rbox((s * 0.44, RA, RR + 0.076), (0.05, 0.08, 0.016), "iron", bev=0)
    elliptic_spring(B, (0, FA, (RF + 0.10 + 0.84) / 2), 0.36, (0.84 - RF - 0.10) / 2, "x", "iron", w=0.045,
                    t=0.012, leaves=1)
    for s in (1, -1):
        elliptic_spring(B, (s * 0.44, RA, (RR + 0.075 + 0.84) / 2), 0.38, (0.84 - RR - 0.075) / 2, "y", "iron",
                        w=0.045, t=0.012, leaves=1)
    B.beam((-0.56, FA, 0.865), (0.56, FA, 0.865), 0.08, 0.05, G, hint=(0, 0, 1), bev=0.01)   # bolsters
    B.beam((-0.56, RA, 0.865), (0.56, RA, 0.865), 0.08, 0.05, G, hint=(0, 0, 1), bev=0.01)
    B.tube(smooth_path([(0, RA + 0.05, RR + 0.02), (0, 0.0, 0.56), (0, FA + 0.05, RF + 0.11)], 8), (0.026, 0.022), 8, G)
    # box: sills, floor boards, three boards a side, front end boards, tailgate
    x_in, x_out = 0.52, 0.542
    y0, y1 = -1.10, 1.48
    for s in (1, -1):
        B.beam((s * 0.40, y0, 0.905), (s * 0.40, y1, 0.905), 0.07, 0.05, G, hint=(0, 0, 1), bev=0.008)
    bi = 0
    for k in range(6):
        x = lerp(-0.45, 0.45, k / 5)
        with B.part(grain=(0, 1, 0), board=bi):
            B.rbox((x, (y0 + y1) / 2, 0.938), (0.178, y1 - y0, 0.022), W, bev=0)
        bi += 1
    zs = [(0.950, 1.064), (1.068, 1.182), (1.186, 1.300)]
    for s in (1, -1):
        for z0, z1 in zs:
            with B.part(grain=(0, 1, 0), board=bi):
                B.rbox((s * (x_in + x_out) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x_out - x_in, y1 - y0 + 0.044, z1 - z0),
                       W, bev=0.004)
            bi += 1
    for yy in (y0 - 0.011, y1 + 0.011):
        for z0, z1 in zs:
            with B.part(grain=(1, 0, 0), board=bi):
                B.rbox((0, yy, (z0 + z1) / 2), (2 * x_in, 0.022, z1 - z0), W, bev=0.004)
            bi += 1
    # tailgate cleats, iron hinge rod and chains to the sides
    for s in (1, -1):
        with B.part(grain=(0, 0, 1), board=bi):
            B.rbox((s * 0.36, y1 + 0.033, 1.125), (0.06, 0.022, 0.35), W, bev=0.004)
        bi += 1
    B.tube([(-0.56, y1 + 0.03, 0.952), (0.56, y1 + 0.03, 0.952)], 0.009, 6, "iron")
    for s in (1, -1):
        a = Vector((s * 0.50, y1 + 0.03, 1.285))
        b = Vector((s * (x_out + 0.008), y1 - 0.20, 1.285))
        for k in range(3):
            t0 = (k + 0.5) / 3
            p = a.lerp(b, t0) + Vector((0, 0, -0.035 * math.sin(math.pi * t0)))
            d = (b - a).normalized()
            axis = Vector((0, 0, 1)) if k % 2 == 0 else d.cross(Vector((0, 0, 1)))
            B.ring(p, 0.019, 0.0, 6, 3, "iron", axis, ellipse=(0.0035, 0.0035))
        B.lathe([(0.0, -0.01), (0.012, -0.01), (0.012, 0.012), (0.0, 0.015)], 8, "iron",
                T(*b) @ (ROT_Y90 if s > 0 else ROT_YM90))
    # iron: stake straps, corner irons, top bands, stake pockets
    for s in (1, -1):
        for y in (-0.80, -0.10, 0.60, 1.25):
            B.rbox((s * (x_out + 0.004), y, 1.115), (0.008, 0.04, 0.39), "iron", bev=0)
            B.rbox((s * (x_out + 0.012), y, 0.905), (0.026, 0.05, 0.06), "iron", bev=0)
        for y in (y0 - 0.02, y1 + 0.02):
            B.rbox((s * (x_out + 0.003), y, 1.12), (0.008, 0.06, 0.37), "iron", bev=0)
        B.rbox((s * (x_in + x_out) / 2, (y0 + y1) / 2, 1.303), (x_out - x_in + 0.012, y1 - y0 + 0.06, 0.008),
               "iron", bev=0)
    # footboard and dash in front of the box, braces
    with B.part(grain=(1, 0, 0), board=bi):
        M = T(0, -1.27, 1.005) @ RX(math.radians(-14))
        B.rbox((0, 0, 0), (1.06, 0.34, 0.024), W, M, bev=0.004)
    bi += 1
    for z0 in (1.03, 1.15):
        with B.part(grain=(1, 0, 0), board=bi):
            B.rbox((0, -1.445, z0 + 0.057), (1.06, 0.022, 0.114), W, bev=0.004)
        bi += 1
    for s in (1, -1):
        B.beam((s * 0.50, -1.10, 0.95), (s * 0.50, -1.43, 1.04), 0.03, 0.008, "iron", hint=(1, 0, 0), bev=0)
        B.beam((s * 0.50, -1.43, 1.0), (s * 0.50, -1.43, 1.27), 0.03, 0.008, "iron", hint=(1, 0, 0), bev=0)
    # driver's seat on bent iron risers, cushion, back rail on spindles
    sy = -0.80
    for s in (1, -1):
        for dy in (-0.14, 0.14):
            B.tube(smooth_path([(s * 0.535, sy + dy * 1.4, 1.30), (s * 0.52, sy + dy * 1.15, 1.36),
                                (s * 0.50, sy + dy, 1.405)], 5, 3), 0.009, 5, "iron")
    with B.part(grain=(1, 0, 0), board=bi):
        B.rbox((0, sy, 1.418), (1.12, 0.38, 0.03), W, bev=0.006, seg=1)
    bi += 1
    B.rbox((0, sy, 1.465), (1.06, 0.34, 0.07), "leather", bev=0.03, seg=1)
    with B.part(grain=(1, 0, 0), board=bi):
        B.rbox((0, sy + 0.20, 1.62), (1.12, 0.03, 0.10), W, bev=0.006, seg=1)
    bi += 1
    for x in (-0.50, -0.17, 0.17, 0.50):
        B.tube([(x, sy + 0.17, 1.43), (x, sy + 0.20, 1.57)], 0.008, 5, "iron")
    shafts(B, "delivery-wagon", G)
    return B, {}


# ----------------------------------------------------------------------------------------------
# Stage B of "Street traffic, round 2" (2026-12-02): Model T coupe, Dodge Brothers touring car,
# far versions (<node>_lo) of all five vehicles, wheels as separate parts, seat points.
# ----------------------------------------------------------------------------------------------
def tub_plan(W, y0, y1, rc, cy, grooves=((), ()), nc=6):
    """Plan path (x, y, nx, ny, groove) of an open touring tub: left front, round the rear, right
    front (as t_plan, with the sizes passed in; cy + rc must be y1)."""
    def side(x, sgn, gr):
        ys = {y0, cy}
        for g in gr:
            ys |= {g - 0.006, g, g + 0.006}
        return [(x, y, sgn, 0.0, any(abs(y - g) < 1e-6 for g in gr)) for y in sorted(ys, reverse=(sgn < 0))]
    pts = side(W, 1, grooves[0])
    cx = W - rc
    for k in range(1, nc + 1):
        a = math.radians(90 * k / nc)
        pts.append((cx + rc * math.cos(a), cy + rc * math.sin(a), math.cos(a), math.sin(a), False))
    pts.append((0.0, y1, 0.0, 1.0, False))
    for k in range(0, nc):
        a = math.radians(90 + 90 * k / nc)
        pts.append((-cx + rc * math.cos(a), cy + rc * math.sin(a), math.cos(a), math.sin(a), False))
    pts += side(-W, -1, grooves[1])
    return pts


def tub_shell(B, W, y0, y1, rc, cy, prof, grooves=((), ()), z_tuck=0.80, tuck=0.075, nc=6, mat="enamel",
              groove_rows=9):
    """Double-walled open body: the closed profile [(offset, z)] swept along tub_plan; the rear
    curves under below z_tuck; door lines are 5 mm grooves at the given y."""
    zb = prof[0][1]
    rings = []
    for x, y, nx, ny, groove in tub_plan(W, y0, y1, rc, cy, grooves, nc):
        ring = []
        for k, (o, z) in enumerate(prof):
            oo = o
            if ny > 0.25 and z < z_tuck:
                oo -= ny * tuck * ((z_tuck - z) / (z_tuck - zb)) ** 2
            if groove and k < groove_rows:
                oo -= 0.005
            ring.append(Vector((x + nx * oo, y + ny * oo, z)))
        rings.append(ring)
    B.loop_loft(rings, mat, closed=False, caps=True)


def steering(B, rim_c, r=0.19, length=0.53, light=False, K="enamel"):
    """Column, wheel (rim centre rim_c, axis as on the Model T so the kits' `Drive` hands fit) and
    the spark / throttle quadrant. light: fewer sides (coupe, Dodge)."""
    ax = Vector((0.0, 0.40, 0.34)).normalized()
    col1 = Vector(rim_c) - ax * 0.045
    col0 = col1 - ax * length
    nr, ns, nc_ = (16, 4, 6) if light else (28, 4, 10)
    B.tube([col0, col1], 0.021, nc_, K, nrm=(1, 0, 0))
    hub = col1 + ax * 0.03
    B.ring(hub + ax * 0.015, r, 0.013, nr, ns, K, ax, ellipse=(0.014, 0.012))
    u = ax.cross(Vector((1, 0, 0))).normalized()
    v = ax.cross(u)
    for k in range(4):
        a = 2 * math.pi * (k + 0.5) / 4
        d = math.cos(a) * u + math.sin(a) * v
        B.tube([hub, hub + ax * 0.012 + d * (r - 0.01)], [(0.006, 0.012), (0.005, 0.009)], 4 if light else 6, K, nrm=ax)
    B.lathe([(0.0, -0.03), (0.032, -0.03), (0.036, 0.0), (0.028, 0.025), (0.0, 0.03)], 8 if light else 12, K,
            T(*hub) @ frame_from(ax))
    q = col1 - ax * 0.06
    B.lathe([(0.0, -0.006), (0.075, -0.006), (0.075, 0.006), (0.0, 0.006)], 8 if light else 14, "iron",
            T(*q) @ frame_from(ax))
    for a in (0.6, 2.4):
        d = math.cos(a) * u + math.sin(a) * v
        B.tube([q + ax * 0.012, q + ax * 0.012 + d * 0.13], [0.005, 0.004], 3 if light else 5, "iron", nrm=ax)


def glass_quad(B, pts, d):
    with B.part(recalc=False):
        B.face([B.vert(p) for p in pts], "glass", d=d)


# ----------------------------------------------------------------------------------------------
# Ford Model T coupe, 1917-20 form (PHOTO for the type: the Muirhead Union Hotel card)
# Same chassis, hood, radiator, fenders, head lamps and wheels as the touring car. Tall closed
# two-seat cab (flat leatherette roof, two doors with drop glass, quarter lights, two-piece
# windshield, small back light) and a rounded rear deck. Electric equipment (1919 on, standard on
# closed cars): no oil side lamps.
# ----------------------------------------------------------------------------------------------
CP = dict(yf=-0.44, yb=0.90, rc=0.11, W=0.548, xr=0.21, thick=0.04,
          ys=(-0.44, -0.385, 0.20, 0.265, 0.60, 0.79),
          zs=(0.585, 1.05, 1.14, 1.34, 1.60, 1.76, 1.885),
          off=(-0.03, 0.004, 0.0, -0.003, -0.007, -0.010, -0.012))


def coupe_cols(nc=3):
    W, yb, rc = CP["W"], CP["yb"], CP["rc"]
    cols = [(W, y, 1.0, 0.0) for y in CP["ys"]]
    for k in range(1, nc + 1):
        a = math.radians(90 * k / nc)
        cols.append((W - rc + rc * math.cos(a), yb - rc + rc * math.sin(a), math.cos(a), math.sin(a)))
    cols += [(CP["xr"], yb, 0.0, 1.0), (-CP["xr"], yb, 0.0, 1.0)]
    for k in range(0, nc):
        a = math.radians(90 + 90 * k / nc)
        cols.append((-(W - rc) + rc * math.cos(a), yb - rc + rc * math.sin(a), math.cos(a), math.sin(a)))
    cols += [(-W, y, -1.0, 0.0) for y in reversed(CP["ys"])]
    return cols


def coupe_grid(nc=3, zs=None, off=None):
    cols = coupe_cols(nc)
    zs = zs or CP["zs"]
    off = off or CP["off"]
    return [[Vector((x + nx * o, y + ny * o, z)) for x, y, nx, ny in cols] for z, o in zip(zs, off)], cols


def coupe_cab(B):
    K = "enamel"
    G, cols = coupe_grid()
    n = len(cols)                                   # 20 columns: cells 1 / 3 = left door / quarter light,
    wins = {1: (2, 5), 3: (2, 5), n - 3: (2, 5), n - 5: (2, 5), 9: (3, 4)}     # 9 = back light
    skip = [(r, c) for c, (r0, r1) in wins.items() for r in range(r0, r1)]
    B.sheet_holed(G, CP["thick"], K, skip=skip)
    for c, (r0, r1) in wins.items():
        nx, ny = cols[c][2] + cols[c + 1][2], cols[c][3] + cols[c + 1][3]
        glass_quad(B, [G[r0][c], G[r0][c + 1], G[r1][c + 1], G[r1][c]], (nx, ny, 0))
    W, yf = CP["W"], CP["yf"]
    # front: filler board on the cowl, two-piece windshield in a painted frame, header panel
    B.rbox((0, yf + 0.006, 1.135), (2 * W - 0.02, 0.028, 0.22), K, bev=0)
    for z in (1.245, 1.508):
        B.beam((-W + 0.018, yf, z), (W - 0.018, yf, z), 0.022, 0.028, K, hint=(0, 0, 1), bev=0.005, seg=1)
    B.rbox((0, yf + 0.004, 1.828), (2 * W - 0.03, 0.036, 0.118), K, bev=0)
    for z0, z1 in ((1.255, 1.498), (1.518, 1.772)):
        B.rbox((0, yf, (z0 + z1) / 2), (2 * W - 0.03, 0.006, z1 - z0), "glass", bev=0)
    # roof: leatherette on a crowned deck, small overhang all round, a little more over the windshield
    hw = W + 0.05
    R = []
    for y in (yf - 0.085, yf, 0.23, 0.72, CP["yb"] + 0.04):
        droop = 0.018 if y < yf - 0.01 else 0.0
        R.append([Vector((x, y, 1.925 + 0.034 * (1 - (x / hw) ** 2) - droop)) for x in
                  (-hw, -hw * 0.6, 0.0, hw * 0.6, hw)])
    B.sheet(R, 0.05, "top_fabric")
    # rear deck (turtle back)
    secs = [hood_section(y, hw_, zb, zs_, zt, 3.0, k=3) for y, hw_, zb, zs_, zt in
            ((0.86, 0.50, 0.60, 0.90, 1.05), (1.25, 0.49, 0.60, 0.88, 1.03), (1.55, 0.46, 0.60, 0.84, 0.985),
             (1.68, 0.40, 0.62, 0.78, 0.90), (1.725, 0.30, 0.66, 0.735, 0.82))]
    B.loop_loft(secs, K, closed=False, caps=True)
    # inside: floor mat, seat for two, steering
    B.rbox((0, 0.20, 0.63), (2 * W - 0.06, 1.24, 0.02), "rubber", bev=0)
    B.rbox((0, 0.46, 0.70), (2 * W - 0.06, 0.62, 0.14), K, bev=0)
    B.rbox((0, 0.42, 0.83), (2 * W - 0.08, 0.50, 0.13), "leather", bev=0.04, seg=1)
    B.rbox((0, 0, 0), (2 * W - 0.08, 0.10, 0.52), "leather", T(0, 0.745, 1.13) @ RX(math.radians(-11)), bev=0.03, seg=1)
    steering(B, (0.27, -0.126, 1.269), light=True)
    # outside door handles (the doors are hinged at the rear); the door check lines are in the bake
    for s in (1, -1):
        x = s * (W + CP["thick"] / 2)
        B.tube([(x, -0.30, 1.00), (x + s * 0.022, -0.30, 1.00), (x + s * 0.024, -0.235, 1.00)], 0.007, 5, "iron")


def build_model_t_coupe():
    B = Builder()
    Wh = {}
    for key, y, rear in (("f", FA_T, False), ("r", RA_T, True)):
        Bw = Builder()
        for s in (1, -1):
            wheel_model_t(Bw, s * TR_T, y, s, 0.381, rear, nseg=24, lugs=False, hub_seg=10)
        Wh[key] = (Bw, (0.0, y, 0.375))
    t_chassis(B, light=True)
    t_hood_cowl(B)
    t_radiator(B)
    t_fenders(B)
    t_lamps(B, side_lamps=False, seg=10, tail=(0.40, 1.755, 0.72))
    coupe_cab(B)
    return B, Wh


# ----------------------------------------------------------------------------------------------
# Dodge Brothers touring car, 1919-20 (TYPICAL): 114 in wheelbase, top folded down in its boot.
# The driver's place repeats the Model T's (floor, cushion, wheel), so the man kit's `Drive` fits.
# ----------------------------------------------------------------------------------------------
DG = dict(FA=-1.45, RA=1.45, TR=0.72, R=0.42, zc=0.414, W=0.62, y0=-0.30, y1=1.98, rc=0.34, cy=1.64,
          floor=0.52, belt=1.07, doors=(-0.20, 0.40, 0.78, 1.26), rad_f=-1.83, rad_b=-1.70, hood_b=-0.84, hood_f=0.275, hood_r=0.365, rad_hx=0.29,
          driver=(0.29, 0.30), ws_top=1.70, ws_mid=1.455)
DG_PROF = [(-0.02, 0.47), (0.0, 0.49), (0.006, 0.62), (0.008, 0.85), (0.002, 1.014), (-0.009, 1.051),
           (-0.027, 1.070), (-0.046, 1.067), (-0.059, 1.049), (-0.061, 1.01), (-0.059, 0.53), (-0.04, 0.47)]


def dg_hood_hw(y):
    return lerp(DG["hood_f"], DG["hood_r"], (y - DG["rad_b"]) / (DG["hood_b"] - DG["rad_b"]))


def dg_hood_secs(k=5, steps=8):
    secs = [hood_section(DG["rad_b"] - 0.005, DG["hood_f"], 0.60, 1.07, 1.165, 3.4, k),
            hood_section(DG["hood_b"], DG["hood_r"], 0.60, 1.08, 1.185, 3.4, k)]
    for i in range(1, steps + 1):
        t = i / steps
        e = sstep(t)
        y = lerp(DG["hood_b"], DG["y0"] + 0.004, t)
        secs.append(hood_section(y, lerp(DG["hood_r"], DG["W"] + 0.002, e), lerp(0.60, 0.49, e), lerp(1.08, 1.062, e),
                                 lerp(1.185, 1.205, t ** 0.85), lerp(3.4, 3.0, t), k))
    return secs


def dg_fender_paths():
    FA, RA = DG["FA"], DG["RA"]
    zc, Rf = DG["zc"], 0.50
    front = [(FA + Rf * math.cos(math.radians(178)) - 0.01, zc + Rf * math.sin(math.radians(178)) - 0.035)]
    for a in (168, 150, 130, 110, 90, 70, 52):
        front.append((FA + Rf * math.cos(math.radians(a)), zc + Rf * math.sin(math.radians(a))))
    front += [(FA + 0.40, 0.70), (FA + 0.47, 0.56), (FA + 0.53, 0.455), (FA + 0.60, 0.415), (FA + 0.66, 0.41)]
    rear = [(RA - 0.66, 0.41), (RA - 0.60, 0.415), (RA - 0.53, 0.45), (RA - 0.47, 0.54), (RA - 0.41, 0.66)]
    for a in (124, 105, 85, 65, 45, 25, 8):
        rear.append((RA + 0.51 * math.cos(math.radians(a)), 0.42 + 0.51 * math.sin(math.radians(a))))
    return front, rear


def dg_body(B):
    K = "enamel"
    d = DG["doors"]
    tub_shell(B, DG["W"], DG["y0"], DG["y1"], DG["rc"], DG["cy"], DG_PROF, (d, d), z_tuck=0.78, tuck=0.10)
    B.rbox((0, 0.80, DG["floor"] - 0.01), (2 * DG["W"] - 0.12, 2.16, 0.02), "rubber", bev=0)
    # front seat (bench): base, cushion (top 0.255 above the floor, as on the Model T), pleated back
    B.rbox((0, 0.31, 0.61), (1.10, 0.54, 0.20), K, bev=0)
    B.rbox((0, 0.30, 0.71), (1.06, 0.50, 0.13), "leather", bev=0.045, seg=2)
    pleated_back(B, -0.52, 0.52, 0.80, 1.085, 0.565, math.radians(12), 7, panel=K)
    # rear seat over the axle
    B.rbox((0, 1.58, 0.61), (1.06, 0.56, 0.22), K, bev=0)
    B.rbox((0, 1.545, 0.78), (1.02, 0.52, 0.13), "leather", bev=0.045, seg=2)
    pleated_back(B, -0.36, 0.36, 0.89, 1.075, 1.805, math.radians(16), 6, panel=None, depth=0.07)
    for s in (1, -1):
        B.tube([(s * 0.50, 1.24, 0.87), (s * 0.495, 1.58, 0.90), (s * 0.38, 1.77, 0.93)], 0.055, 6, "leather")
    # robe rail on the back of the front seat
    B.tube([(-0.40, 0.70, 0.98), (-0.40, 0.735, 1.0), (0.40, 0.735, 1.0), (0.40, 0.70, 0.98)], 0.008, 4, "iron")


def dg_hood(B):
    K = "enamel"
    B.loop_loft(dg_hood_secs(), K, closed=False, caps=True)
    # louvres: a row of pressed slats low on each hood side
    for s in (1, -1):
        for i in range(11):
            y = -1.60 + 0.066 * i
            B.rbox((s * (dg_hood_hw(y) + 0.003), y, 0.84), (0.012, 0.020, 0.25), K, bev=0)
    # centre hinge
    B.tube([(0, DG["rad_b"], 1.168), (0, DG["hood_b"], 1.188)], 0.006, 4, K, nrm=(0, 0, 1))


def dg_radiator(B):
    yf, yb = DG["rad_f"], DG["rad_b"]
    hx = DG["rad_hx"]
    outer = radiator_outline(hx, 0.56, 1.19, 1.208, 0.085)
    inner = radiator_outline(hx - 0.06, 0.63, 1.085, 1.098, 0.05)
    bev = 0.014

    def loop(pts2, y):
        return [Vector((p[0], y, p[1])) for p in pts2]
    loops = [loop(outer, yb), loop(outer, yf + bev), loop(outline_offset(outer, -bev), yf),
             loop(outline_offset(inner, 0.008), yf), loop(inner, yf + 0.008), loop(inner, yb)]
    B.loop_loft(loops, "enamel", closed=True)
    n = 20
    with B.part(recalc=False):
        top, bot = [], []
        for j in range(n * 2 + 1):
            x = lerp(-(hx - 0.053), hx - 0.053, j / (n * 2))
            y = yf + 0.034 if j % 2 == 0 else yf + 0.046
            top.append(B.vert((x, y, 1.10)))
            bot.append(B.vert((x, y, 0.62)))
        B.grid([bot, top], "radiator_core", d=(0, -1, 0))
    for z in (0.74, 0.86, 0.98):
        B.rbox((0, yf + 0.033, z), (2 * hx - 0.11, 0.004, 0.006), "radiator_core", bev=0)
    # plain round badge on the header tank (no lettering) and the filler cap
    B.lathe([(0.0, 0.0), (0.036, 0.0), (0.036, 0.006), (0.028, 0.011), (0.0, 0.012)], 12,
            ["reflector", "reflector", "reflector", "iron"], T(0, yf, 1.146) @ ROT_X90)
    B.lathe([(0.0, 0.0), (0.026, 0.0), (0.026, 0.020), (0.040, 0.024), (0.042, 0.040), (0.034, 0.050),
             (0.012, 0.054), (0.0, 0.055)], 10, "enamel", T(0, (yf + yb) / 2, 1.196))
    B.rbox((0, (yf + yb) / 2, 0.545), (2 * hx + 0.05, 0.11, 0.05), "enamel", bev=0.012, seg=1)


def fender_sec(hw, c=0.028):
    pts = []
    for i in range(5):
        l = -hw + 2 * hw * i / 4
        pts.append((l, c * (1 - (l / hw) ** 2)))
    pts += [(hw + 0.007, -0.009), (hw - 0.002, -0.018)]
    for l in (0.5 * hw, -0.5 * hw):
        pts.append((l, c * (1 - (l / hw) ** 2) * 0.95 - 0.0055))
    pts += [(-hw + 0.002, -0.018), (-hw - 0.007, -0.009)]
    return pts


def dg_fenders(B):
    K = "enamel"
    front, rear = dg_fender_paths()
    xc = 0.745
    for s in (1, -1):
        for path, hw, n in ((front, 0.125, 14), (rear, 0.125, 12)):
            B.sweep(smooth_path([(s * xc, y, z) for y, z in path], n), fender_sec(hw, 0.042), K, lat=(1, 0, 0))
        y0, y1 = DG["FA"] + 0.66, DG["RA"] - 0.66
        B.rbox((s * 0.74, 0, 0.398), (0.255, y1 - y0 + 0.04, 0.022), K, bev=0.008, seg=1)
        B.rbox((s * 0.74, 0, 0.4105), (0.225, y1 - y0 - 0.02, 0.004), "rubber", bev=0)
        B.rbox((s * 0.617, 0, 0.452), (0.008, y1 - y0, 0.10), K, bev=0)             # splash apron
        for y in (-0.55, 0.0, 0.55):
            B.beam((s * 0.39, y, 0.47), (s * 0.84, y, 0.375), 0.03, 0.008, "iron", hint=(0, 0, 1), bev=0)
        B.rbox((s * 0.47, -1.28, 0.605), (0.31, 0.90, 0.008), K, bev=0)             # shelf hood / fender


def dg_lamps(B, seg=12):
    K = "enamel"
    for s in (1, -1):
        c = Vector((s * 0.445, -1.80, 0.925))
        M = T(*c) @ ROT_X90
        prof = [(0.0, -0.150), (0.070, -0.135), (0.108, -0.090), (0.120, -0.035), (0.120, 0.0),
                (0.128, 0.008), (0.126, 0.022), (0.110, 0.026), (0.106, 0.016), (0.055, -0.035), (0.0, -0.058)]
        B.lathe(prof, seg, [K] * 8 + ["reflector"] * 3, M)
        with B.part(recalc=False):
            rings = []
            for r, z in ((0.109, 0.020), (0.060, 0.033), (0.0, 0.038)):
                if r == 0:
                    rings.append([B.vert(M @ Vector((0, 0, z)))] * seg)
                else:
                    rings.append([B.vert(M @ Vector((r * math.cos(2 * math.pi * j / seg),
                                                     r * math.sin(2 * math.pi * j / seg), z))) for j in range(seg)])
            B.grid(rings, "glass", closed_v=True, d=(0, -1, 0))
        # bracket: a post up from the fender apron and the tie bar between the lamps
        B.tube([c + Vector((0, 0.02, -0.11)), Vector((s * 0.445, -1.76, 0.70)), Vector((s * 0.43, -1.72, 0.60))],
               0.013, 5, "iron")
    B.tube([(-0.34, -1.775, 0.90), (0.34, -1.775, 0.90)], 0.009, 4, "iron", nrm=(0, 0, 1))
    # tail lamp beside the spare, on the left
    c = Vector((0.47, 2.07, 0.74))
    M = T(*c) @ ROT_XM90
    B.lathe([(0.0, -0.05), (0.04, -0.05), (0.046, -0.03), (0.046, 0.03), (0.04, 0.04), (0.03, 0.042), (0.0, 0.04)],
            10, K, M)
    with B.part(recalc=False):
        B.face([B.vert(M @ Vector((0.031 * math.cos(2 * math.pi * j / 10), 0.031 * math.sin(2 * math.pi * j / 10), 0.0425)))
                for j in range(10)], "glass", d=(0, 1, 0))
    B.beam((0.47, 1.93, 0.56), (0.47, 2.06, 0.70), 0.03, 0.006, "iron", hint=(1, 0, 0), bev=0)


def dg_windshield(B):
    K = "enamel"
    zt = DG["ws_top"]
    y0, rake = DG["y0"] + 0.012, 0.045                      # the frame leans back a little

    def yy(z):
        return y0 + rake * (z - 1.06) / (zt - 1.06)
    xp = DG["W"] - 0.035
    for s in (1, -1):
        B.beam((s * xp, yy(1.02), 1.02), (s * xp, yy(zt + 0.012), zt + 0.012), 0.028, 0.026, K, hint=(0, 1, 0),
               bev=0.006, seg=1)
    zb, zm = 1.215, DG["ws_mid"]
    for z in (zb, zm - 0.008, zm + 0.008, zt):
        B.beam((-xp + 0.012, yy(z), z), (xp - 0.012, yy(z), z), 0.022, 0.026, K, hint=(0, 0, 1), bev=0.005, seg=1)
    a = math.atan2(rake, zt - 1.06)
    for z0, z1 in ((zb + 0.008, zm - 0.016), (zm + 0.016, zt - 0.008)):
        B.rbox((0, 0, 0), (2 * xp - 0.03, 0.006, z1 - z0 + 0.01), "glass",
               T(0, yy((z0 + z1) / 2), (z0 + z1) / 2) @ RX(-a), bev=0)
    B.rbox((0, y0 - 0.004, 1.135), (2 * xp - 0.03, 0.022, 0.16), K, bev=0)          # filler board on the cowl


def dg_chassis(B):
    K = "enamel"
    FA, RA, zc = DG["FA"], DG["RA"], DG["zc"]
    for s in (1, -1):
        B.rbox((s * 0.37, 0.0, 0.50), (0.05, 3.90, 0.09), K, bev=0.006)
    B.beam((-0.39, -1.80, 0.49), (0.39, -1.80, 0.49), 0.05, 0.08, K, hint=(0, 0, 1), bev=0.008, seg=1)
    B.beam((-0.39, 1.93, 0.50), (0.39, 1.93, 0.50), 0.05, 0.08, K, hint=(0, 0, 1), bev=0)
    # front axle, king pins, spindles, tie rod; half-elliptic springs under the rails
    B.beam((-0.64, FA, zc - 0.03), (0.64, FA, zc - 0.03), 0.045, 0.065, K, hint=(0, 0, 1), bev=0.008, seg=1)
    for s in (1, -1):
        B.lathe([(0.0, -0.06), (0.03, -0.06), (0.03, 0.06), (0.0, 0.06)], 8, K, T(s * 0.655, FA, zc))
        B.tube([(s * 0.65, FA, zc), (s * (DG["TR"] - 0.02), FA, zc)], 0.018, 6, "iron", nrm=(0, 0, 1))
        leaf_spring(B, lambda u, k, s=s: Vector((s * 0.37, FA + 0.02 + u * 0.46, 0.44 - 0.035 * (1 - u * u) - k * 0.009)),
                    0.46, 3, 0.045, 0.008, "iron", (1, 0, 0))
        leaf_spring(B, lambda u, k, s=s: Vector((s * 0.40, RA - 0.05 + u * 0.56, 0.47 - 0.03 * (1 - u * u) - k * 0.009)),
                    0.56, 3, 0.05, 0.008, "iron", (1, 0, 0))
    B.tube([(-0.60, FA + 0.10, zc - 0.02), (0.60, FA + 0.10, zc - 0.02)], 0.011, 5, "iron", nrm=(0, 0, 1))
    # crank
    zk, yk = 0.49, -1.93
    B.tube([(0, -1.74, zk), (0, yk + 0.006, zk)], 0.012, 6, "iron", nrm=(0, 0, 1))
    B.beam((0, yk, zk), (0, yk, zk - 0.16), 0.028, 0.012, "iron", hint=(0, 1, 0), bev=0)
    B.lathe([(0.0, -0.01), (0.016, -0.01), (0.018, 0.085), (0.0, 0.10)], 6, "iron", T(0, yk + 0.004, zk - 0.155) @ ROT_X90)
    # engine pan, gearbox, torque tube, rear axle, muffler
    B.rbox((0, -1.20, 0.43), (0.32, 0.95, 0.16), "iron", bev=0.04, seg=1)
    B.tube([(0, -0.70, 0.44), (0, 0.3, 0.43), (0, RA - 0.10, zc)], [0.07, 0.04, 0.035], 6, "iron")
    rprof = [(0.0, -0.69), (0.045, -0.69), (0.038, -0.60), (0.038, -0.22), (0.075, -0.14),
             (0.125, 0.0), (0.075, 0.14), (0.038, 0.22), (0.038, 0.60), (0.045, 0.69), (0.0, 0.69)]
    B.lathe(rprof, 8, "iron", T(0, RA, zc) @ ROT_Y90)
    B.tube([(-0.24, -0.40, 0.42), (-0.24, 0.50, 0.42)], 0.06, 6, "iron")
    B.tube([(-0.24, 0.50, 0.42), (-0.26, 1.60, 0.40)], 0.018, 5, "iron")
    # spare tyre on its rim, carried upright behind the body on two irons
    ys, zs_ = 2.185, 0.74
    a, b = 0.050, 0.050
    rc = DG["R"] - a
    prof = []
    for k in range(7):
        p = math.radians(-125 + 250 * k / 6)
        prof.append((rc + a * math.cos(p), b * math.sin(p)))
    rs = rc - 0.574 * a
    prof += [(rs - 0.003, b * 0.93), (rs - 0.03, 0.030), (rs - 0.03, -0.030), (rs - 0.003, -b * 0.93)]
    B.lathe(prof, 24, ["rubber"] * 7 + ["enamel"] * 3 + ["rubber"], T(0, ys, zs_) @ ROT_XM90, phase=math.pi / 24,
            closed=True)
    for s in (1, -1):
        B.tube([(s * 0.37, 1.93, 0.52), (s * 0.33, 2.12, 0.56), (s * 0.24, 2.17, zs_ - 0.26)], 0.012, 5, "iron")
        B.tube([(s * 0.30, 2.02, 0.92), (s * 0.30, 2.15, 0.95), (s * 0.24, 2.185, 0.99)], 0.010, 5, "iron")


def dg_top_folded(B):
    """The one-man top folded down: the fabric bundled on the body rim behind the rear seat (in
    its boot), the bows stacked along both sides, two straps."""
    F = "top_fabric"
    plan = tub_plan(DG["W"], 1.08, DG["y1"], DG["rc"], DG["cy"], nc=5)
    pts = []
    for x, y, nx, ny, _g in plan:
        back = max(ny, 0.0)
        pts.append(Vector((x + nx * (0.0 + 0.10 * back), y + ny * (0.0 + 0.10 * back), 1.106 + 0.045 * back)))
    P = smooth_path(pts, 19, 3)
    n = len(P)

    def sec(i):
        t = i / (n - 1)
        e = min(1.0, min(t, 1 - t) / 0.12)                    # taper at the two front ends
        back = math.sin(math.pi * t) ** 1.5
        w = 2 * (0.045 + 0.105 * back) * (0.35 + 0.65 * e)
        h = 2 * (0.034 + 0.040 * back) * (0.45 + 0.55 * e)
        return round_rect_sec(w, h, min(w, h) * 0.42, k=2)
    B.soft = 1
    B.sweep(P, sec, F, lat=(0, 0, 1))
    B.soft = 0
    for s in (1, -1):
        # folded bows (painted wood in iron sockets) lying forward along the body side
        B.beam((s * 0.628, 0.92, 1.092), (s * 0.632, 1.66, 1.105), 0.030, 0.022, "enamel", hint=(0, 0, 1), bev=0.004)
        B.beam((s * 0.628, 1.00, 1.118), (s * 0.632, 1.66, 1.130), 0.026, 0.018, "enamel", hint=(0, 0, 1), bev=0)
        B.lathe([(0.0, -0.014), (0.024, -0.014), (0.024, 0.014), (0.0, 0.014)], 8, "iron",
                T(s * 0.645, 1.62, 1.10) @ (ROT_Y90 if s > 0 else ROT_YM90))
        B.ring((s * 0.47, 1.99, 1.142), 0.10, 0.0, 8, 3, "leather", (0.75 * s, 0.66, 0.0), ellipse=(0.004, 0.014))


def build_dodge_touring():
    B = Builder()
    Wh = {}
    for key, y in (("f", DG["FA"]), ("r", DG["RA"])):
        Bw = Builder()
        for s in (1, -1):
            wheel_model_t(Bw, s * DG["TR"], y, s, DG["R"], True, nseg=24, lugs=True, hub_seg=10, a=0.050, b=0.050,
                          hub_k=1.12, drop=0.006)
        Wh[key] = (Bw, (0.0, y, DG["zc"]))
    dg_chassis(B)
    dg_body(B)
    dg_hood(B)
    dg_radiator(B)
    dg_fenders(B)
    dg_lamps(B)
    dg_windshield(B)
    dx, dy = DG["driver"]
    steering(B, (dx, dy - 0.226, DG["floor"] + 0.629), length=0.72, light=True)
    dg_top_folded(B)
    return B, Wh


# ----------------------------------------------------------------------------------------------
# far versions (<node>_lo): the same silhouettes from a few boxes, lofts and 3-sided tubes; wheels
# 16-sided with flat spokes; the same materials and the same lightmap as the near versions
# ----------------------------------------------------------------------------------------------
def lo_spokes(B, M, n, r, w, t, mat):
    """n spokes as n/2 flat bars across the hub, one face outboard and one inboard."""
    out = (M.to_3x3() @ Vector((0, 0, 1))).normalized()
    with B.part(recalc=False):
        for k in range(n // 2):
            a = math.pi / n + 2 * math.pi * k / n
            d = Vector((math.cos(a), math.sin(a), 0))
            p = Vector((-math.sin(a), math.cos(a), 0))
            for sg in (1, -1):
                z = Vector((0, 0, sg * t / 2))
                B.face([B.vert(M @ (q + z)) for q in (-r * d - w / 2 * p, r * d - w / 2 * p, r * d + w / 2 * p,
                                                     -r * d + w / 2 * p)], mat, d=out * sg)


def lo_car_wheel(B, x, y, side, R, zc, a, b, nspk=12, hub_r=0.075, hub_len=0.105, nseg=16):
    M = wheel_M(x, y, zc, side)
    rs = R - 1.55 * a
    rf = rs - 0.055
    prof = [(rf, -0.020), (rs, -b * 0.75), (R, -b * 0.55), (R, b * 0.55), (rs, b * 0.75), (rf, 0.020)]
    B.lathe(prof, nseg, ["enamel", "rubber", "rubber", "rubber", "enamel", "enamel"], M, phase=math.pi / nseg,
            closed=True)
    lo_spokes(B, M, nspk, rf + 0.004, 0.030, 0.014, "enamel")
    B.lathe([(0.0, -0.05), (hub_r, -0.035), (hub_r, 0.04), (0.0, hub_len)], 6, "enamel", M)


def lo_carriage_wheel(B, x, y, side, R, nspk, tyre_w, felloe_d, hub_r, hub_len, tilt=0.0, gear="gear_paint", nseg=16):
    zc = R * math.cos(tilt) - 0.002
    M = wheel_M(x, y, zc, side, tilt)
    w = tyre_w / 2
    prof = [(R - felloe_d, -w * 0.85), (R, -w), (R, w), (R - felloe_d, w * 0.85)]
    B.lathe(prof, nseg, [gear, "iron", gear, gear], M, phase=math.pi / nseg, closed=True)
    lo_spokes(B, M, nspk, R - felloe_d + 0.004, 0.022, 0.012, gear)
    B.lathe([(0.0, -hub_len * 0.5), (hub_r * 1.1, -hub_len * 0.25), (hub_r * 0.7, hub_len * 0.4), (0.0, hub_len * 0.6)],
            6, gear, M)


def lo_fender(B, pts, hw, c=0.028):
    sec = [(-hw, -0.014), (-hw * 0.5, c * 0.8), (hw * 0.5, c * 0.8), (hw, -0.014), (0.0, c * 0.8 - 0.022)]
    B.sweep(pts, sec, "enamel", lat=(1, 0, 0))


def lo_box(B, c, s, mat, M=Matrix()):
    B.rbox(c, s, mat, M, bev=0)


def lo_bar(B, p0, p1, w, h, mat, hint=(0, 0, 1)):
    B.beam(p0, p1, w, h, mat, hint=hint, bev=0)


def lo_lamp(B, c, r, depth):
    B.lathe([(0.0, -depth), (r * 0.85, -depth * 0.6), (r, 0.0), (0.0, 0.012)], 8, ["enamel", "enamel", "reflector"],
            T(*c) @ ROT_X90)


def lo_radiator(B, yf, yb, outer, core):
    def loop(y):
        return [Vector((p[0], y, p[1])) for p in outer]
    B.loop_loft([loop(yb), loop(yf)], "enamel", closed=False, caps=True)
    x, z0, z1 = core
    with B.part(recalc=False):
        B.face([B.vert(p) for p in ((-x, yf - 0.003, z0), (x, yf - 0.003, z0), (x, yf - 0.003, z1), (-x, yf - 0.003, z1))],
               "radiator_core", d=(0, -1, 0))


def lo_ford_front(B):
    """Chassis, hood, radiator, fenders, running boards and head lamps shared by the two far Fords."""
    K = "enamel"
    for s in (1, -1):
        lo_box(B, (s * 0.36, -0.0175, 0.525), (0.045, 3.185, 0.095), K)
        lo_box(B, (s * 0.705, -0.01, 0.428), (0.25, 1.55, 0.022), K)
        lo_box(B, (s * 0.566, -0.01, 0.512), (0.008, 1.50, 0.15), K)
        lo_lamp(B, (s * 0.385, -1.565, 0.985), 0.112, 0.12)
        lo_bar(B, (s * 0.385, -1.60, 0.88), (s * 0.36, -1.565, 0.54), 0.02, 0.02, "iron", hint=(1, 0, 0))
    lo_bar(B, (-0.63, FA_T, 0.363), (0.63, FA_T, 0.363), 0.042, 0.06, K)
    lo_bar(B, (-0.66, RA_T, 0.38), (0.66, RA_T, 0.38), 0.07, 0.07, "iron")
    B.lathe([(0.0, -0.14), (0.112, 0.0), (0.0, 0.14)], 6, "iron", T(0, RA_T, 0.38) @ ROT_Y90)
    lo_box(B, (0, -1.0, 0.50), (0.30, 1.05, 0.20), "iron")
    lo_bar(B, (0, -1.715, 0.505), (0, -1.715, 0.335), 0.028, 0.012, "iron", hint=(0, 1, 0))      # crank
    secs = [hood_section(-1.535, 0.236, 0.64, 1.05, 1.135, 3.2, k=2), hood_section(-0.88, 0.252, 0.64, 1.07, 1.168, 3.2, k=2),
            hood_section(-0.66, 0.41, 0.62, 1.055, 1.20, 3.1, k=2), hood_section(BODY_Y0 + 0.004, BODY_W + 0.002, 0.60, 1.035, 1.236, 3.0, k=2)]
    B.loop_loft(secs, K, closed=False, caps=True)
    lo_radiator(B, -1.645, -1.53, radiator_outline(0.25, 0.60, 1.165, 1.212, 0.06, k=1), (0.20, 0.665, 1.13))
    front, rear = t_fender_paths()
    for s in (1, -1):
        lo_fender(B, smooth_path([(s * (TR_T + 0.004), y, z) for y, z in front], 8), 0.112)
        lo_fender(B, smooth_path([(s * (TR_T + 0.004), y, z) for y, z in rear], 7), 0.122)


def build_model_t_lo():
    B = Builder()
    K = "enamel"
    for y, rear in ((FA_T, False), (RA_T, True)):
        for s in (1, -1):
            lo_car_wheel(B, s * TR_T, y, s, 0.381, 0.375, 0.044 if rear else 0.039, 0.045 if rear else 0.038)
    lo_ford_front(B)
    prof = [(-0.015, 0.585), (0.003, 0.70), (-0.003, 0.985), (-0.032, 1.041), (-0.064, 1.02), (-0.064, 0.60)]
    tub_shell(B, BODY_W, BODY_Y0, BODY_Y1, BODY_RC, BODY_CY, prof, nc=2)
    lo_box(B, (0, 0.62, 0.63), (1.0, 2.12, 0.02), "rubber")
    lo_box(B, (0, 0.10, 0.795), (1.04, 0.50, 0.20), "leather")
    lo_box(B, (0, 0, 0), (1.02, 0.07, 0.42), "leather", T(0, 0.44, 1.09) @ RX(math.radians(-12)))
    lo_box(B, (0, 1.27, 0.80), (0.98, 0.50, 0.21), "leather")
    lo_box(B, (0, 0, 0), (0.80, 0.08, 0.16), "leather", T(0, 1.60, 0.97) @ RX(math.radians(-16)))
    for s in (1, -1):
        lo_box(B, (s * 0.575, -0.58, 1.01), (0.085, 0.095, 0.17), K)            # oil side lamps
        lo_bar(B, (s * 0.548, -0.44, 1.00), (s * 0.548, -0.44, 1.804), 0.026, 0.024, K, hint=(0, 1, 0))
    for z in (1.236, 1.512, 1.792):
        lo_bar(B, (-0.536, -0.44, z), (0.536, -0.44, z), 0.022, 0.026, K)
    lo_box(B, (0, -0.44, 1.514), (1.07, 0.006, 0.55), "glass")
    B.tube([(0.27, -0.56, 0.90), (0.27, -0.16, 1.24)], 0.021, 3, K, nrm=(1, 0, 0))
    ax = Vector((0.0, 0.40, 0.34)).normalized()
    B.ring(Vector((0.27, -0.126, 1.269)), 0.19, 0.0, 8, 3, K, ax, ellipse=(0.014, 0.012))
    # top: roof, rear curtain with quarters, back light, bow legs
    hw, val, crown = T_HW, 0.045, 0.032
    yf, yr = T_HEADER - 0.02, T_BOWS[-1] + 0.07
    G = [[Vector((l, y, t_zr(y) + (crown * (1 - (l / hw) ** 2) if n is None else n))) for l, n in
          ((-hw, -val), (-hw + 0.014, 0.0), (-hw * 0.5, None), (0.0, None), (hw * 0.5, None), (hw - 0.014, 0.0), (hw, -val))]
         for y in (yf, T_BOWS[0], T_BOWS[1], yr)]
    B.sheet(G, 0.006, "top_fabric")
    py, pz = T_PIVOT
    cols = [(0.545, py, hw - 0.004, T_BOWS[-1]), (0.545, 1.33, hw - 0.004, yr - 0.046), (0.44, 1.575, hw - 0.012, yr - 0.012),
            (0.16, 1.67, 0.16, yr - 0.006)]
    cols = cols + [(-a, b, -c, d) for a, b, c, d in reversed(cols)]
    C = []
    for w in (0.0, 0.5, 1.0):
        row = []
        for xb, yb, xt, yt in cols:
            zt = t_zr(yt) + crown * (1 - (min(abs(xt), hw) / hw) ** 2) - 0.012
            row.append(Vector((lerp(xb, xt, w), lerp(yb, yt, w), lerp(1.040, zt, w))))
        C.append(row)
    B.sheet(C, 0.006, "top_fabric")
    o = Vector((0, 0.008, 0))
    glass_quad(B, [C[1][3] + o, C[1][4] + o, C[1][4].lerp(C[2][4], 0.6) + o, C[1][3].lerp(C[2][3], 0.6) + o], (0, 1, 0))
    for yb in T_BOWS:
        for sx in (1, -1):
            e = Vector((sx * (hw - 0.004), yb, t_zr(yb) - val + 0.008))
            B.tube([Vector((sx * 0.572, py, pz)), e], (0.017, 0.010), 3, K, nrm=(0, 1, 0))
    return B, {}


def build_model_t_coupe_lo():
    B = Builder()
    K = "enamel"
    for y, rear in ((FA_T, False), (RA_T, True)):
        for s in (1, -1):
            lo_car_wheel(B, s * TR_T, y, s, 0.381, 0.375, 0.044 if rear else 0.039, 0.045 if rear else 0.038)
    lo_ford_front(B)
    zs = (0.585, 1.14, 1.76, 1.885)
    off = (-0.01, 0.02, 0.01, 0.008)                        # the outer skin of the near cab
    G, cols = coupe_grid(nc=1, zs=zs, off=off)
    n = len(cols)                                           # 16 columns
    wins = (1, 3, n - 3, n - 5)
    with B.part(recalc=False):
        V = [[B.vert(p) for p in row] for row in G]
        Vi = [[B.vert(p - Vector((cols[j][2], cols[j][3], 0)) * 0.04) for j, p in enumerate(row)] for row in G]
        for i in range(len(zs) - 1):
            for j in range(n - 1):
                d = (cols[j][2] + cols[j + 1][2], cols[j][3] + cols[j + 1][3], 0)
                glass = i == 1 and j in wins
                B.face((V[i][j], V[i][j + 1], V[i + 1][j + 1], V[i + 1][j]), "glass" if glass else K, d)
                if not glass:
                    B.face((Vi[i][j], Vi[i][j + 1], Vi[i + 1][j + 1], Vi[i + 1][j]), K, tuple(-v for v in d))
    W, yf, yb = CP["W"], CP["yf"], CP["yb"]
    glass_quad(B, [(-0.2, yb + 0.022, 1.34), (0.2, yb + 0.022, 1.34), (0.2, yb + 0.022, 1.60), (-0.2, yb + 0.022, 1.60)], (0, 1, 0))
    lo_box(B, (0, yf, 1.508), (2 * W - 0.03, 0.006, 0.53), "glass")
    lo_box(B, (0, yf + 0.004, 1.828), (2 * W - 0.03, 0.036, 0.118), K)
    lo_box(B, (0, yf + 0.006, 1.135), (2 * W - 0.02, 0.028, 0.22), K)
    lo_bar(B, (-W, yf, 1.508), (W, yf, 1.508), 0.022, 0.028, K)
    hw = W + 0.05
    R = [[Vector((x, y, 1.925 + 0.034 * (1 - (x / hw) ** 2))) for x in (-hw, 0.0, hw)] for y in (yf - 0.085, yb + 0.04)]
    B.sheet(R, 0.05, "top_fabric")
    secs = [hood_section(y, hw_, zb, zs_, zt, 3.0, k=2) for y, hw_, zb, zs_, zt in
            ((0.86, 0.50, 0.60, 0.90, 1.05), (1.55, 0.46, 0.60, 0.84, 0.985), (1.725, 0.30, 0.66, 0.735, 0.82))]
    B.loop_loft(secs, K, closed=False, caps=True)
    lo_box(B, (0, 0.45, 0.76), (2 * W - 0.08, 0.56, 0.27), "leather")
    lo_box(B, (0, 0, 0), (2 * W - 0.08, 0.10, 0.52), "leather", T(0, 0.745, 1.13) @ RX(math.radians(-11)))
    return B, {}


def build_dodge_touring_lo():
    B = Builder()
    K = "enamel"
    FA, RA, zc, W = DG["FA"], DG["RA"], DG["zc"], DG["W"]
    for y in (FA, RA):
        for s in (1, -1):
            lo_car_wheel(B, s * DG["TR"], y, s, DG["R"], zc, 0.050, 0.050, hub_r=0.085, hub_len=0.12)
    a, b = 0.050, 0.050                                      # spare
    rs = DG["R"] - 1.55 * a
    B.lathe([(rs - 0.03, -0.03), (rs, -b * 0.75), (DG["R"], -b * 0.55), (DG["R"], b * 0.55), (rs, b * 0.75), (rs - 0.03, 0.03)],
            16, ["enamel", "rubber", "rubber", "rubber", "enamel", "enamel"], T(0, 2.185, 0.74) @ ROT_XM90,
            phase=math.pi / 16, closed=True)
    for s in (1, -1):
        lo_box(B, (s * 0.37, 0.0, 0.50), (0.05, 3.90, 0.09), K)
        lo_box(B, (s * 0.74, 0, 0.398), (0.255, RA - FA - 1.28, 0.022), K)
        lo_box(B, (s * 0.617, 0, 0.452), (0.008, RA - FA - 1.32, 0.10), K)
        lo_lamp(B, (s * 0.445, -1.775, 0.925), 0.125, 0.14)
        lo_bar(B, (s * 0.445, -1.80, 0.81), (s * 0.43, -1.72, 0.60), 0.022, 0.022, "iron", hint=(1, 0, 0))
        lo_bar(B, (s * 0.24, 2.17, 0.50), (s * 0.37, 1.93, 0.52), 0.02, 0.02, "iron")
    lo_bar(B, (-0.64, FA, zc - 0.03), (0.64, FA, zc - 0.03), 0.045, 0.065, K)
    lo_bar(B, (-0.67, RA, zc), (0.67, RA, zc), 0.075, 0.075, "iron")
    B.lathe([(0.0, -0.14), (0.125, 0.0), (0.0, 0.14)], 6, "iron", T(0, RA, zc) @ ROT_Y90)
    lo_box(B, (0, -1.20, 0.45), (0.32, 0.95, 0.20), "iron")
    lo_bar(B, (0, -1.93, 0.49), (0, -1.93, 0.33), 0.028, 0.012, "iron", hint=(0, 1, 0))
    B.loop_loft(dg_hood_secs(k=2, steps=2), K, closed=False, caps=True)
    lo_radiator(B, DG["rad_f"], DG["rad_b"], radiator_outline(DG["rad_hx"], 0.56, 1.19, 1.208, 0.085, k=1), (DG["rad_hx"] - 0.06, 0.63, 1.09))
    front, rear = dg_fender_paths()
    for s in (1, -1):
        lo_fender(B, smooth_path([(s * 0.745, y, z) for y, z in front], 8), 0.125, 0.042)
        lo_fender(B, smooth_path([(s * 0.745, y, z) for y, z in rear], 7), 0.125, 0.042)
    prof = [(-0.02, 0.47), (0.006, 0.62), (0.002, 1.014), (-0.027, 1.070), (-0.059, 1.049), (-0.059, 0.50)]
    tub_shell(B, W, DG["y0"], DG["y1"], DG["rc"], DG["cy"], prof, z_tuck=0.78, tuck=0.10, nc=2)
    lo_box(B, (0, 0.80, DG["floor"] - 0.01), (2 * W - 0.12, 2.16, 0.02), "rubber")
    lo_box(B, (0, 0.30, 0.64), (1.08, 0.52, 0.27), "leather")
    lo_box(B, (0, 0, 0), (1.06, 0.08, 0.34), "leather", T(0, 0.635, 0.94) @ RX(math.radians(-12)))
    lo_box(B, (0, 1.55, 0.675), (1.02, 0.54, 0.34), "leather")
    lo_box(B, (0, 0, 0), (0.90, 0.08, 0.22), "leather", T(0, 1.87, 0.98) @ RX(math.radians(-16)))
    zt = DG["ws_top"]
    xp, y0 = W - 0.035, DG["y0"] + 0.012
    for s in (1, -1):
        lo_bar(B, (s * xp, y0, 1.02), (s * xp, y0 + 0.045, zt + 0.012), 0.028, 0.026, K, hint=(0, 1, 0))
    for z, yy in ((1.215, y0 + 0.012), (DG["ws_mid"], y0 + 0.029), (zt, y0 + 0.045)):
        lo_bar(B, (-xp, yy, z), (xp, yy, z), 0.022, 0.026, K)
    lo_box(B, (0, 0, 0), (2 * xp - 0.03, 0.006, zt - 1.215), "glass",
           T(0, y0 + 0.028, (zt + 1.215) / 2) @ RX(-math.atan2(0.045, zt - 1.06)))
    lo_box(B, (0, y0 - 0.004, 1.135), (2 * xp - 0.03, 0.022, 0.16), K)
    dx, dy = DG["driver"]
    rim = Vector((dx, dy - 0.226, DG["floor"] + 0.629))
    ax = Vector((0.0, 0.40, 0.34)).normalized()
    B.tube([rim - ax * 0.76, rim - ax * 0.03], 0.021, 3, K, nrm=(1, 0, 0))
    B.ring(rim, 0.19, 0.0, 8, 3, K, ax, ellipse=(0.014, 0.012))
    plan = tub_plan(W, 1.08, DG["y1"], DG["rc"], DG["cy"], nc=2)
    pts = [Vector((x + nx * 0.10 * max(ny, 0), y + ny * 0.10 * max(ny, 0), 1.106 + 0.045 * max(ny, 0)))
           for x, y, nx, ny, _g in plan]
    n = len(pts)

    def sec(i):
        t = i / (n - 1)
        back = math.sin(math.pi * t) ** 1.5
        e = 0.4 if i in (0, n - 1) else 1.0
        return rect_sec(2 * (0.045 + 0.105 * back) * e, 2 * (0.034 + 0.040 * back) * e)
    B.sweep(pts, sec, "top_fabric", lat=(0, 0, 1))
    return B, {}


def lo_shafts(B, name, mat):
    L = shaft_layout(name)
    heavy = L["heavy"]
    P = resample(L["pts"], 8)
    for s in (1, -1):
        B.tube([Vector((s * q.x, q.y, q.z)) for q in P], [0.022 * heavy] * 4 + [0.016 * heavy] * 4, 3, mat, nrm=(0, 0, 1))
    yb, zb, xb = L["yb"], L["zb"], L["xb"]
    lo_bar(B, (-xb, yb, zb), (xb, yb, zb), 0.055 * heavy, 0.05 * heavy, mat)
    sx, sy_, sz = L["singletree"]
    lo_bar(B, (-sx, sy_, sz), (sx, sy_, sz), 0.04, 0.04, mat)


def build_buggy_lo():
    B = Builder()
    K, G = "satin_black", "gear_paint"
    FA, RA, RF, RR, TR = -0.80, 0.82, 0.49, 0.535, 0.69
    for y, R, n in ((FA, RF, 14), (RA, RR, 16)):
        for s in (1, -1):
            lo_carriage_wheel(B, s * TR, y, s, R, n, 0.030, 0.042, 0.052, 0.20)
        lo_bar(B, (-0.62, y, R + 0.015), (0.62, y, R + 0.015), 0.045, 0.06, G)
        # elliptic spring: two flat leaves meeting at the ends
        z0, z1 = R + 0.06, 0.795
        zm = (z0 + z1) / 2
        for sg in (1, -1):
            B.sweep([Vector((u * 0.30, y, zm + sg * (z1 - zm) * (1 - abs(u) ** 2.2))) for u in (-1, -0.5, 0, 0.5, 1)],
                    rect_sec(0.038, 0.012), "iron", lat=(0, 1, 0), caps=False)
    B.tube([(0, RA, RR + 0.01), (0, 0.1, RR + 0.045), (0, FA, RF + 0.11)], 0.02, 3, G, nrm=(0, 0, 1))
    lo_box(B, (0, 0.02, 0.92), (0.636, 1.48, 0.25), K)                          # piano-box body
    lo_box(B, (0, 0.42, 1.10), (0.68, 0.52, 0.10), K)
    lo_box(B, (0, 0.40, 1.19), (0.64, 0.46, 0.08), "leather")
    lo_box(B, (0, 0, 0), (0.62, 0.05, 0.38), "leather", T(0, 0.675, 1.32) @ RX(math.radians(-10)))
    lo_box(B, (0, 0, 0), (0.60, 0.012, 0.33), "leather", T(0, -0.80, 1.20) @ RX(math.radians(21)))     # dash

    def zr(y):
        t = (y + 0.12) / 0.86
        return BUGGY_TOP_Z + 0.012 * t + 0.01 * math.sin(math.pi * t)
    hw, hb = 0.40, 0.345
    bows = [-0.10, 0.17, 0.42, 0.64]
    R_ = [[Vector((l, y, zr(y) + (0.032 * (1 - (l / hw) ** 2) if n is None else n))) for l, n in
           ((-hw, -0.045), (-hw + 0.014, 0.0), (0.0, None), (hw - 0.014, 0.0), (hw, -0.045))]
          for y in (bows[0] - 0.02, bows[2], bows[3] + 0.03)]
    B.sheet(R_, 0.006, "top_fabric")
    py, pz = 0.46, 1.30
    cols = [(hb, py, hw, bows[2]), (hb, 0.70, hw, bows[3]), (hb - 0.08, 0.78, hw - 0.05, bows[3] + 0.03)]
    cols = cols + [(-a, b, -c, d) for a, b, c, d in reversed(cols)]
    C = [[Vector((lerp(xb, xt, w), lerp(yb, yt, math.sin(w * math.pi / 2)), lerp(1.24, zr(yt) - 0.03, w)))
          for xb, yb, xt, yt in cols] for w in (0.0, 0.5, 1.0)]
    B.sheet(C, 0.006, "top_fabric")
    for yb in bows:
        for sx in (1, -1):
            B.tube([Vector((sx * (hb + 0.012), py, pz)), Vector((sx * (hw - 0.004), yb, zr(yb) - 0.039))], (0.014, 0.008), 3, K,
                   nrm=(0, 1, 0))
    lo_shafts(B, "buggy", G)
    return B, {}


def build_delivery_wagon_lo():
    B = Builder()
    K, W, G = "satin_black", "wagon_wood", "gear_paint"
    FA, RA, RF, RR, TR = -0.95, 0.95, 0.45, 0.53, 0.73
    for y, R, n in ((FA, RF, 12), (RA, RR, 14)):
        tilt = math.atan(0.026 / (R - 0.05))
        for s in (1, -1):
            lo_carriage_wheel(B, s * TR, y, s, R, n, 0.038, 0.05, 0.06, 0.24, tilt=tilt)
        lo_bar(B, (-0.64, y, R + 0.02), (0.64, y, R + 0.02), 0.06, 0.08, G)
        lo_bar(B, (-0.56, y, 0.75), (0.56, y, 0.75), 0.10, 0.28, G)             # spring + bolster block
    B.tube([(0, RA, RR + 0.02), (0, 0.0, 0.56), (0, FA, RF + 0.11)], 0.024, 3, G, nrm=(0, 0, 1))
    # box: outer and inner skins, top rim, floor
    x0, x1, y0, y1, z0, z1 = 0.52, 0.542, -1.10, 1.48, 0.927, 1.305

    def quad(pts, d):
        B.face([B.vert(p) for p in pts], W, d=d)
    zb = [(0.950, 1.066), (1.066, 1.184), (1.184, z1)]         # the three boards a side (board ids as near)
    bi = 6
    for s in (1, -1):
        for k, (za, zc_) in enumerate(zb):
            with B.part(grain=(0, 1, 0), board=bi, recalc=False):
                zo = z0 if k == 0 else za
                quad([(s * x1, y0 - 0.022, zo), (s * x1, y1 + 0.022, zo), (s * x1, y1 + 0.022, zc_), (s * x1, y0 - 0.022, zc_)], (s, 0, 0))
                quad([(s * x0, y0, za), (s * x0, y1, za), (s * x0, y1, zc_), (s * x0, y0, zc_)], (-s, 0, 0))
            bi += 1
        with B.part(grain=(0, 1, 0), board=bi - 1, recalc=False):
            quad([(s * x0, y0, z1), (s * x0, y1, z1), (s * x1, y1 + 0.022, z1), (s * x1, y0 - 0.022, z1)], (0, 0, 1))
    for k in range(6):                                           # floor boards
        xa, xb_ = lerp(-x0, x0, k / 6), lerp(-x0, x0, (k + 1) / 6)
        with B.part(grain=(0, 1, 0), board=k, recalc=False):
            quad([(xa, y0, 0.949), (xb_, y0, 0.949), (xb_, y1, 0.949), (xa, y1, 0.949)], (0, 0, 1))
    with B.part(grain=(0, 1, 0), board=0, recalc=False):
        quad([(-x1, y0 - 0.022, z0), (x1, y0 - 0.022, z0), (x1, y1 + 0.022, z0), (-x1, y1 + 0.022, z0)], (0, 0, -1))
    for yy, sg in ((y0, -1), (y1, 1)):
        for k, (za, zc_) in enumerate(zb):
            with B.part(grain=(1, 0, 0), board=bi, recalc=False):
                zo = z0 if k == 0 else za
                quad([(-x1, yy + sg * 0.022, zo), (x1, yy + sg * 0.022, zo), (x1, yy + sg * 0.022, zc_), (-x1, yy + sg * 0.022, zc_)], (0, sg, 0))
                quad([(-x0, yy, za), (x0, yy, za), (x0, yy, zc_), (-x0, yy, zc_)], (0, -sg, 0))
            bi += 1
        with B.part(grain=(1, 0, 0), board=bi - 1, recalc=False):
            quad([(-x1, yy + sg * 0.022, z1), (x1, yy + sg * 0.022, z1), (x0, yy, z1), (-x0, yy, z1)], (0, 0, 1))
    with B.part(grain=(1, 0, 0)):
        lo_box(B, (0, 0, 0), (1.06, 0.34, 0.024), W, T(0, -1.27, 1.005) @ RX(math.radians(-14)))
        lo_box(B, (0, -1.445, 1.147), (1.06, 0.022, 0.234), W)
        lo_box(B, (0, -0.80, 1.418), (1.12, 0.38, 0.03), W)
        lo_box(B, (0, -0.60, 1.62), (1.12, 0.03, 0.10), W)
    lo_box(B, (0, -0.80, 1.465), (1.06, 0.34, 0.07), "leather")
    for s in (1, -1):
        lo_bar(B, (s * 0.52, -0.80, 1.30), (s * 0.50, -0.80, 1.405), 0.30, 0.012, "iron", hint=(0, 1, 0))
        lo_bar(B, (s * 0.50, -0.60, 1.43), (s * 0.50, -0.60, 1.57), 0.016, 0.016, "iron", hint=(0, 1, 0))
    lo_shafts(B, "delivery-wagon", G)
    return B, {}


# ----------------------------------------------------------------------------------------------
# seat points (T4): where the scene puts a rider entity, in the vehicle node's Blender frame
# (x = the vehicle's left, y = back, z = up; scene / glTF child position = (x, z, -y)).
#   "drive": the man kit's `Drive` clip; the entity origin is the floor point under the driver
#            (cushion top = origin + 0.255, steering rim centre = origin + (0, -0.226, 0.629)).
#   "sit":   a kit's `Sit` clip. The table gives the cushion point (x, y of the seat-back face at
#            cushion height, z of the cushion top); the entity origin is that point +
#            (0, -back, -seat + SIT_SINK), back / seat = the kit's row in KIT_SIT (lowest and
#            rearmost point of the seat of the trousers / skirt in `Sit`, measured on the exported
#            GLBs by tools/blender/cars_preview.py). SIT_SINK presses every sitter 2 cm into the
#            cushion (the `Drive` pose sits 2.4 cm in); a seat's 5th value is an extra drop: the
#            Model T's front passenger sits 5 cm deeper (hidden by the body side), or his upright
#            `Sit` pose would put his cap through the top.
# ----------------------------------------------------------------------------------------------
KIT_SIT = {"man": dict(seat=0.375, back=0.416, top=1.371), "woman": dict(seat=0.361, back=0.357, top=1.299),
           "boy": dict(seat=0.371, back=0.319, top=1.186)}
SIT_SINK = 0.02
SEATS = {
    "model-t": [("driver", "drive", "man", (0.27, 0.10, 0.64)), ("front", "sit", "man", (-0.27, 0.38, 0.895), 0.05)],
    "dodge-touring": [("driver", "drive", "man", (DG["driver"][0], DG["driver"][1], DG["floor"])),
                      ("front", "sit", "woman", (-0.29, 0.565, 0.775)),
                      ("rear-l", "sit", "boy", (0.27, 1.805, 0.845)), ("rear-r", "sit", "boy", (-0.27, 1.805, 0.845))],
    "buggy": [("left", "sit", "boy", (0.155, 0.64, 1.2275)), ("right", "sit", "man", (-0.155, 0.64, 1.2275))],
}


def seat_point(kind, kit, p, drop=0.0):
    if kind == "drive":
        return tuple(round(v, 3) for v in p)
    k = KIT_SIT[kit]
    return (round(p[0], 3), round(p[1] - k["back"], 3), round(p[2] - k["seat"] - SIT_SINK - drop, 3))


# ----------------------------------------------------------------------------------------------
# objects
# ----------------------------------------------------------------------------------------------
def ensure_materials():
    for n, hx in MATS.items():
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n)
        c = [int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        m.diffuse_color = (*[((x + 0.055) / 1.055) ** 2.4 for x in c], 1.0)


def collection():
    sc = bpy.context.scene
    c = bpy.data.collections.get(COLL) or bpy.data.collections.new(COLL)
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    return c


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def finish(B, name, origin=None, parent=None):
    """origin / parent: a wheel pair - the mesh is moved so the object origin sits on the axle
    line, and the object becomes a child of the vehicle."""
    if origin is not None:
        bmesh.ops.translate(B.bm, verts=B.bm.verts, vec=-Vector(origin))
    old = bpy.data.objects.get(name)
    if old:
        m = old.data
        bpy.data.objects.remove(old)
        if m and m.users == 0:
            bpy.data.meshes.remove(m)
    me = bpy.data.meshes.new(name)
    B.bm.normal_update()
    for e in B.bm.edges:                                   # sharp only at real creases
        if len(e.link_faces) == 2:
            f0, f1 = e.link_faces
            a = f0.normal.angle(f1.normal, 0.0)
            soft = f0[B.sl] and f1[B.sl]
            e.smooth = a < math.radians(80 if soft else SHARP_DEG)
        else:
            e.smooth = True
    B.bm.to_mesh(me)
    B.bm.free()
    used = sorted({p.material_index for p in me.polygons})
    remap = {old_i: new_i for new_i, old_i in enumerate(used)}
    for i in used:
        me.materials.append(bpy.data.materials[MNAMES[i]])
    for p in me.polygons:
        p.material_index = remap[p.material_index]
    for a in ("grain", "board", "soft"):
        if a in me.attributes:
            me.attributes.remove(me.attributes[a])
    ob = bpy.data.objects.new(name, me)
    collection().objects.link(ob)
    # weighted normals (keep sharp), applied so the custom normals go into the GLB
    mod = ob.modifiers.new("WN", "WEIGHTED_NORMAL")
    mod.keep_sharp = True
    mod.weight = 50
    mod.mode = "FACE_AREA"
    with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    if origin is not None:
        ob.location = origin
    if parent is not None:
        ob.parent = parent
    return ob


BUILDERS = [("model-t", build_model_t, build_model_t_lo), ("model-t-coupe", build_model_t_coupe, build_model_t_coupe_lo),
            ("dodge-touring", build_dodge_touring, build_dodge_touring_lo), ("buggy", build_buggy, build_buggy_lo),
            ("delivery-wagon", build_delivery_wagon, build_delivery_wagon_lo)]
NODES = [b[0] for b in BUILDERS]
LO_LIMIT = {"model-t": 3000, "model-t-coupe": 2000, "dodge-touring": 2400, "buggy": 1600, "delivery-wagon": 1200}
NEAR_LIMIT = {"model-t-coupe": 10000, "dodge-touring": 12000}


def vehicle_objects(name):
    """[root, wheel pairs ...] of a near vehicle (objects that exist)."""
    return [o for o in (bpy.data.objects.get(n) for n in (name, name + "-wheels-f", name + "-wheels-r")) if o]


def build_all():
    ensure_materials()
    c = collection()
    for o in list(c.objects):
        m = o.data
        bpy.data.objects.remove(o)
        if m and m.users == 0:
            bpy.data.meshes.remove(m)
    report = {}
    for name, fn, fn_lo in BUILDERS:
        B, wheels = fn()
        ob = finish(B, name)
        body = tri_count(ob)
        total = body
        for key, (Bw, origin) in wheels.items():
            w = finish(Bw, "%s-wheels-%s" % (name, key), origin=origin, parent=ob)
            total += tri_count(w)
            zmax = max(v.co.z for v in w.data.vertices)
            print("AXLE %s-wheels-%s pivot (0, %.3f, %.3f) wheel radius %.3f (rolling radius %.3f), tris %d"
                  % (name, key, origin[1], origin[2], zmax, origin[2], tri_count(w)))
        lo = finish(fn_lo()[0], name + "_lo")
        report[name] = (total, tri_count(lo))
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(b) for o in vehicle_objects(name) for b in o.bound_box]
        size = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        print(name, "tris", total, "(body %d + wheels %d)" % (body, total - body), "| _lo", report[name][1],
              "(limit %d)" % LO_LIMIT[name], "| size x %.2f y %.2f z %.2f" % tuple(size),
              "" if total <= NEAR_LIMIT.get(name, 10 ** 9) and report[name][1] <= LO_LIMIT[name] else "  <-- OVER THE LIMIT")
    for name in HORSE:
        L = shaft_layout(name)
        print("HITCH", name, "horse origin (0, %.3f, 0), horse scale %.2f; shaft tips (+-%.3f, %.3f, %.3f); "
              "singletree ends (+-%.3f, %.3f, %.3f); reins end (%.3f, %.3f, %.3f)"
              % ((-L["hitch"], L["scale"]) + tuple(L["tip"]) + tuple(L["singletree"]) + tuple(L["rein_end"])))
    for name, seats in SEATS.items():
        for seat, kind, kit, p, *drop in seats:
            q = seat_point(kind, kit, p, *drop)
            print("SEAT %s %s: %s kit, clip %s, entity origin (%.3f, %.3f, %.3f) = scene child position \"%.3f %.3f %.3f\""
                  % (name, seat, kit, "Drive" if kind == "drive" else "Sit", q[0], q[1], q[2], q[0], q[2], -q[1])
                  + ("" if kind == "drive" else "; cushion point (%.3f, %.3f, %.3f)" % tuple(p)))
    print("KIT_SIT (seat height, rearmost point, top of the head above the kit origin in `Sit`):", KIT_SIT,
          "sink", SIT_SINK)
    return report


if not globals().get("VEHICLES_LIB_ONLY"):
    build_all()
