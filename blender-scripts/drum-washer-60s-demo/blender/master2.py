"""60 秒功能演示母版（滚筒：0.9kg 单滚筒 / 上下双筒）：按 config/board_<kind>.json 搭场景并逐帧渲染。
一个连续的 Blender 场景按时间轴求值：镜头（硬切）、门、滚筒转角（转速积分）、透视、进水/水温、加热、风路光带、蓝光、
面板显示（tools/panel_frames.py 出的状态图）、衣物（blender/bake_cloth.py 的布料模拟回放）、壁挂墙面、收尾落台。
相机 / 门 / 滚筒 / 产品根逐帧打关键帧（甩干镜头开运动模糊）；其余属性在渲染每帧前直接设置。
用法: Blender -b --factory-startup --python blender/master.py -- --kind single --quality preview|final [--t0 0 --t1 60] [--stills 1.5,8,15]
已存在的帧跳过（可断点续渲）。
"""
import bpy, bmesh, sys, json, math, time, os
from pathlib import Path
import numpy as np
from mathutils import Vector, Matrix
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender")); sys.path.insert(0, str(ROOT / "tools"))
import product as PR, look as LK, garments_07kg as GK
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
KIND = arg("--kind", "single"); Q = arg("--quality", "preview")
W, H = map(int, arg("--size", "540x960" if Q == "preview" else "2160x3840").split("x"))
FPS = int(arg("--fps", "30" if Q == "preview" else "60"))
SAMPLES = int(arg("--samples", "16" if Q == "preview" else "24"))
B = json.load(open(ROOT / f"config/board_{KIND}.json")); DUR = B["duration"]; NF = int(round(DUR * FPS))
OUTDIR = Path(arg("--outdir", str(ROOT / f"build/frames/{KIND}_{Q}")))
t_start = time.time()

def lerp(a, b, x): return a + (b - a) * x
def smooth(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def track(keys, t):
    if not keys: return 0.0
    if t <= keys[0][0]: return keys[0][1]
    for (ta, va), (tb, vb) in zip(keys, keys[1:]):
        if t <= tb: return lerp(va, vb, smooth((t - ta) / max(1e-6, tb - ta)))
    return keys[-1][1]
def lin(keys, t):
    return float(np.interp(t, [k[0] for k in keys], [k[1] for k in keys]))
def integrate_rpm(keys, t):
    ang = 0.0
    for (t0, r0), (t1, r1) in zip(keys, keys[1:]):
        if t <= t0: break
        dt = min(t, t1) - t0; slope = (r1 - r0) / max(1e-6, t1 - t0)
        ang += (r0 * dt + 0.5 * slope * dt * dt) / 60 * math.pi * 2
        if t <= t1: return ang
    if t > keys[-1][0]: ang += keys[-1][1] / 60 * math.pi * 2 * (t - keys[-1][0])
    return ang
def srgb(h):
    h = h.lstrip("#"); return [PR.srgb2lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]

# ================= 场景 =================
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF
MODEL = B.get("model", KIND); VARIANT = B.get("variant")   # 横版：model=twin，variant=horizontal（parts_map.variants.horizontal）
DATA = B.get("data_kind", MODEL)                              # 面板状态图、布料模拟沿用哪一款的（横版与竖版双筒时间轴相同）
Pd = PR.load(ROOT, MODEL, variant=VARIANT); PR.rig(Pd); LK.assign_materials(Pd, ROOT)
V, PM, parts = Pd["V"], Pd["pm"], Pd["parts"]
FN = json.load(open(PR.SRC[MODEL]["dir"] / f"config/{'storyboard_horizontal' if VARIANT == 'horizontal' else 'storyboard'}.json"))["functions"]
FRAME_ANG = math.radians(V["frame"]["rotate_z_deg"]) if V.get("frame") else 0.0   # 整机绕正面轴的转角（产品坐标）
if B.get("palette") == "graphite_whitehandle":   # 0.7kg 波轮配色：石墨灰金属漆机身；门圈与半圆把手白色（用户 2026-11-10）
    _bm = json.loads(os.environ["BODY_MAT"]) if os.environ.get("BODY_MAT") else B.get("body_mat", ["#6b6d71", 0.4, 0.36, 0.45, 0.16])   # [色, 金属, 粗糙, 清漆, 清漆粗糙]
    _M = Pd["mats"]; _g = LK.principled("body_graphite", srgb(_bm[0]), *_bm[1:])
    _door_ids = {i for d in V["doors"].values() for i in d["parts"]}
    for gid, o in parts.items():
        for sl in o.material_slots:
            if sl.material in (_M["body"], _M["hingeWhite"], _M["lifter"]) and not (gid in _door_ids and sl.material is _M["body"]):
                sl.material = _g
MAIN, OTHER = B["main"], B["other"]
DRUMS = list(V["drums"].keys()); DOORS = list(V["doors"].keys())
cyD = {n: V["drums"][n]["center"][1] for n in DRUMS}

# 门玻璃法线朝向检查：黑玻璃面的法线应朝外（产品 +Z = Blender −Y）；朝里的面翻转（否则反射全黑）
for gid, o in parts.items():
    gm = [i for i, sl in enumerate(o.material_slots) if sl.material == Pd["mats"]["doorGlass"]]
    if not gm: continue
    me = o.data; acc = 0.0; ids = []
    for p_ in me.polygons:
        if p_.material_index in gm: acc += p_.normal.y * p_.area; ids.append(p_.index)
    print(f"门玻璃 g{gid} 法线 y 加权 {acc:+.5f}（负 = 朝外）", flush=True)
    if acc > 0 and arg("--no-flip") is None:
        for i in ids: me.polygons[i].flip()
        me.update(); print(f"  已翻转 g{gid} 的 {len(ids)} 个面", flush=True)
# 黑玻璃门的“柔光箱反射”：按反射方向在顶部 / 左前方加一层很淡的发光（暗场里没有真实环境可反射，产品摄影里这层高光来自柔光箱）
def glass_reflection(m):
    nt = m.node_tree; N = nt.nodes; L_ = nt.links; b = N["Principled BSDF"]
    ge = N.new("ShaderNodeNewGeometry"); neg = N.new("ShaderNodeVectorMath"); neg.operation = "SCALE"; neg.inputs["Scale"].default_value = -1
    L_.new(ge.outputs["Incoming"], neg.inputs[0])
    rf = N.new("ShaderNodeVectorMath"); rf.operation = "REFLECT"; L_.new(neg.outputs[0], rf.inputs[0]); L_.new(ge.outputs["Normal"], rf.inputs[1])
    sp = N.new("ShaderNodeSeparateXYZ"); L_.new(rf.outputs[0], sp.inputs[0])
    def mr(sock, a, c):
        x = N.new("ShaderNodeMapRange"); x.interpolation_type = "SMOOTHSTEP"; x.inputs["From Min"].default_value = a; x.inputs["From Max"].default_value = c; L_.new(sock, x.inputs["Value"]); return x.outputs[0]
    def op(o_, a, c):
        x = N.new("ShaderNodeMath"); x.operation = o_; L_.new(a, x.inputs[0])
        if isinstance(c, float): x.inputs[1].default_value = c
        else: L_.new(c, x.inputs[1])
        return x.outputs[0]
    top = op("MULTIPLY", mr(sp.outputs["Z"], 0.35, 0.75), 0.30)
    left = op("MULTIPLY", op("MULTIPLY", mr(sp.outputs["X"], -0.35, -0.75), mr(sp.outputs["Z"], -0.25, 0.1)), 0.18)
    k = N.new("ShaderNodeValue"); k.name = "REFLK"; k.outputs[0].default_value = 1.0
    tot = op("MULTIPLY", op("ADD", top, left), k.outputs[0])
    L_.new(tot, b.inputs["Emission Strength"]); b.inputs["Emission Color"].default_value = (0.92, 0.95, 1.0, 1)
    return k
REFLK = [glass_reflection(Pd["mats"]["doorGlass"])]
if arg("--debug-glass"):
    _b = Pd["mats"]["doorGlass"].node_tree.nodes["Principled BSDF"]; _b.inputs["Base Color"].default_value = (1, 0, 0, 1); _b.inputs["Roughness"].default_value = 0.5
    print("DOOR GLASS USERS", [o.name for o in parts.values() if any(sl.material == Pd["mats"]["doorGlass"] for sl in o.material_slots)], flush=True)
# ---- 滚筒内补光（开门、透视时照亮内桶）----
INNER = {}
for n in DRUMS:
    L = bpy.data.lights.new(f"INNER_{n}", "POINT"); L.energy = 0.0; L.shadow_soft_size = 0.03; L.color = (1, 0.98, 0.95)
    o = bpy.data.objects.new(f"INNER_{n}", L); sc.collection.objects.link(o); o.location = PR.P(0, cyD[n] + 0.02, 0.13); INNER[n] = o; PR.attach(o, Pd["root"])

# ---- 加热件发光（洗涤水 PTC / 烘干 PTC）：复制其材质并加发光 ----
def glow_parts(ids, color, name):
    nodes = []
    for gid in ids:
        o = parts.get(gid)
        if not o: continue
        for i, s in enumerate(o.material_slots):
            m = s.material.copy(); m.name = f"{name}_{gid}_{i}"; b = m.node_tree.nodes["Principled BSDF"]
            b.inputs["Emission Color"].default_value = list(color) + [1]; b.inputs["Emission Strength"].default_value = 0.0
            o.material_slots[i].link = "OBJECT"; o.material_slots[i].material = m; nodes.append(b)
    return nodes
G_HEATW = glow_parts(FN["heatwash"]["heater_ids"], (1.0, 0.35, 0.06), "heatW")
G_HEATD = glow_parts(FN["drying"]["heater_ids"], (1.0, 0.32, 0.05), "heatD")
G_BLUE = glow_parts(FN.get("bluelight", {}).get("module_ids", []), (0.23, 0.43, 1.0), "blue")

# ---- 水：滚筒内的圆弓形水体（不随桶转），液面略随转向倾斜 ----
WATER = {}
wm = bpy.data.materials.new("water"); wm.use_nodes = True; wn = wm.node_tree; wb_ = wn.nodes["Principled BSDF"]
wb_.inputs["Base Color"].default_value = (0.78, 0.9, 1.0, 1); wb_.inputs["Roughness"].default_value = 0.04; wb_.inputs["IOR"].default_value = 1.33
wb_.inputs["Transmission Weight"].default_value = 1.0; wb_.inputs["Emission Color"].default_value = (1.0, 0.45, 0.12, 1); wb_.inputs["Emission Strength"].default_value = 0.0
for a, v in (("use_raytrace_refraction", True), ("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
    try: setattr(wm, a, v)
    except Exception: pass
WARM_MIX = wn.nodes.new("ShaderNodeMix"); WARM_MIX.data_type = "RGBA"; WARM_MIX.inputs["Factor"].default_value = 0.0
WARM_MIX.inputs[6].default_value = (0.78, 0.9, 1.0, 1); WARM_MIX.inputs[7].default_value = (1.0, 0.86, 0.72, 1)
wn.links.new(WARM_MIX.outputs[2], wb_.inputs["Base Color"])
R_W = 0.0925
def water_mesh(name, level):
    bm = bmesh.new()
    if level > 0.01:
        ys = -R_W + level * (R_W - 0.03)        # 液面高度（相对桶心）：level=1 时在桶心下方 3cm
        a0 = math.asin(max(-1, min(1, ys / R_W)))
        N = 48
        pts = [(R_W * math.cos(a0 - (math.pi + 2 * a0) * i / N), R_W * math.sin(a0 - (math.pi + 2 * a0) * i / N)) for i in range(N + 1)]
        z0, z1 = 0.008, 0.152
        front = [bm.verts.new(PR.P(x, y, z1)) for x, y in pts]; back = [bm.verts.new(PR.P(x, y, z0)) for x, y in pts]
        bm.faces.new(front[::-1]); bm.faces.new(back)
        for i in range(len(pts) - 1): bm.faces.new([front[i], front[i + 1], back[i + 1], back[i]])
        bm.faces.new([front[-1], front[0], back[0], back[-1]])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    if not me.materials: me.materials.append(wm)
    return me
for n in DRUMS:
    o = bpy.data.objects.new(f"WATER_{n}", water_mesh(f"WATER_{n}", 0)); sc.collection.objects.link(o)
    o.location = PR.P(0, cyD[n], 0)
    PR.attach(o, Pd["root"]); WATER[n] = {"obj": o, "level": -1}
def set_water(n, level, tilt):
    w = WATER[n]; lv = round(level, 3)
    if abs(lv - w["level"]) > 1e-4:
        water_mesh(f"WATER_{n}", lv); w["level"] = lv
    ang = tilt - FRAME_ANG
    if abs(w["obj"].rotation_euler.y + ang) > 1e-5: w["obj"].rotation_euler.y = -ang
    if w["obj"].hide_render != (lv <= 0.01): w["obj"].hide_render = lv <= 0.01

# ---- 烘干风路：沿已确认的气流路径（风机 → PTC → 进风口 → 门内侧 → 内桶 → 出风口）的发光光带 ----
def catmull(pts, n_per=10):
    P = [Vector(p) for p in pts]; out = []
    for i in range(len(P) - 1):
        p0, p1, p2, p3 = P[max(0, i - 1)], P[i], P[i + 1], P[min(len(P) - 1, i + 2)]
        for k in range(n_per):
            t = k / n_per
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-1]); return out
def tube_mesh(name, pts, radii, ring=10):
    bm = bmesh.new(); uvs = []; L = [0.0]
    for a, b in zip(pts, pts[1:]): L.append(L[-1] + (b - a).length)
    rings = []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        u = d.orthogonal().normalized(); v = d.cross(u)
        rings.append([bm.verts.new(p + (u * math.cos(2 * math.pi * k / ring) + v * math.sin(2 * math.pi * k / ring)) * radii[i]) for k in range(ring)])
    uvl = bm.loops.layers.uv.new("UVMap")
    for i in range(len(rings) - 1):
        for k in range(ring):
            f = bm.faces.new([rings[i][k], rings[i][(k + 1) % ring], rings[i + 1][(k + 1) % ring], rings[i + 1][k]])
            for lp, (ii, kk) in zip(f.loops, [(i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k)]):
                lp[uvl].uv = (L[ii] / L[-1], kk / ring)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    return me
am = bpy.data.materials.new("airflow"); am.use_nodes = True; an = am.node_tree; an.nodes.remove(an.nodes["Principled BSDF"])
uvn = an.nodes.new("ShaderNodeUVMap")
sep = an.nodes.new("ShaderNodeSeparateXYZ"); an.links.new(uvn.outputs["UV"], sep.inputs[0])
ramp = an.nodes.new("ShaderNodeValToRGB"); an.links.new(sep.outputs[0], ramp.inputs["Fac"])
cr = ramp.color_ramp; cr.elements[0].position = 0.0; cr.elements[0].color = (0.23, 0.65, 1.0, 1); cr.elements[1].position = 1.0; cr.elements[1].color = (0.9, 0.9, 0.9, 1)
for pos, col in ((0.12, (0.36, 0.7, 1.0, 1)), (0.2, (1.0, 0.24, 0.0, 1)), (0.55, (1.0, 0.42, 0.0, 1)), (0.8, (1.0, 0.65, 0.3, 1))):
    e = cr.elements.new(pos); e.color = col
# 流动：band = 0.35 + 0.65 * (0.5 + 0.5 sin(2π(u*7 − phase)))
mu = an.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = 7.0; an.links.new(sep.outputs[0], mu.inputs[0])
PHASE = an.nodes.new("ShaderNodeValue"); PHASE.name = "PHASE"
sb = an.nodes.new("ShaderNodeMath"); sb.operation = "SUBTRACT"; an.links.new(mu.outputs[0], sb.inputs[0]); an.links.new(PHASE.outputs[0], sb.inputs[1])
sn = an.nodes.new("ShaderNodeMath"); sn.operation = "SINE"; m2 = an.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; m2.inputs[1].default_value = 2 * math.pi
an.links.new(sb.outputs[0], m2.inputs[0]); an.links.new(m2.outputs[0], sn.inputs[0])
band = an.nodes.new("ShaderNodeMapRange"); band.inputs["From Min"].default_value = -1; band.inputs["To Min"].default_value = 0.25; an.links.new(sn.outputs[0], band.inputs["Value"])
AIR = an.nodes.new("ShaderNodeValue"); AIR.name = "AIR"
mf = an.nodes.new("ShaderNodeMath"); mf.operation = "MULTIPLY"; an.links.new(band.outputs[0], mf.inputs[0]); an.links.new(AIR.outputs[0], mf.inputs[1])
# 头尾淡出
ee = an.nodes.new("ShaderNodeFloatCurve"); an.links.new(sep.outputs[0], ee.inputs["Value"])
cv = ee.mapping.curves[0]; cv.points[0].location = (0, 0); cv.points[1].location = (1, 0); cv.points.new(0.04, 1); cv.points.new(0.96, 1); ee.mapping.update()
mf2 = an.nodes.new("ShaderNodeMath"); mf2.operation = "MULTIPLY"; an.links.new(mf.outputs[0], mf2.inputs[0]); an.links.new(ee.outputs[0], mf2.inputs[1])
em = an.nodes.new("ShaderNodeEmission"); an.links.new(ramp.outputs["Color"], em.inputs["Color"]); em.inputs["Strength"].default_value = 12.0
tr = an.nodes.new("ShaderNodeBsdfTransparent"); add = an.nodes.new("ShaderNodeAddShader")
mxs = an.nodes.new("ShaderNodeMixShader"); an.links.new(mf2.outputs[0], mxs.inputs[0]); an.links.new(tr.outputs[0], mxs.inputs[1]); an.links.new(em.outputs[0], mxs.inputs[2])
an.links.new(mxs.outputs[0], an.nodes["Material Output"].inputs["Surface"])
try: am.surface_render_method = "BLENDED"
except Exception: pass
AIR_OBJS = []
for stm in FN["drying"]["streams"]:
    cy = cyD.get(stm["drum"], cyD[MAIN])
    pts = catmull([PR.P(p[0], p[1] + cy, p[2]) for p in stm["path"]], 10)
    nseg = len(stm["path"]) - 1; sp = stm["spread"]
    rad = [0.35 * lin(sp, i / 10) + 0.0025 for i in range(len(pts))]
    o = bpy.data.objects.new("AIRFLOW", tube_mesh("AIRFLOW", pts, rad)); o.data.materials.append(am); sc.collection.objects.link(o); PR.attach(o, Pd["root"]); AIR_OBJS.append(o)
    rad2 = [r * 2.2 for r in rad]
    o2 = bpy.data.objects.new("AIRFLOW_HALO", tube_mesh("AIRFLOW_HALO", pts, rad2)); am2 = am.copy(); am2.node_tree.nodes["Emission"].inputs["Strength"].default_value = 1.2
    o2.data.materials.append(am2); sc.collection.objects.link(o2); PR.attach(o2, Pd["root"]); AIR_OBJS.append(o2)

# ---- 蓝光（单滚筒）----
BLUE = None
if FN.get("bluelight"):
    bl = FN["bluelight"]; ep = PR.P(*bl["emit_point"]); ed = Vector(PR.P(*bl["emit_dir"])).normalized()
    L = bpy.data.lights.new("BLUE_SPOT", "SPOT"); L.color = (0.25, 0.45, 1.0); L.spot_size = math.radians(bl["light"]["angle_deg"] * 2); L.spot_blend = 0.6; L.energy = 0.0; L.shadow_soft_size = 0.01
    so = bpy.data.objects.new("BLUE_SPOT", L); sc.collection.objects.link(so); so.location = ep
    so.rotation_euler = ed.to_track_quat("-Z", "Y").to_euler(); PR.attach(so, Pd["root"])
    bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=0.004, radius2=bl["beam"]["radius"] * 0.8, depth=bl["beam"]["length"], end_fill_type="NOTHING")
    cone = bpy.context.object; cone.name = "BLUE_BEAM"
    cone.rotation_euler = ed.to_track_quat("-Z", "Y").to_euler(); cone.location = ep + ed * bl["beam"]["length"] / 2
    bm_ = bpy.data.materials.new("blue_beam"); bm_.use_nodes = True; bn = bm_.node_tree; bn.nodes.remove(bn.nodes["Principled BSDF"])
    lw = bn.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
    inv = bn.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0; bn.links.new(lw.outputs["Facing"], inv.inputs[1])
    BEAM = bn.nodes.new("ShaderNodeValue"); BEAM.name = "BEAM"
    mm = bn.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; bn.links.new(inv.outputs[0], mm.inputs[0]); bn.links.new(BEAM.outputs[0], mm.inputs[1])
    e2 = bn.nodes.new("ShaderNodeEmission"); e2.inputs["Color"].default_value = (0.23, 0.43, 1.0, 1); e2.inputs["Strength"].default_value = 2.0
    t2 = bn.nodes.new("ShaderNodeBsdfTransparent"); x2 = bn.nodes.new("ShaderNodeMixShader")
    bn.links.new(mm.outputs[0], x2.inputs[0]); bn.links.new(t2.outputs[0], x2.inputs[1]); bn.links.new(e2.outputs[0], x2.inputs[2]); bn.links.new(x2.outputs[0], bn.nodes["Material Output"].inputs["Surface"])
    try: bm_.surface_render_method = "BLENDED"
    except Exception: pass
    cone.data.materials.append(bm_); PR.attach(cone, Pd["root"])
    BLUE = {"spot": so, "beam": BEAM, "energy": 0.6}

# ---- 面板（门玻璃前表面的曲面圆盘，随门转；状态图按帧切换，加法发光）----
PROFILE = PM.get("panel", {}).get("glass_profile_mm") or [[0, 241.26], [25, 241.15], [35, 240.89], [55, 240.49], [65, 239.96], [75, 239.33], [85, 238.62], [95, 237.84], [105, 237.07]]
def glass_z(rmm):
    for (r0, z0), (r1, z1) in zip(PROFILE, PROFILE[1:]):
        if rmm <= r1: return z0 + (z1 - z0) * max(0, (rmm - r0) / (r1 - r0))
    return PROFILE[-1][1]
R_PANEL = PM.get("panel", {}).get("radius_m", 0.065); TEX = 2.048 * R_PANEL
PANELS = {}
for dn, ptrack in B["panel"].items():
    mp = json.load(open(ROOT / f"build/panel/{DATA}_{dn}/map.json"))
    imgs = {}
    for sid in sorted({f[0] for f in mp["frames"] if f[0] >= 0}):
        imgs[sid] = bpy.data.images.load(str(ROOT / f"build/panel/{DATA}_{dn}/s_{sid:03d}.jpg"), check_existing=True)
    cy = cyD[dn]; bm = bmesh.new(); N = 64; rings = []
    uvl = bm.loops.layers.uv.new("UVMap")
    cverts = bm.verts.new(PR.P(0, cy, glass_z(0) / 1000 + 0.0005))
    prev = None
    for j in range(1, 25):
        r = R_PANEL * j / 24
        ring = [bm.verts.new(PR.P(r * math.cos(2 * math.pi * k / N), cy + r * math.sin(2 * math.pi * k / N), glass_z(r * 1000) / 1000 + 0.0005)) for k in range(N)]
        for k in range(N):
            vs = [cverts, ring[k], ring[(k + 1) % N]] if prev is None else [prev[k], ring[k], ring[(k + 1) % N], prev[(k + 1) % N]]
            f = bm.faces.new(vs)
        prev = ring
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co; ux, uy = co.x / TEX, (co.z - cy) / TEX
            if FRAME_ANG: ca, sa = math.cos(FRAME_ANG), math.sin(FRAME_ANG); ux, uy = ux * ca - uy * sa, ux * sa + uy * ca
            lp[uvl].uv = (0.5 + ux, 0.5 + uy)
    me = bpy.data.meshes.new(f"PANEL_{dn}"); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    pm = bpy.data.materials.new(f"panel_{dn}"); pm.use_nodes = True; pn = pm.node_tree; pn.nodes.remove(pn.nodes["Principled BSDF"])
    tex = pn.nodes.new("ShaderNodeTexImage"); tex.extension = "CLIP"
    if imgs: tex.image = next(iter(imgs.values()))
    pe = pn.nodes.new("ShaderNodeEmission"); pe.inputs["Strength"].default_value = 0.0; pn.links.new(tex.outputs["Color"], pe.inputs["Color"])
    pt = pn.nodes.new("ShaderNodeBsdfTransparent"); pa = pn.nodes.new("ShaderNodeAddShader")
    pn.links.new(pe.outputs[0], pa.inputs[0]); pn.links.new(pt.outputs[0], pa.inputs[1]); pn.links.new(pa.outputs[0], pn.nodes["Material Output"].inputs["Surface"])
    try: pm.surface_render_method = "BLENDED"
    except Exception: pass
    me.materials.append(pm)
    po = bpy.data.objects.new(f"PANEL_{dn}", me); sc.collection.objects.link(po); po.visible_shadow = False
    PR.attach(po, Pd["doors"][dn])
    PANELS[dn] = {"obj": po, "tex": tex, "em": pe, "imgs": imgs, "frames": mp["frames"]}

# ---- 衣物（布料模拟回放）----
GAR = {}
for dn, gs in B["garments"].items():
    jp = ROOT / f"build/cloth/{DATA}_{dn}.json"
    if not jp.exists(): print("缺少布料模拟", jp, flush=True); continue
    info = json.load(open(jp)); arr = np.fromfile(ROOT / f"build/cloth/{DATA}_{dn}.bin", dtype=np.float32).reshape(info["frames"], info["verts"], 3)
    me = bpy.data.meshes.new(f"GARMENTS_{dn}"); me.from_pydata([(0, 0, 0)] * info["verts"], [], info["faces"]); me.validate()
    me.polygons.foreach_set("material_index", np.array(info["face_mat"], dtype=np.int32))
    for p in me.polygons: p.use_smooth = True
    for c in info["colors"]:
        me.materials.append(GK.knit(c)); me.materials.append(GK.knit(c, band=True))
    o = bpy.data.objects.new(f"GARMENTS_{dn}", me); sc.collection.objects.link(o); o.location = PR.P(0, cyD[dn], 0)
    sub = o.modifiers.new("smooth", "SUBSURF"); sub.levels = 0; sub.render_levels = 1
    sol = o.modifiers.new("thickness", "SOLIDIFY"); sol.thickness = 0.0007; sol.offset = 0
    PR.attach(o, Pd["root"])
    GAR[dn] = {"obj": o, "arr": arr, "info": info, "spec": gs}
def set_garments(dn, t):
    g = GAR.get(dn)
    if not g: return
    gs, info, arr = g["spec"], g["info"], g["arr"]; t_in = info["t0"]; o = g["obj"]
    vis = gs["visible"][0] - 0.3 <= t <= gs["visible"][1]
    if o.hide_render != (not vis): o.hide_render = not vis
    if not vis: return
    fpos = max(0.0, (t - t_in) * info["fps"]); i0 = min(int(fpos), info["frames"] - 1); i1 = min(i0 + 1, info["frames"] - 1); k = fpos - int(fpos)
    P_ = arr[i0] * (1 - k) + arr[i1] * k
    dphi = integrate_rpm(B["rpm"][dn], max(t, t_in)) - integrate_rpm(info["sim_rpm"], max(t, t_in))
    dphi -= FRAME_ANG
    c, s = math.cos(dphi), math.sin(dphi)
    x = P_[:, 0] * c - P_[:, 1] * s; y = P_[:, 0] * s + P_[:, 1] * c; z = P_[:, 2]
    if t < t_in:   # 放入：从桶口上方滑进去（0.3 秒），之后接布料模拟的自然下落
        e = 1 - smooth((t - (t_in - 0.3)) / 0.3); y = y + 0.035 * e; z = z + 0.10 * e
    co = np.stack([x, -z, y], 1).astype(np.float32)   # 滚筒局部 → Blender（相对滚筒中心）
    o.data.vertices.foreach_set("co", co.ravel()); o.data.update()

# ---- 整机摆放（横版：绕正面轴转、平移落地），之后再按实际包围盒布置地台、灯光、相机、环境 ----
ROOT_BASE = Vector((0, 0, 0))
if V.get("frame"):
    Pd["root"].rotation_euler = (0, -FRAME_ANG, 0); ROOT_BASE = PR.P(*V["frame"]["position"]); Pd["root"].location = ROOT_BASE
bpy.context.view_layer.update()
lo, hi = LK.bbox(Pd)
ST = LK.stage(Pd, ped_r=(max(hi.x - lo.x, hi.y - lo.y) * (0.72 if VARIANT == "horizontal" else 0.95))); LIG, WB = LK.lights(Pd)
if VARIANT == "horizontal":
    for o_ in LIG.values(): o_.data.energy *= 1.5   # 横放后整机矮，灯随高度缩近、能量按平方缩小，略补
BASE_E = {k: o.data.energy for k, o in LIG.items()}
cam, cam_t = LK.camera(50)
LK.render_settings(W, H, SAMPLES, rt=arg("--rt", "1") == "1", max_rough=float(arg("--maxrough", "0.5")), rt_scale=arg("--rtscale", "1"),
                  shadow_rays=int(arg("--shrays", "2")), shadow_steps=int(arg("--shsteps", "8")))
# ---- 环境反射：相机看到的仍是暗背景；反射 / 漫射里有顶部柔光箱 + 左前竖条（黑玻璃门、不锈钢、机身上的柔和高光）----
REFL = []
def world_env():
    wt = sc.world.node_tree; N = wt.nodes; Lk_ = wt.links
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); Lk_.new(tc.outputs["Generated"], sp.inputs[0])
    def mr(sock, a, b):
        m = N.new("ShaderNodeMapRange"); m.interpolation_type = "SMOOTHSTEP"; m.inputs["From Min"].default_value = a; m.inputs["From Max"].default_value = b
        Lk_.new(sock, m.inputs["Value"]); return m.outputs[0]
    def mul(x, y):
        m = N.new("ShaderNodeMath"); m.operation = "MULTIPLY"; Lk_.new(x, m.inputs[0])
        if isinstance(y, float): m.inputs[1].default_value = y
        else: Lk_.new(y, m.inputs[1])
        return m.outputs[0]
    def add(x, y):
        m = N.new("ShaderNodeMath"); m.operation = "ADD"; Lk_.new(x, m.inputs[0]); Lk_.new(y, m.inputs[1]); return m.outputs[0]
    top = mul(mr(sp.outputs["Z"], 0.45, 0.85), 1.6)
    strip = mul(mul(mr(sp.outputs["Y"], -0.15, -0.6), mr(sp.outputs["X"], -0.2, -0.65)), mul(mr(sp.outputs["Z"], -0.15, 0.15), mr(sp.outputs["Z"], 0.65, 0.35)))
    rstrip = mul(mul(mr(sp.outputs["Y"], -0.15, -0.6), mr(sp.outputs["X"], 0.35, 0.75)), mul(mr(sp.outputs["Z"], -0.05, 0.2), mr(sp.outputs["Z"], 0.5, 0.3)))
    env = add(add(top, mul(strip, 1.3)), mul(rstrip, 0.5))
    cmb = N.new("ShaderNodeCombineColor"); [Lk_.new(env, cmb.inputs[i]) for i in range(3)]
    Lk_.new(cmb.outputs[0], WB.inputs["Color"])
    # 相机看到的背景：胶片透明 + 合成里垫暗色底（世界光只用于照明和反射）
    sc.render.film_transparent = True
    tr_ = sc.node_tree; rl_ = tr_.nodes["Render Layers"]; gl_ = next(n for n in tr_.nodes if n.bl_idname == "CompositorNodeGlare")
    ao_ = tr_.nodes.new("CompositorNodeAlphaOver"); ao_.inputs[1].default_value = (0.0105, 0.0115, 0.0145, 1)
    tr_.links.new(rl_.outputs["Image"], ao_.inputs[2]); tr_.links.new(ao_.outputs[0], gl_.inputs["Image"])
world_env()
# 反光板（相机不可见，只进反射探针）+ 反射球探针：黑玻璃门、不锈钢里有柔光箱高光
for nm, pos, sz, st in (("REFL_TOP", (0.0, hi.z + 0.5, 0.75), (1.2, 0.35), 6.0), ("REFL_LEFT", (-0.75, (lo.z + hi.z) / 2 + 0.15, 0.7), (0.25, 1.0), 4.0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=PR.P(*pos)); r_ = bpy.context.object; r_.name = nm; r_.scale = (sz[0], sz[1], 1)
    c_ = r_.constraints.new("TRACK_TO"); c_.target = PR.empty(nm + "_T", ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2)); c_.track_axis = "TRACK_Z"; c_.up_axis = "UP_Y"
    rm_ = bpy.data.materials.new(nm); rm_.use_nodes = True; rn_ = rm_.node_tree; rn_.nodes.remove(rn_.nodes["Principled BSDF"])
    ee_ = rn_.nodes.new("ShaderNodeEmission"); ee_.inputs["Strength"].default_value = st; rn_.links.new(ee_.outputs[0], rn_.nodes["Material Output"].inputs[0])
    r_.data.materials.append(rm_); r_.visible_camera = False; r_.visible_shadow = False
    REFL.append((ee_, st))
try:
    if arg("--noprobe"): raise RuntimeError("跳过反射球探针")
    bpy.ops.object.lightprobe_add(type="SPHERE", location=((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2))
    pr_ = bpy.context.object; pr_.data.influence_distance = max(hi.z - lo.z, 0.4) * 1.6; pr_.data.falloff = 0.3
    try: pr_.data.clip_start = 0.25
    except Exception: pass
except Exception as ex: print("probe", ex)


# ---- 墙面（壁挂镜头）----
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, (lo.z + hi.z) / 2))
wall = bpy.context.object; wall.name = "WALL"; wall.rotation_euler = (math.radians(90), 0, 0); wall.location.y = hi.y + 0.004
wall.data.materials.append(LK.principled("wall_matte", (0.32, 0.31, 0.3), 0.0, 0.85))
WALL_L = LK.area("WALL_KEY", Vector(((lo.x + hi.x) / 2 - 1.1, lo.y - 1.3, (lo.z + hi.z) / 2 + 0.25)), 2.5, 2.5, 0.0, (1, 0.97, 0.92), PR.empty("WALL_TGT", (0.15, hi.y, (lo.z + hi.z) / 2)))

# ================= 关键帧：相机 / 门 / 滚筒 / 产品根 =================
def shot_at(t):
    for s in B["shots"]:
        if s["t0"] <= t < s["t1"]: return s
    return B["shots"][-1]
def cam_state(t):
    s = shot_at(t); u = (t - s["t0"]) / (s["t1"] - s["t0"]); ks = s["keys"]
    if u <= ks[0]["u"]: a, b, x = ks[0], ks[0], 0
    else:
        for a, b in zip(ks, ks[1:]):
            if u <= b["u"]: x = (u - a["u"]) / max(1e-6, b["u"] - a["u"]); break
        else: a, b, x = ks[-1], ks[-1], 0
    x = 0.5 * x + 0.5 * smooth(x)
    o = {k: lerp(a["orbit"][k], b["orbit"][k], x) for k in ("az", "el", "dist")}
    tg = [lerp(a["target"][j], b["target"][j], x) for j in range(3)]; lens = lerp(a["lens"], b["lens"], x)
    az, el = math.radians(o["az"]), math.radians(o["el"])
    pos = [tg[0] + math.sin(az) * math.cos(el) * o["dist"], tg[1] + math.sin(el) * o["dist"], tg[2] + math.cos(az) * math.cos(el) * o["dist"]]
    return PR.P(*pos), PR.P(*tg), lens, s
DROP = B["drop"]
def root_z(t):
    if t < 53.5: return 0.0
    if t < DROP["t0"]: return DROP["h"]
    x = min(1, (t - DROP["t0"]) / (DROP["t1"] - DROP["t0"])); return DROP["h"] * (1 - x * x) if x < 1 else 0.0
TQ = [(f - 1) / FPS for f in range(1, NF + 1)]
for f, t in enumerate(TQ, 1):
    p, tg, lens, s = cam_state(t)
    cam.location = p; cam.keyframe_insert("location", frame=f); cam_t.location = tg; cam_t.keyframe_insert("location", frame=f)
    cam.data.lens = lens; cam.data.keyframe_insert("lens", frame=f)
    for dn in DOORS:
        ax_ = 0 if V["doors"][dn].get("axis", [0, 1, 0])[0] else 2
        Pd["doors"][dn].rotation_euler[ax_] = PR.door_angle(Pd, dn, track(B["doors"].get(dn, [[0, 0]]), t)); Pd["doors"][dn].keyframe_insert("rotation_euler", index=ax_, frame=f)
    for dn in DRUMS:
        Pd["drums"][dn].rotation_euler.y = -integrate_rpm(B["rpm"].get(dn, [[0, 0], [60, 0]]), t); Pd["drums"][dn].keyframe_insert("rotation_euler", index=1, frame=f)
    Pd["root"].location.z = ROOT_BASE.z + root_z(t); Pd["root"].keyframe_insert("location", index=2, frame=f)
def fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action: return []
    try: return list(ad.action.fcurves)
    except Exception: return [fc for l in ad.action.layers for st in l.strips for cb in st.channelbags for fc in cb.fcurves]
for idb in [cam, cam_t, cam.data, Pd["root"]] + list(Pd["doors"].values()) + list(Pd["drums"].values()):
    for fc in fcurves(idb):
        for kp in fc.keyframe_points: kp.interpolation = "CONSTANT" if idb in (cam, cam_t, cam.data) else "LINEAR"
print(f"关键帧 {NF} 帧 {time.time() - t_start:.0f}s", flush=True)

# ================= 每帧直接设置的状态 =================
door_ids = {dn: set(V["doors"][dn]["parts"]) for dn in DOORS}
drum_ids = {i for dn in DRUMS for i in V["drums"][dn]["parts"]}
def xray_map(mode, k):
    """零件 id → 透明度"""
    m = {}
    if mode.startswith("door"):
        ds = DOORS if mode == "door_both" else [MAIN]; a = 0.6 if mode == "door_half" else 0.93
        for dn in ds:
            for i in door_ids[dn]: m[i] = a * k
        return m
    spec = FN["heatwash" if mode == "heatwash" else "drying" if mode == "drying" else "bluelight"]["xray"]
    focus, semi = set(spec["focus"]), set(spec["semi"])
    keep = set(FN["drying"]["heater_ids"]) if mode == "drying" else set(FN.get("bluelight", {}).get("module_ids", [])) if mode == "bluelight" else focus
    for gid in parts:   # 风道件半透明（看得见里面的风路光带），加热件 / 蓝光模块保持实体
        m[gid] = (0.0 if gid in keep else 0.5 if gid in focus else 1 - spec["alpha_semi"] if gid in semi else 1 - spec["alpha_other"]) * k
    return m
def xray_at(t):
    for t0, t1, mode, fd in B["xray"]:
        if t0 <= t < t1:   # 渐变都在区间内完成，不跨镜头切点
            k = 1.0 if fd == 0 else min(smooth((t - t0) / fd) if not any(abs(t0 - s_["t0"]) < 1e-6 for s_ in B["shots"]) else 1.0,
                                       smooth((t1 - t) / fd) if not any(abs(t1 - s_["t1"]) < 1e-6 for s_ in B["shots"]) else 1.0)
            if mode == "door_half": k = 1.0 if t < t1 else 0.0
            return mode, k
    return None, 0.0
# 透视镜头里几乎看不见（透明度 93%）的内部小零件直接隐藏：混合透明的物体数从两百多降到几十，渲染快很多，画面几乎没差别
SHELL_ROLES = {"body", "doorGlass", "doorSurround", "chrome", "hingeWhite"}
def _diag(o):
    a = np.array([o.matrix_world @ Vector(c) for c in o.bound_box]); return float(np.linalg.norm(a.max(0) - a.min(0)))
SHELL = {gid for gid, o in parts.items() if set(Pd["roles"][gid]) & SHELL_ROLES or _diag(o) > 0.18}
print(f"外壳零件 {len(SHELL)} / {len(parts)}", flush=True)
_hidden = set()
_last_x = {}; _orig = {}
def set_xr(o, v):
    """xr>0：各材质槽换成透视副本；xr=0：换回实体材质"""
    if o.name not in _orig: _orig[o.name] = [sl.material for sl in o.material_slots]
    gh = v > 0
    if gh != bool(o.get("_gh", 0)):
        for sl, m in zip(o.material_slots, _orig[o.name]): sl.material = LK.ghost(m) if gh else m
        o["_gh"] = int(gh); o.visible_shadow = not gh   # 透视中的半透明零件不投影（透明阴影在每帧阴影图重建时很贵）
    o["xr"] = v; o.update_tag()
def sv(sock, v):
    """只在数值变化时写入：避免每帧把世界 / 材质标记为已修改（世界光照会因此每帧重新烘焙，非常慢）"""
    if abs(sock.default_value - v) > 1e-5: sock.default_value = v
def sva(obj, attr, v):
    if abs(getattr(obj, attr) - v) > 1e-5: setattr(obj, attr, v)
def svb(obj, attr, v):
    if getattr(obj, attr) != v: setattr(obj, attr, v)
def apply_state(t):
    s = shot_at(t); wall_on = bool(s.get("wall"))
    # 透视
    mode, k = xray_at(t); m = xray_map(mode, k) if mode else {}
    hide = set()
    if mode in ("heatwash", "drying", "bluelight") and k > 0.3:
        spec = FN["heatwash" if mode == "heatwash" else "drying" if mode == "drying" else "bluelight"]["xray"]
        keep_ids = set(spec["focus"]) | set(spec["semi"]) | SHELL
        hide = {gid for gid in parts if gid not in keep_ids}
    for gid in hide ^ _hidden:
        svb(parts[gid], "hide_render", gid in hide)
    _hidden.clear(); _hidden.update(hide)
    for gid, o in parts.items():
        v = round(m.get(gid, 0.0), 3)
        if _last_x.get(gid) != v: set_xr(o, v); _last_x[gid] = v
    # 灯光
    Lk = B["lights"]
    for k_, o in LIG.items():
        grp = "rim" if k_.startswith("rim") else k_
        sva(o.data, "energy", BASE_E[k_] * track(Lk.get(grp, [[0, 1]]), t) * (0.55 if wall_on and grp == "rim" else 0.0 if wall_on and grp == "top" else 1.0))   # 壁挂镜头关顶灯：面光源只照下半空间，会在墙上切出一道硬边光带
    sv(WB.inputs["Strength"], track(Lk["world"], t))
    for ee_, st in REFL: sv(ee_.inputs["Strength"], st * track(Lk["key"], t) * (0.5 if wall_on else 1.0))
    for k_ in REFLK: sv(k_.outputs[0], track(Lk["key"], t))
    sv(ST["ring_em"].inputs["Strength"], 6.0 * track(Lk["ring"], t))
    for o in (ST["floor"], ST["ped"], ST["ring"]): svb(o, "hide_render", wall_on)
    svb(wall, "hide_render", not wall_on); sva(WALL_L.data, "energy", 14.0 if wall_on else 0.0)
    # 内桶补光
    xr_door = k if (mode or "").startswith("door") else 0.0
    for dn in DRUMS:
        base = track(B["inner_light"], t)
        sva(INNER[dn].data, "energy", 1.6 * max(base, 0.5 * xr_door, 0.35 * (k if mode in ("heatwash", "drying", "bluelight") else 0)))
    # 水
    rpmM = lin(B["rpm"][MAIN], t)
    for dn in DRUMS:
        lv = track(B["water"].get(dn, [[0, 0]]), t); r = lin(B["rpm"].get(dn, [[0, 0], [60, 0]]), t)
        set_water(dn, lv, math.radians(max(-8, min(8, r * 0.12))))
    wk = track(B["water_warm"], t); sv(WARM_MIX.inputs["Factor"], wk); sv(wb_.inputs["Emission Strength"], 0.25 * wk)
    for b in G_HEATW: sv(b.inputs["Emission Strength"], 6.0 * track(B["heater_water"], t))
    for b in G_HEATD: sv(b.inputs["Emission Strength"], 6.0 * track(B["heater_dry"], t))
    a = track(B["airflow"], t); sv(AIR.outputs[0], a); sv(PHASE.outputs[0], t * 1.6)
    for o in AIR_OBJS:
        svb(o, "hide_render", a < 0.01)
        for mm_ in o.data.materials:
            sv(mm_.node_tree.nodes["AIR"].outputs[0], a); sv(mm_.node_tree.nodes["PHASE"].outputs[0], t * 1.6)
    if BLUE:
        bv = track(B["blue"], t); sva(BLUE["spot"].data, "energy", 2.5 * bv); sv(BLUE["beam"].outputs[0], 0.22 * bv)
        for b in G_BLUE: sv(b.inputs["Emission Strength"], 8.0 * bv)
    # 面板
    fi = min(NF - 1, int(round(t * 60)))
    for dn, p in PANELS.items():
        sid, lv = p["frames"][min(len(p["frames"]) - 1, fi)]
        if sid >= 0:
            if p["tex"].image != p["imgs"][sid]: p["tex"].image = p["imgs"][sid]
        dim = 1 - 0.75 * (k if (mode in ("door", "door_both") or (mode == "door_half" and dn == MAIN)) else 0)
        dim *= 1 - 0.85 * (k if mode in ("heatwash", "drying", "bluelight") else 0)
        sv(p["em"].inputs["Strength"], (2.2 * lv * dim) if sid >= 0 else 0.0)
        svb(p["obj"], "hide_render", sid < 0)
    # 衣物
    for dn in GAR: set_garments(dn, t)
    # 运动模糊：甩干与开门即停
    svb(sc.render, "use_motion_blur", (28.6 <= t <= 31.3) or (48.5 <= t <= 50.6))

sc.render.motion_blur_shutter = 0.5
# ================= 渲染 =================
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / f"build/master_{KIND}_{Q}.blend"))
OUTDIR.mkdir(parents=True, exist_ok=True)
if arg("--stills"):
    SD = ROOT / "review/stills"; SD.mkdir(parents=True, exist_ok=True)
    for ts in [float(x) for x in arg("--stills").split(",")]:
        f = int(round(ts * FPS)) + 1; sc.frame_set(f); apply_state(ts)
        sc.render.filepath = str(SD / f"{KIND}_{Q}{arg('--tag', '')}_{ts:05.2f}s.png"); bpy.ops.render.render(write_still=True)
        print(f"静帧 {ts}s {time.time() - t_start:.0f}s", flush=True)
else:
    f0 = int(round(float(arg("--t0", "0")) * FPS)) + 1; f1 = min(NF, int(round(float(arg("--t1", str(DUR))) * FPS)))
    n = 0; tr0 = time.time()
    for f in range(f0, f1 + 1):
        out = OUTDIR / f"f_{f:04d}.png"
        if out.exists() and out.stat().st_size > 0: continue
        t = (f - 1) / FPS; sc.frame_set(f); apply_state(t)
        tmp = OUTDIR / f"tmp_{f:04d}.png"; sc.render.filepath = str(tmp); bpy.ops.render.render(write_still=True); tmp.rename(out); n += 1
        if n % 20 == 1: print(f"  帧 {f}/{f1}（{t:.2f}s）已渲 {n} 帧，{(time.time() - tr0) / n:.1f}s/帧", flush=True)
    print(f"完成 {n} 帧 {time.time() - t_start:.0f}s", flush=True)
