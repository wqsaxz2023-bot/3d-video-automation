"""微距镜头：95℃ 除菌洗——面料上三种示意细菌（白色念珠菌 / 大肠杆菌 / 金黄色葡萄球菌）在升温中缩小、褪色、消散（约 4 秒，竖屏）。
用户 2026-10-16：45℃ 加热洗 = 分解污渍，95℃ 除菌洗 = 高温灭杀细菌。细菌只画 5 只、彼此分散的卡通化形状（不画密集颗粒，
对密集恐惧症观众友好），不出现任何杀菌率数字。面料针织纹同 macro_stain.py。
用法: Blender -b --factory-startup --python blender/macro_bacteria.py -- --out build/shots/L_bacteria --size 540x960 [--frames 1,40,90]
"""
import bpy, math, sys, time
from pathlib import Path
from mathutils import Vector
ROOT = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
OUT = Path(arg("--out", str(ROOT / "build/shots/L_bacteria"))); OUT.mkdir(parents=True, exist_ok=True)
W, H = map(int, arg("--size", "540x960").split("x"))
FPS, DUR = 30, 4.0; NF = round(FPS * DUR)
FRAMES = [int(x) for x in arg("--frames", "").split(",") if x] or list(range(1, NF + 1))
FABRIC = arg("--color", "#a9c8e6")   # 浅蓝面料：乳白、粉红、金黄三种菌色都看得清
t0 = time.time()
def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c] + [1.0]
def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF

# ---------------- 面料（同 macro_stain.py 的针织纹）----------------
bpy.ops.mesh.primitive_plane_add(size=1); fab = bpy.context.object; fab.name = "FABRIC"; fab.scale = (0.09, 0.16, 1)
bpy.ops.object.transform_apply(scale=True)
sub = fab.modifiers.new("sub", "SUBSURF"); sub.subdivision_type = "SIMPLE"; sub.levels = sub.render_levels = 6
tx = bpy.data.textures.new("folds", "CLOUDS"); tx.noise_scale = 0.06; tx.noise_depth = 1
dp = fab.modifiers.new("folds", "DISPLACE"); dp.texture = tx; dp.strength = 0.004; dp.mid_level = 0.5
for p in fab.data.polygons: p.use_smooth = True
m = bpy.data.materials.new("knit_macro"); m.use_nodes = True; nt = m.node_tree; N = nt.nodes; Lk = nt.links.new
b = next(n for n in N if n.type == "BSDF_PRINCIPLED")
tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); Lk(tc.outputs["Object"], sep.inputs[0])
def math_(op, a, bb=None):
    n = N.new("ShaderNodeMath"); n.operation = op
    if isinstance(a, (int, float)): n.inputs[0].default_value = a
    else: Lk(a, n.inputs[0])
    if bb is not None:
        if isinstance(bb, (int, float)): n.inputs[1].default_value = bb
        else: Lk(bb, n.inputs[1])
    return n.outputs[0]
u = math_("MULTIPLY", sep.outputs["X"], 560.0); v = math_("MULTIPLY", sep.outputs["Y"], 760.0)
fx = math_("SUBTRACT", math_("MULTIPLY", math_("FRACT", u), 2.0), 1.0); ax = math_("ABSOLUTE", fx)
vy = math_("FRACT", math_("ADD", v, math_("MULTIPLY", ax, 0.55)))
h = math_("MULTIPLY", math_("SINE", math_("MULTIPLY", vy, math.pi)), math_("SUBTRACT", 1.0, math_("MULTIPLY", ax, ax)))
bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.55; bp.inputs["Distance"].default_value = 0.00025; Lk(h, bp.inputs["Height"]); Lk(bp.outputs["Normal"], b.inputs["Normal"])
b.inputs["Base Color"].default_value = srgb(FABRIC); b.inputs["Roughness"].default_value = 0.7
b.inputs["Sheen Weight"].default_value = 0.8; b.inputs["Sheen Roughness"].default_value = 0.3; b.inputs["Specular IOR Level"].default_value = 0.35
fab.data.materials.append(m)

# ---------------- 三种细菌（示意，按各自形态与颜色）：用户 2026-10-17 指定标注 白色念珠菌 / 大肠杆菌 / 金黄色葡萄球菌 ----------------
#   白色念珠菌：酵母菌，乳白色椭圆细胞，带一个出芽；大肠杆菌：杆状，粉红（革兰阴性染色色调），几根细鞭毛；
#   金黄色葡萄球菌：球形，金黄色，7 个成一小串（个数少、个头大，不做成密集颗粒）。每种一组，按时间先后缩小、褪色、消散。
def bact_mat(name, c0, c1, glow, sss=0.35, alpha_attr="decay"):
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree
    for n in list(t.nodes):
        if n.type != "OUTPUT_MATERIAL": t.nodes.remove(n)
    out = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
    pb = t.nodes.new("ShaderNodeBsdfPrincipled"); pb.inputs["Roughness"].default_value = 0.32; pb.inputs["Coat Weight"].default_value = 0.6
    pb.inputs["Subsurface Weight"].default_value = sss; pb.inputs["Subsurface Radius"].default_value = (1.0, 0.8, 0.6)
    nz = t.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 4
    cr = t.nodes.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].position = 0.38; cr.color_ramp.elements[1].position = 0.64
    cr.color_ramp.elements[0].color = (*c0, 1); cr.color_ramp.elements[1].color = (*c1, 1)
    t.links.new(nz.outputs["Fac"], cr.inputs[0]); t.links.new(cr.outputs[0], pb.inputs["Base Color"])
    lw = t.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
    em = t.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (*glow, 1)
    mu = t.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = 1.2
    t.links.new(lw.outputs["Facing"], mu.inputs[0]); t.links.new(mu.outputs[0], em.inputs["Strength"])
    ad = t.nodes.new("ShaderNodeAddShader"); t.links.new(pb.outputs[0], ad.inputs[0]); t.links.new(em.outputs[0], ad.inputs[1])
    tr = t.nodes.new("ShaderNodeBsdfTransparent"); mx = t.nodes.new("ShaderNodeMixShader")
    at = t.nodes.new("ShaderNodeAttribute"); at.attribute_type = "OBJECT"; at.attribute_name = alpha_attr
    t.links.new(at.outputs["Fac"], mx.inputs[0]); t.links.new(ad.outputs[0], mx.inputs[1]); t.links.new(tr.outputs[0], mx.inputs[2]); t.links.new(mx.outputs[0], out.inputs["Surface"])
    try: m.surface_render_method = "BLENDED"
    except Exception: pass
    m.use_backface_culling = True
    return m
M_CAN = bact_mat("candida_albicans", (0.80, 0.74, 0.60), (0.97, 0.94, 0.86), (1.0, 0.97, 0.88), 0.5)      # 乳白
M_ECO = bact_mat("e_coli", (0.62, 0.10, 0.28), (0.95, 0.42, 0.60), (1.0, 0.55, 0.72), 0.35)                  # 粉红
M_SAU = bact_mat("s_aureus", (0.62, 0.30, 0.0), (0.98, 0.66, 0.05), (1.0, 0.72, 0.12), 0.12)                  # 金黄
def blob(name, loc, scale, rot_z, mat, parent, wobble=0.02, seg=40):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=1.0, location=loc)
    o = bpy.context.object; o.name = name; o.scale = scale; o.rotation_euler = (0, 0, math.radians(rot_z))
    for p in o.data.polygons: p.use_smooth = True
    o.data.materials.append(mat)
    if wobble:
        dm = o.modifiers.new("wobble", "DISPLACE"); tx_ = bpy.data.textures.new(name + "_w", "CLOUDS"); tx_.noise_scale = 0.7; dm.texture = tx_; dm.strength = wobble
    o.parent = parent; return o
def group(name, loc):
    e = bpy.data.objects.new(name, None); sc.collection.objects.link(e); e.location = loc; return e
SPECIES = []
# 白色念珠菌：母细胞椭圆 + 出芽（左上）
g = group("CANDIDA", (-0.018, 0.017, 0.0)); parts = []
parts.append(blob("CAN_mother", (-0.018, 0.017, 0.0042), (0.0068, 0.0052, 0.0042), 20, M_CAN, None))
parts.append(blob("CAN_bud", (-0.0095, 0.0202, 0.0030), (0.0033, 0.0030, 0.0028), 20, M_CAN, None))
parts.append(blob("CAN_cell2", (-0.029, 0.006, 0.0038), (0.0060, 0.0047, 0.0038), -35, M_CAN, None))
SPECIES.append(("白色念珠菌", g, parts, 1.2, (-0.018, 0.017, 0.010)))
# 大肠杆菌：两根杆菌 + 细鞭毛（右侧）
g = group("ECOLI", (0.020, 0.002, 0.0)); parts = []
for k, (x, y, a) in enumerate(((0.016, 0.010, 28), (0.026, -0.006, -18))):
    rod = blob(f"ECO_rod{k}", (x, y, 0.0030), (0.0085, 0.0030, 0.0030), a, M_ECO, None, wobble=0.012); parts.append(rod)
    for j in range(3):   # 鞭毛：从杆菌一端伸出的细波浪线（每根杆菌 3 根，不密集）
        cu = bpy.data.curves.new(f"ECO_fl{k}{j}", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.00022; cu.bevel_resolution = 2
        sp = cu.splines.new("POLY"); n_ = 18; sp.points.add(n_ - 1)
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a)); side = (-1 if j % 2 else 1) * (0.4 + 0.25 * j)
        for q in range(n_):
            u = q / (n_ - 1); along = -0.0085 - 0.016 * u; wav = 0.0022 * math.sin(u * 9 + j * 1.7) + side * 0.004 * u
            sp.points[q].co = (x + along * ca - wav * sa, y + along * sa + wav * ca, 0.0026 + 0.0008 * u, 1)
        fo = bpy.data.objects.new(f"ECO_fl{k}{j}", cu); sc.collection.objects.link(fo); fo.data.materials.append(M_ECO); parts.append(fo)
SPECIES.append(("大肠杆菌", g, parts, 1.55, (0.021, 0.002, 0.010)))
# 金黄色葡萄球菌：7 个球成一小串（左下）
g = group("SAUREUS", (-0.008, -0.019, 0.0)); parts = []
for k, (dx, dy, dz) in enumerate(((0, 0, 0), (0.0062, 0.0012, 0), (-0.0058, 0.0020, 0), (0.0012, 0.0060, 0), (0.0026, -0.0056, 0), (-0.0040, -0.0048, 0), (0.0008, 0.0006, 0.0050))):
    parts.append(blob(f"SAU_{k}", (-0.008 + dx, -0.019 + dy, 0.0033 + dz), (0.0033, 0.0033, 0.0033), 0, M_SAU, None, wobble=0.01, seg=32))
SPECIES.append(("金黄色葡萄球菌", g, parts, 1.9, (-0.008, -0.019, 0.011)))
for _, g, parts, _, _ in SPECIES:
    for o in parts:
        mw = o.matrix_world.copy(); o.parent = g; o.matrix_parent_inverse = g.matrix_world.inverted(); o.matrix_world = mw
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    for i, (_, g, parts, td, _) in enumerate(SPECIES):
        k = smooth((t - td) / 0.9); s_ = (1 - 0.7 * k) * (1 + 0.035 * math.sin(t * 4.5 + i))
        g.scale = (s_, s_, s_); g.keyframe_insert("scale", frame=f)
        for o in parts: o["decay"] = k; o.keyframe_insert('["decay"]', frame=f)

# ---------------- 升温：暖色主光渐强、整体泛暖，之后回落 ----------------
def area(name, loc, e, size, col):
    L = bpy.data.lights.new(name, "AREA"); L.energy = e; L.size = size; L.color = col
    o = bpy.data.objects.new(name, L); sc.collection.objects.link(o); o.location = loc
    c = o.constraints.new("TRACK_TO"); c.target = fab; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"; return L
key = area("KEY", (-0.12, -0.08, 0.18), 0.85, 0.12, (0.92, 0.97, 1.0)); area("RIM", (0.15, 0.12, 0.06), 0.8, 0.05, (0.7, 0.85, 1.0)); area("TOP", (0, 0, 0.3), 0.2, 0.3, (1, 1, 1))   # 白色面料：主光比粉色版低，针织纹不过曝
heat = area("HEAT", (0.1, -0.12, 0.12), 0.0, 0.2, (1.0, 0.55, 0.22))
for f in range(1, NF + 1):
    t = (f - 1) / FPS; hk = smooth((t - 0.2) / 1.0) * (1 - smooth((t - 3.2) / 0.7))
    heat.energy = 1.5 * hk; heat.keyframe_insert("energy", frame=f)
    key.energy = 0.85 * (1 - 0.35 * hk); key.keyframe_insert("energy", frame=f)
w = sc.world = bpy.data.worlds.new("W"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.022, 0.04, 1)
cd = bpy.data.cameras.new("CAM"); cd.lens = 90; cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36
cd.dof.use_dof = True; cd.dof.focus_distance = 0.155; cd.dof.aperture_fstop = 8.0
cam = bpy.data.objects.new("CAM", cd); sc.collection.objects.link(cam); sc.camera = cam
for f, (y, z) in ((1, (-0.11, 0.115)), (NF, (-0.097, 0.102))):
    cam.location = (0.0, y, z); cam.rotation_euler = (math.radians(43), 0, 0); cam.keyframe_insert("location", frame=f)
sc.render.engine = "BLENDER_EEVEE_NEXT"; sc.eevee.taa_render_samples = int(arg("--samples", "24"))
sc.render.resolution_x, sc.render.resolution_y = W, H
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
except Exception: pass
# 标注点屏幕坐标（每种菌：出现时与开始消散时两处位置，后期用 \\move 跟随镜头推近）
from bpy_extras.object_utils import world_to_camera_view
LB = {}
for name, g, parts, td, anchor in SPECIES:
    t0_, t1_ = 0.35 + 0.15 * len(LB), td + 0.45; pos = []
    for tt in (t0_, t1_):
        sc.frame_set(round(tt * FPS) + 1); bpy.context.view_layer.update(); v = world_to_camera_view(sc, cam, Vector(anchor)); pos.append([round(v.x, 4), round(1 - v.y, 4)])
    LB[name] = {"t0": round(t0_, 3), "t1": round(t1_, 3), "a": pos[0], "b": pos[1]}
import json as _json
(ROOT / "build/shots/L_bacteria_labels.json").write_text(_json.dumps({"bacteria": LB}, ensure_ascii=False, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "macro_bacteria.blend"))
for f in FRAMES:
    sc.frame_set(f); sc.render.filepath = str(OUT / f"f_{f:04d}.png"); bpy.ops.render.render(write_still=True)
print(f"done {len(FRAMES)} 帧 {time.time() - t0:.0f}s", flush=True)
