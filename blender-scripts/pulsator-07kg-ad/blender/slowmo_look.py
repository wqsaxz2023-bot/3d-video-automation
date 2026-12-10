"""慢镜头水下机位的画面调整（不影响已烘焙的布料）：机位改为水中平视、浅景深虚化桶壁（避免桶壁/桶底密集小孔成为画面主体）、
水体更浓的蓝色纵深、弱运动模糊。用法: Blender -b scene_slowmo.blend --python blender/slowmo_look.py -- --out build/scene_slowmo_look.blend [json 覆盖]
"""
import bpy, sys, json, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[argv.index("--out") + 1]; OV = json.loads(argv[argv.index("--ov") + 1]) if "--ov" in argv else {}
sc = bpy.context.scene; cam = sc.camera; tgt = cam.constraints[0].target
def P(x, y, z): return Vector((x, -z, y))
K = OV.get("cam", [{"f": 1, "pos": [0.0, 0.205, 0.08], "target": [0.0, 0.2, -0.05], "lens": 24}, {"f": sc.frame_end, "pos": [0.006, 0.207, 0.076], "target": [0.0, 0.2, -0.05], "lens": 25}])
for o in (cam, tgt): o.animation_data_clear()
cam.data.animation_data_clear()
for k in K:
    cam.location = P(*k["pos"]); cam.keyframe_insert("location", frame=k["f"])
    tgt.location = P(*k["target"]); tgt.keyframe_insert("location", frame=k["f"])
    cam.data.lens = k["lens"]; cam.data.keyframe_insert("lens", frame=k["f"])
cam.data.shift_x = 0.0
if OV.get("track"):   # 机位在桶轴上不动，镜头方向跟着衣物（每帧取衣物主体的方位与距离，平滑后写关键帧；对焦距离同步）
    import numpy as np
    o = bpy.data.objects["CLOTHES"]; T = OV["track"]; rows = []
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg); me = ev.to_mesh()
        V = np.array([v.co[:] for v in me.vertices]); ev.to_mesh_clear()
        ang = np.arctan2(V[:, 1], V[:, 0]); h, edges = np.histogram(ang, bins=36, range=(-np.pi, np.pi))
        k = int(np.argmax(np.convolve(np.r_[h[-2:], h, h[:2]], np.ones(5), "valid")))   # 衣物最多的方向（5 格平滑）
        a0 = (edges[k] + edges[k + 1]) / 2; sel = np.abs(np.angle(np.exp(1j * (ang - a0)))) < 0.6
        c = V[sel].mean(0) if sel.any() else V.mean(0)
        rows.append([math.atan2(c[1], c[0]), c[2], math.hypot(c[0], c[1])])
    R = np.array(rows); R[:, 0] = np.unwrap(R[:, 0])
    ker = np.ones(T.get("smooth", 9)) / T.get("smooth", 9)
    pad = lambda x: np.convolve(np.r_[[x[0]] * 4, x, [x[-1]] * 4], ker, "valid")
    A, Z, D = pad(R[:, 0]), pad(R[:, 1]), pad(R[:, 2])
    tgt.animation_data_clear(); cam.data.animation_data_clear()
    for i, f in enumerate(range(sc.frame_start, sc.frame_end + 1)):
        tgt.location = (math.cos(A[i]) * 0.09, math.sin(A[i]) * 0.09, Z[i] + T.get("tilt", 0.02)); tgt.keyframe_insert("location", frame=f)
        cam.data.dof.focus_distance = max(0.03, D[i] - T.get("focus_back", 0.0)); cam.data.dof.keyframe_insert("focus_distance", frame=f)
        cam.data.lens = T.get("lens", 22); cam.data.keyframe_insert("lens", frame=f)
    print("track OK", R[:3].round(3).tolist())
d = cam.data.dof; d.use_dof = True; d.focus_distance = OV.get("focus", 0.07); d.aperture_fstop = OV.get("fstop", 1.4)
if OV.get("focus_obj"):   # 对焦跟随指定物体（漂浮衣物）：每帧取相机到物体中心的距离
    fo = bpy.data.objects[OV["focus_obj"]]
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f); d.focus_distance = (fo.matrix_world.translation - cam.matrix_world.translation).length + OV.get("focus_off", 0.0)
        d.keyframe_insert("focus_distance", frame=f)
m = bpy.data.materials["water"]
for n in m.node_tree.nodes:
    if n.type == "PRINCIPLED_VOLUME": n.inputs["Density"].default_value = OV.get("density", 7.0)
sc.render.motion_blur_shutter = OV.get("shutter", 0.06)
# 背景减噪：桶壁孔洞在近景里是密集亮点（对密集恐惧症观众不友好）→ 隐藏孔后面被照亮的外桶，桶壁改为偏暗的缎面不锈钢，配合浅景深虚化
for n in OV.get("hide", ["g0", "g77"]):
    ob = bpy.data.objects.get(n)
    if ob: ob.hide_render = True
for mn in ("stainless_drum_wall", "stainless_polished"):
    mm = bpy.data.materials.get(mn)
    if mm:
        b_ = mm.node_tree.nodes["Principled BSDF"]; b_.inputs["Roughness"].default_value = OV.get("wall_rough", 0.42)
        k = OV.get("wall_dark", 0.35)
        if not b_.inputs["Base Color"].links: b_.inputs["Base Color"].default_value = (0.86 * k, 0.86 * k, 0.86 * k, 1)
        else:
            mixn = b_.inputs["Base Color"].links[0].from_node
            try: mixn.inputs[6].default_value = (0.86 * k, 0.86 * k, 0.86 * k, 1)
            except Exception: pass
if OV.get("backer", True):   # 桶壁孔后面放一圈哑光深色筒：孔与筋条格栅透出的是暗色而不是外面的灯光（不出现成排的亮点）
    import bmesh
    from mathutils import Matrix
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=0.1015, radius2=0.1015, depth=0.2, matrix=Matrix.Translation((0, 0, 0.2)))
    bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=0.1015, matrix=Matrix.Translation((0, 0, 0.112)))
    bme = bpy.data.meshes.new("HOLE_BACKER"); bm.to_mesh(bme); bm.free()
    bk = bpy.data.objects.new("HOLE_BACKER", bme); sc.collection.objects.link(bk)
    bmat = bpy.data.materials.new("hole_backer"); bmat.use_nodes = True; bb = next(n for n in bmat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bb.inputs["Base Color"].default_value = OV.get("backer_color", (0.012, 0.02, 0.03, 1)); bb.inputs["Roughness"].default_value = 1.0
    bme.materials.append(bmat)
dk = None
for n in OV.get("dark_objs", []):   # 水面以上被洗涤灯照亮的白色零件（如外桶上圈 g79）在慢镜头顶部成一块亮斑 → 本镜头压暗
    ob = bpy.data.objects.get(n)
    if not ob: continue
    if dk is None:
        dk = bpy.data.materials.new("slowmo_dark"); dk.use_nodes = True
        db = next(x for x in dk.node_tree.nodes if x.type == "BSDF_PRINCIPLED"); db.inputs["Base Color"].default_value = (0.015, 0.04, 0.065, 1); db.inputs["Roughness"].default_value = 1.0
    for sl in ob.material_slots: sl.link = "OBJECT"; sl.material = dk
w = sc.world.node_tree.nodes["Background"]; w.inputs["Color"].default_value = (0.02, 0.06, 0.1, 1)
# 水面不要闪烁的亮点（细碎高光对密集恐惧症观众不友好）：去掉水面波纹凹凸；桶口白色格孔圈压暗
for n in bpy.data.materials["water"].node_tree.nodes:
    if n.type == "BUMP": n.inputs["Strength"].default_value = 0.0
    if n.type == "BSDF_GLOSSY":
        n.inputs["Roughness"].default_value = 0.35
        if "surface_gloss" in OV: g_ = OV["surface_gloss"]; n.inputs["Color"].default_value = (g_, g_, g_, 1)   # 水下看水面的倒影减弱（不出现衣物的白色倒影）
for mn in ("basket_ring_white", "tub_white_plastic"):
    mm = bpy.data.materials.get(mn)
    if mm: mm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.2, 0.22, 1)
for fc in (sc.world.node_tree.animation_data.action.fcurves if sc.world.node_tree.animation_data and sc.world.node_tree.animation_data.action else []):
    pass
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("look OK", OUT)
