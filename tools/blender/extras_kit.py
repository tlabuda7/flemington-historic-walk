"""
Background extras - shared "body kit" build: the MAN kit (batch 1: `sweeper` X1; batch 2: `derby` X2,
`cap` X3, `motorist` X9 + clip `IdleHandsBack`, see the BATCH 2 section).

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
  * Sit (added in batch 4, exported from batch 5): UAL Sitting_Idle_Loop x2 slowed 1.2 = 4.0 s
    (build_sit).
  * Batch 5 (see the BATCH 5 section): outfit `delivery` (X4) with four crates, the bone prop_R
    (child of root) carrying the moving crate, the clips Shift (8.0 s, crate moved between two
    piles, feet planted) and Drive (UAL Driving_Loop re-posed into the Model T's left seat).
  Every part carries ob["block"] = the 512 px atlas block it is unwrapped into
  (skin_man | sweeper | props), see extras_kit_bake.py.
  * KIT FIX 2026-12-01 (close-up audit; search "KIT FIX" / "kit fix" below): trousers are one
    connected surface with a fork at the crotch and legs skinned to their own side only
    (build_legs, own_side_legs); shirt collars tuck into the neckline, start their fall on the
    stand and have a lid to the neck (soft_collar, club_collar, collar_lid, stand_mid, fall_row);
    the neck skin is a column inside the collar (neck_column); hems clear the heel; the delivery
    coat follows the trouser legs (coat_follow_legs). Used by the boy kit too. Check renders:
    tools/blender/kitfix_preview.py.

Blender: Z up, metres, front faces -Y, origin on the ground between the feet.
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix, Quaternion

_ROOT = r"C:\Users\Tarik\AppFactory\Flemington Historic Walk"
PICKELL_LIB_ONLY = True
exec(open(os.path.join(_ROOT, r"tools\blender\npc_pickell.py"), encoding="utf-8").read())
PICKELL_LIB_ONLY = False
# the UAL Sitting_Idle_Loop is kept too: it becomes the clip `Sit` (build_sit; seated Model T driver)
KEEP_CLIPS = dict(KEEP_CLIPS, Sitting_Idle_Loop="Sit", Driving_Loop="Drive")   # Drive: build_drive (batch 5)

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
# batch 2 slots (appended: the batch-1 indices stay as they were)
MATS += ["SUIT_BROWN", "BOWTIE", "FELT", "HATBAND", "HAIR_GREY", "MOUST", "BUTTON",
         "CHAMBRAY", "WC_DARK", "BRACES", "TWEED", "BOOT_BROWN",
         "DUSTER", "SUIT_GREY", "TIE", "CHECK", "OXFORD", "GLASS", "BRASS", "LEATHER", "HAIR_DARK"]
# round 2 slots (appended again: every earlier index stays)
MATS += ["SUIT_LGREY", "BOATER_STRAW"]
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
        lid = getattr(self, "lid", None)
        if lid:                     # collar lid: inner ring vertices (neck_fill_weights)
            at = me.attributes.new("lidin", "FLOAT", "POINT")
            at.data.foreach_set("value", [1.0 if i in lid else 0.0 for i in range(len(me.vertices))])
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
        # kit fix 2026-12-01: the back of the neckline rises to just under the collar's fall (was
        # + 0.018: a 3 cm band of shirt showed between the waistcoat and the collar at the back)
        return 1.398 + 0.040 * (pf / math.pi) ** 0.8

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
        soft_collar(mb, self, "SHIRT")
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
        cr = self.crotch
        # KIT FIX 2026-12-01: the trousers are ONE connected surface. The hip tube's lowest ring is
        # the fork: it dips toward the crotch at the front and back mid line, and each leg hangs
        # from its half of that ring + the crotch point (12 = 11 + 1 vertices, see `fork` below).
        # Before, the hip tube and the two leg tubes were three loose shells closed by a cone: a
        # step at the hips, and inner-thigh vertices skinned to the OTHER leg (a hanging wedge).
        zs = np.linspace(cr + 0.048, ZX["tr_top"], 4)
        phis = np.linspace(0, TAU, 20, endpoint=False)

        def hip_pt(zi, z, p):
            if zi > 0:
                return T.surf(z, p, 0.008)
            pf = abs(((p + math.pi) % TAU) - math.pi)
            d = min(pf, math.pi - pf)                       # 0 on the mid line (front or back)
            return T.surf(z - 0.030 * max(0.0, 1.0 - d / math.radians(40)), p, 0.010)
        hip0 = mb.grid([[hip_pt(zi, z, p) for p in phis] for zi, z in enumerate(zs)], "TROUSERS", closed=True)
        yc = 0.5 * (mb.v[hip0].y + mb.v[hip0 + 10].y) + 0.004
        ci = len(mb.v)
        mb.v.append(Vector((0.0, yc, cr - 0.004)))          # the crotch point
        leg_side = {}                                       # vertex index -> +1 (his left) / -1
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
            z_top = cr - 0.030
            zs = [0.12, 0.22, 0.33, 0.44, 0.53, 0.62, min(0.71, z_top - 0.045), z_top]

            def own_side(q):                 # a trouser leg never crosses the mid line
                if q.x * sg < 0.003:
                    q.x = sg * 0.003
                return q
            # kit fix 2026-12-01: the hem clears the shoe's heel counter (the heel stuck out through
            # the back of the hem as a ragged patch): behind the leg the three lowest rings are at
            # least as far from the leg axis as the heel's back corners (+ 7 mm)
            ffw = B.ws([f"foot_{side}", f"ball_{side}"])
            ffm = (ffw >= 0.4) & (co[:, 0] * sg > 0.0) & (co[:, 2] < 0.10)
            heel_back = float(co[ffm][:, 1].max()) + 0.010               # = the shoe's heel_y below

            def cuff(z, p, r, k=1.0):
                back = smooth01((-math.cos(p) - 0.15) / 0.5)
                if back <= 0.0:
                    return r
                need = math.hypot(heel_back + 0.007 + L.centre(z)[0], 0.026)
                return max(r, r + k * back * (need - r))
            rows = [[own_side(L.point(z, p, cuff(z, p, rad(z, p), 0.5) if z < 0.13 else rad(z, p))) for p in ph]
                    for z in zs]
            inner = [L.point(hem_z(p, 0.050), p, cuff(0.05, p, rad(0.08, p)) - 0.005) for p in ph]
            hem = [L.point(hem_z(p, 0.040), p, cuff(0.04, p, rad(0.08, p)) + 0.002) for p in ph]
            lb = mb.grid([inner, hem] + rows, "TROUSERS", closed=True)
            for i_ in range(lb, len(mb.v)):
                leg_side[i_] = sg
            # the fork: leg ring vertex j (j = 0 front, 3 = +x, 6 back, 9 = -x) hangs from the hip
            # ring vertex k (k = 0 front mid, 5 = +x, 10 back mid, 15 = -x) or the crotch point
            top = lb + (len(rows) + 1) * 12
            if sg > 0:
                fork = {9: ci, 10: hip0, 11: hip0 + 1}
                fork.update({j: hip0 + j + 2 for j in range(0, 9)})
            else:
                fork = {3: ci, 2: hip0, 1: hip0 + 19, 0: hip0 + 18, 11: hip0 + 17, 10: hip0 + 16}
                fork.update({j: hip0 + j + 6 for j in range(4, 10)})
            for j in range(12):
                j1 = (j + 1) % 12
                mb.f.append((fork[j], fork[j1], top + j1, top + j)); mb.fm.append("TROUSERS"); mb.fuv.append(None)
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
        zf = cr + 0.012                      # below: a leg (or the fork), facing away from its thigh axis
        tro = mb.build(c, orient=lambda p: ((lx if p.x > 0 else rx) if p.z < zf else 0.0,
                                            -T.centre(min(max(p.z, T.ss[0]), T.ss[-1]))[0] if p.z >= zf else 0.02,
                                            p.z))
        at = tro.data.attributes.new("legside", "INT", "POINT")      # read by own_side_legs, then removed
        at.data.foreach_set("value", [leg_side.get(i_, 0) for i_ in range(len(tro.data.vertices))])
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


COLLAR_SHAPES = ((1.425, 0.024, 0.032, 8.0, 15),      # soft_collar: zb base, zb rise to the back, top, open deg, n
                 (1.428, 0.028, 0.040, 9.0, 14))      # club_collar


def neck_column(lo, N):
    """KIT FIX 2026-12-01: inside the collars the neck skin is a column that fits inside the collar's
    top edge. The collars are 14 / 15-sided rings through points of the neck field; where the neck
    turns into the shoulder slope (about 120 deg from the front) the real skin bulges out between
    two ring points, and the head part (cut from the body at z > 1.398 inside an ellipse) also took
    in the start of the shoulder slope lower down: those faces stuck out through the collar as
    small skin-coloured and dark triangles (the reviewer's "specks"). Every head vertex below the
    collar top is pulled inside the collar's top polygon (2 mm clear of the cloth); just above the
    top edge the limit opens as a cone, so the visible neck keeps its shape."""
    c = np.array(N.centre(1.47), float)
    polys = []
    for z0, rise, top, open_deg, n in COLLAR_SHAPES:
        zt = lambda ph, z0=z0, rise=rise, top=top: z0 + rise * (0.5 - 0.5 * math.cos(ph)) + top
        pts = []
        for ph in np.linspace(math.radians(open_deg), math.radians(360 - open_deg), n):
            q = N.surf(zt(ph), ph, 0.002)
            pts.append((-q.y, q.x))                     # (e1, e2) components: e1 = front, e2 = his left
        polys.append((pts, zt))
    n_in = 0
    for v in lo.data.vertices:
        u = np.array((-v.co.y, v.co.x)) - c
        r = float(np.hypot(u[0], u[1]))
        if r < 1e-6 or v.co.z > 1.53:
            continue
        ph = math.atan2(u[1], u[0])
        lim = 1e9
        for pts, zt in polys:
            rr = ray_poly(pts, c, u / r)
            lim = min(lim, rr + 1.5 * max(0.0, v.co.z - (zt(ph) - 0.004)))
        if r > lim:
            k = lim / r
            v.co.x = c[1] + u[1] * k; v.co.y = -(c[0] + u[0] * k)
            n_in += 1
    lo.data.update()
    print("NECK column: vertices pulled inside the collar ring", n_in)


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
    neck_column(lo, garments.N)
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
        if name == "trousers":
            own_side_legs(ob)
        neck_fill_weights(ob)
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


def build_sit(arm, slow=1.2, cycles=2, reset=False):
    """Sit: UAL Sitting_Idle_Loop (40 frames) played twice, slowed x1.2 -> 96 frames = 4.0 s at
    24 fps; the last frame is frame 0 again (exact seam). The UAL keeps the feet still in this clip;
    the seat (pelvis) sits behind the origin. Also used by the boy kit (extras_kit_boy.py)."""
    a = bpy.data.actions.get("Sitting_Idle_Loop")
    if a is None:
        print("SIT: no Sitting_Idle_Loop (KEEP_CLIPS?)")
        return None
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    L = a.frame_range[1] - a.frame_range[0]
    total = int(round(cycles * L * slow))
    sit = new_action_like("Sit", arm)
    frames = []
    for f in range(0, total + 1):
        t = a.frame_range[0] + ((f / slow) % L if f < total else 0.0)
        frames.append((f, sample_action(a, arm, t)))
    write_pose_keys(arm, sit, frames)
    sit.use_frame_range = True
    sit.frame_start, sit.frame_end = 0, total
    sit.use_fake_user = True
    bpy.data.actions.remove(a)
    # write_pose_keys leaves the last Sit pose on the pose bones: reset=True puts them back to rest,
    # else every later step that evaluates the posed donor body (the sweeper's weight transfer) sees
    # him sitting (the man kit; the boy kit keeps the default, so its built GLB stays reproducible)
    if reset:
        for pb in arm.pose.bones:
            pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
        bpy.context.view_layer.update()
    print("SIT clip", total, "frames")
    return sit


def setup_tracks(arm, names=("Idle", "Sweep", "Talk", "IdleHandsBack", "Sit", "Shift", "Drive", "Walk")):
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


# =============================================================================================
# BATCH 2: outfits `derby` (X2), `cap` (X3), `motorist` (X9) on the same body and rig, and the
# clip `IdleHandsBack` (Idle with both arms keyed behind the back, hands clasped).
# Head + hands are NOT built here: the bake copies the sweeper's (shared skin_man block, same
# UVs and weights); suit sleeves cut the hand copy at |x| > HAND_CUT (forearm inside the sleeve).
# =============================================================================================
OUTFITS_B2 = ("derby", "cap", "motorist")
HAND_CUT = {"derby": 0.62, "motorist": 0.62}            # cap: rolled sleeves, full forearms


def named(ob, outfit, part, block=None):
    ob.name = ob.data.name = f"PART_{outfit}_{part}"
    ob["block"] = block or outfit
    ob["outfit"] = outfit
    return ob


def remap(ob, mp):
    """Change material slots by MATS name, e.g. {"TROUSERS": "SUIT_GREY"}."""
    idx = {MATS.index(a): MATS.index(b) for a, b in mp.items()}
    mi = [idx.get(p.material_index, p.material_index) for p in ob.data.polygons]
    ob.data.polygons.foreach_set("material_index", mi)
    ob.data.update()


def pf_of(p):
    """0 at the front .. pi at the back."""
    return abs(((p + math.pi) % TAU) - math.pi)


# ------------------------------------------------------------------ coats (sack coat, duster)
def coat_rows(J, zs, x_open, M, off_fn=None):
    rows = []
    phis = None
    for z in zs:
        xo = x_open(z)
        pl = solve_phi_for_x(J, z, xo, +1) if xo > 1e-4 else 0.0
        pr = solve_phi_for_x(J, z, xo, -1) if xo > 1e-4 else TAU
        if pr <= pl:
            pr += TAU
        phis = np.linspace(pl, pr, M)
        rows.append([J.surf(z, p, off_fn(z, p) if off_fn else 0.0) for p in phis])
    return rows, phis


def lapel(mb, J, side, x_open, b1, gorge, notch, mat, n=8):
    """Lapel lying on the coat front: inner edge = the roll line (front edge), outer edge with
    the notch; folded back over the coat (offsets as Pickell's)."""
    x0 = x_open(b1)
    inner = [(x0, b1)] + [(x_open(z), z) for z in np.linspace(b1 + 0.02, gorge, 6)]
    outer = [(x0, b1), (x0 + 0.035, b1 + 0.045), (x0 + 0.072, b1 + 0.11), (max(x0 + 0.08, 0.108), notch - 0.035),
             (max(x0 + 0.09, 0.118), notch), (max(x0 + 0.07, 0.096), notch + 0.036), (inner[-1][0] + 0.004, gorge)]
    I = resample(inner, n); O = resample(outer, n)
    rows = []
    for t, off in ((0.0, 0.0085), (0.5, 0.0075), (1.0, 0.0065), (1.0, 0.0015)):
        row = []
        for k in range(n):
            x, z = I[k] * (1 - t) + O[k] * t
            phi = solve_phi_for_x(J, z, max(x, 0.0005), side)
            row.append(J.surf(z, phi, off))
        rows.append(row)
    mb.grid(rows, mat)


def build_coat(G, name, J, zh, x_open, mat, lapel_b1, M=22, z_mid=None, buttons=(), pockets=True, off_fn=None):
    mb = MBX(name)
    zs = list(np.linspace(zh, 1.20, z_mid or 9)) + [1.26, 1.32, 1.37]
    rows, last_phis = coat_rows(J, zs, x_open, M, off_fn)
    neck_row = [G.neckline(p) for p in last_phis]
    mid = []
    for a_, b_ in zip(rows[-1], neck_row):
        q = a_.lerp(b_, 0.5); q.z += 0.010
        mid.append(q)
    rows += [mid, neck_row]
    cy = -J.centre(zh)[0]
    hem_in = []
    n0 = len(rows[0])
    for k, p in enumerate(rows[0]):
        d = Vector((p.x, p.y - cy, 0.0)).normalized()
        e = min(1.0, min(k, n0 - 1 - k) / 3.0)
        hem_in.append(p - d * 0.005 * e + Vector((0, 0, 0.012 * e)))
    mb.grid([hem_in] + rows, mat)
    for side in (1, -1):
        lapel(mb, J, side, x_open, lapel_b1, Z["gorge"], Z["notch"], mat)
    for z in buttons:
        p = J.surf(z, TAU - 0.05, 0.0015)
        nrm = (p - Vector((0.0, -J.centre(z)[0], z))).normalized()
        mb.disc(p, nrm, 0.0095, "BUTTON", n=6, depth=0.003)
    if pockets:
        for side in (1, -1):
            z0 = 0.885
            phis_p = [(p * side) % TAU for p in np.linspace(math.radians(42), math.radians(74), 4)]
            mb.grid([[J.surf(z0, p, 0.0055) for p in phis_p], [J.surf(z0 + 0.052, p, 0.0035) for p in phis_p]], mat)
    return mb.build(bpy.data.collections[COLL], orient=G.ref_torso())


def build_coat_collar(G, J, mat, name="collar", n=14, coat=None):
    """Pickell's coat collar (low poly); the fall is laid onto the built coat (nearest point +
    7.5 mm) so it follows the real shoulder slope of any coat cut."""
    from mathutils.bvhtree import BVHTree
    cb = BVHTree.FromPolygons([v.co for v in coat.data.vertices], [tuple(p.vertices) for p in coat.data.polygons]) if coat else None
    mb = MBX(name)
    zb = lambda p: 1.428 + 0.028 * (0.5 - 0.5 * math.cos(p))
    phis = np.linspace(math.radians(50), math.radians(310), n)
    r0 = [G.neckline(p, 0.001) for p in phis]
    r1 = [G.N.surf(zb(p) + 0.027, p, 0.0245) for p in phis]
    r2 = [G.N.surf(zb(p) + 0.029, p, 0.0315) for p in phis]
    r3 = []
    for p in phis:
        drop = 0.034 + 0.012 * max(0.0, 1 - pf_of(p) / math.radians(80))
        # on the coat's shoulder bridge (row 1.37 -> neckline, as build_coat lofts it)
        A = J.surf(1.37, p); Bn = G.neckline(p)
        z = G.zneck(p) - drop
        t = min(1.0, max(0.0, (z - A.z) / max(Bn.z - A.z, 1e-4)))
        q = A.lerp(Bn, t); q.z += 0.020 * t * (1 - t)
        out = Vector((q.x, q.y + G.N.centre(1.45)[0], 0.0))
        out = out.normalized() if out.length > 1e-6 else Vector((0, -1, 0))
        r3.append(q + (out + Vector((0, 0, 0.6))).normalized() * 0.0075)
    mb.grid([r0, r1, r2, r3], mat)
    return mb.build(bpy.data.collections[COLL], orient=lambda p: (0.0, -G.N.centre(1.45)[0], p.z - 0.12))


def build_full_sleeves(G, mat, ease_add=0.0, K=10, name="sleeves"):
    """Pickell's coat sleeve, low poly, + a 1 cm starched shirt cuff (separate part)."""
    mb = MBX(name); cmb = MBX("cuffs")
    B = G.B; co = B.co
    for side, sg in (("l", 1), ("r", -1)):
        sh = G.bones[f"upperarm_{side}"][0]
        wr = G.bones[f"hand_{side}"][0]
        w = B.ws([f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}"])
        m = (w >= 0.5) & (co[:, 0] * sg > abs(sh.x) - 0.04) & (co[:, 0] * sg < abs(wr.x) + 0.005)
        m &= np.hypot(co[:, 1] - sh.y, co[:, 2] - sh.z) < 0.075
        F = Field(co[m], o=tuple(sh), a=(sg, 0, 0), e1=(0, 0, 1), e2=(0, -sg, 0),
                  s0=-0.04, s1=abs(wr.x - sh.x) + 0.005, ds=0.015, half=0.01, K=48)
        s_end = abs(wr.x - sh.x) - 0.012
        ss = [-0.045, 0.0, 0.06, 0.13, 0.20, 0.25, 0.30, 0.37, 0.44, s_end]
        phis = np.linspace(0, TAU, K, endpoint=False)

        def rad(s, p):
            r_min = lin([(-0.045, 0.057), (0.03, 0.060), (0.2, 0.058), (s_end, 0.051)], s) + ease_add
            ease = lin([(-0.045, 0.013), (0.1, 0.018), (s_end, 0.014)], s) + ease_add
            r = max(F.radius(s, p) + ease, r_min)
            return r * lin([(-0.045, 0.5), (-0.01, 0.82), (0.02, 1.0)], s)
        mb.grid([[F.point(s, p, rad(s, p)) for p in phis] for s in ss], mat, closed=True)
        cr = [[F.point(s, p, F.radius(s, p) + dr) for p in phis]
              for s, dr in ((s_end - 0.03, 0.0062), (s_end + 0.0115, 0.0055))]
        cmb.grid(cr, "SHIRT", closed=True)
    c = bpy.data.collections[COLL]
    return (mb.build(c, orient=lambda p: (p.x, 0.063, 1.355)), cmb.build(c, orient=lambda p: (p.x, 0.063, 1.355)))


def build_rolled_sleeves(G, mat):
    """The sweeper's rolled shirt sleeve without the sleeve garters."""
    mb = MBX("sleeves")
    B = G.B; co = B.co
    for side, sg in (("l", 1), ("r", -1)):
        sh = G.bones[f"upperarm_{side}"][0]
        el = G.bones[f"lowerarm_{side}"][0]
        L = abs(el.x - sh.x)
        w = B.ws([f"upperarm_{side}", f"lowerarm_{side}"])
        m = (w >= 0.5) & (co[:, 0] * sg > abs(sh.x) - 0.04) & (co[:, 0] * sg < abs(el.x) + 0.07)
        m &= np.hypot(co[:, 1] - sh.y, co[:, 2] - sh.z) < 0.075
        F = Field(co[m], o=tuple(sh), a=(sg, 0, 0), e1=(0, 0, 1), e2=(0, -sg, 0),
                  s0=-0.04, s1=L + 0.06, ds=0.015, half=0.01, K=40)
        phis = np.linspace(0, TAU, 10, endpoint=False)
        sr = L - 0.030

        def rad(s, p, ease):
            r_min = lin([(-0.045, 0.052), (0.05, 0.054), (0.2, 0.050), (L, 0.046)], s)
            r = max(F.radius(s, p) + ease, r_min)
            return r * lin([(-0.045, 0.55), (-0.01, 0.84), (0.02, 1.0)], s)
        spec = [(-0.045, 0.012), (-0.005, 0.015), (0.045, 0.016), (0.11, 0.016), (0.17, 0.016),
                (sr - 0.022, 0.016), (sr - 0.008, 0.024), (sr + 0.010, 0.026), (sr + 0.026, 0.020),
                (sr + 0.031, 0.007)]
        mb.grid([[F.point(s, p, rad(s, p, e)) for p in phis] for s, e in spec], mat, closed=True)
    return mb.build(bpy.data.collections[COLL], orient=lambda p: (p.x, 0.062, 1.355))


# ------------------------------------------------------------------ waistcoat / shirt / collar / ties
def wc_panels(mb, G, mat, x_open_fn, zs, cols=5, p1_deg=105):
    W = G.W
    for side in (1, -1):
        rows = []
        for zi, z in enumerate(zs):
            p0 = solve_phi_for_x(W, z, max(x_open_fn(z), 0.0004), side)
            p1 = (math.radians(p1_deg) * side) % TAU
            if side < 0 and p1 > p0:
                p1 -= TAU
            if side > 0 and p1 < p0:
                p1 += TAU
            row = []
            for k in range(cols):
                u = k / (cols - 1)
                p = p0 + (p1 - p0) * u
                zz = z
                if zi == 0:      # waistcoat points: notch at the front edge, point, rising to the side
                    zz = z + (0.022 * (1.0 - u / 0.25) if u < 0.25 else 0.05 * ((u - 0.25) / 0.75) ** 0.9)
                zz = min(zz, lin([(0.0, 1.44), (0.6, 1.43), (1.0, 1.385), (1.85, 1.35)], pf_of(p)))
                row.append(W.surf(zz, p % TAU))
            rows.append(row)
        mb.grid(rows, mat)


# KIT FIX 2026-12-01 (collars; "a hole in the neck of a boy"). Seen from behind and from above
# (an adult looks down on a boy's collar) the shirt collars showed three faults:
#   1. a see-through band at the back between the collar and the waistcoat / shirt neckline (the
#      stand ended 2 cm above the neckline): the stand's lowest row now TUCKS INTO the neckline
#      (collar_tuck: 1 cm below it, inside it) from the sides round the back;
#   2. a dark slot between the stand and the fall (the fall started 3.5 mm outside the stand):
#      the fall now starts ON the stand's top edge;
#   3. the open gap between the neck and the collar: closed by a LID a few mm below the top edge,
#      from the stand in to well inside the neck; its inner ring (attribute "lidin") is skinned to
#      the neck (neck_fill_weights), so the lid bridges the gap when the head bends (Kneel, Crouch).
COLLAR_LID = 0.022           # how far inside the neck surface the lid's inner ring sits


def collar_tuck(G, zb, p, dz, tuck_from):
    """Height of the stand's lowest row: `zb - dz` at the throat (as before), blending to 1 cm
    below the garment neckline (GarmentsX.zneck_v) from `tuck_from` (rad from the front) on."""
    k = smooth01((pf_of(p) - tuck_from) / math.radians(50))
    return (1 - k) * (zb(p) - dz) + k * min(zb(p) - dz, G.zneck_v(p) - 0.010)


def collar_lid(mb, G, mat, zb, phis, dz, top):
    """`top` = the stand's top row; the lid's outer ring hangs straight below it."""
    N = G.N
    b = mb.grid([[Vector((t.x, t.y, zb(p) + dz)) for t, p in zip(top, phis)],
                 [N.surf(zb(p) + dz - 0.006, p, -COLLAR_LID) for p in phis]], mat)
    n = len(phis)
    mb.lid = set(getattr(mb, "lid", ())) | set(range(b + n, b + 2 * n))


def fall_row(G, zb, row, top_dz, lo, hi):
    """Evens out one row of the collar's fall. The rows are points of the neck field + an offset;
    where the neck turns into the shoulder slope the field's radius jumps between two neighbouring
    points, which folded the fall into a sharp crease there (a dark slit from the side). Each
    point keeps its direction and height, but its distance beyond the stand's top edge is kept
    between `lo` and `hi` and smoothed along the row."""
    N = G.N
    c = N.centre(1.47)
    pol = []
    for q in row:
        u1 = -q.y - c[0]; u2 = q.x - c[1]
        ph = math.atan2(u2, u1)
        t = N.surf(zb(ph) + top_dz, ph, 0.004)
        pol.append((ph, math.hypot(u1, u2) - math.hypot(-t.y - c[0], t.x - c[1]), math.hypot(-t.y - c[0], t.x - c[1])))
    d = [min(hi, max(lo, x[1])) for x in pol]
    for _ in range(2):
        d = [d[0]] + [0.25 * d[i - 1] + 0.5 * d[i] + 0.25 * d[i + 1] for i in range(1, len(d) - 1)] + [d[-1]]
    out = []
    for q, (ph, _d, rt), dd in zip(row, pol, d):
        r = rt + dd
        out.append(Vector((c[1] + r * math.sin(ph), -(c[0] + r * math.cos(ph)), q.z)))
    return out


def stand_mid(G, zb, phis, top, dz):
    """The stand's middle row. At the throat it hugs the neck (+ 4 mm) as before. Round the back
    the neck widens downward into the shoulder slope and the stand used to follow it, lying almost
    in the plane of the fall above it: the two crossed each other in places, which baked a small
    dark V into the fall (the reviewer's "V-notch"). There the row now hangs straight below the top
    row (the neck skin inside is a column: neck_column), well clear of the fall."""
    N = G.N
    c = N.centre(1.47)
    rad = lambda q: math.hypot(-q.y - c[0], q.x - c[1])
    row = []
    for t, p in zip(top, phis):
        q = N.surf(zb(p) + dz, p, 0.004)
        row.append(Vector((t.x, t.y, q.z)) if rad(q) > rad(t) else q)
    return row


def club_collar(mb, G, mat, n=14, tuck_from=0.0):
    N = G.N
    zb = lambda p: 1.428 + 0.028 * (0.5 - 0.5 * math.cos(p))
    phis = np.linspace(math.radians(9), math.radians(351), n)
    top = [N.surf(zb(p) + 0.04, p, 0.004) for p in phis]
    mb.grid([[N.surf(collar_tuck(G, zb, p, 0.016, tuck_from), p, 0.0065 - 0.002 * smooth01((pf_of(p) - tuck_from) / 0.9))
              for p in phis], stand_mid(G, zb, phis, top, 0.0), top], mat)
    collar_lid(mb, G, mat, zb, phis, 0.033, top)
    fall = [list(top)]
    for t, dz, dr in ((0.5, 0.022, 0.0128), (1.0, -0.006, 0.0160)):
        p0 = math.radians(11 + 16 * t ** 1.4)
        row = []
        for u in np.linspace(0.0, 1.0, n):
            p = p0 + (TAU - 2 * p0) * u
            corner = max(0.0, 1 - (pf_of(p) - p0) / math.radians(14)) if t > 0.9 else 0.0
            row.append(N.surf(zb(p) + dz + 0.010 * corner ** 1.5, p, dr))
        fall.append(fall_row(G, zb, row, 0.04, 0.005 if t < 0.9 else 0.010, 0.016 if t < 0.9 else 0.030))
    mb.grid(fall, mat)


def soft_collar(mb, G, mat, n=15, tuck_from=0.0):
    """The sweeper's soft turn-down collar (all shirt outfits of the man and boy kits)."""
    N = G.N
    zb = lambda p: 1.425 + 0.024 * (0.5 - 0.5 * math.cos(p))
    phis = np.linspace(math.radians(8), math.radians(352), n)
    top = [N.surf(zb(p) + 0.032, p, 0.0040) for p in phis]
    mb.grid([[N.surf(collar_tuck(G, zb, p, 0.014, tuck_from), p, 0.0062 - 0.002 * smooth01((pf_of(p) - tuck_from) / 0.9))
              for p in phis], stand_mid(G, zb, phis, top, 0.002), top], mat)
    collar_lid(mb, G, mat, zb, phis, 0.026, top)
    p0 = math.radians(28)
    mb.grid([list(top), fall_row(G, zb, [N.surf(zb(p0 + (TAU - 2 * p0) * u) - 0.004, p0 + (TAU - 2 * p0) * u, 0.0150)
                                         for u in np.linspace(0.0, 1.0, n)], 0.032, 0.010, 0.030)], mat)


def neck_fill_weights(ob):
    """The collar lid's inner ring follows the neck (100 % neck_01), whatever the collar does."""
    at = ob.data.attributes.get("lidin")
    if at is None:
        return
    vals = [d.value for d in at.data]
    g = ob.vertex_groups.get("neck_01") or ob.vertex_groups.new(name="neck_01")
    idx = [i for i, v in enumerate(vals) if v > 0.5]
    for vg in ob.vertex_groups:
        if vg != g:
            vg.remove(idx)
    g.add(idx, 1.0, "REPLACE")
    ob.data.attributes.remove(ob.data.attributes["lidin"])
    print("COLLAR lid", ob.name, len(idx), "inner vertices on neck_01")


def shirt_panel(mb, G, mat, z0, z1=1.435, n_rows=4, half=0.62, cols=5):
    S = G.S
    rows = [[S.surf(min(z, z1 - 0.03 * abs(p) / half), p % TAU) for p in np.linspace(-half, half, cols)]
            for z in np.linspace(z0, z1, n_rows)]
    mb.grid(rows, mat)


def four_in_hand(mb, G, mat, z_bottom):
    N, S = G.N, G.S
    fz = 1.43
    kc = N.surf(fz + 0.014, 0.0, 0.0175)
    w0, w1 = 0.0165, 0.0105
    knot = [kc + Vector((-w0, 0.002, 0.017)), kc + Vector((w0, 0.002, 0.017)),
            kc + Vector((w1, -0.003, -0.016)), kc + Vector((-w1, -0.003, -0.016))]
    back = [p + Vector((0, 0.016, 0)) for p in knot]
    mb.poly(list(reversed(knot)), mat)
    for i in range(4):
        j = (i + 1) % 4
        mb.poly([knot[i], knot[j], back[j], back[i]], mat)
    blade = []
    for z, w in ((fz - 0.004, 0.010), (1.33, 0.024), (z_bottom, 0.029)):
        phw = w / 0.11
        blade.append([S.surf(z, -phw % TAU, 0.0018), S.surf(z, 0.0, 0.0028), S.surf(z, phw, 0.0018)])
    mb.grid(blade, mat)


def bow_tie(mb, G, mat):
    """Black bow tie (batwing) on the collar front: knot block + two lofted wings."""
    N = G.N
    fz = 1.442
    kc = N.surf(fz, 0.0, 0.0185)
    kw, kh, kd = 0.0065, 0.0075, 0.007
    f = [kc + Vector((sx * kw, -0.001, sz * kh)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    b = [p + Vector((0, kd, 0)) for p in f]
    mb.poly(f, mat)
    for i in range(4):
        j = (i + 1) % 4
        mb.poly([f[j], f[i], b[i], b[j]], mat)
    for sg in (1, -1):
        rows = []
        for u in np.linspace(0.0, 1.0, 4):
            x = sg * (kw * 0.8 + 0.040 * u)
            h = 0.0055 + 0.0105 * math.sin(math.pi * min(1.0, u * 1.25)) ** 0.7
            h = max(h, 0.0095) if u > 0.9 else h
            yb = N.surf(fz, (x / 0.055) % TAU, 0.0175).y
            row = [Vector((x, yb - 0.0015, fz + h)), Vector((x, yb - 0.0045 - 0.002 * math.sin(math.pi * u), fz)),
                   Vector((x, yb - 0.0015, fz - h))]
            rows.append(row)
        mb.grid(rows, mat)


def own_side_legs(ob):
    """KIT FIX 2026-12-01: a trouser-leg vertex (attribute "legside" from build_legs) never follows
    the OTHER leg's bones. The weights are copied from the body by nearest surface, and for the
    inner-thigh vertices near the mid line that is sometimes the other thigh: those vertices
    stayed behind with the other leg and hung between the thighs as a jagged wedge. Their
    other-side weight is given to the same bone of their own side. Call after finish_weights."""
    at = ob.data.attributes.get("legside")
    if at is None:
        return 0
    side = [d.value for d in at.data]
    names = {g.index: g.name for g in ob.vertex_groups}
    n = 0
    for v in ob.data.vertices:
        sg = side[v.index]
        if sg == 0:
            continue
        bad, good = ("_r", "_l") if sg > 0 else ("_l", "_r")
        for gi, w in [(ge.group, ge.weight) for ge in v.groups]:      # copied: the loop edits v.groups
            nm = names[gi]
            if nm.endswith(bad) and w > 0.0:
                tgt = ob.vertex_groups.get(nm[:-2] + good) or ob.vertex_groups.new(name=nm[:-2] + good)
                names[tgt.index] = tgt.name
                ob.vertex_groups[nm].remove([v.index])
                tgt.add([v.index], w, "ADD")
                n += 1
    ob.data.attributes.remove(ob.data.attributes["legside"])
    print("LEGS", ob.name, "other-leg weights moved to the own side:", n)
    return n


def close_crotch(tro, crotch):
    """(No-op since the kit fix of 2026-12-01: build_legs makes the fork itself.) Was: a shallow
    cone from the hip tube's bottom ring down to the crotch."""
    return
    me = tro.data
    ring = list(range(20))
    c = Vector(np.mean([me.vertices[i].co[:] for i in ring], 0))
    bm_ = bmesh.new(); bm_.from_mesh(me)
    bm_.verts.ensure_lookup_table(); bm_.faces.ensure_lookup_table()
    rv = [bm_.verts[i] for i in ring]
    mi = bm_.faces[0].material_index
    cv = bm_.verts.new(Vector((c.x, c.y + 0.004, crotch - 0.004)))
    ng = bm_.faces.layers.bool.get("nogrid")
    new = []
    for j in range(20):
        f = bm_.faces.new((rv[(j + 1) % 20], rv[j], cv))
        f.material_index = mi; f.smooth = True
        if ng is not None:
            f[ng] = True
        new.append(f)
    bm_.normal_update()
    if sum(f.normal.z for f in new) > 0:                 # the cone faces down / out
        bmesh.ops.reverse_faces(bm_, faces=new)
    bm_.to_mesh(me); bm_.free()
    me.update()


def seat_flare(tro, G):
    """No coat over his hips (X3): widen the two lowest rings of the hip tube (build_legs: 4 rings
    x 20, first in the mesh) so it laps over the tops of the leg tubes instead of leaving a step.
    (No-op since the kit fix of 2026-12-01: the legs hang from the hip tube, there is no step.)"""
    return
    me = tro.data
    zs = np.linspace(G.crotch + 0.048, ZX["tr_top"], 4)
    phis = np.linspace(0, TAU, 20, endpoint=False)
    for j, p in enumerate(phis):
        me.vertices[j].co = G.T.surf(G.crotch + 0.040, p, 0.020)
        me.vertices[20 + j].co = G.T.surf(zs[1], p, 0.013)
    me.update()


# ------------------------------------------------------------------ hats
def head_radii(objs, axis_y, band_fn, K, ease):
    """Outermost hair / skin round a vertical axis at and just above the band (Williamson's)."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(o, dg) for o in objs]
    phis = np.linspace(0, TAU, K, endpoint=False)
    rr = []
    for p in phis:
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        best = 0.0
        for dz, k_ in ((-0.004, 1.0), (0.0, 1.0), (0.012, 1.0), (0.025, 0.99), (0.045, 0.97)):
            o = Vector((0.0, axis_y, band_fn(p) + dz))
            for t in trees:
                h = t.ray_cast(o + d * 0.25, -d, 0.25)
                if h[0] is not None:
                    best = max(best, (h[0] - o).length * k_)
        rr.append(best + ease)
    rr = np.array(rr)
    for _ in range(2):
        rr = np.maximum(rr, 0.25 * np.roll(rr, 1) + 0.5 * rr + 0.25 * np.roll(rr, -1))
    return phis, rr


DERBY = dict(z_band=1.650, tip=0.008, axis_y=-0.016, ease=0.0045, K=14)


def derby_band(p):
    return DERBY["z_band"] + DERBY["tip"] * (0.5 - 0.5 * math.cos(p))


def build_derby_hat(objs):
    """Black felt derby (bowler): rounded crown on a straight band, black grosgrain band, narrow
    brim curled up at the sides with a rolled edge. Rigid on Head."""
    ax_y = DERBY["axis_y"]
    phis, rr = head_radii(objs, ax_y, derby_band, DERBY["K"], DERBY["ease"])
    K = len(phis)
    mb = MBX("hat")

    def P(k, dr, dz):
        p = phis[k]
        return Vector((0.0, ax_y, derby_band(p) + dz)) + Vector((math.sin(p), -math.cos(p), 0.0)) * (rr[k] + dr)

    prof = [(0.0, -0.001), (0.0016, 0.024), (0.0008, 0.026), (0.004, 0.068), (-0.010, 0.100), (-0.036, 0.117)]
    rows = [[P(k, dr, dz) for k in range(K)] for dr, dz in prof]
    b0 = mb.grid_m(rows, ["HATBAND", "HATBAND", "FELT", "FELT", "FELT"], closed=True)
    top = Vector((0.0, ax_y, DERBY["z_band"] + DERBY["tip"] * 0.5 + 0.122))
    mb.fan(list(range(b0 + 5 * K, b0 + 6 * K)), top, "FELT")
    W = lambda p: 0.037 + 0.010 * math.cos(p) ** 2
    curl = lambda p: 0.016 * math.sin(p) ** 2 - 0.003 * math.cos(p) ** 2
    brim = [[P(k, 0.0, 0.0) for k in range(K)],
            [P(k, W(phis[k]), curl(phis[k])) for k in range(K)],
            [P(k, W(phis[k]) - 0.003, curl(phis[k]) - 0.006) for k in range(K)],
            [P(k, 0.0, -0.005) for k in range(K)]]
    mb.grid(brim, "FELT", closed=True)

    def orient(c_):
        p = math.atan2(c_.x, -(c_.y - ax_y))
        k = int(round((p % TAU) / TAU * K)) % K
        rel = math.hypot(c_.x, c_.y - ax_y) - rr[k]
        if rel > 0.004 and c_.z < derby_band(p) + 0.02:
            u = min(1.0, rel / W(p))
            d = Vector((math.sin(p), -math.cos(p), 0.0))
            return tuple(Vector((0.0, ax_y, derby_band(p) + curl(p) * u - 0.0028)) + d * (rr[k] + rel - 0.004))
        return (0.0, ax_y, min(c_.z, derby_band(p) + 0.06))
    ob = mb.build(bpy.data.collections[COLL], orient=orient)
    print("DERBY radius", round(float(rr.min()), 4), round(float(rr.max()), 4), "tris", tri_count(ob))
    return ob


FLAT = dict(z_band=1.646, tip=0.012, axis_y=-0.014, ease=0.0045, K=14)


def flat_band(p):
    return FLAT["z_band"] + FLAT["tip"] * (0.5 - 0.5 * math.cos(p))


def build_flat_cap(objs, mat, goggles=False):
    """Flat cap: band, a flat top panel pulled forward and down over a short stiff peak.
    goggles: driving goggles pushed up on the crown front (leather cups, glass, strap)."""
    ax_y = FLAT["axis_y"]
    phis, rr = head_radii(objs, ax_y, flat_band, FLAT["K"], FLAT["ease"])
    K = len(phis)
    mb = MBX("hat")

    def P(k, dr, dz, fwd=0.0):
        p = phis[k]
        return (Vector((0.0, ax_y - fwd, flat_band(p) + dz))
                + Vector((math.sin(p), -math.cos(p), 0.0)) * (rr[k] + dr))
    r0 = [P(k, 0.0, -0.001) for k in range(K)]
    r1 = [P(k, 0.0012, 0.018) for k in range(K)]
    r2, r3 = [], []
    for k in range(K):
        fr = (0.5 + 0.5 * math.cos(phis[k])) ** 1.5           # 1 front .. 0 back
        # low crown: hardly wider than the head at the back and sides, the top panel pulled
        # forward and down over the peak at the front
        r2.append(P(k, 0.005 + 0.030 * fr, 0.034 - 0.012 * fr, fwd=0.014 * fr))
        q = P(k, 0.0, 0.0)
        d = Vector((math.sin(phis[k]), -math.cos(phis[k]), 0.0))
        r3.append(Vector((0.0, ax_y - 0.016 * fr, 1.722 - 0.012 * fr)) + d * (0.78 * rr[k] + 0.022 * fr))
    b0 = mb.grid([r0, r1, r2, r3], mat, closed=True)
    top = Vector((0.0, ax_y - 0.012, 1.734))
    mb.fan(list(range(b0 + 3 * K, b0 + 4 * K)), top, mat)
    # peak: short, stiff, angled down
    pk = np.linspace(math.radians(-72), math.radians(72), 7)

    def pkp(p, out, dz):
        d = Vector((math.sin(p), -math.cos(p), 0.0))
        k = int(round((p % TAU) / TAU * K)) % K
        L = 0.050 * max(0.0, math.cos(p)) ** 0.7
        return Vector((0.0, ax_y, flat_band(p) + dz - 0.22 * L * out)) + d * (rr[k] + 0.002 + L * out)
    mb.grid([[pkp(p, 0.0, 0.001) for p in pk], [pkp(p, 1.0, 0.001) for p in pk],
             [pkp(p, 1.0, -0.003) for p in pk], [pkp(p, 0.0, -0.004) for p in pk]], mat)
    if goggles:
        for sg in (1, -1):
            p = sg * 0.45
            k = int(round((p % TAU) / TAU * K)) % K
            ctr = 0.45 * r1[k] + 0.55 * r2[k]
            d = Vector((math.sin(p), -math.cos(p), 0.0))
            nrm = (d + Vector((0, 0, 0.9))).normalized()
            t1 = nrm.cross(Vector((0, 0, 1))).normalized(); t2 = nrm.cross(t1)
            ring = [ctr + 0.019 * (math.cos(TAU * j / 6) * t1 + math.sin(TAU * j / 6) * t2) for j in range(6)]
            ring2 = [q + nrm * 0.012 for q in ring]
            g0 = mb.grid([ring, ring2], "LEATHER", closed=True)
            mb.fan(list(range(g0 + 6, g0 + 12)), ctr + nrm * 0.0135, "GLASS")
        # strap round the band, from cup to cup behind the head
        sp = np.linspace(0.62, TAU - 0.62, 9)
        rows = []
        for dz in (0.004, 0.017):
            row = []
            for p in sp:
                k = int(round((p % TAU) / TAU * K)) % K
                kk = (k + 1) % K
                t = ((p % TAU) / TAU * K) - int((p % TAU) / TAU * K)
                r = rr[k] * (1 - t) + rr[kk] * t + 0.0030
                row.append(Vector((0.0, ax_y, flat_band(p) + dz)) + Vector((math.sin(p), -math.cos(p), 0)) * r)
            rows.append(row)
        mb.grid(rows, "LEATHER")

    def orient(c_):
        p = math.atan2(c_.x, -(c_.y - ax_y))
        return (0.0, ax_y - 0.01, min(c_.z, flat_band(p) + 0.03) - (0.01 if c_.z < flat_band(p) + 0.003 else 0.0))
    ob = mb.build(bpy.data.collections[COLL], orient=orient)
    print("FLAT CAP radius", round(float(rr.min()), 4), round(float(rr.max()), 4), "tris", tri_count(ob))
    return ob


def trimmed_hair(src_hair, outfit, band_fn, mat, keep_above=0.010):
    """Copy of the sweeper's (weighted) hair with the part inside the hat crown removed."""
    ob = src_hair.copy(); ob.data = src_hair.data.copy()
    bpy.data.collections[COLL].objects.link(ob)
    bm_ = bmesh.new(); bm_.from_mesh(ob.data)
    kill = [f for f in bm_.faces
            if all(v.co.z > band_fn(math.atan2(v.co.x, -(v.co.y - FLAT["axis_y"]))) + keep_above for v in f.verts)]
    bmesh.ops.delete(bm_, geom=kill, context="FACES")
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context="VERTS")
    bm_.to_mesh(ob.data); bm_.free()
    ob.data.polygons.foreach_set("material_index", [MATS.index(mat)] * len(ob.data.polygons))
    named(ob, outfit, "hair")
    return ob


MOUST_X = dict(half_w=0.029, T=0.0011)


def build_moustache_decal(head):
    """Grey clipped moustache 'painted' as a 1 mm decal over the upper lip of the shared head
    (the face texture is shared by every man, so the paint lives in the outfit block)."""
    from mathutils.bvhtree import BVHTree
    tr = BVHTree.FromObject(head, bpy.context.evaluated_depsgraph_get())
    top = lambda ax: lin([(0.0, 1.5565), (0.012, 1.5555), (0.020, 1.551), (0.025, 1.544), (0.029, 1.534)], ax)
    bot = lambda ax: lin([(0.0, 1.5285), (0.012, 1.528), (0.022, 1.5262), (0.026, 1.524), (0.029, 1.522)], ax)
    hw = MOUST_X["half_w"]
    xs = [hw * math.sin(0.5 * math.pi * (-1 + 2 * k / 8)) for k in range(9)]
    rows = []
    for v in (0.0, 0.45, 1.0):
        row = []
        for x in xs:
            ax = abs(x)
            z = bot(ax) + (top(ax) - bot(ax)) * v
            h = tr.ray_cast(Vector((x, -0.30, z)), Vector((0, 1, 0)), 0.4)
            p, n = (h[0], h[1]) if h[0] is not None else (Vector((x, -0.11, z)), Vector((0, -1, 0)))
            n = (n + Vector((0, -0.6, 0))).normalized()
            row.append(p + n * (0.0005 + MOUST_X["T"] * (1 - (ax / hw) ** 2) * (1.0 if v < 0.9 else 0.4)))
        rows.append(row)
    mb = MBX("moust")
    mb.grid(rows, "MOUST")
    return mb.build(bpy.data.collections[COLL], orient=lambda q: (q.x, -0.06, q.z))


# ------------------------------------------------------------------ outfit builders
def build_derby(G, src_hair, head):
    """X2: dark brown three-piece suit, white club collar, black bow tie, black derby, grey
    moustache (decal), black boots."""
    o = "derby"
    parts = {}
    parts["jacket"] = named(build_coat(G, "jacket", G.J, G.crotch - 0.035, G.x_open, "SUIT_BROWN", Z["jk_b1"],
                                       buttons=(Z["jk_b1"], Z["jk_b2"]), pockets=False), o, "jacket")
    parts["collar"] = named(build_coat_collar(G, G.J, "SUIT_BROWN", coat=parts["jacket"]), o, "collar")
    sl, cf = build_full_sleeves(G, "SUIT_BROWN")
    parts["sleeves"] = named(sl, o, "sleeves"); parts["cuffs"] = named(cf, o, "cuffs")
    mb = MBX("front")
    xo = lambda z: lin([(Z["wc_v"], 0.0), (1.36, 0.042), (1.44, 0.066)], z) if z > Z["wc_v"] else 0.0
    wc_panels(mb, G, "SUIT_BROWN", xo, [Z["wc_bot"], 1.02, 1.11, 1.20, Z["wc_v"], 1.36, 1.44])
    shirt_panel(mb, G, "SHIRT", Z["wc_v"] - 0.03)
    club_collar(mb, G, "SHIRT")
    bow_tie(mb, G, "BOWTIE")
    parts["front"] = named(mb.build(bpy.data.collections[COLL], orient=G.ref_torso(0.02)), o, "front")
    tro, sho = G.build_legs(bpy.data.collections[COLL])
    close_crotch(tro, G.crotch)
    remap(tro, {"TROUSERS": "SUIT_BROWN"})
    parts["trousers"] = named(tro, o, "trousers"); parts["shoes"] = named(sho, o, "shoes")
    parts["hat"] = named(build_derby_hat([src_hair, head]), o, "hat")
    parts["hair"] = trimmed_hair(src_hair, o, derby_band, "HAIR_GREY")
    parts["moust"] = named(build_moustache_decal(head), o, "moust")
    return parts


def build_cap(G, src_hair, head):
    """X3: faded blue chambray shirt-sleeves (rolled), unbuttoned dark waistcoat, braces, dark
    trousers, grey tweed flat cap, brown boots."""
    o = "cap"
    parts = {}
    W, N = G.W, G.N
    mb = MBX("vest")
    xo = lambda z: lin([(ZX["wc_bot"], 0.062), (1.10, 0.050), (1.25, 0.050), (1.36, 0.064), (1.44, 0.076)], z)
    zs = [ZX["wc_bot"], 0.975, 1.03, 1.09, 1.15, 1.21, 1.27, 1.33, 1.37]
    M = 22
    rows = []
    for zi, z in enumerate(zs):
        pl = solve_phi_for_x(W, z, xo(z), +1)
        pr = solve_phi_for_x(W, z, xo(z), -1)
        if pr <= pl:
            pr += TAU
        row = []
        for k, p in enumerate(np.linspace(pl, pr, M)):
            zz = z
            if zi == 0:
                u = min(k, M - 1 - k) / (M - 1)
                zz = z - 0.030 * max(0.0, 1 - u / 0.10) + 0.012 * smooth01((u - 0.05) / 0.25)
            row.append(W.surf(zz, p % TAU, 0.004 if zi == 0 else 0.002))       # hangs open, a little loose
        rows.append(row)
    last_phis = np.linspace(pl, pr, M)
    neck_row = [N.surf(G.zneck_v(p), p % TAU, 0.0095) for p in last_phis]
    mid = []
    for a_, b_ in zip(rows[-1], neck_row):
        q = a_.lerp(b_, 0.45); q.z += 0.006
        mid.append(q)
    rows += [mid, neck_row]
    mb.grid(rows, "WC_DARK")
    parts["vest"] = named(mb.build(bpy.data.collections[COLL], orient=G.ref_torso()), o, "vest")
    mb = MBX("front")
    shirt_panel(mb, G, "CHAMBRAY", 1.00, 1.425, n_rows=6, half=1.00, cols=5)    # kit fix 2026-12-01: was 0.70 (a see-through wedge beside the collar under the open waistcoat)
    soft_collar(mb, G, "CHAMBRAY")
    # braces: two dark straps from the waistband up under the waistcoat shoulders
    S = G.S
    for sg in (1, -1):
        rows = []
        for z in (1.02, 1.12, 1.22, 1.32, 1.39):
            xc = lin([(1.02, 0.056), (1.39, 0.070)], z)
            row = []
            for dx in (-0.011, 0.011):
                p = solve_phi_for_x(S, z, xc + dx, sg)
                row.append(S.surf(z, p, 0.0035))
            rows.append(row if sg > 0 else row[::-1])
        mb.grid(rows, "BRACES")
    parts["front"] = named(mb.build(bpy.data.collections[COLL], orient=G.ref_torso(0.02)), o, "front")
    parts["sleeves"] = named(build_rolled_sleeves(G, "CHAMBRAY"), o, "sleeves")
    tro, sho = G.build_legs(bpy.data.collections[COLL])
    seat_flare(tro, G)
    close_crotch(tro, G.crotch)
    remap(sho, {"SHOE": "BOOT_BROWN"})
    parts["trousers"] = named(tro, o, "trousers"); parts["shoes"] = named(sho, o, "shoes")
    parts["hat"] = named(build_flat_cap([src_hair, head], "TWEED"), o, "hat")
    parts["hair"] = trimmed_hair(src_hair, o, flat_band, "HAIR")
    return parts


def build_motorist(G, src_hair, head):
    """X9: light tan linen duster, unbuttoned, over a grey suit (waistcoat + trousers), white
    soft collar, dark tie, light check driving cap with goggles pushed up, brown oxfords."""
    o = "motorist"
    parts = {}
    cr = G.crotch
    back = lambda phis: 0.5 - 0.5 * np.cos(phis)
    D = offset_field(G.T, lambda s, ph: 0.026 + 0.008 * back(ph)
                     + 0.022 * min(1.0, max(0.0, (cr + 0.11 - s) / 0.12))
                     + 0.022 * np.maximum(np.cos(ph), 0.0) * min(1.0, max(0.0, (cr + 0.16 - s) / 0.12)),
                     hang_from=1.22, hang_rate=0.0020, smooth=10, floor=0.024)
    G.D = D
    xo = lambda z: lin([(0.48, 0.118), (0.70, 0.098), (0.90, 0.085), (1.05, 0.078), (1.10, 0.076),
                        (Z["gorge"], 0.088), (1.44, 0.094), (1.6, 0.1)], z)
    parts["duster"] = named(build_coat(G, "duster", D, 0.48, xo, "DUSTER", 1.10, z_mid=10, pockets=False,
                                       off_fn=lambda z, p: 0.020 * smooth01((0.76 - z) / 0.28)), o, "duster")
    parts["collar"] = named(build_coat_collar(G, D, "DUSTER", coat=parts["duster"]), o, "collar")
    sl, cf = build_full_sleeves(G, "DUSTER", ease_add=0.005)
    parts["sleeves"] = named(sl, o, "sleeves"); parts["cuffs"] = named(cf, o, "cuffs")
    mb = MBX("front")
    xw = lambda z: lin([(Z["wc_v"], 0.0), (1.36, 0.040), (1.44, 0.062)], z) if z > Z["wc_v"] else 0.0
    wc_panels(mb, G, "SUIT_GREY", xw, [Z["wc_bot"], 1.02, 1.11, 1.20, Z["wc_v"], 1.36, 1.44], p1_deg=115)
    shirt_panel(mb, G, "SHIRT", Z["wc_v"] - 0.03)
    soft_collar(mb, G, "SHIRT")
    four_in_hand(mb, G, "TIE", Z["wc_v"] - 0.02)
    parts["front"] = named(mb.build(bpy.data.collections[COLL], orient=G.ref_torso(0.02)), o, "front")
    tro, sho = G.build_legs(bpy.data.collections[COLL])
    close_crotch(tro, G.crotch)
    remap(tro, {"TROUSERS": "SUIT_GREY"}); remap(sho, {"SHOE": "OXFORD"})
    parts["trousers"] = named(tro, o, "trousers"); parts["shoes"] = named(sho, o, "shoes")
    parts["hat"] = named(build_flat_cap([src_hair, head], "CHECK", goggles=True), o, "hat")
    parts["hair"] = trimmed_hair(src_hair, o, flat_band, "HAIR_DARK")
    return parts


# ------------------------------------------------------------------ batch-2 skinning
def skirt_blend(ob, crotch, top, k_max=1.0, t_max=0.55):
    """Long skirts / coat tails: below `top` blend toward pelvis + the two thighs (apron rule),
    so the cloth neither splits between the legs nor lets the knees through."""
    gs = {n: (ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)) for n in ("pelvis", "thigh_l", "thigh_r")}
    names = {g.index: g.name for g in ob.vertex_groups}
    for v in ob.data.vertices:
        p = v.co
        k = k_max * smooth01((top - p.z) / 0.14)
        if k <= 0:
            continue
        tm = t_max + (0.30 if p.y < -0.02 else 0.0)            # front panels follow the thighs more
        t = tm * smooth01((crotch + 0.05 - p.z) / 0.22)
        sx = max(-1.0, min(1.0, p.x / 0.10))
        tgt = {"pelvis": 1.0 - t, "thigh_l": t * (0.5 + 0.5 * sx), "thigh_r": t * (0.5 - 0.5 * sx)}
        cur = {names[g.group]: g.weight for g in v.groups}
        tot = sum(cur.values()) or 1.0
        allk = set(cur) | set(tgt)
        for n in allk:
            w = (1 - k) * cur.get(n, 0.0) / tot + k * tgt.get(n, 0.0)
            g = ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)
            if w > 1e-4:
                g.add([v.index], w, "REPLACE")
            elif n in cur:
                g.remove([v.index])


def coat_follow_legs(coat, tro, crotch, top=1.08):
    """KIT FIX 2026-12-01 (delivery, clip Shift): below the waist the buttoned work coat takes the
    weights of the trousers under it (nearest point), fading in over 5 cm below `top` and
    out again toward the mid line (there skirt_blend's pelvis + both thighs stays, so the coat does
    not split between the legs). Before, the coat's front only followed the thighs fully 17 cm
    below the crotch while the trousers did at the crotch: bending over the crate (hips 54 deg)
    pushed the thighs through the coat front as two dark blotches, and a slit opened at the hip."""
    mask = coat.vertex_groups.new(name="LEGMASK")
    n = 0
    for v in coat.data.vertices:
        k = smooth01((top - v.co.z) / 0.05) * smooth01((abs(v.co.x) - 0.012) / 0.04)
        if k > 0.0:
            mask.add([v.index], k, "REPLACE"); n += 1
    m = coat.modifiers.new("DT3", "DATA_TRANSFER")
    m.object = tro; m.use_vert_data = True
    m.data_types_verts = {"VGROUP_WEIGHTS"}; m.vert_mapping = "POLYINTERP_NEAREST"
    m.layers_vgroup_select_src = "ALL"; m.layers_vgroup_select_dst = "NAME"
    m.vertex_group = "LEGMASK"; m.mix_mode = "REPLACE"; m.mix_factor = 1.0
    for vg in tro.vertex_groups:
        if vg.name not in coat.vertex_groups:
            coat.vertex_groups.new(name=vg.name)
    activate(coat)
    while coat.modifiers[0] != m:                      # before the armature modifier
        bpy.ops.object.modifier_move_up(modifier=m.name)
    bpy.ops.object.modifier_apply(modifier=m.name)
    coat.vertex_groups.remove(coat.vertex_groups["LEGMASK"])
    finish_weights(coat, smooth=1)
    print("COAT", coat.name, "follows the trouser legs:", n, "vertices")


def stage_weights_b2(parts, donor, arm, crotch, coat, hip_src):
    """Layers that sit on the coat / waistcoat take their weights from it (they never cross it);
    hat + moustache rigid on Head; the hair copy keeps the sweeper's weights."""
    sh_x = abs(arm.data.bones["upperarm_l"].head_local.x)
    from_layer = {"collar": coat, "front": coat if coat in ("jacket", "vest") else None}
    order = [coat] + [k for k in parts if k != coat]
    for name in order:
        ob = parts[name]
        if name == "hair":
            continue
        if name in ("hat", "moust"):
            transfer_weights(ob, donor, arm, rigid="Head")
            m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
            continue
        src = parts[from_layer[name]] if from_layer.get(name) else donor
        transfer_weights(ob, src, arm)
        if name == "trousers":
            mask = ob.vertex_groups.new(name="HIPMASK")
            for v in ob.data.vertices:
                t = min(1.0, max(0.0, (v.co.z - (crotch + 0.06)) / 0.08))
                if t > 0:
                    mask.add([v.index], t, "REPLACE")
            m = ob.modifiers.new("DT2", "DATA_TRANSFER")
            m.object = parts[hip_src]; m.use_vert_data = True
            m.data_types_verts = {"VGROUP_WEIGHTS"}; m.vert_mapping = "POLYINTERP_NEAREST"
            m.layers_vgroup_select_src = "ALL"; m.layers_vgroup_select_dst = "NAME"
            m.vertex_group = "HIPMASK"; m.mix_mode = "REPLACE"; m.mix_factor = 1.0
            for vg in parts[hip_src].vertex_groups:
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
        if name == "collar":
            blend_to_bone(ob, "spine_03", lambda p: 0.85)
        if name == "sleeves":
            for side, sg in (("l", 1.0), ("r", -1.0)):
                blend_to_bone(ob, f"clavicle_{side}",
                              lambda p, sg=sg: 0.0 if p.x * sg < 0 else
                              0.85 * min(1.0, max(0.0, (sh_x + 0.05 - p.x * sg) / 0.09)))
        if name in ("jacket", "duster", "vest"):
            def collar_f(p):
                rr = math.hypot(p.x, p.y + 0.005)
                return 0.85 * min(1.0, max(0.0, (p.z - 1.37) / 0.03)) * min(1.0, max(0.0, (0.15 - rr) / 0.04))
            blend_to_bone(ob, "spine_03", collar_f)
        if name == "vest":
            blend_to_bone(ob, "pelvis", lambda p: 0.85 * smooth01((ZX["band_lo"] + 0.03 - p.z) / 0.08))
        if name == "jacket":
            blend_to_bone(ob, "pelvis", lambda p: min(1.0, max(0.0, (crotch + 0.12 - p.z) / 0.14)) * 0.85)

            def front_f(p):
                if p.y > -0.03 or p.z > 1.07:
                    return 0.0
                return 0.75 * min(1.0, (1.07 - p.z) / 0.07) * min(1.0, (-0.03 - p.y) / 0.04)
            blend_to_bone(ob, "spine_01", lambda p: 0.5 * front_f(p) if p.z > 0.95 else 0.0)
            blend_to_bone(ob, "pelvis", front_f)
        if name == "duster":
            skirt_blend(ob, crotch, crotch + 0.16)
        finish_weights(ob, smooth=0 if name in ("hat", "moust") else (4 if name in ("jacket", "duster") else 2))
        if name == "trousers":
            own_side_legs(ob)
        neck_fill_weights(ob)
        m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    for ob in parts.values():
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()


# ------------------------------------------------------------------ clip IdleHandsBack
HB_FRAMES = 144
HB_CURL = {"l": {"01": 0.25, "02": 0.35, "03": 0.25}, "r": {"01": 0.60, "02": 0.75, "03": 0.45}}
HB_THUMB = {"l": {"01": 0.05, "02": 0.15, "03": 0.15}, "r": {"01": 0.25, "02": 0.45, "03": 0.35}}


def hb_targets(yb):
    """Rest-frame (pelvis-relative) wrist targets: left hand against the small of the back, palm
    out, fingers to his right; the right hand cups it from behind, fingers to his left."""
    W = {"l": Vector((0.080, yb + 0.020, 1.010)), "r": Vector((-0.078, yb + 0.054, 0.995))}
    F = {"l": Vector((-1.0, 0.10, -0.45)).normalized(), "r": Vector((1.0, 0.10, -0.40)).normalized()}
    N = {"l": Vector((0.0, 1.0, 0.0)), "r": Vector((0.0, -1.0, 0.0))}
    POLE_ = {"l": Vector((1.0, 0.55, -0.15)), "r": Vector((-1.0, 0.55, -0.15))}
    return W, F, N, POLE_


def build_hands_back(arm, yb):
    sc = bpy.context.scene
    SP = SweepPose(arm)
    R = SP.R
    idle = bpy.data.actions["Idle"]
    act = bpy.data.actions.get("IdleHandsBack")
    if act:
        bpy.data.actions.remove(act)
    arm.animation_data_create()
    arm.animation_data.action = idle
    if hasattr(arm.animation_data, "action_slot") and len(getattr(idle, "slots", [])):
        arm.animation_data.action_slot = idle.slots[0]
    P = arm.pose.bones
    rec = []
    for f in range(HB_FRAMES + 1):
        sc.frame_set(f)
        rec.append({n: P[n].matrix.copy() for n in SP.order})
    act = bpy.data.actions.new("IdleHandsBack"); act.use_fake_user = True
    arm.animation_data.action = act
    for pb in P:
        pb.rotation_mode = "QUATERNION"
    Wt, Fd, Nd, PL = hb_targets(yb)
    prev_q = {}
    reach = []
    hand_desc = {}
    for n in SP.order:
        b = arm.data.bones[n]
        while b.parent and b.parent.name not in ("hand_l", "hand_r"):
            b = b.parent
        if b.parent:
            hand_desc[n] = b.parent.name[-1]
    for f, pose0 in enumerate(rec):
        pose = dict(pose0)
        Mp = pose["pelvis"] @ R["pelvis"].inverted()
        M3 = Mp.to_3x3()
        for side in ("l", "r"):
            palm_l, thumb_l, _g = SP.hand_loc[side]
            H3 = _map(palm_l, Vector((0, 1, 0)), M3 @ Nd[side], M3 @ Fd[side])
            S = SP.fk(pose, f"upperarm_{side}").translation
            a, b = SP.len[f"arm_{side}"]
            Wp = Mp @ Wt[side]
            reach.append(round((Wp - S).length / (a + b), 3))
            Wr = SP.chain(pose, f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}", S, Wp,
                          (M3 @ PL[side]).normalized(), (a, b))
            SP.twist_split(pose, f"lowerarm_{side}", H3, 0.5)
            pose[f"hand_{side}"] = Matrix.Translation(Wr) @ H3.to_4x4()
        for n in SP.order:
            if n not in hand_desc:
                continue
            side = hand_desc[n]
            p = SP.par[n]
            base = pose[p] @ R[p].inverted() @ R[n]
            parts_ = n.split("_")
            ang = 0.0
            if parts_[0] in ("index", "middle", "ring", "pinky") and parts_[1] in HB_CURL[side]:
                ang = HB_CURL[side][parts_[1]] * (1.0 if parts_[0] != "pinky" else 1.1)
            elif parts_[0] == "thumb" and parts_[1] in HB_THUMB[side]:
                ang = HB_THUMB[side][parts_[1]]
            if ang:
                ang *= CURL_SIGNS.get(parts_[0] + "_" + side, 1.0)
                base = base @ Matrix.Rotation(ang, 4, "X")
            pose[n] = base
        for n in SP.order:
            p = SP.par[n]
            ref = (pose[p] @ R[p].inverted() @ R[n]) if p else R[n]
            loc, qn, _s = (ref.inverted() @ pose[n]).decompose()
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
    act.frame_start, act.frame_end = 0, HB_FRAMES
    arm.animation_data.action = None
    print("HANDSBACK reach", min(reach), max(reach))


# ------------------------------------------------------------------ layer check (all clips)
def poke_check(pairs, clips, step=8, tol=0.0015, reach=0.03, inside=False):
    """Count inner-layer vertices that end up outside the outer layer (nearest point on the
    outer shell within `reach`, on its outward side by more than `tol`), worst frame per clip."""
    from mathutils.bvhtree import BVHTree
    arm = arm_global()
    sc = bpy.context.scene
    out = {}
    for clip in clips:
        act = bpy.data.actions[clip]
        arm.animation_data.action = act
        if hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
            arm.animation_data.action_slot = act.slots[0]
        for inner, outer, zlo, zhi in pairs:
            worst = 0
            for f in range(int(act.frame_range[0]), int(act.frame_range[1]) + 1, step):
                sc.frame_set(f)
                oc, ot = _eval_world(bpy.data.objects[outer])
                bvh = BVHTree.FromPolygons(oc, ot)
                ic, _t = _eval_world(bpy.data.objects[inner])
                bad = 0
                for p in ic:
                    if not (zlo < p.z < zhi):
                        continue
                    loc, nrm, idx, d = bvh.find_nearest(p, reach)
                    if loc is not None and ((p - loc).dot(nrm) < -tol if inside else (p - loc).dot(nrm) > tol):
                        bad += 1
                worst = max(worst, bad)
            out[(clip, inner.split("_", 2)[2], outer.split("_", 2)[2])] = worst
    arm.animation_data.action = None
    print("POKE", {f"{k[0]}:{k[1]}>{k[2]}": v for k, v in out.items()})
    return out


def build_batch2(G, sweeper_parts, arm):
    src_hair = sweeper_parts["hair"]; head = sweeper_parts["head"]
    # build_sweep leaves its last frame on the pose bones: everything below works in the rest pose
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    outfits = {}
    outfits["derby"] = build_derby(G, src_hair, head)
    outfits["cap"] = build_cap(G, src_hair, head)
    outfits["motorist"] = build_motorist(G, src_hair, head)
    donor = bpy.data.objects["SRC_Body"]
    stage_weights_b2(outfits["derby"], donor, arm, G.crotch, "jacket", "jacket")
    stage_weights_b2(outfits["cap"], donor, arm, G.crotch, "vest", "vest")
    stage_weights_b2(outfits["motorist"], donor, arm, G.crotch, "duster", "front")
    arm.data.pose_position = "POSE"
    yb = G.D.surf(1.0, math.pi).y
    build_hands_back(arm, yb)
    poke_check([("PART_derby_trousers", "PART_derby_jacket", 0.77, 1.0),
                ("PART_derby_front", "PART_derby_jacket", 0.95, 1.40)], ("Idle", "Talk"))
    poke_check([("PART_cap_front", "PART_cap_vest", 1.0, 1.36),
                ("PART_cap_trousers", "PART_cap_vest", 0.94, 1.0)], ("Idle", "Talk"))
    poke_check([("PART_motorist_trousers", "PART_motorist_duster", 0.48, 1.0),
                ("PART_motorist_front", "PART_motorist_duster", 0.95, 1.36)], ("IdleHandsBack", "Idle"))
    poke_check([("PART_sweeper_hands", "PART_motorist_duster", 0.80, 1.20)], ("IdleHandsBack",), inside=True)
    for o, parts in outfits.items():
        tot = 0
        for k, ob in parts.items():
            t = tri_count(ob); tot += t
            print("PART", o, k, t)
        sk = tri_count(head) + (tri_count(sweeper_parts["hands"]) if o not in HAND_CUT else 0)
        print("OUTFIT", o, "clothes", tot, "+ head/hands (copied in the bake) ~", sk,
              "(cut hands counted in the bake)")
    return outfits


# =============================================================================================
# BATCH 5: outfit `delivery` (X4, grocery delivery man) with his crates, the clip `Shift`
# (feet planted: lift a crate off the low pile on his right, turn, set it on the stack on his
# left, straighten, pause, then carry it back), the bone `prop_R` (child of root) that carries
# the moving crate, and the clip `Drive` (UAL Driving_Loop torso, re-posed onto the Model T's
# left seat, steering wheel and floor: tools/blender/vehicles.py t_body / t_steering).
# =============================================================================================
MATS += ["WORKCOAT", "MOUST_DARK", "CRATE", "CRATE_END", "PRODUCE"]
KIT_K = 1.006                       # the bake scales the kit ~0.6 % up to 1.74 m (see BROOM_L)

# crates (grocer's produce crate: slatted sides, cleated end boards with hand holes)
CR = dict(L=0.46, W=0.31, H=0.28, cleat=0.016)
SHIFT_FRAMES = 192                  # 8.0 s at 24 fps
SH = dict(phi1=math.radians(-58), phi2=math.radians(58), r1=0.54, r2=0.54, r_carry=0.36,
          lift=0.12, n1=2, n2=3)    # piles of lidded crates: right n1 high, left n2 high
SH_FEET = {"l": (Vector((0.125, -0.005, 0.0)), math.radians(9)),
           "r": (Vector((-0.125, -0.005, 0.0)), math.radians(-9))}
SH_POLE = {"l": Vector((1.0, 0.3, -0.4)), "r": Vector((-1.0, 0.3, -0.4))}
SH_REACH = 0.95                     # bend just enough that neither arm is straighter than this


def _crate_frame(phi, r, zb):
    """Crate-local -> rig: origin at the bottom centre, +X along the crate (his left when he faces
    it), +Y toward him, the crate standing on z = zb at distance r in direction phi (0 = ahead,
    + = to his left)."""
    d = Vector((math.sin(phi), -math.cos(phi), 0.0))
    return Matrix.Translation(d * r + Vector((0, 0, zb))) @ Matrix.Rotation(phi, 4, "Z")


def _quad(mb, loc, pts, nrm, mat):
    a, b, c = Vector(pts[0]), Vector(pts[1]), Vector(pts[2])
    if (b - a).cross(c - a).dot(Vector(nrm)) < 0:
        pts = pts[::-1]
    mb.poly([Vector(p) for p in pts], mat)
    loc.extend([Vector(p) for p in pts])


def _box(mb, loc, c, s, mat, skip=(), mats=None):
    cx, cy, cz = c
    sx, sy, sz = (v / 2 for v in s)
    F = {"+X": ([(cx + sx, cy - sy, cz - sz), (cx + sx, cy + sy, cz - sz), (cx + sx, cy + sy, cz + sz), (cx + sx, cy - sy, cz + sz)], (1, 0, 0)),
         "-X": ([(cx - sx, cy - sy, cz - sz), (cx - sx, cy + sy, cz - sz), (cx - sx, cy + sy, cz + sz), (cx - sx, cy - sy, cz + sz)], (-1, 0, 0)),
         "+Y": ([(cx - sx, cy + sy, cz - sz), (cx + sx, cy + sy, cz - sz), (cx + sx, cy + sy, cz + sz), (cx - sx, cy + sy, cz + sz)], (0, 1, 0)),
         "-Y": ([(cx - sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz + sz), (cx - sx, cy - sy, cz + sz)], (0, -1, 0)),
         "+Z": ([(cx - sx, cy - sy, cz + sz), (cx + sx, cy - sy, cz + sz), (cx + sx, cy + sy, cz + sz), (cx - sx, cy + sy, cz + sz)], (0, 0, 1)),
         "-Z": ([(cx - sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz - sz), (cx + sx, cy + sy, cz - sz), (cx - sx, cy + sy, cz - sz)], (0, 0, -1))}
    for k, (pts, n) in F.items():
        if k in skip:
            continue
        _quad(mb, loc, pts, n, (mats or {}).get(k, mat))


def crate_local(mb, loc, open_top):
    """One crate in crate-local coords (bottom centre origin): body box, an inset produce top
    (open) or a flush lid (closed), a cleat board on each end (hand hole painted)."""
    L, W, H, t = CR["L"], CR["W"], CR["H"], CR["cleat"]
    if open_top:
        _box(mb, loc, (0, 0, H / 2), (L, W, H), "CRATE", skip=("+Z",))
        rim = 0.016
        dz = 0.022                  # apples heaped nearly to the rim
        o = [(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)]
        i_ = [(-L / 2 + rim, -W / 2 + rim), (L / 2 - rim, -W / 2 + rim), (L / 2 - rim, W / 2 - rim), (-L / 2 + rim, W / 2 - rim)]
        for k in range(4):
            j = (k + 1) % 4
            _quad(mb, loc, [(o[k][0], o[k][1], H), (o[j][0], o[j][1], H), (i_[j][0], i_[j][1], H), (i_[k][0], i_[k][1], H)],
                  (0, 0, 1), "CRATE")
            mid = Vector(((i_[k][0] + i_[j][0]) / 2, (i_[k][1] + i_[j][1]) / 2, 0))
            _quad(mb, loc, [(i_[k][0], i_[k][1], H), (i_[j][0], i_[j][1], H), (i_[j][0], i_[j][1], H - dz),
                            (i_[k][0], i_[k][1], H - dz)], tuple(-mid.normalized()), "CRATE")
        _quad(mb, loc, [(p[0], p[1], H - dz) for p in i_], (0, 0, 1), "PRODUCE")
    else:
        _box(mb, loc, (0, 0, H / 2), (L, W, H), "CRATE")
    for ex in (-1, 1):
        _box(mb, loc, (ex * (L / 2 + t / 2), 0, H / 2 - 0.004), (t, W - 0.02, H - 0.012), "CRATE",
             skip=("-X",) if ex > 0 else ("+X",), mats={"+X" if ex > 0 else "-X": "CRATE_END"})


def build_crates(c):
    """PART_delivery_crate (the moving one, on prop_R; rest = on the right pile) and
    PART_delivery_crates (the two piles, on root)."""
    out = {}
    H = CR["H"]
    piles = [(SH["phi1"], SH["r1"], k * H, False) for k in range(SH["n1"])] +             [(SH["phi2"], SH["r2"], k * H, False) for k in range(SH["n2"])]
    for name, items in (("crate", [(SH["phi1"], SH["r1"], SH["n1"] * H, True)]), ("crates", piles)):
        mb = MBX(name)
        loc = []
        for k, (phi, r, zb, open_top) in enumerate(items):
            n0 = len(mb.v)
            crate_local(mb, loc, open_top)
            M = _crate_frame(phi, r, zb)
            mb.v[n0:] = [M @ v for v in mb.v[n0:]]
        ob = mb.build(c)
        for p in ob.data.polygons:
            p.use_smooth = False
        lay = ob.data.uv_layers.new(name="Local")           # crate-local: u along the boards, v up
        for poly in ob.data.polygons:
            pts = [loc[vi] for vi in poly.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            for li, vi in zip(poly.loop_indices, poly.vertices):
                q = loc[vi]
                if abs(n.z) > 0.7 * n.length:
                    uv = (q.x, q.y + 2.0)
                elif abs(n.y) > 0.7 * n.length:
                    uv = (q.x, q.z)
                else:
                    uv = (q.y + 4.0, q.z)
                lay.data[li].uv = uv
        out[name] = named(ob, "delivery", name)
    print("CRATES", {k: tri_count(v) for k, v in out.items()})
    return out


def add_prop_bone(arm):
    """prop_R: child of root, rest = the moving crate's rest frame (bottom centre, on the right pile)."""
    if "prop_R" in arm.data.bones:
        return
    M = _crate_frame(SH["phi1"], SH["r1"], SH["n1"] * CR["H"])
    activate(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones.new("prop_R")
    eb.head = M.translation
    eb.tail = M.translation + Vector((0, 0, 0.15))
    eb.roll = 0.0
    eb.parent = arm.data.edit_bones["root"]
    eb.use_deform = True
    bpy.ops.object.mode_set(mode="OBJECT")
    print("BONES", len(arm.data.bones))


def build_delivery(G, src_hair, head):
    """X4: knee-length tan cotton work coat buttoned at the waist over a white shirt and dark tie,
    dark trousers, black derby, black boots, clipped dark moustache (decal)."""
    o = "delivery"
    parts = {}
    cr = G.crotch
    back = lambda phis: 0.5 - 0.5 * np.cos(phis)
    D = offset_field(G.T, lambda s, ph: 0.024 + 0.008 * back(ph)
                     + 0.020 * min(1.0, max(0.0, (cr + 0.11 - s) / 0.12))
                     + 0.020 * np.maximum(np.cos(ph), 0.0) * min(1.0, max(0.0, (cr + 0.16 - s) / 0.12)),
                     hang_from=1.22, hang_rate=0.0020, smooth=10, floor=0.022)
    G.D5 = D
    xo = lambda z: lin([(0.56, 0.070), (0.70, 0.040), (0.83, 0.010), (1.11, 0.010), (1.20, 0.040),
                        (Z["gorge"], 0.075), (1.44, 0.090), (1.6, 0.1)], z)
    btn = (0.875, 0.99, 1.10)
    parts["duster"] = named(build_coat(G, "duster", D, 0.56, xo, "WORKCOAT", 1.12, z_mid=10, pockets=False,
                                       buttons=btn,
                                       off_fn=lambda z, p: 0.016 * smooth01((0.80 - z) / 0.24)), o, "duster")
    parts["collar"] = named(build_coat_collar(G, D, "WORKCOAT", coat=parts["duster"]), o, "collar")
    sl, cf = build_full_sleeves(G, "WORKCOAT", ease_add=0.004)
    parts["sleeves"] = named(sl, o, "sleeves")
    parts["cuffs"] = named(cf, o, "cuffs")
    mb = MBX("front")
    shirt_panel(mb, G, "SHIRT", 1.06)
    soft_collar(mb, G, "SHIRT")
    four_in_hand(mb, G, "TIE", 1.09)
    parts["front"] = named(mb.build(bpy.data.collections[COLL], orient=G.ref_torso(0.02)), o, "front")
    tro, sho = G.build_legs(bpy.data.collections[COLL])
    close_crotch(tro, G.crotch)
    parts["trousers"] = named(tro, o, "trousers")
    parts["shoes"] = named(sho, o, "shoes")
    parts["hat"] = named(build_derby_hat([src_hair, head]), o, "hat")
    parts["hair"] = trimmed_hair(src_hair, o, derby_band, "HAIR_DARK")
    m = build_moustache_decal(head)
    remap(m, {"MOUST": "MOUST_DARK"})
    m.data.update()
    for v in m.data.vertices:            # 1.2 mm further off the lip: the dark decal must not z-fight
        v.co += v.normal * 0.0012
    parts["moust"] = named(m, o, "moust")
    return parts


def rig_props(crates, arm):
    for name, bone in (("crate", "prop_R"), ("crates", "root")):
        ob = crates[name]
        for vg in list(ob.vertex_groups):
            ob.vertex_groups.remove(vg)
        g = ob.vertex_groups.new(name=bone)
        g.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
        m = ob.modifiers.new("Armature", "ARMATURE")
        m.object = arm
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()


# ------------------------------------------------------------------ pose keying helper
def key_pose(SP, P, f, pose, prev_q, curl=None, thumb=None, curl_k=None):
    """Fill every bone not in `pose` from its parent (+ finger curls), then key all basis
    transforms at frame f. curl_k: {"l": k, "r": k} finger-curl factors per hand."""
    for n in SP.order:
        if n in pose:
            continue
        p = SP.par[n]
        base = pose[p] @ SP.R[p].inverted() @ SP.R[n]
        parts_ = n.split("_")
        ang = 0.0
        side = parts_[-1]
        if curl is not None and side in ("l", "r") and len(parts_) == 3:
            k = (curl_k or {}).get(side, 1.0)
            if parts_[0] in ("index", "middle", "ring", "pinky") and parts_[1] in curl:
                ang = k * curl[parts_[1]] * (1.0 if parts_[0] != "pinky" else 1.08)
            elif parts_[0] == "thumb" and parts_[1] in thumb:
                ang = k * thumb[parts_[1]]
            if ang:
                ang *= CURL_SIGNS.get(parts_[0] + "_" + side, 1.0)
                base = base @ Matrix.Rotation(ang, 4, "X")
        pose[n] = base
    for n in SP.order:
        p = SP.par[n]
        ref = (pose[p] @ SP.R[p].inverted() @ SP.R[n]) if p else SP.R[n]
        loc, qn, _s = (ref.inverted() @ pose[n]).decompose()
        if n in prev_q and prev_q[n].dot(qn) < 0:
            qn = -qn
        prev_q[n] = qn
        pb = P[n]
        pb.location = loc
        pb.rotation_quaternion = qn
        pb.scale = (1, 1, 1)
        pb.keyframe_insert("location", frame=f, group=n)
        pb.keyframe_insert("rotation_quaternion", frame=f, group=n)


def _record(arm, act, frames, names):
    sc = bpy.context.scene
    arm.animation_data_create()
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]
    out = []
    for f in frames:
        sc.frame_set(f)
        out.append({n: arm.pose.bones[n].matrix.copy() for n in names})
    return out


def _seg(f, keys):
    """Piecewise smoothstep through (frame, value) keys (zero speed at every key)."""
    if f <= keys[0][0]:
        return keys[0][1]
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if f <= f1:
            return v0 + (v1 - v0) * smooth01((f - f0) / max(f1 - f0, 1e-6))
    return keys[-1][1]


# ------------------------------------------------------------------ clip Shift
# timeline (frames): pause 0-10, reach the crate on the right pile 10-30, grip 30-34, carry to
# the left stack 34-70, settle 70-76, let go + straighten 76-92, pause 92-106, reach 106-124,
# grip 124-128, carry back 128-164, settle 164-170, let go + straighten 170-186, pause 186-192
SH_W = [(0, 0.0), (10, 0.0), (30, 1.0), (76, 1.0), (92, 0.0), (106, 0.0), (124, 1.0), (170, 1.0),
        (186, 0.0), (192, 0.0)]
SH_CARRY = ((34, 70, +1), (128, 164, -1))


def crate_state(f):
    """Moving crate frame at frame f (rig space, crate-local origin = bottom centre)."""
    H = CR["H"]
    p1 = (SH["phi1"], SH["r1"], SH["n1"] * H)
    p2 = (SH["phi2"], SH["r2"], SH["n2"] * H)
    s = None
    for a, b, dirn in SH_CARRY:
        if a <= f <= b:
            u = smooth01((f - a) / (b - a))
            s = u if dirn > 0 else 1.0 - u
            break
    if s is None:
        at2 = SH_CARRY[0][1] < f < SH_CARRY[1][0]
        p = p2 if at2 else p1
        return _crate_frame(*p), p
    phi = p1[0] + (p2[0] - p1[0]) * smooth01((s - 0.14) / 0.72)
    r = p1[1] + (p2[1] - p1[1]) * s - (p1[1] - SH["r_carry"]) * math.sin(math.pi * s) ** 0.8
    zb = p1[2] + (p2[2] - p1[2]) * smooth01((s - 0.2) / 0.6) + SH["lift"] * math.sin(math.pi * s) ** 0.55
    return _crate_frame(phi, r, zb), (phi, r, zb)


def crate_grips(Mc):
    """Hand contacts on the two end cleats: contact point, palm normal, thumb direction (rig)."""
    L, W, H, t = CR["L"], CR["W"], CR["H"], CR["cleat"]
    out = {}
    for side, sg in (("l", 1.0), ("r", -1.0)):
        cp = Mc @ Vector((sg * (L / 2 + t + 0.004), 0.06, H - 0.085))
        palm = Mc.to_3x3() @ Vector((-sg, 0.0, 0.0))
        thumb = Mc.to_3x3() @ Vector((0.0, 0.25, 1.0)).normalized()
        out[side] = (cp, palm.normalized(), thumb)
    return out


def build_shift(arm):
    SP = SweepPose(arm)
    R = SP.R
    P = arm.pose.bones
    # hanging hands: Idle frame 0, relative to spine_03
    rec = _record(arm, bpy.data.actions["Idle"], [0], ["spine_03", "hand_l", "hand_r"])[0]
    hang = {s: rec["spine_03"].inverted() @ rec[f"hand_{s}"] for s in ("l", "r")}
    act = bpy.data.actions.get("Shift")
    if act:
        bpy.data.actions.remove(act)
    act = bpy.data.actions.new("Shift")
    act.use_fake_user = True
    arm.animation_data.action = act
    for pb in P:
        pb.rotation_mode = "QUATERNION"
    Mc0 = _crate_frame(SH["phi1"], SH["r1"], SH["n1"] * CR["H"])
    prev_q = {}
    rep = dict(reach=[], hinge=[], grip=[], handz=[])
    PRE = {"01": 0.75, "02": 0.85, "03": 0.6}
    PTH = {"01": 0.15, "02": 0.35, "03": 0.3}

    def torso(pose, yaw, H, look):
        h = math.radians(H)
        drop = 0.012 + 0.09 * (H / 60.0) ** 1.3
        backs = 0.13 * math.sin(min(h, 1.2) * 0.8)
        Rz = Matrix.Rotation(0.42 * yaw, 3, "Z")
        ppos = R["pelvis"].translation + Rz @ Vector((0.0, backs, 0.0)) + Vector((0, 0, -drop))
        Rp = Rz @ Matrix.Rotation(0.50 * h, 3, "X")
        pose["root"] = R["root"].copy()
        pose["pelvis"] = SP.fk(pose, "pelvis", Rp, ppos)
        cum = Rp.copy()
        for bn, ys, hs in (("spine_01", 0.20, 0.20), ("spine_02", 0.20, 0.17), ("spine_03", 0.18, 0.13)):
            cum = Matrix.Rotation(ys * yaw, 3, "Z") @ cum @ Matrix.Rotation(hs * h, 3, "X")
            pose[bn] = SP.fk(pose, bn, cum)
        for side in ("l", "r"):
            pose[f"clavicle_{side}"] = SP.fk(pose, f"clavicle_{side}", cum)
        pose["neck_01"] = SP.fk(pose, "neck_01", cum)
        hp = SP.fk(pose, "Head", cum).translation
        fwd = (cum @ Vector((0, -1, 0))).normalized()
        lk = (look - hp).normalized()
        lk = fwd.lerp(lk, 0.6).normalized()
        q = fwd.rotation_difference(lk)
        pose["neck_01"] = SP.fk(pose, "neck_01", Quaternion().slerp(q, 0.4).to_matrix() @ cum)
        pose["Head"] = SP.fk(pose, "Head", q.to_matrix() @ cum)
        return cum

    for f in range(SHIFT_FRAMES + 1):
        ff = f % SHIFT_FRAMES
        w = _seg(ff, SH_W)
        Mc, (phi_c, r_c, zb_c) = crate_state(ff)
        G4 = crate_grips(Mc)
        yaw = phi_c * (0.30 + 0.65 * w)
        look = Mc @ Vector((0, 0, CR["H"] * 0.6))

        def targets(pose):
            T = {}
            for side in ("l", "r"):
                palm_l, thumb_l, _g = SP.hand_loc[side]
                cp, pn, th = G4[side]
                H3g = _map(palm_l, thumb_l, pn, th)
                Wg = cp - H3g @ (0.078 * Vector((0, 1, 0)) + 0.038 * palm_l.normalized())
                Mh = pose["spine_03"] @ hang[side]
                H3h = Mh.to_3x3().normalized()
                Wh = Mh.translation
                H3 = H3h.to_quaternion().slerp(H3g.to_quaternion(), w).to_matrix()
                away = -pn * 0.10 + Mc.to_3x3().col[1].normalized() * 0.07 + Vector((0, 0, 0.05))
                Wt = Wh.lerp(Wg, w) + away * math.sin(math.pi * w) ** 0.7
                T[side] = (Wt, H3)
            return T
        best = None
        for H in [0.0] + list(np.arange(2.0, 86.0, 2.0)):
            pose = {}
            torso(pose, yaw, H, look)
            T = targets(pose)
            worst = 0.0
            for side in ("l", "r"):
                S = SP.fk(pose, f"upperarm_{side}").translation
                a, b = SP.len[f"arm_{side}"]
                worst = max(worst, (T[side][0] - S).length / (a + b))
            best = (H, pose, T, worst)
            if worst <= SH_REACH * w + 1.0 * (1.0 - w):      # hanging arms are nearly straight
                break
        H, pose, T, worst = best
        rep["hinge"].append(H)
        rep["reach"].append(round(worst, 3))
        for side in ("l", "r"):
            S = SP.fk(pose, f"upperarm_{side}").translation
            a, b = SP.len[f"arm_{side}"]
            Wt, H3 = T[side]
            pole = (pose["spine_03"].to_3x3() @ R["spine_03"].to_3x3().inverted() @ SH_POLE[side]).normalized()
            Wr = SP.chain(pose, f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}", S, Wt, pole, (a, b))
            SP.twist_split(pose, f"lowerarm_{side}", H3, 0.5)
            pose[f"hand_{side}"] = Matrix.Translation(Wr) @ H3.to_4x4()
            if w > 0.999:
                rep["grip"].append(round((Wr - Wt).length, 4))
            rep["handz"].append(round(Wr.z, 3))
        for side in ("l", "r"):
            A, fy = SH_FEET[side]
            A = Vector((A.x, A.y, R[f"foot_{side}"].translation.z))
            S = SP.fk(pose, f"thigh_{side}").translation
            pole = Vector((math.sin(fy), -math.cos(fy), 0.0))
            SP.chain(pose, f"thigh_{side}", f"calf_{side}", f"foot_{side}", S, A, pole, SP.len[f"leg_{side}"])
            pose[f"foot_{side}"] = Matrix.Translation(A) @ (Matrix.Rotation(fy, 3, "Z") @ R[f"foot_{side}"].to_3x3()).to_4x4()
        pose["prop_R"] = Mc @ Mc0.inverted() @ R["prop_R"]
        key_pose(SP, P, f, pose, prev_q, PRE, PTH, {"l": 0.35, "r": 0.35})
    for fc in iter_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, SHIFT_FRAMES
    arm.animation_data.action = None
    print("SHIFT hinge max", max(rep["hinge"]), "reach max", max(rep["reach"]),
          "grip error max", max(rep["grip"]) if rep["grip"] else None,
          "wrist z", min(rep["handz"]), max(rep["handz"]))
    return rep


# ------------------------------------------------------------------ clip Drive (Model T)
# Model T (vehicles.py, Blender car coords, front -Y, ground z 0, driver on the LEFT = +X):
# seat cushion top z 0.895 (y -0.15..0.35), seat back from y 0.38 leaning 12 deg, floor z 0.64,
# steering rim centre (0.27, -0.126, 1.269), radius 0.19, column axis (0, 0.762, 0.648).
CAR = dict(origin=Vector((0.27, 0.10, 0.64)),           # the driver's origin: on the car floor under him
           rim_c=Vector((0.27, -0.126, 1.269)), rim_r=0.19,
           rim_ax=Vector((0.0, 0.40, 0.34)).normalized(),
           pelvis=Vector((0.27, 0.205, 0.955)), ankle_y=-0.37, ankle_x=0.105,
           grip_deg=62.0, wobble_deg=3.0)
DRIVE_FRAMES = 80                                       # Driving_Loop (40 f) twice = 3.33 s


def car_to_kit(p):
    return (Vector(p) - CAR["origin"]) / KIT_K


def build_drive(arm):
    src = bpy.data.actions.get("Driving_Loop")
    if src is None:
        print("DRIVE: no Driving_Loop (KEEP_CLIPS?)")
        return None
    SP = SweepPose(arm)
    R = SP.R
    P = arm.pose.bones
    for pb in P:
        pb.rotation_mode = "QUATERNION"
    L = int(round(src.frame_range[1] - src.frame_range[0]))
    f0 = int(round(src.frame_range[0]))
    rec = _record(arm, src, [f0 + (f % L) for f in range(DRIVE_FRAMES + 1)], SP.order)
    mean_p = Vector(np.mean([r["pelvis"].translation[:] for r in rec], 0))
    shift = car_to_kit(CAR["pelvis"]) - mean_p
    act = bpy.data.actions.get("Drive")
    if act:
        bpy.data.actions.remove(act)
    act = bpy.data.actions.new("Drive")
    act.use_fake_user = True
    arm.animation_data.action = act
    c = car_to_kit(CAR["rim_c"])
    ax = CAR["rim_ax"]
    rr = CAR["rim_r"] / KIT_K
    X = Vector((1, 0, 0))
    up = (Vector((0, 0, 1)) - ax.dot(Vector((0, 0, 1))) * ax).normalized()
    prev_q = {}
    rep = dict(reach=[], knee=[], grip=[])
    for f, r in enumerate(rec):
        pose = {}
        for n in ("root", "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "Head", "clavicle_l", "clavicle_r",
                  "thigh_l", "thigh_r"):
            pose[n] = R["root"].copy() if n == "root" else Matrix.Translation(shift) @ r[n]
        wob = math.radians(CAR["wobble_deg"]) * math.sin(TAU * f / DRIVE_FRAMES)
        for side, sg in (("l", 1.0), ("r", -1.0)):
            th = sg * math.radians(CAR["grip_deg"]) + wob
            radial = math.sin(th) * X + math.cos(th) * up
            Pr = c + rr * radial
            tang = math.cos(th) * X - math.sin(th) * up
            toward12 = (-tang if sg > 0 else tang).normalized()
            back = (radial + 0.55 * ax).normalized()
            palm_l, thumb_l, grip_l = SP.hand_loc[side]
            H3 = _map(palm_l, thumb_l, -back, toward12)
            Wt = Pr - H3 @ grip_l
            S = SP.fk(pose, f"upperarm_{side}").translation
            a, b = SP.len[f"arm_{side}"]
            rep["reach"].append(round((Wt - S).length / (a + b), 3))
            pole = Vector((sg * 0.8, 0.3, -0.6))
            Wr = SP.chain(pose, f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}", S, Wt, pole, (a, b))
            SP.twist_split(pose, f"lowerarm_{side}", H3, 0.5)
            pose[f"hand_{side}"] = Matrix.Translation(Wr) @ H3.to_4x4()
            rep["grip"].append(round((Wr - Wt).length, 4))
        for side, sg in (("l", 1.0), ("r", -1.0)):
            A = car_to_kit(Vector((CAR["origin"].x + sg * CAR["ankle_x"], CAR["ankle_y"], CAR["origin"].z)))
            A = Vector((A.x, A.y, R[f"foot_{side}"].translation.z))
            S = SP.fk(pose, f"thigh_{side}").translation
            kpole = Vector((0, -0.5, 1.0))
            E, _w = SP.two_bone(S, A, *SP.len[f"leg_{side}"], kpole)
            rep["knee"].append(tuple(round(v, 3) for v in (E * KIT_K + CAR["origin"])))
            SP.chain(pose, f"thigh_{side}", f"calf_{side}", f"foot_{side}", S, A, kpole, SP.len[f"leg_{side}"])
            fy = sg * math.radians(6)
            pose[f"foot_{side}"] = Matrix.Translation(A) @ (Matrix.Rotation(fy, 3, "Z") @ R[f"foot_{side}"].to_3x3()).to_4x4()
        key_pose(SP, P, f, pose, prev_q, CURL, THUMB, {"l": 0.9, "r": 0.9})
    for fc in iter_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, DRIVE_FRAMES
    arm.animation_data.action = None
    bpy.data.actions.remove(src)
    ks = rep["knee"]
    print("DRIVE reach", min(rep["reach"]), max(rep["reach"]), "grip err", max(rep["grip"]),
          "knee (car) z max", max(k[2] for k in ks), "y", min(k[1] for k in ks), max(k[1] for k in ks))
    return rep


def build_batch5(G, sweeper_parts, arm):
    src_hair = sweeper_parts["hair"]
    head = sweeper_parts["head"]
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    add_prop_bone(arm)
    parts = build_delivery(G, src_hair, head)
    donor = bpy.data.objects["SRC_Body"]
    stage_weights_b2(parts, donor, arm, G.crotch, "duster", "front")
    coat_follow_legs(parts["duster"], parts["trousers"], G.crotch)
    # own atlas share for the dark moustache (the bake's PART_WEIGHT "moustache"; derby keeps "moust")
    parts["moust"].name = parts["moust"].data.name = "PART_delivery_moustache"
    crates = build_crates(bpy.data.collections[COLL])
    rig_props(crates, arm)
    parts.update(crates)
    arm.data.pose_position = "POSE"
    build_shift(arm)
    build_drive(arm)
    poke_check([("PART_delivery_trousers", "PART_delivery_duster", 0.56, 1.0),
                ("PART_delivery_front", "PART_delivery_duster", 0.95, 1.36)], ("Shift", "Idle"))
    tot = 0
    for k, ob in parts.items():
        t = tri_count(ob)
        tot += t
        print("PART delivery", k, t)
    print("OUTFIT delivery clothes+crates", tot, "+ head", tri_count(head), "+ cut hands (bake)")
    return parts


# =============================================================================================
# ROUND 2 (street crowd, 2026-12-01): outfit `boater` (a summer gentleman: light grey sack suit
# with waistcoat, white soft collar, dark tie, straw boater with a black ribbon, brown oxfords,
# clean-shaven, short brown hair) and the clip `Walk` (UAL Walk_Formal_Loop, 32 frames = 1.333 s,
# in place: it has been in the .blend since batch 1, now it is exported too, see setup_tracks).
# The prop-less variant `clerk`, the far meshes `<outfit>_lo` and the tint mask `_TINT` are made
# in the bake (extras_kit_bake.py, ROUND 2 section).
# Built after batch 5, so every earlier build is unchanged.
# =============================================================================================
BOATER = dict(crown=0.080 / KIT_K, band=0.030, brim=0.075 / KIT_K, thick=0.005, K=18, ease=0.0045)


def build_boater_hat(objs):
    """Straw boater: stiff oval crown 8 cm high with a flat top, black ribbon band, flat stiff brim
    (7.5 cm wide: about 0.36 m front to back). Rigid on Head. Crown, top and brim are separate
    grids, so the hard edges stay hard under smooth shading."""
    ax_y = DERBY["axis_y"]
    phis, rr = head_radii(objs, ax_y, derby_band, BOATER["K"], BOATER["ease"])
    K = len(phis)
    H, B, W, T = BOATER["crown"], BOATER["band"], BOATER["brim"], BOATER["thick"]
    mb = MBX("hat")

    def P(k, dr, dz, s=1.0):
        p = phis[k]
        return Vector((0.0, ax_y, derby_band(p) + dz)) + Vector((math.sin(p), -math.cos(p), 0.0)) * ((rr[k] + dr) * s)

    mb.grid_m([[P(k, 0.0010, -0.001) for k in range(K)], [P(k, 0.0016, B) for k in range(K)],
               [P(k, 0.0008, B + 0.002) for k in range(K)], [P(k, 0.0, H) for k in range(K)]],
              ["HATBAND", "HATBAND", "BOATER_STRAW"], closed=True)
    t0 = mb.grid([[P(k, 0.0, H) for k in range(K)], [P(k, 0.0, H + 0.001, 0.55) for k in range(K)]],
                 "BOATER_STRAW", closed=True)
    mb.fan(list(range(t0 + K, t0 + 2 * K)), Vector((0.0, ax_y, DERBY["z_band"] + DERBY["tip"] * 0.5 + H + 0.001)),
           "BOATER_STRAW")
    mb.grid([[P(k, 0.0, 0.0) for k in range(K)], [P(k, W, 0.0) for k in range(K)],
             [P(k, W, -T) for k in range(K)], [P(k, 0.0, -T) for k in range(K)]], "BOATER_STRAW", closed=True)

    def orient(c_):
        p = math.atan2(c_.x, -(c_.y - ax_y))
        k = int(round((p % TAU) / TAU * K)) % K
        rel = math.hypot(c_.x, c_.y - ax_y) - rr[k]
        if rel > 0.006 and c_.z < derby_band(p) + 0.004:          # the brim: a thin slab
            d = Vector((math.sin(p), -math.cos(p), 0.0))
            return tuple(Vector((0.0, ax_y, derby_band(p) - 0.5 * T)) + d * (rr[k] + min(rel, W - 0.004)))
        return (0.0, ax_y, min(c_.z, derby_band(p) + H - 0.02))
    ob = mb.build(bpy.data.collections[COLL], orient=orient)
    print("BOATER radius", round(float(rr.min()), 4), round(float(rr.max()), 4), "tris", tri_count(ob))
    return ob


def build_boater(G, src_hair, head):
    """Round 2: the derby's three-piece suit geometry in light grey summer cloth, soft collar and
    four-in-hand tie (the motorist's), brown oxfords, straw boater, no moustache."""
    o = "boater"
    C = "SUIT_LGREY"
    parts = {}
    parts["jacket"] = named(build_coat(G, "jacket", G.J, G.crotch - 0.035, G.x_open, C, Z["jk_b1"],
                                       buttons=(Z["jk_b1"], Z["jk_b2"]), pockets=False), o, "jacket")
    parts["collar"] = named(build_coat_collar(G, G.J, C, coat=parts["jacket"]), o, "collar")
    sl, cf = build_full_sleeves(G, C)
    parts["sleeves"] = named(sl, o, "sleeves"); parts["cuffs"] = named(cf, o, "cuffs")
    mb = MBX("front")
    xo = lambda z: lin([(Z["wc_v"], 0.0), (1.36, 0.042), (1.44, 0.066)], z) if z > Z["wc_v"] else 0.0
    wc_panels(mb, G, C, xo, [Z["wc_bot"], 1.02, 1.11, 1.20, Z["wc_v"], 1.36, 1.44])
    shirt_panel(mb, G, "SHIRT", Z["wc_v"] - 0.03)
    soft_collar(mb, G, "SHIRT")
    four_in_hand(mb, G, "TIE", Z["wc_v"] - 0.02)
    parts["front"] = named(mb.build(bpy.data.collections[COLL], orient=G.ref_torso(0.02)), o, "front")
    tro, sho = G.build_legs(bpy.data.collections[COLL])
    close_crotch(tro, G.crotch)
    remap(tro, {"TROUSERS": C}); remap(sho, {"SHOE": "OXFORD"})
    parts["trousers"] = named(tro, o, "trousers"); parts["shoes"] = named(sho, o, "shoes")
    parts["hat"] = named(build_boater_hat([src_hair, head]), o, "hat")
    parts["hair"] = trimmed_hair(src_hair, o, derby_band, "HAIR")
    return parts


def close_loop(act):
    """Exact loop seam: the UAL walk loops end a few millimetres off in the arms. The difference
    last key - first key of every channel is taken out as a linear ramp over the clip (a quaternion
    whose last key is the negated first one is handled by its sign), and the last key is set to
    the first. Used on the NEW walk / crouch clips only."""
    f0, f1 = act.frame_range
    groups = {}
    for fc in iter_fcurves(act):
        groups.setdefault(fc.data_path, []).append(fc)
    worst = 0.0
    for dp, fcs in groups.items():
        sgn = 1.0
        if dp.endswith("rotation_quaternion") and len(fcs) == 4:
            if sum(fc.keyframe_points[0].co.y * fc.keyframe_points[-1].co.y for fc in fcs) < 0:
                sgn = -1.0
        for fc in fcs:
            kps = fc.keyframe_points
            if len(kps) < 2:
                continue
            first = kps[0].co.y
            d = kps[-1].co.y - sgn * first
            worst = max(worst, abs(d))
            if sgn > 0:
                for kp in kps:
                    w = (kp.co.x - f0) / (f1 - f0)
                    kp.co.y -= d * w; kp.handle_left.y -= d * w; kp.handle_right.y -= d * w
                kps[-1].co.y = first
            fc.update()
    print("LOOP", act.name, "largest end-start key difference removed", round(worst, 6))


def walk_report(arm, name="Walk"):
    """Loop seam and in-place check of a walk clip (the speed is measured in the bake, at the
    final scale). Also used by the woman and boy kits."""
    a = bpy.data.actions[name]
    f0, f1 = int(a.frame_range[0]), int(a.frame_range[1])
    arm.animation_data_create()
    arm.animation_data.action = a
    if hasattr(arm.animation_data, "action_slot") and len(getattr(a, "slots", [])):
        arm.animation_data.action_slot = a.slots[0]
    sc = bpy.context.scene
    mats = {}
    px = []
    for f in range(f0, f1 + 1):
        sc.frame_set(f); bpy.context.view_layer.update()
        px.append(arm.pose.bones["pelvis"].matrix.translation.copy())
        if f in (f0, f1):
            mats[f] = [pb.matrix.copy() for pb in arm.pose.bones]
    seam = max((m0.translation - m1.translation).length for m0, m1 in zip(mats[f0], mats[f1]))
    px = np.array([tuple(p) for p in px])
    print("WALK clip", name, f1 - f0, "frames; seam mm", round(seam * 1000, 4), "pelvis range x/y/z mm",
          [round(float(v) * 1000, 1) for v in (px.max(0) - px.min(0))])
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


def build_round2(G, sweeper_parts, arm):
    src_hair = sweeper_parts["hair"]; head = sweeper_parts["head"]
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    close_loop(bpy.data.actions["Walk"])
    parts = build_boater(G, src_hair, head)
    donor = bpy.data.objects["SRC_Body"]
    stage_weights_b2(parts, donor, arm, G.crotch, "jacket", "jacket")
    arm.data.pose_position = "POSE"
    poke_check([("PART_boater_trousers", "PART_boater_jacket", 0.77, 1.0),
                ("PART_boater_front", "PART_boater_jacket", 0.95, 1.40)], ("Idle", "Talk", "Walk"))
    tot = 0
    for k, ob in parts.items():
        t = tri_count(ob); tot += t
        print("PART boater", k, t)
    print("OUTFIT boater clothes", tot, "+ head", tri_count(head), "+ cut hands (bake)")
    walk_report(arm)
    return parts


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------
def build_all():
    new_file()
    with win_ctx():
        arm = stage_rig_x()
        build_sit(arm, reset=True)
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
        for k, ob in parts.items():
            tag(ob, "skin_man" if k in ("head", "hands") else ("props" if k == "broom" else OUTFIT))
        tot = 0
        for k, ob in parts.items():
            t = tri_count(ob); tot += t
            print("PART", k, t)
        print("TOTAL TRIS", tot)
        # batch 2 (after the sweeper, so his build is unchanged)
        global OUTFITS2
        OUTFITS2 = build_batch2(G, parts, arm)
        # batch 5 (after batch 2, so every earlier build is unchanged)
        global OUTFITS5
        OUTFITS5 = build_batch5(G, parts, arm)
        # round 2 (after batch 5, so every earlier build is unchanged)
        global OUTFITS_R2
        OUTFITS_R2 = build_round2(G, parts, arm)
        setup_tracks(arm)
        for o in bpy.data.collections[WORK].objects:
            o.hide_set(True)
        apron_check()
        bpy.ops.wm.save_mainfile()
    global LAST
    LAST = dict(G=G, arm=arm, parts=parts)
    return parts


if not globals().get("EXTRAS_LIB_ONLY"):
    PARTS = build_all()
