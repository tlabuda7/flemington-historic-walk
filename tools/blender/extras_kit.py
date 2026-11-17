"""
Background extras - shared "body kit" build (batch 1: the MAN kit, outfit `sweeper`, X1).

Run inside Blender (MPFB 2.0.18 extension enabled, MakeHuman CC0 system-asset pack loaded):
    exec(open(r"<project>/tools/blender/extras_kit.py").read())

Same pipeline as the talking townsfolk: tools/blender/npc_pickell.py is loaded as a library
(PICKELL_LIB_ONLY) and only what makes a cheap background extra is overridden:
  * ONE base man (MakeHuman CC0, age 0.5 = about 25 y, 1.72 m before the final uniform scale to
    1.74 m in the bake) on the unchanged Quaternius UAL rig (65 bones), moved into the UAL T-pose
    exactly as Pickell. Only head + neck and hands + forearms are MakeHuman (decimated hard);
    eyes, brows and lashes are painted onto the face (eye openings filled), no eyeball meshes.
  * Outfit `sweeper` (store porter about 20): white shirt with the sleeves rolled to the elbow and
    black sleeve garters, soft turn-down collar, dark grey waistcoat, dark trousers, light tan
    canvas half-apron (waist to knee), black work shoes; bareheaded, short side-parted brown hair.
    Low-poly lofted shells over the posed body (Pickell's Field / MB helpers, far fewer rows).
  * Prop: corn broom 1.40 m (about 70 tris), part of the outfit mesh, weighted 100 % to hand_r.
  * Clips: Idle (Pickell's, narrow stance, level gaze) and the NEW hand-keyed loop `Sweep`
    (58 frames = 2.42 s at 24 fps): feet planted (fixed matrices: zero foot drift), knees eased,
    hips turned 20 deg to his left, two strokes from his right to his left with the bristles on the
    walk and a 3 cm lifted return; arms by analytic two-bone IK onto the broom handle, fingers
    curled round it. Talk / Walk stay in the .blend (fake user) for later batches.
  Every part carries ob["block"] = the 512 px atlas block it is unwrapped into
  (skin_man | sweeper | props), see extras_kit_bake.py.

Blender: Z up, metres, front faces -Y, origin on the ground between the feet.
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix, Quaternion

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
PICKELL_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\npc_pickell.py"), encoding="utf-8").read())
PICKELL_LIB_ONLY = False

# ---------------------------------------------------------------------------------------------
# overrides
# ---------------------------------------------------------------------------------------------
BLEND = os.path.join(ROOT, r"assets\models\source\extras-kit.blend")
COLL = "Extras_Man"
WORK = "Extras_Man_Work"
RIG_NAME = "ExtrasMan_Rig"
OUTFIT = "sweeper"
MACRO = dict(gender=1.0, age=0.5, muscle=0.5, weight=0.5, proportions=0.6, height=0.45)
PROXIES = (("Eyes", r"eyes\low-poly\low-poly.mhclo"),
           ("Eyebrows", r"eyebrows\eyebrow001\eyebrow001.mhclo"),
           ("Hair", r"hair\short02\short02.mhclo"))
MATS = ["SKIN", "HAIR", "EYE", "VEST", "SHIRT", "TROUSERS", "APRON", "SHOE", "GARTER",
        "STRAW", "HANDLE", "WIRE"]
HEAD_TRIS = 820            # head + neck + ears (eye openings filled)
HAIR_TRIS = 230
HAND_TRIS = 760            # both hands + bare forearms
FOREARM_X = 0.395          # |x| beyond which the MakeHuman arm skin is kept (inside the rolled sleeve)
PART_X = 0.028             # side parting on his left (+x)

ZX = dict(wc_bot=0.935, wc_v=1.255, tr_top=1.03, band_lo=0.990, band_hi=1.010, hem=0.515,
          wrap=math.radians(96))


def smooth01(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


class MBX(MB):
    """MB that also unwraps every lofted grid as ONE rectangular UV island in metres (UV layer
    "Grid"; fans / single polygons are flagged in the face attribute "nogrid" and get smart
    projected in the bake) - a handful of clean islands instead of dozens of fragments."""

    def __init__(self, name):
        super().__init__(name)
        self.fuv = []
        self._isl = 0

    def _uvs(self, P, closed, flip, base):
        rows = len(P); cols = len(P[0])
        ncol = cols + 1 if closed else cols
        U = [0.0]
        for j in range(1, ncol):
            U.append(U[-1] + float(np.mean([(Vector(P[i][j % cols]) - Vector(P[i][j - 1])).length for i in range(rows)])))
        V = [0.0]
        for i in range(1, rows):
            V.append(V[-1] + float(np.mean([(Vector(P[i][j]) - Vector(P[i - 1][j])).length for j in range(cols)])))
        off = 0.0               # islands may overlap here: the bake packs them per atlas block
        self._isl += 1
        uc = cols if closed else cols - 1
        for i in range(rows - 1):
            for j in range(uc):
                vid = lambda ii, jj: base + ii * cols + (jj % cols)
                cs = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
                self.fuv.append({vid(ii, jj): (off + U[jj], V[ii]) for ii, jj in cs})

    def grid(self, P, mat, closed=False, flip=False):
        base = super().grid(P, mat, closed, flip)
        self._uvs(P, closed, flip, base)
        return base

    def grid_m(self, P, mats, closed=False):
        """Grid whose row strips carry their own material (mats[i] for strip i -> i+1)."""
        base = len(self.v); rows = len(P); cols = len(P[0])
        for row in P:
            self.v.extend([Vector(tuple(p)) for p in row])
        uc = cols if closed else cols - 1
        for i in range(rows - 1):
            for j in range(uc):
                a = base + i * cols + j; b = base + i * cols + (j + 1) % cols
                self.f.append((a, b, b + cols, a + cols)); self.fm.append(mats[i])
        self._uvs(P, closed, False, base)
        return base

    def fan(self, ring_idx, centre, mat, flip=False):
        n0 = len(self.f)
        super().fan(ring_idx, centre, mat, flip)
        self.fuv += [None] * (len(self.f) - n0)

    def poly(self, pts, mat):
        super().poly(pts, mat)
        self.fuv.append(None)

    def build(self, c, orient=None):
        ob = super().build(c, orient)
        me = ob.data
        assert len(me.polygons) == len(self.fuv)
        lay = me.uv_layers.new(name="Grid")
        ng = me.attributes.new("nogrid", "BOOLEAN", "FACE")
        for k, poly in enumerate(me.polygons):
            d = self.fuv[k]
            ng.data[k].value = d is None
            for li, vi in zip(poly.loop_indices, poly.vertices):
                lay.data[li].uv = d[vi] if d is not None else (0.0, 0.0)
        return ob


def tag(ob, block):
    ob["block"] = block
    ob["outfit"] = OUTFIT
    return ob


# ---------------------------------------------------------------------------------------------
# rig + clips (Pickell's stage_rig: Idle / Talk / Walk; renamed)
# ---------------------------------------------------------------------------------------------
def stage_rig_x():
    arm = stage_rig()
    arm.name = arm.data.name = RIG_NAME
    return arm


def arm_global():
    return bpy.data.objects[RIG_NAME]


def stage_human():
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    work = bpy.data.collections[WORK]
    md = TargetService.get_default_macro_info_dict()
    md.update(MACRO)
    md["race"] = {"asian": 0.0, "caucasian": 1.0, "african": 0.0}
    bm_obj = HumanService.create_human(macro_detail_dict=md)
    bpy.context.view_layer.update()
    activate(bm_obj)
    rig = HumanService.add_builtin_rig(bm_obj, "game_engine")
    prox = {}
    for kind, rel in PROXIES:
        activate(bm_obj)
        prox[kind] = HumanService.add_mhclo_asset(os.path.join(MH_DATA, rel), bm_obj, asset_type=kind,
                                                  subdiv_levels=0, material_type="NONE")
    bpy.context.view_layer.update()
    D = retarget_deltas(rig, arm_global())
    src = {}
    co = evaluated_coords(bm_obj)
    src["Body"] = bake_copy(bm_obj, lbs(bm_obj, co, D), "SRC_Body", work, keep_group="body")
    for kind, ob in prox.items():
        co = evaluated_coords(ob)
        src[kind] = bake_copy(ob, lbs(ob, co, D), "SRC_" + kind, work)
    for ob in [bm_obj, rig] + list(prox.values()):
        bpy.data.objects.remove(ob, do_unlink=True)
    for o in src.values():
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
    print("HUMAN", {k: len(v.data.vertices) for k, v in src.items()})
    return src


def head_landmarks(body, eyes):
    co = np.array([v.co[:] for v in body.data.vertices])
    hw = BodyData(body).ws(["Head"])
    hd = co[hw > 0.5]
    ec = np.array([v.co[:] for v in eyes.data.vertices])
    out = dict(top=float(hd[:, 2].max()), front_y=float(hd[:, 1].min()), back_y=float(hd[:, 1].max()),
               half_w=float(np.abs(hd[:, 0]).max()), chin=float(hd[:, 2].min()),
               eye_z=float(ec[:, 2].mean()), eye_x=float(np.abs(ec[:, 0]).mean()), eye_front=float(ec[:, 1].min()))
    print("HEAD", {k: round(v, 4) for k, v in out.items()})
    return out


# ---------------------------------------------------------------------------------------------
# hairline (young, full; short back and sides) relative to the head top, side parting
# ---------------------------------------------------------------------------------------------
HAIR_REL = [(0, -0.049), (12, -0.049), (24, -0.053), (36, -0.061), (46, -0.070), (54, -0.082),
            (61, -0.097), (67, -0.110), (73, -0.120), (79, -0.098), (98, -0.096), (104, -0.124),
            (115, -0.140), (130, -0.154), (150, -0.170), (165, -0.180), (180, -0.183)]
HAIRLINE = [(a, 1.718 + d) for a, d in HAIR_REL]          # re-set from the measured head top


def set_hairline(top, eye_y):
    global HAIRLINE, HEAD_C
    HAIRLINE = [(a, top + d) for a, d in HAIR_REL]
    HEAD_C = Vector((0.0, -0.012, top - 0.145))


def z_hair(az):
    base = lin(HAIRLINE, az)
    if az < 76:                      # a slightly irregular young front hairline
        r = math.radians(az)
        fade = 1.0 - smooth01((az - 60) / 16)
        base += fade * (0.0035 * math.sin(r * 13 + 0.7) + 0.0020 * math.sin(r * 29 + 2.1))
    return base


# ---------------------------------------------------------------------------------------------
# garments (low poly)
# ---------------------------------------------------------------------------------------------
class GarmentsX(Garments):
    def __init__(self, body_ob, arm):
        super().__init__(body_ob, arm)
        self._apron_env = {}
        # this young body's neck vertices carry < 0.5 neck_01 weight: Pickell's neck field had
        # empty slices below 1.45 m (collar sank into the neck at the back) - include spine_03
        B = self.B; co = B.co
        armw = B.ws(["upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r"])
        neck = co[(B.ws(["neck_01", "Head", "spine_03"]) >= 0.5) & (co[:, 2] > 1.36) & (co[:, 2] < 1.56)
                  & (armw < 0.05) & (np.abs(co[:, 0]) < 0.068)]
        self.N = Field(neck, s0=1.38, s1=1.54, ds=0.01, half=0.008, **TORSO_FRAME)
        for z in (1.41, 1.44, 1.47):
            print("NECK field z", z, "front y", round(self.N.surf(z, 0.0).y, 3), "back y", round(self.N.surf(z, math.pi).y, 3))

    # ------------------------------------------------------------------ waistcoat
    def x_open_v(self, z):
        zv = ZX["wc_v"]
        return lin([(zv, 0.0), (1.36, 0.047), (1.44, 0.068)], z) if z > zv else 0.0

    def zneck_v(self, p):
        pf = abs(((p + math.pi) % TAU) - math.pi)
        return 1.398 + 0.018 * (pf / math.pi) ** 0.8

    def build_vest(self, c):
        W, N = self.W, self.N
        mb = MBX("vest")
        zs = [ZX["wc_bot"], 0.975, 1.03, 1.09, 1.15, 1.21, 1.27, 1.33, 1.37]
        M = 22
        rows = []
        for zi, z in enumerate(zs):
            xo = self.x_open_v(z)
            pl = solve_phi_for_x(W, z, max(xo, 0.0005), +1)
            pr = solve_phi_for_x(W, z, max(xo, 0.0005), -1)
            if pr <= pl:
                pr += TAU
            row = []
            for k, p in enumerate(np.linspace(pl, pr, M)):
                zz = z
                if zi == 0:      # waistcoat points at the front edges, hem rising to the sides
                    u = min(k, M - 1 - k) / (M - 1)
                    zz = z - 0.032 * max(0.0, 1 - u / 0.10) + 0.012 * smooth01((u - 0.05) / 0.25)
                row.append(W.surf(zz, p % TAU, 0.002 if zi == 0 else 0.0))
            rows.append(row)
        last_phis = np.linspace(pl, pr, M)
        neck_row = [N.surf(self.zneck_v(p), p % TAU, 0.0095) for p in last_phis]
        for t in (0.45,):
            mid = []
            for a_, b_ in zip(rows[-1], neck_row):
                q = a_.lerp(b_, t); q.z += 0.006
                mid.append(q)
            rows.append(mid)
        rows.append(neck_row)
        mb.grid(rows, "VEST")
        return mb.build(c, orient=self.ref_torso())

    # ------------------------------------------------------------------ shirt front + collar
    def build_front(self, c):
        S, N = self.S, self.N
        mb = MBX("front")
        zs = np.linspace(ZX["wc_v"] - 0.03, 1.425, 4)
        rows = [[S.surf(min(z, 1.425 - 0.02 * abs(p) / 0.6), p % TAU) for p in np.linspace(-0.6, 0.6, 5)]
                for z in zs]
        mb.grid(rows, "SHIRT")
        # soft turn-down collar: stand + fall, open in a narrow V at the throat (top button done up)
        zb = lambda p: 1.425 + 0.024 * (0.5 - 0.5 * math.cos(p))
        phis = np.linspace(math.radians(8), math.radians(352), 15)
        stand_b = [N.surf(zb(p) - 0.014, p, 0.0062) for p in phis]
        stand0 = [N.surf(zb(p) + 0.002, p, 0.0040) for p in phis]
        stand1 = [N.surf(zb(p) + 0.032, p, 0.0040) for p in phis]
        fall = []
        for t, dz, dr in ((0.0, 0.034, 0.0075), (1.0, -0.004, 0.0150)):
            p0 = math.radians(10 + 18 * t)
            fall.append([N.surf(zb(p0 + (TAU - 2 * p0) * u) + dz, p0 + (TAU - 2 * p0) * u, dr)
                         for u in np.linspace(0.0, 1.0, 15)])
        mb.grid([stand_b, stand0, stand1], "SHIRT")
        mb.grid(fall, "SHIRT")
        return mb.build(c, orient=self.ref_torso(0.02))

    # ------------------------------------------------------------------ shirt sleeves (rolled)
    def build_sleeves(self, c):
        mb = MBX("sleeves")
        B = self.B; co = B.co
        for side, sg in (("l", 1), ("r", -1)):
            sh = self.bones[f"upperarm_{side}"][0]
            el = self.bones[f"lowerarm_{side}"][0]
            L = abs(el.x - sh.x)
            w = B.ws([f"upperarm_{side}", f"lowerarm_{side}"])
            m = (w >= 0.5) & (co[:, 0] * sg > abs(sh.x) - 0.04) & (co[:, 0] * sg < abs(el.x) + 0.07)
            m &= np.hypot(co[:, 1] - sh.y, co[:, 2] - sh.z) < 0.075
            F = Field(co[m], o=tuple(sh), a=(sg, 0, 0), e1=(0, 0, 1), e2=(0, -sg, 0),
                      s0=-0.04, s1=L + 0.06, ds=0.015, half=0.01, K=40)
            K = 10
            phis = np.linspace(0, TAU, K, endpoint=False)
            sr = L - 0.040                        # roll sits just above the elbow

            def rad(s, p, ease):
                r_min = lin([(-0.045, 0.052), (0.05, 0.054), (0.2, 0.050), (L, 0.046)], s)
                r = max(F.radius(s, p) + ease, r_min)
                return r * lin([(-0.045, 0.55), (-0.01, 0.84), (0.02, 1.0)], s)
            spec = [(-0.045, 0.012, "SHIRT"), (-0.005, 0.015, "SHIRT"), (0.045, 0.016, "SHIRT"),
                    (0.090, 0.012, "GARTER"), (0.096, 0.0155, "GARTER"), (0.118, 0.0155, "GARTER"),
                    (0.124, 0.012, "SHIRT"), (0.165, 0.016, "SHIRT"), (sr - 0.022, 0.016, "SHIRT"),
                    (sr - 0.008, 0.024, "SHIRT"), (sr + 0.010, 0.026, "SHIRT"), (sr + 0.026, 0.020, "SHIRT"),
                    (sr + 0.031, 0.007, None)]
            rows = [[F.point(s, p, rad(s, p, e)) for p in phis] for s, e, _ in spec]
            mb.grid_m(rows, [m_ for _, _, m_ in spec[:-1]], closed=True)
        return mb.build(c, orient=lambda p: (p.x, 0.062, 1.355))           # the T-pose arm axis

    # ------------------------------------------------------------------ trousers + shoes
    def build_legs(self, c):
        B = self.B; co = B.co
        mb = MBX("trousers")
        T = self.T
        zs = np.linspace(self.crotch + 0.048, ZX["tr_top"], 4)
        phis = np.linspace(0, TAU, 20, endpoint=False)
        mb.grid([[T.surf(z, p, 0.008 if z > self.crotch + 0.06 else 0.002) for p in phis] for z in zs],
                "TROUSERS", closed=True)
        shoe_mb = MBX("shoes")
        for side, sg in (("l", 1), ("r", -1)):
            w = B.ws([f"thigh_{side}", f"calf_{side}", f"foot_{side}"])
            m = (w >= 0.5) & (co[:, 0] * sg > 0.0) & (co[:, 2] < self.crotch + 0.05)
            th = self.bones[f"thigh_{side}"][0]
            L0 = Field(co[m & (co[:, 2] > 0.09)], o=(th.x, 0, 0), a=(0, 0, 1), e1=(0, -1, 0), e2=(1, 0, 0),
                       s0=0.06, s1=self.crotch + 0.04, ds=0.02, half=0.012, K=48)
            L = offset_field(L0, lambda s_, ph_: 0.0 * ph_ + 0.002, hang_from=self.crotch - 0.02,
                             hang_rate=0.0016, smooth=2)
            ph = np.linspace(0, TAU, 12, endpoint=False)

            def rad(z, p):
                prof = lin([(0.0, 0.064), (0.5, 0.070), (0.7, 0.081)], z)
                return max(L.radius(max(z, 0.08), p) + 0.013, prof)

            def hem_z(p, base):
                return base + 0.034 * max(0.0, math.cos(p)) ** 1.5    # front rests on the instep
            zs = [0.12, 0.22, 0.33, 0.44, 0.53, 0.62, 0.71, self.crotch + 0.065]
            rows = [[L.point(z, p, rad(z, p)) for p in ph] for z in zs]
            inner = [L.point(hem_z(p, 0.050), p, rad(0.08, p) - 0.005) for p in ph]
            hem = [L.point(hem_z(p, 0.040), p, rad(0.08, p) + 0.002) for p in ph]
            mb.grid([inner, hem] + rows, "TROUSERS", closed=True)
            # shoe: a plain black work shoe (blucher last), low poly
            fw = B.ws([f"foot_{side}", f"ball_{side}"])
            fm = (fw >= 0.4) & (co[:, 0] * sg > 0.0) & (co[:, 2] < 0.10)
            F_ = co[fm]
            heel_y = float(F_[:, 1].max()) + 0.010
            toe_y = float(F_[:, 1].min()) - 0.017
            Ls = heel_y - toe_y
            heel_x = float(np.mean(F_[F_[:, 1] > heel_y - 0.05][:, 0]))
            toe_x = float(np.mean(F_[F_[:, 1] < toe_y + 0.06][:, 0]))
            prof = [(0.0, 0.021, 0.066, 0.0), (0.10, 0.035, 0.082, 0.0), (0.30, 0.038, 0.086, 0.0),
                    (0.52, 0.045, 0.064, 0.002), (0.74, 0.049, 0.048, 0.005), (0.91, 0.036, 0.036, 0.008),
                    (1.0, 0.008, 0.020, 0.010)]
            srows = []
            for u, hw, hh, shift in prof:
                y = heel_y - u * Ls
                xc = heel_x + (toe_x - heel_x) * u - sg * shift
                lift = 0.009 * max(0.0, (u - 0.72) / 0.28) ** 1.6
                welt = 0.004 if 0.02 < u < 0.99 else 0.0015
                row = [Vector((xc + sg * (hw + welt), y, lift)), Vector((xc + sg * (hw + welt), y, lift + 0.012))]
                for th_ in np.linspace(0.0, math.pi, 5):
                    ex = math.cos(th_); ez = math.sin(th_) ** 0.8
                    row.append(Vector((xc + sg * hw * ex, y, lift + 0.013 + (hh - 0.013) * ez)))
                row += [Vector((xc - sg * (hw + welt), y, lift + 0.012)), Vector((xc - sg * (hw + welt), y, lift)),
                        Vector((xc, y, lift))]
                srows.append(row)
            base = shoe_mb.grid(srows, "SHOE", closed=True)
            n = len(srows[0])
            first = list(range(base, base + n))
            last = list(range(base + (len(srows) - 1) * n, base + len(srows) * n))
            cb = Vector(np.mean([np.array(p) for p in srows[0]], 0)); cb.y += 0.006
            ct = Vector(np.mean([np.array(p) for p in srows[-1]], 0)); ct.y -= 0.004
            shoe_mb.fan(first, cb, "SHOE")
            shoe_mb.fan(last, ct, "SHOE")
        lx, rx = self.bones["thigh_l"][0].x, self.bones["thigh_r"][0].x
        tro = mb.build(c, orient=lambda p: ((lx if p.x > 0 else rx) if p.z < self.crotch else 0.0,
                                            -T.centre(min(max(p.z, T.ss[0]), T.ss[-1]))[0] if p.z >= self.crotch else 0.02,
                                            p.z))
        fl, fr = self.bones["foot_l"][0].x, self.bones["foot_r"][0].x
        sho = shoe_mb.build(c, orient=lambda p: ((fl if p.x > 0 else fr), -0.07, 0.035))
        return tro, sho

    # ------------------------------------------------------------------ canvas half-apron
    def apron_radius(self, z, p, ease=0.024):
        """Radius from a vertical axis through the waist centre of a cloth hanging straight
        down from the waist tape: 2D hull of the body sections from the tape down to z (+ ease)."""
        key = (round(z, 4), round(ease, 5))
        if key not in self._apron_env:
            T = self.T
            yc = -T.centre(ZX["band_lo"])[0]
            ph = np.linspace(0, TAU, 72, endpoint=False)
            if z >= ZX["band_lo"]:
                levels = [z]
            else:
                levels = list(np.arange(ZX["band_lo"], max(z, T.ss[0]) - 1e-6, -0.01)) + [max(z, T.ss[0])]
            pts = []
            tp = self._tro_pts
            for zz in levels:
                e = ease if zz < self.crotch + 0.10 else min(ease, 0.021)
                pts += [tuple(T.surf(zz, q, e))[:2] for q in ph]
                sel = tp[np.abs(tp[:, 2] - zz) < 0.012]
                for x, y in sel[:, :2]:                   # the trouser legs themselves (+ ease)
                    r = math.hypot(x, y - yc)
                    if r > 1e-6:
                        k = (r + 0.030) / r
                        pts.append((x * k, yc + (y - yc) * k))
            self._apron_env[key] = (hull2d(np.array(pts)), yc)
        H, yc = self._apron_env[key]
        d = np.array([math.sin(p), -math.cos(p)])
        return ray_poly(H, np.array([0.0, yc]), d), yc

    def apron_pt(self, z, p, off=0.0, ease=0.024):
        r, yc = self.apron_radius(z, p, ease)
        amp = 0.004 * smooth01((0.90 - z) / 0.30)
        fold = 0.6 * math.sin(5 * p + 0.6) + 0.4 * math.sin(11 * p + 2.1)
        pf = abs(((p + math.pi) % TAU) - math.pi)
        side = 0.010 * smooth01((pf - 1.0) / 0.6) * smooth01((0.85 - z) / 0.3)
        r += amp * fold * (1.0 - smooth01((pf - 1.2) / 0.4)) + side + off
        return Vector((r * math.sin(p), yc - r * math.cos(p), z))

    def build_apron(self, c, trousers):
        self._tro_pts = np.array([v.co[:] for v in trousers.data.vertices])
        self._apron_env = {}
        mb = MBX("apron")
        Wr = ZX["wrap"]
        n = 15
        phis = [(-Wr + 2 * Wr * k / (n - 1)) % TAU for k in range(n)]
        zs = [ZX["hem"], 0.60, 0.69, 0.78, 0.87, 0.94]
        rows = [[self.apron_pt(z, p) for p in phis] for z in zs]
        rows.append([self.apron_pt(ZX["band_lo"] - 0.004, p, ease=0.0195) for p in phis])
        rows.append([self.apron_pt(ZX["band_hi"], p, ease=0.0180) for p in phis])
        mb.grid(rows, "APRON")
        # tie tape round the back (over the waistcoat hem / trousers) + two short tails
        T = self.T
        ph = np.linspace(Wr - 0.05, TAU - Wr + 0.05, 9)
        zc = 0.5 * (ZX["band_lo"] + ZX["band_hi"])
        tape = [[T.surf(z, p, 0.0215) for p in ph] for z in (zc - 0.008, zc + 0.008)]
        mb.grid(tape, "APRON")
        for dx, ln in ((-0.012, 0.16), (0.014, 0.13)):
            rows_t = []
            for k in range(3):
                u = k / 2
                z = zc - 0.006 - ln * u
                row = []
                for sx in (-0.011, 0.011):
                    x = dx + sx
                    p_ = (math.pi - math.atan2(x, 0.12)) % TAU
                    y = max(T.surf(zz, p_, 0.0235).y for zz in np.linspace(z, zc, 5))
                    row.append(Vector((x, y, z)))
                rows_t.append(row)
            mb.grid(rows_t, "APRON")
        return mb.build(c, orient=lambda p: (0.0, -self.T.centre(min(max(p.z, self.T.ss[0]), self.T.ss[-1]))[0],
                                             p.z))


# ---------------------------------------------------------------------------------------------
# head, neck, hands + forearms, hair (eye openings filled, eyes painted in the bake)
# ---------------------------------------------------------------------------------------------
def fill_eye_sockets(ob, eyes):
    """The MakeHuman socket is a closed pocket behind the eyeball: every head vertex that has the
    eyeball in front of it is moved onto the eyeball's front surface, so the low head shows a
    smooth eye surface that takes the painted eye in the bake (no eyeball mesh)."""
    from mathutils.bvhtree import BVHTree
    ebvh = BVHTree.FromObject(eyes, bpy.context.evaluated_depsgraph_get())
    n = 0
    for v in ob.data.vertices:
        hit = ebvh.ray_cast(v.co + Vector((0, 0.0002, 0)), Vector((0, -1, 0)), 0.03)
        if hit[0] is not None:
            v.co = hit[0] + Vector((0, -0.0004, 0))
            n += 1
    ob.data.update()
    print("EYES socket verts moved", n)


def stage_skin(src, garments, lm):
    work = bpy.data.collections[WORK]
    main = bpy.data.collections[COLL]
    body = src["Body"]
    B = garments.B
    co = B.co
    from mathutils.bvhtree import BVHTree
    proxy = src["Hair"]
    pbvh = BVHTree.FromObject(proxy, bpy.context.evaluated_depsgraph_get())
    top = lm["top"]
    above_v = np.array([p[2] > z_hair(az_of(p)) for p in co]) & (co[:, 2] > 1.45)
    above_v &= B.ws(["ears"]) < 0.3 if "ears" in B.w else True
    vm = np.zeros(len(co), bool)
    for poly in body.data.polygons:
        if sum(above_v[i] for i in poly.vertices) >= 2 and co[poly.vertices[0], 2] > 1.45:
            for i in poly.vertices:
                vm[i] = True
    hair = keep_faces(body, "PART_sweeper_hair", vm, main)
    hm = hair.data
    bm_ = bmesh.new(); bm_.from_mesh(hm)
    kill = [f for f in bm_.faces if sum(1 for v in f.verts if v.co.z > z_hair(az_of(v.co))) < 2]
    bmesh.ops.delete(bm_, geom=kill, context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    sbvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    for it in range(4):
        new = {}
        for v in bm_.verts:
            if v.is_boundary and (it == 0 or az_of(v.co) > 75):
                nb = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
                if len(nb) == 2:
                    new[v] = v.co * 0.4 + (nb[0].co + nb[1].co) * 0.3
        for v, c_ in new.items():
            loc, _n, _i, _d = sbvh.find_nearest(c_)
            v.co = loc if loc is not None else c_
    bm_.to_mesh(hm); bm_.free()
    bm_ = bmesh.new(); bm_.from_mesh(hm); bm_.normal_update()
    bnd = {v.index for v in bm_.verts if v.is_boundary}
    nrm = {v.index: v.normal.copy() for v in bm_.verts}
    bm_.free()
    for v in hm.vertices:
        p = v.co.copy()
        n = nrm[v.index]
        hit = pbvh.ray_cast(p + n * 0.0005, n, 0.05)
        d_short = hit[3] if hit[0] is not None else 0.004
        t = min(0.0100, max(0.0032, 0.50 * d_short))
        t += 0.0040 * smooth01((p.z - (top - 0.050)) / 0.035)      # a little volume on top
        side = smooth01((top - 0.055 - p.z) / 0.035)                # short back and sides
        t *= 1.0 - 0.45 * side
        above = p.z - z_hair(az_of(p))
        taper = min(1.0, max(0.0, above / 0.014)) ** 0.8
        t = 0.0016 + (t - 0.0016) * taper
        if v.index in bnd:
            t = 0.0012
        if p.z > top - 0.05 and p.y < 0.035:                        # side parting (his left)
            g = math.exp(-((p.x - PART_X) / 0.0050) ** 2)
            t = max(0.0013, t - 0.0040 * g)
            if p.x < PART_X:
                t += 0.0012 * min(1.0, (PART_X - p.x) / 0.03)
        v.co = p + n * t
    hm.update()
    decimate_to(hair, HAIR_TRIS)
    # ---- high-res head (bake source) + low-res head
    neck_r = np.hypot(co[:, 0] / 0.064, (co[:, 1] - 0.0) / 0.075)
    head_mask = (co[:, 2] > 1.398) & (np.abs(co[:, 0]) < 0.11) & ((co[:, 2] > 1.47) | (neck_r < 1.0))
    hi = keep_faces(body, "HI_head", head_mask, work)
    at = hi.data.attributes.new("hairzone", "FLOAT", "POINT")
    at.data.foreach_set("value", [min(1.0, max(0.0, (v.co.z - z_hair(az_of(v.co)) + 0.010) / 0.012))
                                  for v in hi.data.vertices])
    hbvh = BVHTree.FromObject(hair, bpy.context.evaluated_depsgraph_get())
    lo = keep_faces(hi, "PART_sweeper_head", np.ones(len(hi.data.vertices), bool), main)
    bm_ = bmesh.new(); bm_.from_mesh(lo.data)
    covered = set()
    for v in bm_.verts:
        loc, nrm_, idx, d = hbvh.find_nearest(v.co)
        if v.co.z - z_hair(az_of(v.co)) < 0.008:
            continue
        if loc is not None and d < 0.016 and (loc - v.co).dot(v.normal) > 0:
            hit = hbvh.ray_cast(v.co + v.normal * 0.0005, v.normal, 0.03)
            if hit[0] is not None:
                covered.add(v.index)
    kill = [f for f in bm_.faces if all(v.index in covered for v in f.verts)]
    bmesh.ops.delete(bm_, geom=kill, context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    bm_.to_mesh(lo.data); bm_.free()
    fill_eye_sockets(lo, src["Eyes"])
    decimate_to(lo, HEAD_TRIS)
    bm_ = bmesh.new(); bm_.from_mesh(lo.data); bm_.normal_update()
    for v in bm_.verts:                      # scalp never pokes through the thin hair shell
        t = min(1.0, max(0.0, (v.co.z - z_hair(az_of(v.co)) + 0.002) / 0.004))
        if t > 0:
            v.co -= v.normal * 0.0025 * t
    bm_.to_mesh(lo.data); bm_.free()
    # ---- forearms + hands (from inside the rolled sleeve)
    hmask = np.abs(co[:, 0]) > FOREARM_X
    hands_hi = keep_faces(body, "HI_hands", hmask, work)
    hands = keep_faces(body, "PART_sweeper_hands", hmask, main)
    decimate_to(hands, HAND_TRIS)
    for ob in (hair, lo, hands):
        ob.data.materials.clear()
        for m in MATS:
            ob.data.materials.append(bpy.data.materials.get("SRC_" + m) or bpy.data.materials.new("SRC_" + m))
        for p in ob.data.polygons:
            p.use_smooth = True
    hair.data.polygons.foreach_set("material_index", [MATS.index("HAIR")] * len(hair.data.polygons))
    lo.data.polygons.foreach_set("material_index", [MATS.index("SKIN")] * len(lo.data.polygons))
    hands.data.polygons.foreach_set("material_index", [MATS.index("SKIN")] * len(hands.data.polygons))
    # the eye proxy stays in the work collection as a bake source only
    src["Eyes"].name = "HI_eyes"
    src["Eyes"].hide_set(True)
    src["Eyebrows"].hide_render = True
    src["Eyebrows"].hide_set(True)
    hi.hide_set(True); hands_hi.hide_set(True)
    print("SKIN parts", {o.name: tri_count(o) for o in (hair, lo, hands)})
    return dict(hair=hair, head=lo, hands=hands)


# ---------------------------------------------------------------------------------------------
# skinning
# ---------------------------------------------------------------------------------------------
def set_weights(ob, fn):
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    groups = {}
    for v in ob.data.vertices:
        for b, w in fn(v.co).items():
            if w <= 1e-4:
                continue
            g = groups.get(b) or ob.vertex_groups.new(name=b)
            groups[b] = g
            g.add([v.index], w, "REPLACE")


def apron_weights(p):
    if p.z > ZX["band_lo"] - 0.006 or p.y > 0.0:
        k = smooth01((p.z - 0.95) / 0.06)
        return {"pelvis": 1.0 - 0.25 * k, "spine_01": 0.25 * k}
    t = 0.95 * smooth01((0.97 - p.z) / 0.20)
    sx = max(-1.0, min(1.0, p.x / 0.10))
    return {"pelvis": 1.0 - t, "thigh_l": t * (0.5 + 0.5 * sx), "thigh_r": t * (0.5 - 0.5 * sx)}


def stage_weights(parts, donor, arm, crotch):
    sh_x = abs(arm.data.bones["upperarm_l"].head_local.x)
    order = ["vest"] + [k for k in parts if k != "vest"]
    for name in order:
        ob = parts[name]
        if name == "apron":
            set_weights(ob, apron_weights)
        else:
            transfer_weights(ob, parts["vest"] if name == "front" else donor, arm)
        if name == "trousers":
            mask = ob.vertex_groups.new(name="HIPMASK")
            for v in ob.data.vertices:
                t = min(1.0, max(0.0, (v.co.z - (crotch + 0.06)) / 0.08))
                if t > 0:
                    mask.add([v.index], t, "REPLACE")
            m = ob.modifiers.new("DT2", "DATA_TRANSFER")
            m.object = parts["vest"]; m.use_vert_data = True
            m.data_types_verts = {"VGROUP_WEIGHTS"}; m.vert_mapping = "POLYINTERP_NEAREST"
            m.layers_vgroup_select_src = "ALL"; m.layers_vgroup_select_dst = "NAME"
            m.vertex_group = "HIPMASK"; m.mix_mode = "REPLACE"; m.mix_factor = 1.0
            for vg in parts["vest"].vertex_groups:
                if vg.name not in ob.vertex_groups:
                    ob.vertex_groups.new(name=vg.name)
            activate(ob)
            bpy.ops.object.modifier_apply(modifier=m.name)
            ob.vertex_groups.remove(ob.vertex_groups["HIPMASK"])
            for side, sg in (("l", 1.0), ("r", -1.0)):
                blend_to_bone(ob, f"thigh_{side}", lambda p, sg=sg: 0.0 if p.x * sg <= 0.0 else
                              0.8 * min(1.0, max(0.0, (crotch + 0.07 - p.z) / 0.06))
                              * min(1.0, max(0.0, (p.z - 0.45) / 0.15)))
        if name == "front":
            nz = lambda p: (p.z > 1.41 and math.hypot(p.x, p.y + 0.01) < 0.085)
            blend_to_bone(ob, "neck_01", lambda p: (0.55 if p.y < 0.0 else 0.30) if nz(p) else 0.0)
        if name == "sleeves":
            for side, sg in (("l", 1.0), ("r", -1.0)):
                blend_to_bone(ob, f"clavicle_{side}",
                              lambda p, sg=sg: 0.0 if p.x * sg < 0 else
                              0.85 * min(1.0, max(0.0, (sh_x + 0.05 - p.x * sg) / 0.09)))
        if name == "vest":
            def collar_f(p):
                rr = math.hypot(p.x, p.y + 0.005)
                return 0.85 * min(1.0, max(0.0, (p.z - 1.37) / 0.03)) * min(1.0, max(0.0, (0.15 - rr) / 0.04))
            blend_to_bone(ob, "spine_03", collar_f)
            blend_to_bone(ob, "pelvis", lambda p: 0.85 * smooth01((ZX["band_lo"] + 0.03 - p.z) / 0.08))
        finish_weights(ob, smooth=0 if name in ("head", "hands", "hair") else (3 if name in ("vest", "apron") else 2))
        m = ob.modifiers.new("Armature", "ARMATURE")
        m.object = arm
    for ob in parts.values():
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()


# ---------------------------------------------------------------------------------------------
# the Sweep clip (hand-keyed procedurally) + the broom
# ---------------------------------------------------------------------------------------------
SWEEP_FRAMES = 58                    # 2.42 s at 24 fps, two strokes
BROOM_L = 1.40 / 1.006               # the bake scales the kit ~0.6 % up to 1.74 m
BROOM_HEAD = 0.40                    # bristle length (tip to the top of the stitched head)
S_TOP = BROOM_L - 0.06               # left (top) hand: grip centre along the axis from the tip
S_LOW = 1.08                         # right (lower) hand
PSI0, PSI1 = math.radians(-36), math.radians(18)     # stroke from his right to his left
BRUSH = 0.60                         # share of each stroke with the bristles on the walk
LIFT = 0.030
G_TOP = Vector((-0.08, -0.38, 1.17))               # top grip centre (mid-stroke)
PELVIS_YAW = math.radians(20)
PELVIS_TILT = 3                      # deg forward
LEANS = (("spine_01", 8, 0.25), ("spine_02", 10, 0.40), ("spine_03", 7, 0.35))   # deg lean, twist share
FEET = {"l": (Vector((0.120, -0.120, 0.0)), math.radians(26)),     # in line with the turned hips
        "r": (Vector((-0.165, 0.040, 0.0)), math.radians(8))}
POLE = {"l": Vector((1.0, -0.25, -0.55)), "r": Vector((-0.9, 0.45, -0.55))}
BACK = {"l": Vector((0.25, -0.85, 0.45)), "r": Vector((-0.85, -0.35, 0.2))}   # back-of-hand dirs, mid-stroke
CURL = {"01": 1.20, "02": 1.35, "03": 0.85}
THUMB = {"01": 0.15, "02": 0.45, "03": 0.45}


def _frame(x, y):
    """Orthonormal 3x3 with columns (x', y, z') - y exact, x orthogonalised."""
    y = y.normalized()
    x = (x - x.dot(y) * y).normalized()
    z = x.cross(y)
    return Matrix((x, y, z)).transposed()


def _map(local_a, local_b, world_a, world_b):
    """Rotation taking the two (orthogonal) local vectors onto the two world vectors."""
    def f(a, b):
        a = a.normalized(); b = (b - b.dot(a) * a).normalized()
        return Matrix((a, b, a.cross(b))).transposed()
    return f(world_a, world_b) @ f(local_a, local_b).transposed()


def _bone_depth(b):
    d = 0
    while b.parent:
        b = b.parent; d += 1
    return d


class SweepPose:
    def __init__(self, arm):
        self.arm = arm
        bones = sorted(arm.data.bones, key=_bone_depth)
        self.order = [b.name for b in bones]
        self.R = {b.name: b.matrix_local.copy() for b in bones}
        self.par = {b.name: (b.parent.name if b.parent else None) for b in bones}
        R = self.R
        self.len = {}
        for side in ("l", "r"):
            self.len[f"arm_{side}"] = ((R[f"lowerarm_{side}"].translation - R[f"upperarm_{side}"].translation).length,
                                       (R[f"hand_{side}"].translation - R[f"lowerarm_{side}"].translation).length)
            self.len[f"leg_{side}"] = ((R[f"calf_{side}"].translation - R[f"thigh_{side}"].translation).length,
                                       (R[f"foot_{side}"].translation - R[f"calf_{side}"].translation).length)
        # hinge signs (elbow flexes the forearm forward, knee flexes the shin back)
        self.hsign = {}
        for chain, fwd in (("upperarm", Vector((0, -1, 0))), ("thigh", Vector((0, 1, 0)))):
            for side in ("l", "r"):
                n = f"{chain}_{side}"
                m3 = R[n].to_3x3()
                u = m3.col[1].normalized()
                bent = (u + 0.3 * fwd).normalized()
                self.hsign[n] = 1.0 if m3.col[0].dot(u.cross(bent)) > 0 else -1.0
        # hand: palm normal (down in the T-pose) and thumb side (forward) in hand-local axes
        self.hand_loc = {}
        for side in ("l", "r"):
            m3 = R[f"hand_{side}"].to_3x3()
            palm = m3.transposed() @ Vector((0, 0, -1))
            thumb = m3.transposed() @ Vector((0, -1, 0))
            fdir = Vector((0, 1, 0))
            grip = 0.086 * fdir + 0.031 * palm.normalized() - 0.004 * thumb.normalized()
            self.hand_loc[side] = (palm, thumb, grip)

    def fk(self, pose, name, rot3=None, pos=None):
        p = self.par[name]
        R = self.R
        attach = (pose[p] @ R[p].inverted() @ R[name]) if p else R[name].copy()
        if rot3 is None and pos is None:
            return attach
        t = attach.translation if pos is None else pos
        m3 = attach.to_3x3() if rot3 is None else rot3 @ R[name].to_3x3()
        return Matrix.Translation(t) @ m3.to_4x4()

    @staticmethod
    def two_bone(S, Wt, a, b, pole):
        d = Wt - S
        L = d.length
        L = min(L, (a + b) * 0.9995)
        dh = d.normalized()
        x = (a * a - b * b + L * L) / (2 * L)
        h = math.sqrt(max(a * a - x * x, 0.0))
        q = pole - pole.dot(dh) * dh
        q = q.normalized() if q.length > 1e-6 else dh.orthogonal().normalized()
        E = S + dh * x + q * h
        return E, S + dh * L

    def chain(self, pose, up, lo, end, S, Wt, pole, side_len):
        a, b = side_len
        E, Wr = self.two_bone(S, Wt, a, b, pole)
        u = (E - S).normalized(); f = (Wr - E).normalized()
        n = u.cross(f)
        n = n.normalized() if n.length > 1e-6 else pole.cross(u).normalized()
        n *= self.hsign[up]
        R = self.R
        Fu = _frame(n, u)
        pose[up] = Matrix.Translation(S) @ (Fu @ _frame(R[up].to_3x3().col[0], R[up].to_3x3().col[1]).transposed()
                                            @ R[up].to_3x3()).to_4x4()
        Fl = _frame(n, f)
        pose[lo] = Matrix.Translation(E) @ (Fl @ _frame(R[lo].to_3x3().col[0], R[lo].to_3x3().col[1]).transposed()
                                            @ R[lo].to_3x3()).to_4x4()
        return Wr

    def twist_split(self, pose, lo, hand3, k=0.5):
        """Give the forearm k of the twist between its hinge frame and the hand (about its axis)."""
        m = pose[lo]
        y = m.to_3x3().col[1].normalized()
        xa = m.to_3x3().col[0].normalized()
        xh = hand3.col[0] - hand3.col[0].dot(y) * y
        if xh.length < 1e-6:
            return
        xh.normalize()
        ang = math.atan2(xa.cross(xh).dot(y), xa.dot(xh))
        Rt = Matrix.Rotation(k * ang, 3, y)
        pose[lo] = Matrix.Translation(m.translation) @ (Rt @ m.to_3x3()).to_4x4()


def broom_state(ph):
    """Broom-local frame (columns x=width, y=face, z=handle axis; origin = bristle tip centre) at
    loop phase ph in [0, 1): two strokes per loop."""
    u = (2.0 * ph) % 1.0
    if u < BRUSH:
        s = smooth01(u / BRUSH)
        psi = PSI0 + (PSI1 - PSI0) * s
        lift = 0.0
        sn = 2 * s - 1
    else:
        v = (u - BRUSH) / (1 - BRUSH)
        s = smooth01(v)
        psi = PSI1 + (PSI0 - PSI1) * s
        lift = LIFT * math.sin(math.pi * v)
        sn = 1 - 2 * s
    G = G_TOP + Vector((-0.045 * sn, 0.012 * (1 - sn * sn), 0.012 * math.sin(math.pi * u)))
    rho = math.sqrt(max(S_TOP ** 2 - (G.z - lift) ** 2, 0.01))
    C = Vector((G.x + rho * math.sin(psi), G.y - rho * math.cos(psi), lift))
    h = (G - C).normalized()
    t = Vector((math.cos(psi), math.sin(psi), 0.0))
    n = (t - t.dot(h) * h).normalized()
    w = n.cross(h)
    M = Matrix.Translation(C) @ Matrix((w, n, h)).transposed().to_4x4()
    return M, psi, sn, lift


def broom_slope():
    """Slope of the bristle cut so the tip edge lies flat on the walk at mid-stroke."""
    M, *_ = broom_state(0.5 * BRUSH / 2)
    w = M.to_3x3().col[0]; h = M.to_3x3().col[2]
    return -w.z / h.z


def broom_local_mesh():
    """Corn broom, broom-local coords (z up the handle, origin at the bristle tip centre)."""
    mb = MBX("broom")
    k = broom_slope()
    hw_tip, hw_top, th_tip, th_top = 0.140, 0.080, 0.022, 0.036
    zs = [0.0, 0.215, 0.232, 0.315, 0.332, BROOM_HEAD]
    rows = []
    for z in zs:
        t = z / BROOM_HEAD
        hw = hw_tip + (hw_top - hw_tip) * t ** 0.9
        th = th_tip + (th_top - th_tip) * t
        ring = []
        for x, y in ((-hw, -th), (hw, -th), (hw, th), (-hw, th)):
            zz = z + (k * x if z == 0.0 else 0.0)
            ring.append(Vector((x, y, zz)))
        rows.append(ring)
    # shoulder of the head tapering into the handle
    rows.append([Vector((x * 0.30, y * 0.55, BROOM_HEAD + 0.055)) for x, y in
                 ((-hw_top, -th_top), (hw_top, -th_top), (hw_top, th_top), (-hw_top, th_top))])
    mats = ["STRAW", "WIRE", "STRAW", "WIRE", "STRAW", "STRAW"]      # two rows of red stitching
    base = mb.grid_m(rows, mats, closed=True)
    mb.poly([rows[0][3], rows[0][2], rows[0][1], rows[0][0]], "STRAW")
    # handle: 6-sided rod
    r = 0.0135
    ring = lambda z: [Vector((r * math.cos(TAU * j / 6), r * math.sin(TAU * j / 6), z)) for j in range(6)]
    hb = mb.grid([ring(BROOM_HEAD + 0.02), ring(BROOM_L - 0.004)], "HANDLE", closed=True)
    mb.fan(list(range(hb + 6, hb + 12)), Vector((0, 0, BROOM_L)), "HANDLE")
    return mb


def build_sweep(arm):
    sc = bpy.context.scene
    SP = SweepPose(arm)
    R = SP.R
    act = bpy.data.actions.get("Sweep")
    if act:
        bpy.data.actions.remove(act)
    act = bpy.data.actions.new("Sweep"); act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    P = arm.pose.bones
    for pb in P:
        pb.rotation_mode = "QUATERNION"
    prev_q = {}
    G_hand_r = None
    report = dict(reach=[], tipz=[], gripdiff=[])
    bm_local = broom_local_mesh()
    tip_pts = bm_local.v[0:4]                      # bristle tip edge (first ring)
    for f in range(SWEEP_FRAMES + 1):
        ph = (f % SWEEP_FRAMES) / SWEEP_FRAMES
        M, psi, sn, lift = broom_state(ph)
        # keep the lowest bristle point on the walk (+3 mm) or the lift above it
        zmin = min((M @ v).z for v in tip_pts)
        M = Matrix.Translation((0, 0, 0.003 + lift - zmin)) @ M
        report["tipz"].append(round(min((M @ v).z for v in tip_pts), 4))
        B3 = M.to_3x3(); Cb = M.translation; hax = B3.col[2]
        pose = {}
        pose["root"] = R["root"].copy()
        # torso: hips turned, knees eased, slight sway with the stroke; spine leans in and twists
        drop = 0.030 + 0.006 * (1 - sn * sn)
        ppos = R["pelvis"].translation + Vector((0.012 * sn, -0.020, -drop))
        Rp = Matrix.Rotation(PELVIS_YAW + 0.03 * sn, 3, "Z") @ Matrix.Rotation(math.radians(PELVIS_TILT), 3, "X")
        pose["pelvis"] = SP.fk(pose, "pelvis", Rp, ppos)
        twist = 0.30 * (psi - 0.5 * (PSI0 + PSI1))
        cum = Rp.copy()
        for bn, lean, tw in LEANS:
            cum = Matrix.Rotation(tw * twist - (0.25 if bn == "spine_01" else 0.0) * PELVIS_YAW, 3, "Z") @ cum
            cum = cum @ Matrix.Rotation(math.radians(lean), 3, "X")
            pose[bn] = SP.fk(pose, bn, cum)
        R3 = cum
        # head: look at the broom head
        for side, sg, ang in (("l", 1, -0.05), ("r", -1, 0.16)):
            pose[f"clavicle_{side}"] = SP.fk(pose, f"clavicle_{side}", R3 @ Matrix.Rotation(sg * -ang, 3, "Z"))
        pose["neck_01"] = SP.fk(pose, "neck_01", R3)
        hp = SP.fk(pose, "Head", R3).translation
        fwd = (R3 @ Vector((0, -1, 0))).normalized()
        look = (Cb + hax * 0.15 - hp).normalized()
        look = fwd.lerp(look, 0.55).normalized()
        q = fwd.rotation_difference(look)
        Rn = Quaternion().slerp(q, 0.4).to_matrix() @ R3
        pose["neck_01"] = SP.fk(pose, "neck_01", Rn)
        pose["Head"] = SP.fk(pose, "Head", q.to_matrix() @ R3)
        # arms onto the handle
        for side, s_ax in (("l", S_TOP), ("r", S_LOW)):
            palm_l, thumb_l, grip_l = SP.hand_loc[side]
            P_ = Cb + hax * s_ax
            dloc = getattr(SP, "dloc_" + side, None)
            if dloc is None:
                bw = BACK[side] - BACK[side].dot(hax) * hax
                dloc = B3.transposed() @ bw.normalized()
                setattr(SP, "dloc_" + side, dloc)
            d = (B3 @ dloc).normalized()
            H3 = _map(palm_l, thumb_l, -d, hax)            # palm faces the handle, thumb up it
            Wt = P_ - H3 @ grip_l
            S = SP.fk(pose, f"upperarm_{side}").translation
            a, b = SP.len[f"arm_{side}"]
            report["reach"].append((side, round((Wt - S).length / (a + b), 3)))
            Wr = SP.chain(pose, f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}", S, Wt,
                          (R3 @ POLE[side]).normalized(), (a, b))
            SP.twist_split(pose, f"lowerarm_{side}", H3, 0.5)
            pose[f"hand_{side}"] = Matrix.Translation(Wr) @ H3.to_4x4()     # H3: hand-local -> armature
            if side == "r":
                G = pose["hand_r"].inverted() @ M
                if G_hand_r is None:
                    G_hand_r = G
                else:
                    report["gripdiff"].append(round((G.translation - G_hand_r.translation).length, 5))
        # legs: feet planted (fixed matrices)
        for side in ("l", "r"):
            A, yaw = FEET[side]
            A = Vector((A.x, A.y, R[f"foot_{side}"].translation.z))
            S = SP.fk(pose, f"thigh_{side}").translation
            pole = Vector((math.sin(yaw), -math.cos(yaw), 0.0))
            SP.chain(pose, f"thigh_{side}", f"calf_{side}", f"foot_{side}", S, A, pole, SP.len[f"leg_{side}"])
            pose[f"foot_{side}"] = Matrix.Translation(A) @ (Matrix.Rotation(yaw, 3, "Z") @ R[f"foot_{side}"].to_3x3()).to_4x4()
        # everything else: rest relative to the parent (+ finger curls)
        for n in SP.order:
            if n in pose:
                continue
            p = SP.par[n]
            base = pose[p] @ R[p].inverted() @ R[n]
            parts_ = n.split("_")
            ang = 0.0
            if parts_[0] in ("index", "middle", "ring", "pinky") and parts_[1] in CURL:
                ang = CURL[parts_[1]] * (1.0 if parts_[0] != "pinky" else 1.08)
            elif parts_[0] == "thumb" and parts_[1] in THUMB:
                ang = THUMB[parts_[1]]
            if ang:
                ang *= SP.curl_sign.get(parts_[0] + "_" + parts_[-1], 1.0) if hasattr(SP, "curl_sign") else 1.0
                base = base @ Matrix.Rotation(ang, 4, "X")
            pose[n] = base
        # key the basis transforms
        for n in SP.order:
            p = SP.par[n]
            ref = (pose[p] @ R[p].inverted() @ R[n]) if p else R[n]
            basis = ref.inverted() @ pose[n]
            loc, qn, _s = basis.decompose()
            if n in prev_q and prev_q[n].dot(qn) < 0:
                qn = -qn
            prev_q[n] = qn
            pb = P[n]
            pb.location = loc; pb.rotation_quaternion = qn; pb.scale = (1, 1, 1)
            pb.keyframe_insert("location", frame=f, group=n)
            pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
    for fc in iter_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, SWEEP_FRAMES
    arm.animation_data.action = None
    rl = [r for s_, r in report["reach"] if s_ == "l"]; rr = [r for s_, r in report["reach"] if s_ == "r"]
    print("SWEEP reach L", min(rl), max(rl), "R", min(rr), max(rr),
          "tip z", min(report["tipz"]), max(report["tipz"]),
          "grip drift", max(report["gripdiff"]) if report["gripdiff"] else 0)
    return G_hand_r, bm_local


def finger_curl_signs(arm):
    """+X rotation must bend each finger toward the palm (down in the T-pose)."""
    out = {}
    for side in ("l", "r"):
        for f in ("index", "middle", "ring", "pinky", "thumb"):
            b = arm.data.bones[f"{f}_01_{side}"]
            m = b.matrix_local
            tip = m.inverted() @ b.tail_local
            moved = m @ (Matrix.Rotation(0.4, 4, "X") @ tip)
            dz = moved.z - b.tail_local.z
            out[f"{f}_{side}"] = 1.0 if dz < 0 else -1.0
            if f == "thumb":      # thumb closes toward the palm centre (and down)
                out[f"{f}_{side}"] = 1.0 if dz < 0 else -1.0
    print("CURL signs", out)
    return out


def build_broom(G_hand_r, mb_local, arm, c):
    """Broom placed in the rest-pose right hand (rigid on hand_r)."""
    Mr = arm.data.bones["hand_r"].matrix_local
    X = Mr @ G_hand_r
    loc = [v.copy() for v in mb_local.v]
    mb_local.v = [X @ v for v in mb_local.v]
    ob = mb_local.build(c)
    lay = ob.data.uv_layers.new(name="Local")          # broom-local (across, along the axis) for the shader
    for poly in ob.data.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            q = loc[vi]
            lay.data[li].uv = (q.x + 0.5 * q.y, q.z)
    for p in ob.data.polygons:
        p.use_smooth = p.material_index == MATS.index("HANDLE")
    ob.name = ob.data.name = "PART_sweeper_broom"
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    g = ob.vertex_groups.new(name="hand_r")
    g.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    return ob


def setup_tracks(arm, names=("Idle", "Sweep")):
    arm.animation_data_create()
    for tr in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(tr)
    for name in names:
        act = bpy.data.actions[name]
        tr = arm.animation_data.nla_tracks.new()
        tr.name = name
        st = tr.strips.new(name, int(act.frame_range[0]), act)
        st.name = name
        tr.mute = True
    for a in ("Talk", "Walk"):
        if a in bpy.data.actions:
            bpy.data.actions[a].use_fake_user = True
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)


# ---------------------------------------------------------------------------------------------
# check: trousers / waistcoat must stay behind the apron through the clips
# ---------------------------------------------------------------------------------------------
def _eval_world(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    co = [ob.matrix_world @ v.co for v in me.vertices]
    tris = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return co, tris


def apron_check(clips=("Sweep", "Idle"), step=4):
    from mathutils.bvhtree import BVHTree
    arm = arm_global()
    sc = bpy.context.scene
    apr = bpy.data.objects["PART_sweeper_apron"]
    out = {}
    for clip in clips:
        act = bpy.data.actions[clip]
        arm.animation_data.action = act
        worst = 0
        for f in range(int(act.frame_range[0]), int(act.frame_range[1]) + 1, step):
            sc.frame_set(f)
            ac, at = _eval_world(apr)
            bvh = BVHTree.FromPolygons(ac, at)
            # pelvis frame: forward direction of the hips
            pm = arm.matrix_world @ arm.pose.bones["pelvis"].matrix
            ctr = pm.translation
            fwd = (pm.to_3x3() @ arm.data.bones["pelvis"].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0)))
            fwd.z = 0; fwd.normalize()
            bad = 0
            for name in ("PART_sweeper_trousers", "PART_sweeper_vest"):
                co, _t = _eval_world(bpy.data.objects[name])
                for p in co:
                    if not (ZX["hem"] + 0.03 < p.z < ZX["band_lo"] - 0.01):
                        continue
                    d = Vector((p.x - ctr.x, p.y - ctr.y, 0.0))
                    if d.length < 1e-4 or d.normalized().dot(fwd) < math.cos(ZX["wrap"] - 0.35):
                        continue
                    hit = bvh.ray_cast(p, -d.normalized(), 0.06)        # apron just behind it
                    if hit[0] is not None:
                        bad += 1
            worst = max(worst, bad)
        out[clip] = worst
    arm.animation_data.action = None
    print("APRON check (worst frame: verts in front of the apron)", out)
    return out


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------
def build_all():
    new_file()
    with win_ctx():
        arm = stage_rig_x()
        src = stage_human()
        lm = head_landmarks(src["Body"], src["Eyes"])
        set_hairline(lm["top"], lm["eye_front"])
        main = bpy.data.collections[COLL]
        G = GarmentsX(src["Body"], arm)
        parts = dict(vest=G.build_vest(main), front=G.build_front(main), sleeves=G.build_sleeves(main))
        parts["trousers"], parts["shoes"] = G.build_legs(main)
        parts["apron"] = G.build_apron(main, parts["trousers"])
        sk = stage_skin(src, G, lm)
        for k in ("hair", "head", "hands"):
            parts[k] = sk[k]
        for k, ob in parts.items():
            if not ob.name.startswith("PART_sweeper_"):
                ob.name = ob.data.name = "PART_sweeper_" + k
        stage_weights(parts, src["Body"], arm, G.crotch)
        src["Body"].hide_set(True)
        src["Body"].hide_render = True
        global CURL_SIGNS
        CURL_SIGNS = finger_curl_signs(arm)
        SweepPose.curl_sign = CURL_SIGNS
        Gr, mbl = build_sweep(arm)
        parts["broom"] = build_broom(Gr, mbl, arm, main)
        setup_tracks(arm)
        for o in bpy.data.collections[WORK].objects:
            o.hide_set(True)
        for k, ob in parts.items():
            tag(ob, "skin_man" if k in ("head", "hands") else ("props" if k == "broom" else OUTFIT))
        tot = 0
        for k, ob in parts.items():
            t = tri_count(ob); tot += t
            print("PART", k, t)
        print("TOTAL TRIS", tot)
        apron_check()
        bpy.ops.wm.save_mainfile()
    return parts


if not globals().get("EXTRAS_LIB_ONLY"):
    PARTS = build_all()
