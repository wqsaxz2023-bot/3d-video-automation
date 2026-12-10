"""毛巾局部测试（只渲一叠毛巾 + 台面 + 墙，CPU 渲染，不占 GPU、不重渲三套场景）。
  Blender -b --factory-startup --python blender/realistic/towel_lab.py -- --variant base|hem|hem_jit --out review/realistic/towel_lab/x.png
"""
import bpy, sys, math
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import lib
from lib import box, mat_simple, mat_img_pbr, srgb, shade, kelvin, link
from room_a_v2 import towel, mat_quartz_v2, mat_wall_stucco
argv = sys.argv[sys.argv.index("--") + 1:]; arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
V = arg("--variant", "base"); OUT = Path(arg("--out"))
bpy.ops.wm.read_factory_settings(use_empty=True)
box("counter", -0.5, 0.5, -0.3, 0.32, -0.03, 0.0, mat_quartz_v2("quartz", "#d6d0c6", 0.24, 0.035, 0.9, 1100.0), bevel=0.003)
box("wall", -0.5, 0.5, 0.32, 0.4, -0.1, 0.8, mat_wall_stucco("paint", "#e8e3da", 0.88, 0.15))
def tm(nm, hexc):
    return (mat_img_pbr(f"terry_{nm}", "terry_cloth", 0.35, tint=hexc, normal=0.9, rough_add=0.15, ao=0.5, sheen=0.8, spec=0.3),
            mat_img_pbr(f"hem_{nm}", "waffle_pique_cotton", 0.22, tint=shade(srgb(hexc), 0.97), normal=0.5, rough_add=0.1, ao=0.3, sheen=0.4, spec=0.35))
K = dict(bulge=0.6, fill=0.97, crease=1.0, fuzz=60000)
if V != "base": K["hem"] = 0.0022
if V == "hem_jit": K["jitter"] = 2.2
if V == "merged": K.update(fill=1.12, bulge=0.8, jitter=1.6, hem=0.0016)   # 层间压实：内层合成一块，只在折边与包边处可辨
o1, t1 = towel("t0", "tri", 0.0, 0.05, 0.0, 0.31, 0.205, 0.0135 * 0.68, tm("oat", "#d9cfbf"), 11, yaw=math.radians(1.5), layers=6, sag=0.004, **K)
o2, t2 = towel("t1", "tri", -0.005, 0.053, t1 - 0.002, 0.30, 0.2, 0.0125 * 0.68, tm("white", "#f0ede7"), 23, yaw=math.radians(-2.2), layers=6, sag=0.005, **K)
sd = bpy.data.lights.new("SUN", "SUN"); sd.energy = 3.0; sd.angle = math.radians(3.5); sd.color = kelvin(5500)
so = bpy.data.objects.new("SUN", sd); link(so); so.rotation_euler = (math.radians(55), 0, math.radians(-60))
w = bpy.data.worlds.new("w"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.75, 0.8, 0.88, 1); w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9; bpy.context.scene.world = w
camd = bpy.data.cameras.new("C"); cam = bpy.data.objects.new("C", camd); link(cam); bpy.context.scene.camera = cam
lib.set_photo_cam(cam, {"pos": [0.33, 0.14, 0.42], "target": [0.0, 0.03, -0.05], "level": False, "pitchMax": 20, "focal": 60, "fstop": 5.6, "focus": [0.1, 0.04, 0.05]}, 800, 800)
sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 32; sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 800; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
sc.render.filepath = str(OUT); OUT.parent.mkdir(parents=True, exist_ok=True)
import time; t0 = time.time(); bpy.ops.render.render(write_still=True); print("LAB", V, round(time.time() - t0, 1), "s ->", OUT)
