# 从 shoe-washer-v5.blend 渲染组装图纸用的正投影视图与剖视图（Blender 4.5，Cycles，只走相机射线）
# 剖视原理：正交相机放在剖切面上，看到的是被切开实体的内表面（背面），着色器把背面画成 45° 剖面线
# 每个视图输出一张多层 EXR：颜色、物体索引、法线、深度、背面标记（AOV bf）
# 用法：Blender -b -P render_views.py -- <blend 路径> <输出目录>
import bpy, json, math, os, sys
from mathutils import Euler, Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
BLEND, OUT = argv[0], argv[1]
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=BLEND)
scene = bpy.context.scene
MM = 0.001

# 视图表：key → 观察方向、剖切面、模型窗口（mm，u 横向 / v 纵向）、渲染精度（px/mm）、图纸比例
# 方向约定（第一角画法）：前视 u=X v=Z；左视 u=−Y（前在右）v=Z；俯视 u=X v=Y（后在上）
VIEWS = {
    "front": dict(look="+Y", plane=None, win=(-280, 280, -20, 730), ppm=5, ratio=6),
    "left":  dict(look="+X", plane=None, win=(-330, 230, -20, 730), ppm=5, ratio=6),
    "top":   dict(look="-Z", plane=None, win=(-280, 280, -230, 330), ppm=5, ratio=6),
    "AA":    dict(look="+X", plane=-115, win=(-330, 230, -15, 725), ppm=6, ratio=4),
    "BB":    dict(look="+Y", plane=-40, win=(-275, 275, -15, 725), ppm=6, ratio=4),
    "CC":    dict(look="-Z", plane=80, win=(-290, 290, -240, 330), ppm=6, ratio=4),
    "DD":    dict(look="-Z", plane=690, win=(-290, 290, -240, 330), ppm=6, ratio=4),
}

# ---------- 材质：平涂 + 背面剖面线 + 背面标记 AOV ----------
mats = [m for m in bpy.data.materials if m.users]
BASE = {m.name: tuple(m.diffuse_color[:3]) for m in mats}

def build(m, mode, resx, resy, spacing):
    c = BASE[m.name]
    k = 0.88 if mode == "ext" else 0.62          # 外形图更白，剖视图保留零件色调
    fill = tuple(k + (1 - k) * v for v in c)
    hatch_bg = tuple(0.93 * v for v in fill)
    nt = m.node_tree; nt.nodes.clear()
    N = nt.nodes.new; L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    front = N("ShaderNodeEmission"); front.inputs[0].default_value = (*fill, 1)
    back = N("ShaderNodeEmission")
    tc = N("ShaderNodeTexCoord")
    vm = N("ShaderNodeVectorMath"); vm.operation = "MULTIPLY"; vm.inputs[1].default_value = (resx, resy, 0)
    sep = N("ShaderNodeSeparateXYZ")
    add = N("ShaderNodeMath"); add.operation = "ADD"
    div = N("ShaderNodeMath"); div.operation = "DIVIDE"; div.inputs[1].default_value = spacing
    fr = N("ShaderNodeMath"); fr.operation = "FRACT"
    lt = N("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = 0.11
    mix = N("ShaderNodeMix"); mix.data_type = "RGBA"
    mix.inputs[6].default_value = (*hatch_bg, 1); mix.inputs[7].default_value = (0.22, 0.23, 0.25, 1)
    geo = N("ShaderNodeNewGeometry")
    ms = N("ShaderNodeMixShader")
    aov = N("ShaderNodeOutputAOV"); aov.aov_name = "bf"
    L(tc.outputs["Window"], vm.inputs[0]); L(vm.outputs[0], sep.inputs[0])
    L(sep.outputs[0], add.inputs[0]); L(sep.outputs[1], add.inputs[1])
    L(add.outputs[0], div.inputs[0]); L(div.outputs[0], fr.inputs[0]); L(fr.outputs[0], lt.inputs[0])
    L(lt.outputs[0], mix.inputs[0]); L(mix.outputs[2], back.inputs[0])
    L(geo.outputs["Backfacing"], ms.inputs[0]); L(front.outputs[0], ms.inputs[1]); L(back.outputs[0], ms.inputs[2])
    L(ms.outputs[0], out.inputs[0])
    L(geo.outputs["Backfacing"], aov.inputs["Value"])
    m.surface_render_method = "DITHERED"; m.use_backface_culling = False

# ---------- 场景设置 ----------
meshes = [o for o in scene.objects if o.type == "MESH"]
index_map = {}
for i, o in enumerate(sorted(meshes, key=lambda o: o.name), 1):
    o.pass_index = i; index_map[i] = o.name
    o.hide_render = False
    o.location = (0, 0, 0)          # 防止爆炸偏移残留（.blend 存的是装配态）
    # 各零件绕自身包围盒中心缩 0.1%：相邻零件重合的面错开约 0.25 mm，剖面才不会被邻件“抢走”
    vs = [v.co for v in o.data.vertices]
    c = Vector(((min(v.x for v in vs) + max(v.x for v in vs)) / 2, (min(v.y for v in vs) + max(v.y for v in vs)) / 2, (min(v.z for v in vs) + max(v.z for v in vs)) / 2))
    o.data.transform(Matrix.Translation(c) @ Matrix.Scale(0.999, 4) @ Matrix.Translation(-c))
for vl in scene.view_layers: vl.use = False
vl = scene.view_layers["全部"]; vl.use = True; vl.name = "VL"
for lc in vl.layer_collection.children: lc.exclude = False
vl.use_pass_z = True; vl.use_pass_normal = True; vl.use_pass_object_index = True
if "bf" not in [a.name for a in vl.aovs]:
    a = vl.aovs.add(); a.name = "bf"; a.type = "VALUE"
scene.render.use_freestyle = False
scene.use_nodes = False
scene.render.engine = "CYCLES"
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"; p.get_devices()
    for d in p.devices: d.use = True
    scene.cycles.device = "GPU"
except Exception as e:
    print("CPU 渲染：", e)
scene.cycles.samples = 1; scene.cycles.use_denoising = False
scene.cycles.max_bounces = 0; scene.cycles.transparent_max_bounces = 0
scene.cycles.pixel_filter_type = "BOX"; scene.cycles.filter_width = 0.01
scene.render.film_transparent = False
w = scene.world; w.use_nodes = True
bgn = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
bgn.inputs[0].default_value = (1, 1, 1, 1); bgn.inputs[1].default_value = 1.0
scene.view_settings.view_transform = "Standard"; scene.view_settings.look = "None"
scene.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
scene.render.image_settings.color_depth = "16"
scene.render.image_settings.exr_codec = "ZIP"
scene.render.resolution_percentage = 100

cd = bpy.data.cameras.new("图纸相机"); cd.type = "ORTHO"; cd.sensor_fit = "HORIZONTAL"; cd.clip_end = 20
cam = bpy.data.objects.new("图纸相机", cd); scene.collection.objects.link(cam); scene.camera = cam

ROT = {"+Y": (math.radians(90), 0, 0), "+X": (math.radians(90), 0, math.radians(-90)), "-Z": (0, 0, 0)}
meta = {"index": index_map, "views": {}}
for key, v in VIEWS.items():
    u0, u1, v0, v1 = v["win"]
    resx, resy = int((u1 - u0) * v["ppm"]), int((v1 - v0) * v["ppm"])
    spacing = 2.0 * v["ratio"] * v["ppm"]          # 图纸上约 2 mm 一根剖面线
    for m in mats: build(m, "ext" if v["plane"] is None else "sec", resx, resy, spacing)
    uc, vc = (u0 + u1) / 2 * MM, (v0 + v1) / 2 * MM
    dist = v["plane"] * MM if v["plane"] is not None else None
    if v["look"] == "+Y":
        cam.location = (uc, dist if dist is not None else -3.0, vc)
    elif v["look"] == "+X":
        cam.location = (dist if dist is not None else -3.0, -uc, vc)     # u = −Y
    else:
        cam.location = (uc, vc, dist if dist is not None else 3.0)
    cam.rotation_euler = Euler(ROT[v["look"]], "XYZ")
    cd.ortho_scale = (u1 - u0) * MM
    cd.clip_start = 0.0002 if v["plane"] is not None else 0.01
    scene.render.resolution_x, scene.render.resolution_y = resx, resy
    scene.render.filepath = os.path.join(OUT, f"{key}.exr")
    bpy.ops.render.render(write_still=True)
    meta["views"][key] = dict(v, res=(resx, resy))
    print("rendered", key, resx, resy)
json.dump(meta, open(os.path.join(OUT, "views.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE")
