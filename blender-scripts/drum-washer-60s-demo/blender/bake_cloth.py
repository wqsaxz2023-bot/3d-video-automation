"""衣物布料模拟（Blender 后台）：0.7kg 同款内裤 / 袜子（tools/garments_07kg.py 原样复制）放进滚筒，
内桶碰撞体（桶壁、三条提升筋、桶底、门内挡板）按分镜 rpm 曲线转动。改写自 双桶洗衣机_功能演示/tools/bake_briefs.py。
甩干段转速在模拟里限到 ±160 转/分（衣物已贴壁，再快布料会穿模）；渲染时按“实际转角 − 模拟转角”把衣物刚体转回，衣物与滚筒同步。
从 t_in 起就是可见的：先在桶上方圆弧处放开，自然落到桶底（= 画面里“放进去”的那一下）。
输出 build/cloth/<kind>_<drum>.bin（float32，帧×顶点×3，滚筒局部坐标：截面 x/y、y 向上，桶轴 +z 朝前，0 = 桶底；30fps）
     build/cloth/<kind>_<drum>.json（起始时间、帧数、模拟转速曲线、网格面与材质、颜色）
用法：Blender -b --factory-startup --python blender/bake_cloth.py -- <kind> <drum> [--t1 54]
"""
import bpy, bmesh, sys, os, json, math
import numpy as np
from pathlib import Path
from mathutils import Vector, Matrix
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "tools"))
import garments_07kg as G
argv = sys.argv[sys.argv.index("--") + 1:]
KIND, DRUM = argv[0], argv[1]
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
B = json.load(open(ROOT / f"config/board_{KIND}.json"))
GS = B["garments"][DRUM]; T0 = GS["t_in"]; T1 = float(arg("--t1", GS["visible"][1])); FPS = 30
NF = int(round((T1 - T0) * FPS)) + 1
OUT = ROOT / "build/cloth"; OUT.mkdir(parents=True, exist_ok=True)
R_WALL, DEPTH = 0.0952, 0.160
LIFTERS = [(210, 0.0874), (90, 0.0874), (330, 0.0874)]
LIFTER_W, LIFTER_A = 0.020, (0.0312, 0.1338)
CAP = 160.0
RPM = [[t, max(-CAP, min(CAP, v))] for t, v in B["rpm"][DRUM]]

def integrate_rpm(keys, t):
    ang = 0.0
    for (t0, r0), (t1, r1) in zip(keys, keys[1:]):
        if t <= t0: break
        dt = min(t, t1) - t0; slope = (r1 - r0) / max(1e-6, t1 - t0)
        ang += (r0 * dt + 0.5 * slope * dt * dt) / 60 * math.pi * 2
        if t <= t1: return ang
    if t > keys[-1][0]: ang += keys[-1][1] / 60 * math.pi * 2 * (t - keys[-1][0])
    return ang

def to_bl(x, y, a): return Vector((x, -a, y))

def wrap(v, r0, theta_c, axial, layer=0.8):
    th = math.radians(theta_c) + v.x / r0; r = r0 + v.z * layer
    return to_bl(r * math.cos(th), r * math.sin(th), axial(v.y))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.frame_start, sc.frame_end = 1, NF; sc.render.fps = FPS
bm = bmesh.new(); face_mat = []; colors = []
briefs = [it for it in GS["items"] if it["kind"] == "brief"]; socks = [it for it in GS["items"] if it["kind"] == "sock"]
B_PLACE = [dict(r0=0.058, theta=270, axial=lambda y: 0.153 + y * 0.95), dict(r0=0.074, theta=252, axial=lambda y: 0.007 - y * 0.95)]
for k, it in enumerate(briefs):
    tmp = bmesh.new(); mats = G.brief(tmp, Matrix.Identity(4)); tmp.verts.ensure_lookup_table(); tmp.verts.index_update(); tmp.faces.ensure_lookup_table()
    pl = B_PLACE[k % 2]; vm = {}
    for v in tmp.verts: vm[v.index] = bm.verts.new(wrap(v.co, pl["r0"], pl["theta"], pl["axial"]))
    ci = len(colors); colors.append(it["color"])
    for f, m in zip(tmp.faces, mats):
        bm.faces.new([vm[v.index] for v in f.verts]); face_mat.append(ci * 2 + m)
    tmp.free()
for k, it in enumerate(socks):   # 袜子：沿桶轴方向放在桶上半部不同方位，落下后堆在桶底
    th = math.radians(60 + 60 * k); r = 0.045
    rot = Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Rotation(th + math.pi / 2, 4, "Y")
    M = Matrix.Translation(to_bl(r * math.cos(th), r * math.sin(th) + 0.01, 0.135)) @ Matrix.Rotation(-th, 4, "Y") @ Matrix.Rotation(math.radians(-90 + 15 * k), 4, "X").inverted()
    n0 = len(bm.verts); tmp = bmesh.new(); mats = G.sock(tmp, Matrix.Identity(4)); tmp.verts.ensure_lookup_table(); tmp.verts.index_update(); tmp.faces.ensure_lookup_table()
    # 袜子局部：袜筒沿 −y、脚掌沿 +z → 桶内：袜筒沿桶轴（朝里），脚掌朝下；整体缩到桶内
    vm = {}
    for v in tmp.verts:
        x, y, z = v.co
        vm[v.index] = bm.verts.new(to_bl(r * math.cos(th) + x * math.cos(th + math.pi / 2) * 1.0 + z * 0.35 * math.cos(th), r * math.sin(th) + 0.012 + x * math.sin(th + math.pi / 2) + z * 0.35 * math.sin(th), 0.145 + y * 0.95))
    ci = len(colors); colors.append(it["color"])
    for f, m in zip(tmp.faces, mats):
        bm.faces.new([vm[v.index] for v in f.verts]); face_mat.append(ci * 2 + m)
    tmp.free()
me = bpy.data.meshes.new("garments"); bm.to_mesh(me); bm.free(); me.validate()
for p, k in zip(me.polygons, face_mat): p.material_index = k; p.use_smooth = True
F = [list(p.vertices) for p in me.polygons]; FM = [p.material_index for p in me.polygons]
cloth_obj = bpy.data.objects.new("garments", me); sc.collection.objects.link(cloth_obj)
P = {**G.SOFT, "quality": 15, "air": 2.0, "collision_quality": 6, "bending": 0.6}
cl = cloth_obj.modifiers.new("cloth", "CLOTH"); s = cl.settings
s.quality = P["quality"]; s.mass = P["mass"]; s.air_damping = P["air"]
s.tension_stiffness = P["tension"]; s.compression_stiffness = P["tension"]; s.shear_stiffness = P["shear"]; s.bending_stiffness = P["bending"]
s.tension_damping = P["damping"]; s.compression_damping = P["damping"]; s.shear_damping = P["damping"]; s.bending_damping = 0.5
cs = cl.collision_settings; cs.collision_quality = P["collision_quality"]; cs.distance_min = 0.0015
cs.use_self_collision = True; cs.self_distance_min = 0.0012; cs.self_friction = 5
cl.point_cache.frame_start = 1; cl.point_cache.frame_end = NF
sm = cloth_obj.modifiers.new("smooth", "SMOOTH"); sm.factor = 0.5; sm.iterations = 6

drum = bpy.data.objects.new("DRUM", None); sc.collection.objects.link(drum)
def collider(name, bm, friction=20):
    m = bpy.data.meshes.new(name); bm.to_mesh(m); bm.free()
    o = bpy.data.objects.new(name, m); sc.collection.objects.link(o); o.parent = drum
    o.modifiers.new("collision", "COLLISION"); c = o.collision
    c.thickness_outer = 0.004; c.thickness_inner = 0.004; c.cloth_friction = friction; c.damping = 0.6; c.use_culling = True; c.use_normal = True
    return o
AX = Matrix.Rotation(math.radians(90), 4, "X")
def tube(name, r, a0, a1, friction):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=r, radius2=r, depth=a1 - a0, matrix=AX @ Matrix.Translation((0, 0, (a0 + a1) / 2)))
    bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces)); return collider(name, bm, friction)
tube("wall", R_WALL, -0.004, DEPTH + 0.004, 20); tube("contain", 0.0990, -0.010, DEPTH + 0.010, 0)
bm = bmesh.new()
for deg, rin in LIFTERS:
    th = math.radians(deg); c_, s_ = math.cos(th), math.sin(th); r = (rin + R_WALL) / 2; a = sum(LIFTER_A) / 2
    rot = Matrix(((c_, 0, -s_, 0), (0, 1, 0, 0), (s_, 0, c_, 0), (0, 0, 0, 1)))
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation(to_bl(r * c_, r * s_, a)) @ rot @ Matrix.Diagonal((R_WALL - rin, LIFTER_A[1] - LIFTER_A[0], LIFTER_W, 1)))
collider("lifters", bm)
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=R_WALL, matrix=AX); collider("back", bm)
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=R_WALL, matrix=AX @ Matrix.Translation((0, 0, DEPTH - 0.002)))
bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces)); collider("front", bm)
for f in range(1, NF + 1):
    t = T0 + (f - 1) / FPS
    drum.rotation_euler = (0, -integrate_rpm(RPM, t), 0); drum.keyframe_insert("rotation_euler", frame=f)
ad = drum.animation_data.action
try: fcs = list(ad.fcurves)
except Exception: fcs = [fc for l in ad.layers for st in l.strips for cb in st.channelbags for fc in cb.fcurves]
for fc in fcs:
    for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
bpy.context.view_layer.update(); sc.frame_set(1)
print(f"开始模拟 {KIND} {DRUM}：{NF} 帧（{T0}–{T1}s）", flush=True)
with bpy.context.temp_override(scene=sc):
    bpy.ops.ptcache.bake_all(bake=True)
frames = []
for f in range(1, NF + 1):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); ev = cloth_obj.evaluated_get(dg).to_mesh()
    a = np.empty(len(ev.vertices) * 3, dtype=np.float32); ev.vertices.foreach_get("co", a); cloth_obj.evaluated_get(dg).to_mesh_clear()
    a = a.reshape(-1, 3); frames.append(np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(np.float32))
arr = np.stack(frames); arr.tofile(OUT / f"{KIND}_{DRUM}.bin")
info = {"kind": KIND, "drum": DRUM, "t0": T0, "fps": FPS, "frames": NF, "verts": int(arr.shape[1]), "sim_rpm": RPM, "faces": F, "face_mat": FM, "colors": colors,
        "max_radius_m": float(np.hypot(arr[:, :, 0], arr[:, :, 1]).max()), "axial_range_m": [float(arr[:, :, 2].min()), float(arr[:, :, 2].max())],
        "max_step_m": float(np.abs(np.diff(arr, axis=0)).max())}
json.dump(info, open(OUT / f"{KIND}_{DRUM}.json", "w"), ensure_ascii=False)
print("SIM_OK", {k: v for k, v in info.items() if k not in ("faces", "face_mat", "sim_rpm")}, flush=True)
