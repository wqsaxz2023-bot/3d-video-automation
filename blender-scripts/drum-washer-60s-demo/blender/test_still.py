"""第一轮测试静帧：导入 → 材质 → 灯光地台 → 几个机位。Blender -b --factory-startup --python blender/test_still.py -- --kind twin|single"""
import bpy, sys, math, json, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "blender"))
import product as PR, look as LK
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
KIND = arg("--kind", "single"); OUT = ROOT / "review/test_stills"; OUT.mkdir(parents=True, exist_ok=True)
W, H = map(int, arg("--size", "1080x1920").split("x"))
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
Pd = PR.load(ROOT, KIND); PR.rig(Pd); LK.assign_materials(Pd, ROOT)
lo, hi = LK.bbox(Pd); c = (lo + hi) / 2
info = {"kind": KIND, "parts": len(Pd["parts"]), "bbox_min": list(lo), "bbox_max": list(hi),
        "doors": {n: sorted({r for i in d["parts"] if i in Pd["roles"] for r in Pd["roles"][i]}) for n, d in Pd["V"]["doors"].items()},
        "door_parts": {n: {i: Pd["roles"].get(i) for i in d["parts"]} for n, d in Pd["V"]["doors"].items()}}
print(json.dumps(info, ensure_ascii=False), flush=True)
(OUT / f"{KIND}_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
ST = LK.stage(Pd); ST["ring_em"].inputs["Strength"].default_value = 6.0
L, wb = LK.lights(Pd)
cam, tg = LK.camera(50)
LK.render_settings(W, H, int(arg("--samples", "24")))
bpy.context.scene.render.film_transparent = False
Hh = hi.z - lo.z
def shot(name, az, el, dist, target, lens, doors=0):
    for n in Pd["doors"]: Pd["doors"][n].rotation_euler.z = PR.door_angle(Pd, n, doors)
    tg.location = target
    a, e = math.radians(az), math.radians(el)
    cam.location = target + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist
    cam.data.lens = lens
    bpy.context.scene.render.filepath = str(OUT / f"{KIND}_{name}.png")
    bpy.ops.render.render(write_still=True); print("渲染", name, f"{time.time() - t0:.0f}s", flush=True)
shot("01_hero", 28, 10, Hh * 3.4, c, 50)
d0 = list(Pd["V"]["doors"].values())[0]; door_c = PR.P(0, d0["hinge"][1], 0.22)
shot("02_doors_open", 18, 8, Hh * 3.2, c, 50, doors=100)
shot("03_drum_close", 8, 4, 0.42, PR.P(0, d0["hinge"][1], 0.05), 32, doors=100)
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / f"build/test_{KIND}.blend"))
print("完成", f"{time.time() - t0:.0f}s", flush=True)
