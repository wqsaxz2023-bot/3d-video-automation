"""脚踏款外观渲染。
blender -b -P 06_render_concept.py -- <拆件目录> <方案目录> <输出目录> [cycles_samples]
"""
import bpy, sys, os, json, math, glob
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
src, design, out = argv[0], argv[1], argv[2]
samples = int(argv[3]) if len(argv) > 3 else 96
os.makedirs(out, exist_ok=True)
parts = {p["id"]: p for p in json.load(open(os.path.join(src, "parts.json")))}
Yc = -1480.0
REMOVED = ["P042", "P044", "P049", "P080", "P085", "P086", "P065", "P072", "P087"]
TRAILER = ["P058", "P059", "P060", "P061", "P062", "P063", "P064"]
MODIFIED = ["P088"]          # 后车身左侧前唇开链条让位口
REPURPOSE = ["P023", "P025"]  # 原操纵杆外壳 -> 手刹杆

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
pivot = bpy.data.objects.new("pivot", None); scn.collection.objects.link(pivot)
pivot.location = (-0.1414, Yc / 1000, -0.3175)


def srgb2lin(c): return tuple((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def mat(name, rgb, rough=0.38, metal=0.0, alpha=1.0, emit=None):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*srgb2lin(rgb), 1)
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha; m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    m.diffuse_color = (*rgb, alpha)
    return m


def load(path, name, rgb, rough=0.38, metal=0.0):
    bpy.ops.wm.stl_import(filepath=path)
    o = bpy.context.selected_objects[0]; o.name = name
    o.data.materials.append(mat(f"m_{rgb}_{rough}_{metal}", rgb, rough, metal))
    o.color = (*rgb, 1)
    # 以前轮触地点为支点俯仰 -1.058°，使原模型中偏高12.5mm的后轮落地
    p = Vector((-0.1414, Yc / 1000, -0.3175))
    o.matrix_world = Matrix.Translation(p) @ Matrix.Rotation(math.radians(-1.058), 4, "Y") @ Matrix.Translation(-p) @ Matrix.Diagonal((0.001, 0.001, 0.001, 1))
    bpy.ops.object.shade_auto_smooth(angle=math.radians(35)) if hasattr(bpy.ops.object, "shade_auto_smooth") else None
    return o


orig = {}
for pid, p in parts.items():
    c = tuple(p["color"] or [0.6, 0.6, 0.6])
    metal = 0.0; rough = 0.4
    if c == (0.604, 0.604, 0.604) and p["wall_mm"] < 6 and p["volume_cm3"] < 60 and pid not in ("P031", "P034", "P040", "P045"):
        metal, rough = 0.85, 0.35
    orig[pid] = load(os.path.join(src, "stl", pid + ".stl"), pid, c, rough, metal)

NEWCOL = {"N01": ((0.05, 0.05, 0.05), 0.5, 0.6), "N02": ((0.6, 0.6, 0.62), 0.3, 1.0), "N03": ((0.04, 0.04, 0.04), 0.35, 0.5),
          "N04": ((0.03, 0.03, 0.03), 0.6, 0.0), "N05": ((0.7, 0.7, 0.72), 0.25, 1.0), "N06": ((0.55, 0.55, 0.57), 0.3, 1.0),
          "N07": ((0.1, 0.1, 0.1), 0.5, 0.2), "N08": ((0.6, 0.6, 0.62), 0.3, 1.0), "N09": ((0.7, 0.7, 0.72), 0.25, 1.0),
          "N10": ((0.45, 0.45, 0.47), 0.4, 1.0), "N11": ((0.08, 0.08, 0.08), 0.5, 0.5), "N12": ((0.35, 0.35, 0.37), 0.4, 1.0),
          "N14": ((0.319, 0.133, 0.033), 0.4, 0.0)}
new = {}
for f in sorted(glob.glob(os.path.join(design, "new_parts", "*.stl"))):
    n = os.path.basename(f)[:-4]; c, r, m = NEWCOL[n[:3]]
    new[n] = load(f, n, c, r, m)
bpy.context.view_layer.update()

# 卡丁车的手刹拉线（示意）
# 地面 + 灯光
bpy.ops.mesh.primitive_plane_add(size=12, location=(-0.45, Yc / 1000, -0.3175))
ground = bpy.context.active_object; ground.name = "ground"
gm = mat("ground", (0.93, 0.93, 0.92), 0.8); ground.data.materials.append(gm)
ground.is_shadow_catcher = False

world = bpy.data.worlds.new("w"); scn.world = world; world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = 0.45


def area(name, loc, rot, size, energy):
    l = bpy.data.lights.new(name, "AREA"); l.size = size; l.energy = energy
    o = bpy.data.objects.new(name, l); o.location = loc; o.rotation_euler = rot; scn.collection.objects.link(o)


area("key", (0.6, Yc / 1000 + 1.6, 1.6), (math.radians(-45), math.radians(15), math.radians(170)), 1.8, 420)
area("fill", (-1.6, Yc / 1000 - 1.4, 1.2), (math.radians(50), math.radians(-20), math.radians(-40)), 2.5, 160)
area("top", (-0.45, Yc / 1000, 2.2), (0, 0, 0), 2.5, 180)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scn.collection.objects.link(cam); scn.camera = cam


def bounds(obs):
    lo = Vector((1e9,) * 3); hi = Vector((-1e9,) * 3)
    for o in obs:
        for v in o.bound_box:
            w = o.matrix_world @ Vector(v); lo = Vector(map(min, lo, w)); hi = Vector(map(max, hi, w))
    return lo, hi


def aim(obs, d, ortho=False, pad=1.12, lens=60):
    lo, hi = bounds(obs); c = (lo + hi) / 2; r = (hi - lo).length / 2
    d = Vector(d).normalized()
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.location = c + d * (r * 4 + 1); cam.data.ortho_scale = 2 * r * pad
    else:
        cam.data.lens = lens
        dist = r * pad / math.tan(cam.data.angle / 2) * 1.0
        cam.location = c + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = 100


def show(obs_visible):
    for o in list(orig.values()) + list(new.values()):
        o.hide_render = o not in obs_visible


def cycles(res=(1800, 1200)):
    scn.render.engine = "CYCLES"; scn.cycles.samples = samples; scn.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences; prefs.compute_device_type = "METAL"; prefs.get_devices()
        for d in prefs.devices: d.use = True
        scn.cycles.device = "GPU"
    except Exception as e:
        print("GPU fallback", e)
    scn.render.resolution_x, scn.render.resolution_y = res
    scn.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scn.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    looks = [i.identifier for i in scn.view_settings.bl_rna.properties["look"].enum_items]
    scn.view_settings.look = next((l for l in looks if "Medium High" in l), "None")
    ground.hide_render = False


def workbench(res=(1800, 1200), color="MATERIAL"):
    scn.render.engine = "BLENDER_WORKBENCH"
    sh = scn.display.shading; sh.light = "STUDIO"; sh.color_type = color
    sh.show_cavity = True; sh.cavity_type = "BOTH"; sh.show_object_outline = True; sh.object_outline_color = (0.15, 0.15, 0.15)
    sh.show_shadows = False
    scn.view_settings.view_transform = "Standard"
    scn.render.resolution_x, scn.render.resolution_y = res
    ground.hide_render = True


def render(fn):
    scn.render.filepath = os.path.join(out, fn); bpy.ops.render.render(write_still=True); print("saved", fn)


kart_orig = [o for k, o in orig.items() if k not in TRAILER]
pedal_set = [o for k, o in orig.items() if k not in TRAILER + REMOVED] + list(new.values())
elec_set = kart_orig
mode = argv[4] if len(argv) > 4 else "all"

if mode in ("all", "hero"):
    cycles()
    for nm, d in (("01_脚踏款_左前45", (1.0, 1.05, 0.62)), ("02_脚踏款_左后45", (-1.0, 1.0, 0.55)), ("03_脚踏款_右前45", (1.0, -1.05, 0.62))):
        show(pedal_set); aim(pedal_set, d, lens=55); render(nm + ".png")
    show(elec_set); aim(pedal_set, (1.0, 1.05, 0.62), lens=55); render("00_原电动款_左前45_对比.png")

if mode in ("all", "ortho"):
    workbench()
    show(pedal_set)
    for nm, d in (("04_左视图", (0, 1, 0.0001)), ("05_俯视图", (0, 0, 1)), ("06_前视图", (1, 0, 0.0001)), ("07_后视图", (-1, 0, 0.0001))):
        aim(pedal_set, d, ortho=True, pad=1.08); render(nm + ".png")
    # 机构透视：隐藏链罩、后车身、座椅、座椅底座、左后轮
    hide = {"N14_链罩(新开模)", "P088", "P053", "P052", "P028", "P046", "P047", "P045", "P048"}
    mech = [o for o in pedal_set if o.name not in hide]
    show(mech); aim(pedal_set, (0, 1, 0.0001), ortho=True, pad=1.08); render("08_机构透视_左视图(隐藏链罩座椅后车身左后轮).png")
    aim(pedal_set, (0.9, 1.0, 0.75), ortho=False, pad=1.0, lens=50); render("09_机构透视_左前45.png")

if mode in ("all", "class"):
    workbench(color="OBJECT")
    saved = {o.name: tuple(o.color) for o in list(orig.values()) + list(new.values())}
    for k, o in orig.items():
        o.color = (0.80, 0.81, 0.83, 1)
        if k in MODIFIED: o.color = (1.0, 0.55, 0.0, 1)
        if k in REPURPOSE: o.color = (0.95, 0.85, 0.1, 1)
    for k, o in new.items():
        o.color = (0.1, 0.75, 0.25, 1) if k.startswith("N14") else (0.15, 0.45, 0.95, 1)
    show(pedal_set)
    aim(pedal_set, (1.0, 1.05, 0.62), ortho=False, lens=55); render("10_改动分类_左前45.png")
    aim(pedal_set, (-1.0, 1.0, 0.55), ortho=False, lens=55); render("11_改动分类_左后45.png")
    # 原车：取消的电动件
    for k, o in orig.items():
        o.color = (1.0, 0.0, 0.75, 1) if k in REMOVED else (0.80, 0.81, 0.83, 1)
    show(elec_set); aim(elec_set, (1.0, 1.05, 0.62), ortho=False, lens=55); render("12_原电动款_取消件高亮.png")
    aim(elec_set, (-0.6, -1.0, -0.5), ortho=False, lens=55); render("13_原电动款_取消件高亮_底部.png")
    for n, c in saved.items(): bpy.data.objects[n].color = c
print("DONE")
