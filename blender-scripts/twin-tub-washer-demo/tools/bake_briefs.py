"""Blender 后台脚本：把 0.7kg 演示视频的同款内裤（tools/garments_07kg.py，原样复制）放进双筒内桶做布料模拟，
内桶碰撞体（桶壁、三条提升筋、桶底、门内挡板）按分镜里的 drumUpperRpm 转速曲线转动——与引擎里的内桶转角逐帧一致，
所以提升筋带起、翻落、脱水贴壁都由碰撞得到，不会穿模。

用法：Blender -b --factory-startup --python tools/bake_briefs.py -- <board.json> <clip名> <3D起始时间s> <帧数> <out_dir>
  先在“起始时刻的内桶转角”下静置下落 SETTLE 帧，得到自然堆在桶底的形状，再按转速曲线模拟 <帧数> 帧（第 0 帧 = 静置末态）。
输出 <out_dir>/<clip>.bin（float32，帧×顶点×3，内桶局部坐标：截面 x/y、y 向上，桶轴 +z 朝前，单位 m）
     <out_dir>/<clip>.json（帧数、起始时间、运动量）；首次运行另写 mesh.json（三角面索引与材质分组）。

内桶尺寸取自 build/rig_analysis.json：桶壁半径 95.2 mm、深 160 mm；三条提升筋内缘半径 87.4 mm，
竖版装配后（桶转角为 0 时）位于 210° / 90° / 330°，轴向 31–134 mm。Blender 内坐标 (X, Y, Z) = (x, −z, y)。
"""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import garments_07kg as G  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
BOARD, CLIP, T0, NF, OUTDIR = argv[0], argv[1], float(argv[2]), int(argv[3]), argv[4]
SETTLE = 90
FPS = 30
os.makedirs(OUTDIR, exist_ok=True)

R_WALL, DEPTH = 0.0952, 0.160
LIFTERS = [(210, 0.0874), (90, 0.0874), (330, 0.0874)]
LIFTER_W, LIFTER_A = 0.020, (0.0312, 0.1338)

board = json.load(open(BOARD))
RPM = board["tracks"]["drumUpperRpm"]


def integrate_rpm(keys, t):
    """与 web/js/timeline.js integrateRpm 相同：段内线性转速的精确积分（弧度）。"""
    ang = 0.0
    for (t0, r0), (t1, r1) in zip(keys, keys[1:]):
        if t <= t0:
            break
        dt = min(t, t1) - t0
        slope = (r1 - r0) / max(1e-6, t1 - t0)
        ang += (r0 * dt + 0.5 * slope * dt * dt) / 60 * math.pi * 2
        if t <= t1:
            return ang
    if t > keys[-1][0]:
        ang += keys[-1][1] / 60 * math.pi * 2 * (t - keys[-1][0])
    return ang


def to_bl(x, y, a):
    return Vector((x, -a, y))


def flat_brief():
    """0.7kg 同款内裤，单位矩阵下的平铺坐标与面（材质 0=面料，1=腰带）。"""
    bm = bmesh.new(); mats = G.brief(bm, Matrix.Identity(4))
    bm.verts.ensure_lookup_table(); bm.verts.index_update(); bm.faces.ensure_lookup_table()
    verts = [v.co.copy() for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    return verts, faces, mats


def wrap(v, r0, theta_c, axial, layer=0.8):
    """把平铺内裤沿桶截面圆弧卷起：宽度方向 → 圆周，前后片厚度 → 径向，内裤高度 → 桶轴。"""
    th = math.radians(theta_c) + v.x / r0
    r = r0 + v.z * layer
    return to_bl(r * math.cos(th), r * math.sin(th), axial(v.y))


# ---------- 场景 ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 1, SETTLE + NF
sc.render.fps = FPS

fv, ff, fm = flat_brief()
# 两条内裤：一条腰口朝前、一条腰口朝后，起始卷成两层不相交的圆弧（远离桶壁和提升筋），落下后自然堆在桶底
items = [dict(r0=0.058, theta=270, axial=lambda y: 0.153 + y * 0.95),
         dict(r0=0.074, theta=252, axial=lambda y: 0.007 - y * 0.95)]
phi0 = integrate_rpm(RPM, T0)
V, F, M = [], [], []
for it in items:
    base = len(V)
    V += [wrap(v, it["r0"], it["theta"], it["axial"]) for v in fv]
    F += [[base + i for i in f] for f in ff]
    M += fm
me = bpy.data.meshes.new("briefs"); me.from_pydata([tuple(v) for v in V], [], F); me.validate()
for p, k in zip(me.polygons, M):
    p.material_index = k; p.use_smooth = True
cloth_obj = bpy.data.objects.new("briefs", me); sc.collection.objects.link(cloth_obj)
# 0.7kg 同款软针织参数；子步与空气阻尼加大（从圆弧上方落到桶底、脱水时桶壁线速度约 1.6 m/s）
BEND = float(os.environ.get("BRIEF_BENDING", "0.6"))        # 0.7kg 为 0.1（丝绸感）；桶内堆叠时太软会折出纸巾般的碎褶，取接近棉针织的 0.6
SMOOTH_IT = int(os.environ.get("BRIEF_SMOOTH", "6"))        # 导出前平滑（拓扑不变）：去掉碎褶，相当于 0.7kg 渲染时的细分效果
P = {**G.SOFT, "quality": 15, "air": 2.0, "collision_quality": 6, "bending": BEND}
cl = cloth_obj.modifiers.new("cloth", "CLOTH"); s = cl.settings
s.quality = P["quality"]; s.mass = P["mass"]; s.air_damping = P["air"]
s.tension_stiffness = P["tension"]; s.compression_stiffness = P["tension"]; s.shear_stiffness = P["shear"]; s.bending_stiffness = P["bending"]
s.tension_damping = P["damping"]; s.compression_damping = P["damping"]; s.shear_damping = P["damping"]; s.bending_damping = 0.5
cs = cl.collision_settings; cs.collision_quality = P["collision_quality"]; cs.distance_min = 0.0015
cs.use_self_collision = True; cs.self_distance_min = 0.0012; cs.self_friction = 5
cl.point_cache.frame_start = 1; cl.point_cache.frame_end = SETTLE + NF
if SMOOTH_IT:
    sm = cloth_obj.modifiers.new("smooth", "SMOOTH"); sm.factor = 0.5; sm.iterations = SMOOTH_IT

# 碰撞体：与 0.7kg 工程 add_cloth.py 相同写法——bmesh 生成、单面碰撞（法线朝向衣物）、厚 4 mm、高摩擦；全部挂在 DRUM 空物体下随桶转动
drum = bpy.data.objects.new("DRUM", None); sc.collection.objects.link(drum)
def collider(name, bm, friction=20):
    m = bpy.data.meshes.new(name); bm.to_mesh(m); bm.free()
    o = bpy.data.objects.new(name, m); sc.collection.objects.link(o); o.parent = drum
    o.modifiers.new("collision", "COLLISION"); c = o.collision
    c.thickness_outer = 0.004; c.thickness_inner = 0.004; c.cloth_friction = friction; c.damping = 0.6
    c.use_culling = True; c.use_normal = True
    return o
AX = Matrix.Rotation(math.radians(90), 4, "X")   # 局部 +Z（桶轴）→ Blender −Y（朝前）
def tube(name, r, a0, a1, friction):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=r, radius2=r, depth=a1 - a0, matrix=AX @ Matrix.Translation((0, 0, (a0 + a1) / 2)))
    bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces))   # 法线朝内
    return collider(name, bm, friction)
tube("wall", R_WALL, -0.004, DEPTH + 0.004, 20)
tube("contain", 0.0990, -0.010, DEPTH + 0.010, 0)   # 外侧保护筒（同 0.7kg containment）
bm = bmesh.new()
for deg, rin in LIFTERS:   # 三条提升筋（法线朝外）
    th = math.radians(deg); c_, s_ = math.cos(th), math.sin(th)
    r = (rin + R_WALL) / 2; a = sum(LIFTER_A) / 2
    rot = Matrix(((c_, 0, -s_, 0), (0, 1, 0, 0), (s_, 0, c_, 0), (0, 0, 0, 1)))   # 局部 x→径向、y→桶轴、z→切向
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation(to_bl(r * c_, r * s_, a)) @ rot @ Matrix.Diagonal((R_WALL - rin, LIFTER_A[1] - LIFTER_A[0], LIFTER_W, 1)))
collider("lifters", bm)
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=R_WALL, matrix=AX)   # 桶底：法线朝前
collider("back", bm)
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=R_WALL, matrix=AX @ Matrix.Translation((0, 0, DEPTH - 0.002)))
bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces))   # 门内挡板：法线朝里
collider("front", bm)

# 内桶转角关键帧：绕 glTF +Z 转 φ = 绕 Blender +Y 转 −φ；静置段保持起始转角，之后逐帧跟随转速曲线（线性插值）
for f in range(1, SETTLE + NF + 1):
    t = T0 + max(0, f - SETTLE - 1) / FPS
    drum.rotation_euler = (0, -integrate_rpm(RPM, t), 0)
    drum.keyframe_insert("rotation_euler", frame=f)
for fc in drum.animation_data.action.fcurves:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

bpy.context.view_layer.update()   # 碰撞体在布料之后创建，先刷新依赖关系
sc.frame_set(1)
with bpy.context.temp_override(scene=sc):
    bpy.ops.ptcache.bake_all(bake=True)

# ---------- 导出：第 SETTLE+1 帧（= 3D 起始时刻）起共 NF 帧；Blender (X,Y,Z) → 内桶局部 (x, y, z) = (X, Z, −Y) ----------
frames = []; rmax = 0.0
for f in range(SETTLE + 1, SETTLE + NF + 1):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); ev = cloth_obj.evaluated_get(dg).to_mesh()
    a = np.empty(len(ev.vertices) * 3, dtype=np.float32); ev.vertices.foreach_get("co", a)
    cloth_obj.evaluated_get(dg).to_mesh_clear()
    a = a.reshape(-1, 3); out = np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(np.float32)
    rmax = max(rmax, float(np.hypot(out[:, 0], out[:, 1]).max()))
    frames.append(out)
arr = np.stack(frames)
arr.tofile(os.path.join(OUTDIR, f"{CLIP}.bin"))
info = {"clip": CLIP, "board_start": T0, "frames": NF, "bending": BEND, "smooth_iterations": SMOOTH_IT, "verts": int(arr.shape[1]), "settle_frames": SETTLE,
        "drum_angle_start_rad": phi0, "max_radius_m": rmax,
        "max_step_m": float(max(np.abs(arr[i] - arr[i - 1]).max() for i in range(1, len(arr)))) if len(arr) > 1 else 0.0,
        "axial_range_m": [float(arr[:, :, 2].min()), float(arr[:, :, 2].max())]}
json.dump(info, open(os.path.join(OUTDIR, f"{CLIP}.json"), "w"), ensure_ascii=False, indent=1)
mp = os.path.join(OUTDIR, "mesh.json")
if not os.path.exists(mp):   # 三角面，按材质（0 面料 / 1 腰带）分组
    tri = {0: [], 1: []}
    for f_, k in zip(F, M):
        for i in range(1, len(f_) - 1):
            tri[k] += [f_[0], f_[i], f_[i + 1]]
    json.dump({"verts": len(V), "groups": [{"material": "fabric", "index": tri[0]}, {"material": "band", "index": tri[1]}],
               "source": "tools/garments_07kg.py（0.7kg 广告工程 garments.py 原样复制）两条内裤"}, open(mp, "w"))
print("SIM_OK", json.dumps(info, ensure_ascii=False))
