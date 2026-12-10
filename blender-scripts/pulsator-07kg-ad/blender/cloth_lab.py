"""衣物质感试验台：两条内裤、一双袜子落到台面上，近景渲染若干帧，用来调“柔软内裤”的样子（与洗衣机场景无关，快）。
用法: Blender -b --factory-startup --python blender/cloth_lab.py -- --out build/cloth_lab [--frames 20,45,90]
"""
import bpy, sys, math, time
from pathlib import Path
from mathutils import Matrix, Euler, Vector
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
import garments
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
OUT = Path(arg("--out", str(ROOT / "build/cloth_lab"))); OUT.mkdir(parents=True, exist_ok=True)
FR = [int(x) for x in arg("--frames", "25,50,90").split(",")]
import json as _j
PH = _j.loads(arg("--phys", "{}")); RS = _j.loads(arg("--res", "{}")); garments.RES.update(RS)
SUBL = int(arg("--subsurf", "1"))
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = max(FR); sc.render.fps = 30
bpy.ops.mesh.primitive_plane_add(size=2); fl = bpy.context.object
fl.modifiers.new("collision", "COLLISION"); fl.collision.thickness_outer = 0.002; fl.collision.cloth_friction = 15
fm = bpy.data.materials.new("table"); fm.use_nodes = True; fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.052, 0.058, 1)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.5; fl.data.materials.append(fm)
items = [("brief", "#f6f2ea", (-0.13, 0.06, 0.10), (8, -6, 12)), ("brief", "#f0a9b8", (0.14, 0.03, 0.17), (-10, 12, -18)), ("sock", "#9fc3e6", (0.0, -0.06, 0.25), (6, 0, 75))]
garments.make_garments("G_ALL", [(k, Matrix.Translation(Vector(p)) @ Euler([math.radians(v) for v in r]).to_matrix().to_4x4(), col) for k, col, p, r in items], sc, max(FR), PH)
bpy.data.objects["G_ALL"].modifiers["smooth"].render_levels = SUBL
print("verts", sum(len(o.data.vertices) for o in sc.objects if o.name.startswith("G")), flush=True)
cam_d = bpy.data.cameras.new("C"); cam_d.lens = 30; cam = bpy.data.objects.new("C", cam_d); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0.0, -0.5, 0.42); cam.rotation_euler = (math.radians(50), 0, 0)
for loc, e, s in (((-0.5, -0.4, 0.8), 40, 0.8), ((0.6, 0.2, 0.5), 15, 0.6), ((0, 0.6, 0.4), 20, 0.3)):
    L = bpy.data.lights.new("L", "AREA"); L.energy = e; L.size = s; o = bpy.data.objects.new("L", L); sc.collection.objects.link(o); o.location = loc
    c = o.constraints.new("TRACK_TO"); c.target = fl; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
w = sc.world = bpy.data.worlds.new("W"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.02, 0.02, 0.025, 1)
sc.render.engine = "BLENDER_EEVEE_NEXT"; sc.eevee.taa_render_samples = 32
sc.render.resolution_x = sc.render.resolution_y = 900
try: sc.view_settings.view_transform = "AgX"
except Exception: pass
sc.frame_set(1)
with bpy.context.temp_override(scene=sc): bpy.ops.ptcache.bake_all(bake=True)
print(f"bake {time.time() - t0:.0f}s", flush=True)
for f in FR:
    sc.frame_set(f); sc.render.filepath = str(OUT / f"f_{f:04d}.png"); bpy.ops.render.render(write_still=True)
print(f"done {time.time() - t0:.0f}s", flush=True)
