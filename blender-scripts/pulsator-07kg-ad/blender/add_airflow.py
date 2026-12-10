"""烘干风路：透明上盖里 风机 g80 → PTC g82（发热变橙）→ 出风口 g84/g83/g86 → 暖风向下吹进内桶，沿桶内盘旋（用户确认 2026-10-16）。
气流用几条柔和的暖色光带表现（沿路径流动的明暗渐变），不画颗粒/水珠。PTC 只保留装在出风罩内的部分（导线段遮掉）。
用法: Blender -b <scene.blend> --python blender/add_airflow.py -- --config config/shots/N_dry.json --out <out.blend>
"""
import bpy, bmesh, json, math, sys
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
cfg = json.load(open(arg("--config"))); AF = cfg.get("airflow", {})
sc = bpy.context.scene; FPS = sc.render.fps; NF = sc.frame_end
def P(x, y, z): return Vector((x, -z, y))
def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
T_ON = AF.get("t_on", 0.5); R0, R1 = AF.get("ptc_ramp", [0.4, 1.6])

# ---- PTC：遮掉伸出出风罩的导线段；发热时自发光由暗变橙 ----
ptc = bpy.data.objects.get("g82")
if ptc:
    vg = ptc.vertex_groups.new(name="body"); mw = ptc.matrix_world
    vg.add([v.index for v in ptc.data.vertices if -0.032 < (mw @ v.co).x < 0.032], 1.0, "REPLACE")
    mk = ptc.modifiers.new("only_body", "MASK"); mk.vertex_group = "body"
    m = ptc.material_slots[0].material.copy(); m.name = "ptc_heat"; ptc.material_slots[0].material = m
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Color"].default_value = (1.0, 0.11, 0.0, 1); b.inputs["Base Color"].default_value = (0.25, 0.03, 0.0, 1)
    for f in range(1, NF + 1):
        b.inputs["Emission Strength"].default_value = 1.6 * smooth(((f - 1) / FPS - R0) / (R1 - R0)); b.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)

# ---- 出风口百叶（g83/g86）随 PTC 升温透出橙色暖光：PTC 装在出风罩内看不到（用户 2026-10-17），热量从出风口表现 ----
for gid in (83, 86):
    o = bpy.data.objects.get(f"g{gid}")
    if not o or not o.material_slots: continue
    lm = bpy.data.materials.get("louvre_heat")
    if lm is None:
        lm = o.material_slots[0].material.copy(); lm.name = "louvre_heat"
        lb = next(n for n in lm.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); lb.inputs["Emission Color"].default_value = (1.0, 0.32, 0.05, 1)
        for f in range(1, NF + 1):
            lb.inputs["Emission Strength"].default_value = AF.get("louvre_glow", 1.4) * smooth(((f - 1) / FPS - R0) / (R1 - R0)); lb.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)
    for sl in o.material_slots: sl.material = lm
LI = bpy.data.lights.new("PTC_GLOW", "POINT"); LI.color = (1.0, 0.45, 0.15); LI.shadow_soft_size = 0.01
li = bpy.data.objects.new("PTC_GLOW", LI); sc.collection.objects.link(li); li.location = P(0.0, 0.298, 0.05)   # 出风口外侧一点：照亮出风口与下方气流起点
for f in range(1, NF + 1):
    LI.energy = AF.get("ptc_glow_w", 0.25) * smooth(((f - 1) / FPS - R0) / (R1 - R0)); LI.keyframe_insert("energy", frame=f)

# ---- 气流光带：Catmull-Rom 路径 → 管状网格（U = 沿路径 0..1）----
def catmull(pts, n):
    P_ = [pts[0]] + pts + [pts[-1]]; out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1]); return out
def tube(name, pts, r0, r1, seg=10):
    L = [0.0]
    for a, b_ in zip(pts, pts[1:]): L.append(L[-1] + (b_ - a).length)
    L = [x / L[-1] for x in L]
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); rings = []
    up = Vector((0, 0, 1))
    for i, p in enumerate(pts):
        tng = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = tng.cross(up); a = a.normalized() if a.length > 1e-6 else Vector((1, 0, 0)); bvec = tng.cross(a).normalized()
        r = r0 + (r1 - r0) * L[i]
        rings.append([bm.verts.new(p + (a * math.cos(2 * math.pi * k / seg) + bvec * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)])
    for i in range(len(rings) - 1):
        for k in range(seg):
            f = bm.faces.new([rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]])
            for lo, (ii, kk) in zip(f.loops, [(i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k)]): lo[uvl].uv = (L[ii], kk / seg)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o

# 光带材质：沿 U 流动的柔和明暗（3 段），前端随时间推进（气流从风机出发逐渐到达内桶），颜色从 PTC 的橙到暖白
mat = bpy.data.materials.new("airflow"); mat.use_nodes = True; nt = mat.node_tree
for n in list(nt.nodes):
    if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
N = lambda t: nt.nodes.new(t)
uv = N("ShaderNodeUVMap"); sep = N("ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs[0], sep.inputs[0])
tv = N("ShaderNodeValue"); tv.label = "time"
def math_(op, a, b=None, clamp=False):
    m = N("ShaderNodeMath"); m.operation = op; m.use_clamp = clamp
    for i, x in enumerate((a, b)):
        if x is None: continue
        if isinstance(x, (int, float)): m.inputs[i].default_value = x
        else: nt.links.new(x, m.inputs[i])
    return m.outputs[0]
u = sep.outputs[0]
spd = AF.get("speed", 0.55)
phase = math_("SUBTRACT", math_("MULTIPLY", u, 3.0), math_("MULTIPLY", tv.outputs[0], spd * 3.0))
wave = math_("POWER", math_("ADD", math_("MULTIPLY", math_("SINE", math_("MULTIPLY", phase, 2 * math.pi)), 0.5), 0.5), 2.0)
band = math_("POWER", wave, 1.5) if AF.get("gap") else math_("ADD", math_("MULTIPLY", wave, 0.75), 0.25)   # gap：明暗段之间完全透明，读得出“在流动”
reveal = math_("SUBTRACT", math_("MULTIPLY", math_("SUBTRACT", tv.outputs[0], T_ON), 0.9), u)          # >0 表示气流已到达
front = math_("MULTIPLY", reveal, 12.0, clamp=True)
tail = math_("MULTIPLY", math_("SUBTRACT", 1.0, u), 6.0, clamp=True)                                  # 末端渐隐
head = math_("MULTIPLY", u, 25.0, clamp=True)
alpha = math_("MULTIPLY", math_("MULTIPLY", math_("MULTIPLY", band, front), tail), head)
cr = N("ShaderNodeValToRGB"); nt.links.new(u, cr.inputs[0])
cr.color_ramp.elements[0].color = (1.0, 0.42, 0.12, 1); cr.color_ramp.elements[1].color = (1.0, 0.86, 0.66, 1)
cr.color_ramp.elements[0].position = 0.12; cr.color_ramp.elements[1].position = 0.6
em = N("ShaderNodeEmission"); nt.links.new(cr.outputs[0], em.inputs["Color"]); em.inputs["Strength"].default_value = AF.get("strength", 3.0)
tr = N("ShaderNodeBsdfTransparent"); mx = N("ShaderNodeMixShader")
nt.links.new(alpha, mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs["Surface"])
try: mat.surface_render_method = "BLENDED"
except Exception: pass
for f in range(1, NF + 1):
    tv.outputs[0].default_value = (f - 1) / FPS; tv.outputs[0].keyframe_insert("default_value", frame=f)

bas = bpy.data.objects["BASKET_AXIS"]
for j, (dx, ph, rr) in enumerate([(-0.016, 0.0, 0.052), (-0.005, 1.4, 0.060), (0.006, 2.8, 0.046), (0.017, 4.2, 0.056)]):
    pts = [P(dx * 0.6, 0.317, -0.040), P(dx * 0.8, 0.320, -0.012), P(dx, 0.320, 0.018), P(dx, 0.312, 0.046), P(dx * 1.3, 0.293, 0.056), P(dx * 1.4, 0.274, 0.052)]   # 走在风机/PTC 上方（不被实体零件挡住），从出风口前缘向下
    for k in range(1, 15):   # 出风口下方向下、沿桶内盘旋约 1.1 圈（逆时针，同内桶转向）
        a = math.atan2(0.048, dx * 1.4) + 2 * math.pi * 1.1 * k / 14 + ph * 0.05
        y = 0.272 - 0.10 * k / 14; r = 0.05 + (rr - 0.05) * k / 14
        pts.append(P(r * math.cos(a), y, r * math.sin(a)))
    pts = [Vector(p) for p in catmull([Vector(p) for p in pts], 8)]
    o = tube(f"AIRFLOW_{j}", pts, *AF.get("r", [0.0022, 0.0055])); o.data.materials.append(mat)
    o.visible_shadow = False
# 暖光：出风口下方一盏小点光，随 PTC 升温渐亮，让衣物和桶口带一点暖色
L = bpy.data.lights.new("WARM", "POINT"); L.color = (1.0, 0.62, 0.32); L.shadow_soft_size = 0.02
lo = bpy.data.objects.new("WARM", L); sc.collection.objects.link(lo); lo.location = P(0.0, 0.25, 0.03)
for f in range(1, NF + 1):
    L.energy = AF.get("warm_w", 0.6) * smooth(((f - 1) / FPS - R0) / (R1 - R0)); L.keyframe_insert("energy", frame=f)
bpy.ops.wm.save_as_mainfile(filepath=arg("--out"))
print("烘干风路 OK", arg("--out"), flush=True)
