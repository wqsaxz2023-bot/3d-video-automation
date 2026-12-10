"""加洗衣液镜头：通用透明量杯（刻度线 + “5ml”字样，无品牌）从桶口上方伸入、倾斜，5 毫升蓝色洗衣液倒进内桶（用户 2026-10-16：洗衣液直接倒入内桶）。
只加可见物体与动画（不参与布料模拟），可在布料烘焙之后追加到 .blend。时间读 config 的 "detergent" 段。
用法: Blender -b <scene.blend> --python blender/add_detergent.py -- --config config/pilot_wash350.json --out <scene_out.blend>
"""
import bpy, bmesh, json, math, sys
from pathlib import Path
from mathutils import Vector, Matrix
ROOT = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
cfg = json.load(open(arg("--config"))); DG = cfg["detergent"]
sc = bpy.context.scene; FPS = sc.render.fps; NF = sc.frame_end
def P(x, y, z): return Vector((x, -z, y))
def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
def link(o): sc.collection.objects.link(o); return o
def mat(name, color, alpha=1.0, rough=0.05, emit=0.0, transmission=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color; b.inputs["Roughness"].default_value = rough; b.inputs["Alpha"].default_value = alpha
    b.inputs["Transmission Weight"].default_value = transmission; b.inputs["IOR"].default_value = 1.4
    if emit: b.inputs["Emission Color"].default_value = color; b.inputs["Emission Strength"].default_value = emit
    try: m.surface_render_method = "BLENDED"
    except Exception: pass
    return m

# ---------- 量杯（杯口内半径 1.5cm、高 3.6cm，5ml 液面高约 0.8cm）----------
R_IN, H_CUP, WALL = 0.015, 0.036, 0.0012
h5 = DG.get("ml", 5) * 1e-6 / (math.pi * R_IN * R_IN)          # 5ml 液柱高度（米）
root = link(bpy.data.objects.new("CUP_ROOT", None))
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, segments=64, radius1=R_IN * 0.92, radius2=R_IN, depth=H_CUP, matrix=Matrix.Translation((0, 0, H_CUP / 2)))
bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=R_IN * 0.92)
me = bpy.data.meshes.new("CUP"); bm.to_mesh(me); bm.free()
for p in me.polygons: p.use_smooth = True
cup = link(bpy.data.objects.new("CUP", me)); cup.parent = root
so = cup.modifiers.new("wall", "SOLIDIFY"); so.thickness = WALL; so.offset = 1
cup.data.materials.append(mat("cup_clear_plastic", (0.95, 0.97, 1.0, 1), alpha=0.22, rough=0.04))
# 刻度线（白色）与 “5ml” 字样
white = mat("cup_marks", (1, 1, 1, 1), emit=0.6, rough=0.4)
accent = mat("cup_mark_5ml", (0.2, 0.85, 1.0, 1), emit=4.0, rough=0.3)   # 5ml 刻度线高亮（提醒用量，很多用户会倒多）
for k, hh in enumerate((h5, h5 * 2, h5 * 3)):
    bpy.ops.mesh.primitive_torus_add(major_radius=R_IN * (0.92 + 0.08 * hh / H_CUP) + WALL * 1.1, minor_radius=0.00035 if k == 0 else 0.00016, major_segments=64, minor_segments=8, location=(0, 0, hh))
    tk = bpy.context.object; tk.name = f"CUP_MARK_{k}"; tk.parent = root; tk.data.materials.append(accent if k == 0 else white)
    # 只保留朝镜头一侧的一段刻度：用 Boolean 太重，改为缩放成半圈效果 → 直接保留整圈（细线，视觉上就是刻度）
cu = bpy.data.curves.new("CUP_5ML", "FONT"); cu.body = "5ml"; cu.size = 0.0062; cu.align_x = "LEFT"; cu.align_y = "CENTER"
fp = ROOT / "assets/fonts/LantingheiSC-Demibold.ttf"
if fp.exists(): cu.font = bpy.data.fonts.load(str(fp))
tx = link(bpy.data.objects.new("CUP_5ML", cu)); tx.parent = root; tx.data.materials.append(accent)
tx.location = (0.0, -(R_IN + WALL * 1.6), h5 + 0.0025); tx.rotation_euler = (math.radians(90), 0, 0)
# 杯中洗衣液（蓝色，随倾倒减少）
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=R_IN * 0.92 - 0.0002, radius2=R_IN * 0.92 - 0.0002, depth=1.0, matrix=Matrix.Translation((0, 0, 0.5)))
lm = bpy.data.meshes.new("CUP_LIQUID"); bm.to_mesh(lm); bm.free()
for p in lm.polygons: p.use_smooth = True
liq = link(bpy.data.objects.new("CUP_LIQUID", lm)); liq.parent = root
blue = mat("detergent_blue", (0.12, 0.42, 0.95, 1), alpha=0.82, rough=0.03, emit=0.15)
liq.data.materials.append(blue)

# ---------- 倒出的液流（沿曲线伸长，再从杯口一端收尾）----------
lip_local = Vector((0, -R_IN, H_CUP))   # 倾斜后朝前下的杯口
cu2 = bpy.data.curves.new("POUR", "CURVE"); cu2.dimensions = "3D"; cu2.bevel_depth = DG.get("stream_r", 0.0022); cu2.bevel_resolution = 4; cu2.use_fill_caps = True
sp = cu2.splines.new("NURBS"); sp.points.add(5); sp.use_endpoint_u = True; sp.order_u = 4
stream = link(bpy.data.objects.new("POUR", cu2)); stream.data.materials.append(blue)

# ---------- 动画 ----------
A = Vector(DG["cup_from"]); B_ = Vector(DG["cup_at"]); target = P(*DG["target"])
tin, tt, tp0, tp1, tout = DG["t_in"], DG["t_tilt"], DG["t_pour0"], DG["t_pour1"], DG["t_out"]
tilt_max = math.radians(DG.get("tilt_deg", 115))
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    k_in = smooth((t - tin) / max(1e-3, DG.get("t_at", tt) - tin)); k_out = smooth((t - tp1) / max(1e-3, tout - tp1))   # t_at：量杯到位时间（之后停住展示 5ml 刻度，再倾倒）
    pos = P(*(A.lerp(B_, k_in).lerp(A, k_out)))
    tilt = tilt_max * smooth((t - tt) / max(1e-3, tp0 - tt)) * (1 - smooth((t - tp1) / 0.35))
    root.location = pos; root.rotation_euler = (-tilt, 0, 0)
    root.keyframe_insert("location", frame=f); root.keyframe_insert("rotation_euler", frame=f)
    visible = tin - 0.05 <= t <= tout + 0.05
    for o in [root] + list(root.children):
        o.hide_render = not visible; o.keyframe_insert("hide_render", frame=f)
    pour = smooth((t - tp0) / max(1e-3, tp1 - tp0))
    liq.scale = (1, 1, max(1e-4, h5 * (1 - pour))); liq.keyframe_insert("scale", frame=f)
    # 液流：杯口 → 桶内衣物，抛物线；开始时从杯口向下伸长，结束时上端离开杯口落下
    sc.frame_set(f); bpy.context.view_layer.update()
    lip = root.matrix_world @ lip_local
    grow = smooth((t - tp0) / 0.18); tail = smooth((t - (tp1 - 0.12)) / 0.25)
    for i, pt in enumerate(sp.points):
        u = i / (len(sp.points) - 1)
        p0 = lip.lerp(target, u) + Vector((0, 0, 0.03 * math.sin(math.pi * u) * 0.3))
        pt.co = (*p0, 1.0)
    cu2.bevel_factor_start = tail; cu2.bevel_factor_end = max(tail + 1e-3, grow)
    cu2.keyframe_insert("bevel_factor_start", frame=f); cu2.keyframe_insert("bevel_factor_end", frame=f)
    for i, pt in enumerate(sp.points): pt.keyframe_insert("co", frame=f)
    stream.hide_render = not (tp0 <= t <= tp1 + 0.3); stream.keyframe_insert("hide_render", frame=f)
CK = DG.get("camera")
if CK:
    cam = sc.camera; ct = cam.constraints[0].target if cam.constraints else None
    w0, w1 = CK["t0"], CK["t1"]
    for f in range(1, NF + 1):
        t = (f - 1) / FPS
        k = smooth((t - w0) / 0.35) * (1 - smooth((t - (w1 - 0.35)) / 0.35))
        if k <= 0: continue
        sc.frame_set(f)
        cp, tp, ln = cam.location.copy(), ct.location.copy() if ct else None, cam.data.lens
        cam.location = cp.lerp(P(*CK["pos"]), k); cam.keyframe_insert("location", frame=f)
        if ct: ct.location = tp.lerp(P(*CK["target"]), k); ct.keyframe_insert("location", frame=f)
        cam.data.lens = ln + (CK["lens"] - ln) * k; cam.data.keyframe_insert("lens", frame=f)
bpy.ops.wm.save_as_mainfile(filepath=arg("--out"))
print("加洗衣液镜头 OK", arg("--out"), f"5ml 液柱 {h5 * 1000:.1f}mm", flush=True)
