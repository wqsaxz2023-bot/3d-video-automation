"""桶内落定姿态解算（v5：只用一条粉色内裤，从桶内低处斜放的初始姿态自然塌落到桶底；其余三件在内存中分离删除，粉色内裤形状不改）。
参数：-- <输出目录> <garments 目录> <倾斜度> <绕竖轴转角> <最低点Z> <帧数>
同一 CLOTHES 网格（2 条内裤 + 2 只袜子），按真实桶口几何重新做布料落入。
源 .blend 只读打开、不保存；输出到新目录。网格形状不改，只做刚体摆位（旋转 + 平移）作为初始状态。

与旧试验片的区别：
- 去掉隐形漏斗 FUNNEL_COLLIDER 与盖板 CAP_COLLIDER（旧漏斗按 r=0.094 做，真实桶口内缘约 r=0.078，会造成穿插）。
- 新增真实零件碰撞体：桶口白圈 g77、浅灰口沿 g60、机身 g61、内桶平衡圈 g34（同一 OBJ 连通分量编号，与 Studio partmap 一致），
  只截取桶口附近（Blender Z 0.22–0.45、半径 < 0.2m）的面，减少计算量。内桶壁与桶底仍用旧代理 BASKET_COLLIDER（r=0.093）。
- 初始摆位：每件衣物按主成分轴竖立（内裤 24cm 长边竖直，水平投影约 15×1.4cm，可穿过约 15.6cm 的桶口），居中于桶口上方，错开高度依次落下。
- 布料参数沿用旧试验片（quality 10、mass 0.15、tension 10、shear 5、bending 0.1、air 5、自碰撞）。上盖动画在 2.5 s 后开始合盖，本小样只解算 0–2.4 s。

输出（产品坐标）：<out>/drop_v2_hq.bin / .json / _mesh.json，求值链同 export_clothes_hq.py（边界平滑 → 细分 1 级 → 加厚 0.7mm），
以及 drop_v4_check.json（每帧衣物顶点与桶口零件的最近距离统计）。
用法：<Blender> -b scene_pilot_cloth.blend --factory-startup --disable-autoexec --python-exit-code 1 -P sim_drop_v2.py -- <输出目录> <garments 目录>
"""
import bpy, bmesh, sys, os, json, math, hashlib, time
import numpy as np
from mathutils import Matrix, Vector, Euler
from mathutils.kdtree import KDTree

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, GDIR = argv[0], argv[1]
TILT, YAW, ZMIN, NFA = float(argv[2]), float(argv[3]), float(argv[4]), int(argv[5])
os.makedirs(OUT, exist_ok=True)
NAME = os.path.basename(os.path.normpath(OUT))
NF = NFA
t0 = time.time()
sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = NF
O = bpy.data.objects
o = O["CLOTHES"]; me = o.data
mj = json.load(open(os.path.join(GDIR, "mesh.json"))); flat = json.load(open(os.path.join(GDIR, "flat_layout.json")))
vg_of = np.array(mj["vertGarment"])

# —— 去掉旧漏斗与盖板碰撞 ——
for n in ("FUNNEL_COLLIDER", "CAP_COLLIDER"):
    x = O.get(n)
    if x and "collision" in x.modifiers: x.modifiers.remove(x.modifiers["collision"])

# —— 真实桶口零件碰撞体（截取桶口区域）——
def crop_collider(src_names, name):
    bm = bmesh.new()
    for sn in src_names:
        s = O.get(sn)
        if not s: print("缺零件", sn, flush=True); continue
        tmp = bmesh.new(); tmp.from_mesh(s.data); tmp.transform(s.matrix_world)
        dele = [f for f in tmp.faces if not any(0.22 < v.co.z < 0.45 and math.hypot(v.co.x, v.co.y) < 0.2 for v in f.verts)]
        bmesh.ops.delete(tmp, geom=dele, context="FACES")
        m = bpy.data.meshes.new("tmp"); tmp.to_mesh(m); tmp.free(); bm.from_mesh(m); bpy.data.meshes.remove(m)
    m = bpy.data.meshes.new(name); bm.to_mesh(m); bm.free()
    c = bpy.data.objects.new(name, m); sc.collection.objects.link(c)
    mod = c.modifiers.new("collision", "COLLISION"); cs = c.collision
    cs.thickness_outer = 0.003; cs.thickness_inner = 0.003; cs.cloth_friction = 8; cs.damping = 0.6; cs.use_culling = False
    c.hide_render = True
    print("碰撞体", name, len(m.vertices), "顶点", len(m.polygons), "面", flush=True)
    return c
rim = crop_collider(["g77", "g60", "g61", "g34"], "RIM_COLLIDER_REAL")
rimV = np.array([rim.matrix_world @ v.co for v in rim.data.vertices])
r_rim = np.hypot(rimV[:, 0], rimV[:, 1])
prof = {}
for z, r in zip(rimV[:, 2], r_rim):
    b = round(z * 200) / 200; prof[b] = min(prof.get(b, 9), r)
print("桶口内缘最小半径（Z→r）", [(k, round(v, 4)) for k, v in sorted(prof.items()) if 0.27 <= k <= 0.36], flush=True)

# —— 初始摆位：刚体旋转 + 平移（不改形状）——
co = np.array([v.co[:] for v in me.vertices])                     # Blender 坐标（物体变换为单位阵）
# v3：起点在 D1 机位画面上沿以外（画面上沿在桶口上方约 0.45m 处），衣物从画面外落入；内裤平面法线朝向机位方位（Blender 方位约 -55°），
# 空中能看到轮廓；内裤仍竖立（24cm 腰宽方向竖直），因为正放时宽于桶口（约 15.6cm）会挂在口沿上
# v4：只放粉色内裤。腰宽（24cm）方向从竖直倾斜约 40°（水平投影约 15cm，可过桶口），平面法线朝向机位方位，起点在画面上沿以外
PLACE = [  # 衣物号, 竖直的轴（0=最长,1=中,2=最短）, 绕竖轴转角(度), 倾斜(度), 最低点 Z
    (1, 0, YAW, TILT, ZMIN),
]
KEEP = 1
for g, up, yaw, tilt, zmin in PLACE:   # 倾斜绕“法线”轴（Euler x），使竖轴偏离竖直
    idx = np.where(vg_of == g)[0]; P = co[idx]; c = P.mean(0)
    w, V = np.linalg.eigh(np.cov((P - c).T)); ax = [V[:, 2], V[:, 1], V[:, 0]]       # 长、中、短
    u = ax[up]; n = ax[2] if up != 2 else ax[1]; s_ = np.cross(u, n)
    Rsrc = np.stack([n, s_, u])                                            # 行：x←法线, y←另一轴, z←竖轴
    Rz = np.array(Euler((math.radians(tilt), 0, math.radians(yaw))).to_matrix())
    Q = (P - c) @ Rsrc.T @ Rz.T
    Q[:, 2] -= Q[:, 2].min(); Q += np.array([0.0, 0.0, zmin])
    Q[:, :2] -= Q[:, :2].mean(0)                                            # 水平居中于桶口轴线
    co[idx] = Q
    print("摆位", g, "水平投影(cm)", np.round((Q[:, :2].max(0) - Q[:, :2].min(0)) * 100, 1), "高(cm)", round((Q[:, 2].max() - Q[:, 2].min()) * 100, 1), flush=True)
# 基础形状 = 新初始位置；布料静止形状 = 原网格（刚体摆位不改边长）
for v, p_ in zip(me.vertices, co): v.co = p_
cl = o.modifiers["cloth"]
with bpy.context.temp_override(point_cache=cl.point_cache):   # 旧缓存已烘焙在 .blend 内，必须先释放，否则 frame_set 只回放旧结果
    bpy.ops.ptcache.free_bake()
cl.point_cache.frame_start = 1; cl.point_cache.frame_end = NF
print("旧缓存已释放", cl.point_cache.is_baked, flush=True)

# —— 源工程成片求值链（同 export_clothes_hq.py）+ UV ——
uvl = me.uv_layers.new(name="knit")
co0 = np.array(mj["rest"]).reshape(-1, 3)
uvv = np.zeros((len(co0), 2))
for i, g in enumerate(vg_of):
    R = np.array(flat[g]["R"]); c = np.array(flat[g]["c"]); d = co0[i] - c
    uvv[i] = [R[0] @ d / 0.011, R[2] @ d / 0.011]
for lp in me.loops: uvl.data[lp.index].uv = uvv[lp.vertex_index]
# 只保留粉色内裤：其余三件的顶点在内存里删除（连通部件分离，不改保留件的形状）；源文件不保存
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.where(vg_of != KEEP)[0]], context="VERTS"); bm.to_mesh(me); bm.free(); me.update()
print("保留顶点", len(me.vertices), flush=True)
bm = bmesh.new(); bm.from_mesh(me); bnd = [v.index for v in bm.verts if v.is_boundary]; bm.free()
vg = o.vertex_groups.new(name="edge"); vg.add(bnd, 1.0, "REPLACE")
sm = o.modifiers.new("edge_smooth", "SMOOTH"); sm.factor = 0.65; sm.iterations = 10; sm.vertex_group = "edge"
with bpy.context.temp_override(object=o, active_object=o):
    bpy.ops.object.modifier_move_to_index(modifier="edge_smooth", index=1)
sub = o.modifiers["smooth"]; sub.levels = sub.render_levels; sub.show_viewport = True
o.modifiers["thickness"].show_viewport = True

# —— 逐帧解算 + 导出 + 检查 ——
kd = KDTree(len(rimV))
for i, p in enumerate(rimV): kd.insert(Vector(p), i)
kd.balance()
frames, topo, check = [], None, []
for f in range(1, NF + 1):
    sc.frame_set(f)
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    if topo is None:
        m.calc_loop_triangles()
        tris = np.empty(len(m.loop_triangles) * 3, np.int32); m.loop_triangles.foreach_get("vertices", tris)
        tmat = np.empty(len(m.loop_triangles), np.int32); m.loop_triangles.foreach_get("material_index", tmat)
        uv = np.zeros((len(m.vertices), 2)); cnt = np.zeros(len(m.vertices)); ul = m.uv_layers.get("knit")
        for lp in m.loops: uv[lp.vertex_index] += ul.data[lp.index].uv; cnt[lp.vertex_index] += 1
        topo = (tris, tmat, uv / np.maximum(cnt, 1)[:, None])
    a = np.empty(len(m.vertices) * 3, np.float32); m.vertices.foreach_get("co", a); ev.to_mesh_clear()
    a = a.reshape(-1, 3)
    near = 0; dmin = 9.0
    sel = np.where((a[:, 2] > 0.22) & (a[:, 2] < 0.45) & (np.hypot(a[:, 0], a[:, 1]) < 0.2))[0]
    for i in sel[::2]:
        _, _, d = kd.find(Vector(a[i])); dmin = min(dmin, d); near += d < 0.0025
    r = np.hypot(a[:, 0], a[:, 1])
    check.append({"f": f, "t": round((f - 1) / 30, 3), "near2_5mm": int(near), "minDist_mm": round(dmin * 1000, 2), "zMin": round(float(a[:, 2].min()), 4), "zMax": round(float(a[:, 2].max()), 4),
                  "outsideBasketBelowRim": int(((r > 0.0935) & (a[:, 2] < 0.28)).sum())})
    frames.append(np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1))
    if f % 12 == 0: print("帧", f, check[-1], f"{time.time() - t0:.0f}s", flush=True)
arr = np.stack(frames).astype(np.float32); arr.tofile(os.path.join(OUT, NAME + "_hq.bin"))
tris, tmat, uv = topo
json.dump({"verts": int(arr.shape[1]), "tris": tris.tolist(), "triMat": tmat.tolist(), "uv": np.round(uv, 4).reshape(-1).tolist()}, open(os.path.join(OUT, NAME + "_hq_mesh.json"), "w"))
src = bpy.data.filepath
json.dump({"clip": NAME + "_hq", "params": {"tilt": TILT, "yaw": YAW, "zmin": ZMIN}, "source": src, "sourceSha256": hashlib.sha256(open(src, "rb").read()).hexdigest(), "frameRange": [1, NF], "fps": 30, "frames": NF, "verts": int(arr.shape[1]),
           "binSha256": hashlib.sha256(arr.tobytes()).hexdigest(), "placement": PLACE, "colliders": ["RIM_COLLIDER_REAL(g77,g60,g61,g34 截取)", "BASKET_COLLIDER(旧代理)"], "removed": ["FUNNEL_COLLIDER", "CAP_COLLIDER"],
           "chain": "cloth(重新解算) → edge_smooth → subsurf L1 → solidify 0.7mm", "seconds": round(time.time() - t0, 1)}, open(os.path.join(OUT, NAME + "_hq.json"), "w"), ensure_ascii=False)
json.dump(check, open(os.path.join(OUT, NAME + "_check.json"), "w"), ensure_ascii=False, indent=0)
print("SIM_DONE", arr.shape, f"{time.time() - t0:.0f}s", flush=True)
