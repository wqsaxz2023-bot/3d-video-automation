"""微距镜头：内裤面料上的污渍在洗涤水流中被分解、脱离纤维（约 4.5 秒，竖屏）。
画面全部代码生成：针织纹面料（着色器凹凸）、有机形状污渍（噪声遮罩，随时间从边缘向内消退）、
淡蓝色洗涤液流带在纤维间穿过、褐色污渍丝带向上脱离并淡出。不画细菌、不画密集颗粒（对密集恐惧症观众友好）。
用法: Blender -b --factory-startup --python blender/macro_stain.py -- --out build/macro_stain --size 540x960 [--frames 1,40,90,130]
"""
import bpy, math, sys, time
from pathlib import Path
from mathutils import Vector
ROOT = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
OUT = Path(arg("--out", str(ROOT / "build/macro_stain"))); OUT.mkdir(parents=True, exist_ok=True)
W, H = map(int, arg("--size", "540x960").split("x"))
FPS, DUR = 30, 4.5; NF = round(FPS * DUR)
FRAMES = [int(x) for x in arg("--frames", "").split(",") if x] or list(range(1, NF + 1))
FABRIC = arg("--color", "#f0a9b8")
t0 = time.time()
def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c] + [1.0]
def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF

# ---------------- 面料：起伏的布面（几何轻微褶皱）+ 针织纹（着色器）----------------
bpy.ops.mesh.primitive_plane_add(size=1); fab = bpy.context.object; fab.name = "FABRIC"; fab.scale = (0.09, 0.16, 1)
bpy.ops.object.transform_apply(scale=True)
sub = fab.modifiers.new("sub", "SUBSURF"); sub.subdivision_type = "SIMPLE"; sub.levels = sub.render_levels = 6
tx = bpy.data.textures.new("folds", "CLOUDS"); tx.noise_scale = 0.06; tx.noise_depth = 1
dp = fab.modifiers.new("folds", "DISPLACE"); dp.texture = tx; dp.strength = 0.004; dp.mid_level = 0.5
for p in fab.data.polygons: p.use_smooth = True
m = bpy.data.materials.new("knit_macro"); m.use_nodes = True; nt = m.node_tree; N = nt.nodes; Lk = nt.links.new
b = N["Principled BSDF"]
tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); Lk(tc.outputs["Object"], sep.inputs[0])
def math_(op, a, bb=None, v=None):
    n = N.new("ShaderNodeMath"); n.operation = op
    if isinstance(a, (int, float)): n.inputs[0].default_value = a
    else: Lk(a, n.inputs[0])
    if bb is not None:
        if isinstance(bb, (int, float)): n.inputs[1].default_value = bb
        else: Lk(bb, n.inputs[1])
    return n.outputs[0]
COLS, ROWS = 560.0, 760.0            # 微距放大：约 1.8mm × 1.3mm 一针，针织纹清晰可见
u = math_("MULTIPLY", sep.outputs["X"], COLS); v = math_("MULTIPLY", sep.outputs["Y"], ROWS)
fx = math_("SUBTRACT", math_("MULTIPLY", math_("FRACT", u), 2.0), 1.0)          # -1..1 针内横向
ax = math_("ABSOLUTE", fx)
vy = math_("FRACT", math_("ADD", v, math_("MULTIPLY", ax, 0.55)))                 # V 形针脚
h = math_("MULTIPLY", math_("SINE", math_("MULTIPLY", vy, math.pi)), math_("SUBTRACT", 1.0, math_("MULTIPLY", ax, ax)))
bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.55; bp.inputs["Distance"].default_value = 0.00025; Lk(h, bp.inputs["Height"])
Lk(bp.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.7; b.inputs["Sheen Weight"].default_value = 0.8; b.inputs["Sheen Roughness"].default_value = 0.3
b.inputs["Specular IOR Level"].default_value = 0.35   # 湿润面料：略有光泽
# 污渍遮罩：有机噪声 > 阈值（阈值随时间上升 → 污渍从边缘向内消退）
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 28; nz.inputs["Detail"].default_value = 6; nz.inputs["Roughness"].default_value = 0.62
Lk(tc.outputs["Object"], nz.inputs["Vector"])
rad = math_("LENGTH" if False else "ADD", 0.0)  # 占位，保持节点序号稳定
vec = N.new("ShaderNodeVectorMath"); vec.operation = "LENGTH"; Lk(tc.outputs["Object"], vec.inputs[0])
fall = math_("SUBTRACT", 1.0, math_("MULTIPLY", vec.outputs["Value"], 26.0))       # 中心约 3.8cm 内
blob = math_("ADD", math_("MULTIPLY", nz.outputs["Fac"], 1.15), math_("MULTIPLY", fall, 0.55))
thr = N.new("ShaderNodeValue"); thr.name = "STAIN_THR"
mask = math_("MULTIPLY", math_("SUBTRACT", blob, thr.outputs[0]), 6.0); mask_n = N.new("ShaderNodeClamp"); Lk(mask, mask_n.inputs["Value"])
mask_s = math_("MULTIPLY", mask_n.outputs[0], 0.82)
mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MIX"
mix.inputs[6].default_value = srgb(FABRIC); mix.inputs[7].default_value = srgb("#7d5a34")
Lk(mask_s, mix.inputs["Factor"])
# 水下焦散（伪）：Voronoi 边缘亮纹随时间流动，叠加到自发光
vor = N.new("ShaderNodeTexVoronoi"); vor.voronoi_dimensions = "4D"; vor.feature = "DISTANCE_TO_EDGE"; vor.inputs["Scale"].default_value = 70
Lk(tc.outputs["Object"], vor.inputs["Vector"]); wv = N.new("ShaderNodeValue"); wv.name = "CAUSTIC_W"; Lk(wv.outputs[0], vor.inputs["W"])
ca = math_("POWER", math_("SUBTRACT", 1.0, math_("MULTIPLY", vor.outputs["Distance"], 9.0)), 6.0)
cac = N.new("ShaderNodeClamp"); Lk(ca, cac.inputs["Value"])
em = math_("MULTIPLY", cac.outputs[0], 0.12)
Lk(mix.outputs[2], b.inputs["Base Color"]); b.inputs["Emission Color"].default_value = (0.75, 0.9, 1.0, 1); Lk(em, b.inputs["Emission Strength"])
fab.data.materials.append(m)
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    thr.outputs[0].default_value = 0.5 + 0.75 * smooth((t - 0.8) / 3.0); thr.outputs[0].keyframe_insert("default_value", frame=f)
    wv.outputs[0].default_value = t * 0.35; wv.outputs[0].keyframe_insert("default_value", frame=f)

# ---------------- 洗涤液流带（淡蓝）与脱离的污渍丝带（淡褐）----------------
def ribbon_mat(name, color, alpha):
    mm = bpy.data.materials.new(name); mm.use_nodes = True; t_ = mm.node_tree
    for n in list(t_.nodes):
        if n.type != "OUTPUT_MATERIAL": t_.nodes.remove(n)
    out = next(n for n in t_.nodes if n.type == "OUTPUT_MATERIAL")
    tc_ = t_.nodes.new("ShaderNodeTexCoord"); sx = t_.nodes.new("ShaderNodeSeparateXYZ"); t_.links.new(tc_.outputs["UV"], sx.inputs[0])
    # 沿长度两端淡出 + 沿宽度中间亮
    a1 = t_.nodes.new("ShaderNodeMath"); a1.operation = "SINE"; m1 = t_.nodes.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; m1.inputs[1].default_value = math.pi
    t_.links.new(sx.outputs["X"], m1.inputs[0]); t_.links.new(m1.outputs[0], a1.inputs[0])
    a2 = t_.nodes.new("ShaderNodeMath"); a2.operation = "SINE"; m2 = t_.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"; m2.inputs[1].default_value = math.pi
    t_.links.new(sx.outputs["Y"], m2.inputs[0]); t_.links.new(m2.outputs[0], a2.inputs[0])
    am = t_.nodes.new("ShaderNodeMath"); am.operation = "MULTIPLY"; t_.links.new(a1.outputs[0], am.inputs[0]); t_.links.new(a2.outputs[0], am.inputs[1])
    gv = t_.nodes.new("ShaderNodeValue"); gv.name = "ALPHA"; gv.outputs[0].default_value = alpha
    af = t_.nodes.new("ShaderNodeMath"); af.operation = "MULTIPLY"; t_.links.new(am.outputs[0], af.inputs[0]); t_.links.new(gv.outputs[0], af.inputs[1])
    e = t_.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = color; e.inputs["Strength"].default_value = 2.0
    tr = t_.nodes.new("ShaderNodeBsdfTransparent"); mx_ = t_.nodes.new("ShaderNodeMixShader")
    t_.links.new(af.outputs[0], mx_.inputs[0]); t_.links.new(tr.outputs[0], mx_.inputs[1]); t_.links.new(e.outputs[0], mx_.inputs[2]); t_.links.new(mx_.outputs[0], out.inputs["Surface"])
    try: mm.surface_render_method = "BLENDED"
    except Exception: pass
    return mm, gv
def ribbon(name, pts, width, mat):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1)
    for bp_, p in zip(sp.bezier_points, pts): bp_.co = p; bp_.handle_left_type = bp_.handle_right_type = "AUTO"
    cu.extrude = width; cu.twist_mode = "MINIMUM"
    o = bpy.data.objects.new(name, cu); sc.collection.objects.link(o); cu.materials.append(mat); return o
import random; rnd = random.Random(5)
blue, blue_a = ribbon_mat("detergent_flow", (0.55, 0.8, 1.0, 1), 0.0)
brown, brown_a = ribbon_mat("soil_lift", (0.55, 0.38, 0.22, 1), 0.0)
FLOWS = []
for i in range(7):
    y0 = -0.07 + i * 0.022; z = 0.003 + rnd.random() * 0.004
    pts = [Vector((-0.07 + k * 0.028, y0 + 0.012 * math.sin(k * 1.3 + i), z + 0.002 * math.sin(k + i))) for k in range(6)]
    o = ribbon(f"FLOW_{i}", pts, 0.005 + rnd.random() * 0.003, blue); FLOWS.append((o, rnd.random()))
LIFTS = []
for i in range(5):
    a = rnd.random() * 6.28; r0 = 0.006 + rnd.random() * 0.01
    base = Vector((math.cos(a) * r0, math.sin(a) * r0, 0.002))
    pts = [base + Vector((0.006 * math.sin(k * 0.9 + i), 0.004 * k * math.cos(a), 0.012 * k)) for k in range(5)]
    o = ribbon(f"LIFT_{i}", pts, 0.0035, brown); LIFTS.append((o, 0.8 + rnd.random() * 1.6))
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    blue_a.outputs[0].default_value = 0.55 * smooth((t - 0.5) / 0.6) * (1 - smooth((t - 3.6) / 0.8)); blue_a.outputs[0].keyframe_insert("default_value", frame=f)
    brown_a.outputs[0].default_value = 0.42 * smooth((t - 1.0) / 0.6) * (1 - smooth((t - 3.0) / 0.9)); brown_a.outputs[0].keyframe_insert("default_value", frame=f)
    for o, ph in FLOWS:   # 流带沿 x 方向流过
        o.location.x = -0.03 + ((t * 0.035 + ph * 0.05) % 0.08) - 0.01; o.keyframe_insert("location", index=0, frame=f)
    for o, t1 in LIFTS:   # 污渍丝带从布面升起
        o.location.z = 0.03 * smooth((t - t1) / 1.6); o.keyframe_insert("location", index=2, frame=f)
        s_ = 0.4 + 0.6 * smooth((t - t1) / 1.0); o.scale = (s_, s_, s_); o.keyframe_insert("scale", frame=f)

# ---------------- 灯光 / 相机 / 世界 ----------------
def area(name, loc, e, size, col):
    L = bpy.data.lights.new(name, "AREA"); L.energy = e; L.size = size; L.color = col
    o = bpy.data.objects.new(name, L); sc.collection.objects.link(o); o.location = loc
    c = o.constraints.new("TRACK_TO"); c.target = fab; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"; return o
area("KEY", (-0.12, -0.08, 0.18), 1.3, 0.12, (0.92, 0.97, 1.0)); area("RIM", (0.15, 0.12, 0.06), 1.2, 0.05, (0.7, 0.85, 1.0)); area("TOP", (0, 0, 0.3), 0.4, 0.3, (1, 1, 1))
w = sc.world = bpy.data.worlds.new("W"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.025, 0.05, 1)
cd = bpy.data.cameras.new("CAM"); cd.lens = 90; cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36
cd.dof.use_dof = True; cd.dof.focus_distance = 0.155; cd.dof.aperture_fstop = 5.6
cam = bpy.data.objects.new("CAM", cd); sc.collection.objects.link(cam); sc.camera = cam
for f, (y, z) in ((1, (-0.11, 0.115)), (NF, (-0.095, 0.10))):   # 缓慢推近
    cam.location = (0.0, y, z); cam.rotation_euler = (math.radians(43), 0, 0); cam.keyframe_insert("location", frame=f)
sc.render.engine = "BLENDER_EEVEE_NEXT"; sc.eevee.taa_render_samples = int(arg("--samples", "24"))
sc.render.resolution_x, sc.render.resolution_y = W, H
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
except Exception: pass
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "macro_stain.blend"))
for f in FRAMES:
    sc.frame_set(f); sc.render.filepath = str(OUT / f"f_{f:04d}.png"); bpy.ops.render.render(write_still=True)
print(f"done {len(FRAMES)} 帧 {time.time() - t0:.0f}s", flush=True)
