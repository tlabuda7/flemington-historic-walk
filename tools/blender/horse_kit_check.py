"""
Standing horses - check of the EXPORTED file (assets/models/extras-horse.glb), for the reviewer.

Run in Blender (any file; nothing is kept, the imported objects are removed again):
    exec(open(r"<project>/tools/blender/horse_kit_check.py").read())

Re-imports the GLB and plays both clips on every mesh:
  * vertices skinned 100 % to `root` (strap ends on the vehicle, the tie weight, the rope end at
    the post) must not move;
  * the sole of each hoof: how far it moves from where it stood at frame 0 (in Idle the right
    hind tips onto the front edge of its hoof: its heel lifts, the front edge stays);
  * the lowest point of the mesh (nothing may sink into the road) and the loop seam.
"""
import bpy
import numpy as np

GLB = globals().get("HORSE_CHECK_GLB") or r"C:\Users\Tarik\AppFactory\Flemington Historic Walk\assets\models\extras-horse.glb"
TROT_STRIDE = 2.0          # metres per Trot cycle, as printed by horse_kit.py (stage C)


def _run():
    sc = bpy.context.scene
    before_o, before_a = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=GLB)
    new = [o for o in bpy.data.objects if o not in before_o]
    acts = [a for a in bpy.data.actions if a not in before_a]
    arm = next(o for o in new if o.type == "ARMATURE")
    print("CHECK", GLB)
    print("  joints", len(arm.data.bones), "| clips", [(a.name.split(".")[0], (a.frame_range[1] - a.frame_range[0]) / sc.render.fps) for a in acts])

    def assign(act):
        arm.animation_data_create()
        arm.animation_data.action = act
        if hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
            arm.animation_data.action_slot = act.slots[0]

    def eval_co(ob):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.array([(ob.matrix_world @ v.co)[:] for v in me.vertices])
        ev.to_mesh_clear()
        return co

    for ob in sorted([o for o in new if o.type == "MESH" and o.vertex_groups], key=lambda o: o.name):
        base = ob.name.split(".")[0]
        rest = np.array([(ob.matrix_world @ v.co)[:] for v in ob.data.vertices])
        gi = {g.index: g.name for g in ob.vertex_groups}
        rootv = np.array([any(gi[g.group] == "root" and g.weight > 0.999 for g in v.groups) for v in ob.data.vertices])
        sole = rest[:, 2] < 0.004
        for act in acts:
            assign(act)
            f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
            first = last = None
            mx_root, zmin, mx_sole, mn_sole = 0.0, 9.0, {}, {}
            for f in range(f0, f1 + 1):
                sc.frame_set(f)
                co = eval_co(ob)
                if first is None:
                    first = co
                if rootv.any():
                    mx_root = max(mx_root, float(np.abs(co[rootv] - rest[rootv]).max()))
                d = np.linalg.norm(co[sole] - first[sole], axis=1)
                legs = [("F" if y < 0 else "H") + ("L" if x > 0 else "R") for x, y in rest[sole][:, :2]]
                for key in set(legs):
                    dd = d[[k == key for k in legs]]
                    mx_sole[key] = max(mx_sole.get(key, 0.0), float(dd.max()))
                    mn_sole[key] = max(mn_sole.get(key, 0.0), float(dd.min()))
                zmin = min(zmin, float(co[:, 2].min()))
                last = co
            seam = float(np.linalg.norm(last - first, axis=1).max())
            print("  %-10s %-8s root-skinned verts %3d move %.2f mm | sole: most-moved point / least-moved point mm %s | lowest z %.1f mm | seam %.2f mm"
                  % (base, act.name.split(".")[0], int(rootv.sum()), mx_root * 1000,
                     {k: (round(mx_sole[k] * 1000, 1), round(mn_sole[k] * 1000, 1)) for k in sorted(mx_sole)}, zmin * 1000, seam * 1000))
    trot = next((a for a in acts if a.name.split(".")[0] == "Trot"), None)
    if trot is not None:
        # Trot (in place): while a hoof is planted its sole must move back at TROT_STRIDE per cycle.
        # Sampled 4x per frame (the file's keys are linear, as the web plays them).
        assign(trot)
        f0, f1 = int(trot.frame_range[0]), int(trot.frame_range[1])
        n, sub = f1 - f0, 4
        for ob in sorted([o for o in new if o.type == "MESH" and o.vertex_groups and o.name.split(".")[0] in ("drive", "drive_lo")], key=lambda o: o.name):
            rest = np.array([(ob.matrix_world @ v.co)[:] for v in ob.data.vertices])
            sole = rest[:, 2] < 0.004
            legs = np.array([("F" if y < 0 else "H") + ("L" if x > 0 else "R") for x, y in rest[sole][:, :2]])
            tr = {k: [] for k in sorted(set(legs))}
            zmin, body = 9.0, []
            for k in range(n * sub):
                sc.frame_set(f0 + k // sub, subframe=(k % sub) / sub)
                co = eval_co(ob)
                zmin = min(zmin, float(co[:, 2].min()))
                body.append(float(co[:, 2].max()))
                for key in tr:
                    pts = co[sole][legs == key]
                    tr[key].append((k / (n * sub), float(pts[:, 1].mean()), float(pts[:, 2].max()), float(pts[:, 2].min())))
            out = {}
            for key, rows in tr.items():
                a = np.array(rows)
                down = a[:, 2] < 0.0015                              # the whole sole flat on the road (1.5 mm): the stance
                                                                     # without the last quarter frame of the landing
                u = a[down, 0]
                u = np.where(u - u.min() > 0.5, u - 1.0, u)          # a stance that wraps round the loop
                y = a[down, 1]
                slope = float(np.polyfit(u, y, 1)[0])
                res = y - TROT_STRIDE * u
                out[key] = (round(1000 * float(res.max() - res.min()), 1), round(slope, 3), round(float(down.mean()), 2),
                            round(1000 * float(a[:, 3].max()), 0))
            print("  %-10s Trot: per hoof (slide of the flat-planted sole against a road moving %.2f m per cycle, mm; measured m per cycle; "
                  "share of the cycle flat on the road; highest lift of the sole mm) %s | lowest z %.1f mm | top of the mesh bobs %.1f cm"
                  % (ob.name.split(".")[0], TROT_STRIDE, out, zmin * 1000, 100 * (max(body) - min(body))))
        ob = next(o for o in new if o.name.split(".")[0] == "drive")
        rest = np.array([(ob.matrix_world @ v.co)[:] for v in ob.data.vertices])
        sole = rest[:, 2] < 0.004
        legs = np.array([("F" if y < 0 else "H") + ("L" if x > 0 else "R") for x, y in rest[sole][:, :2]])
        seq = []
        for f in range(f0, f1):
            sc.frame_set(f)
            co = eval_co(ob)
            seq.append("".join("X" if co[sole][legs == key][:, 2].max() < 0.0015 else "." for key in ("FL", "HR", "FR", "HL")))
        print("  Trot footfalls per frame (FL HR FR HL; X = flat on the road):", " ".join(seq))
    for o in new:
        bpy.data.objects.remove(o)
    for a in acts:
        bpy.data.actions.remove(a)
    for blk in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials):
        for d in list(blk):
            if d.users == 0:
                blk.remove(d)
    sc.frame_set(0)


_run()
