"""Blender 后台渲染：总装多视角 + 逐件高亮识别图。
blender -b -P 02_render_parts.py -- <拆件目录> <输出目录> [overview|parts|all] [只渲染的id前缀过滤,逗号分隔]
坐标约定（原STEP）：X=车长方向（-X为车尾），Y=车宽，Z=向上，单位mm。
"""
import bpy, sys, os, json, math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = argv[0], argv[1]
mode = argv[2] if len(argv) > 2 else "all"
only = argv[3].split(",") if len(argv) > 3 and argv[3] else None
os.makedirs(out, exist_ok=True)
parts = json.load(open(os.path.join(src, "parts.json")))

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = "BLENDER_WORKBENCH"
sh = scn.display.shading
sh.light = "STUDIO"; sh.color_type = "OBJECT"; sh.show_cavity = True; sh.cavity_type = "BOTH"
sh.show_object_outline = True; sh.object_outline_color = (0.1, 0.1, 0.1)
scn.render.film_transparent = False
scn.world = bpy.data.worlds.new("w"); scn.world.color = (1, 1, 1)
scn.display_settings.display_device = "sRGB"; scn.view_settings.view_transform = "Standard"
scn.render.resolution_x, scn.render.resolution_y = 1400, 1000

objs = {}
for p in parts:
    f = os.path.join(src, "stl", p["id"] + ".stl")
    bpy.ops.wm.stl_import(filepath=f)
    o = bpy.context.selected_objects[0]
    o.name = p["id"]; o.scale = (0.001, 0.001, 0.001)
    c = p["color"] or [0.6, 0.6, 0.6]
    o.color = (*c, 1)
    objs[p["id"]] = o
bpy.context.view_layer.update()

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scn.collection.objects.link(cam); scn.camera = cam
cam.data.type = "ORTHO"


def bounds(obs):
    lo = Vector((1e9,) * 3); hi = Vector((-1e9,) * 3)
    for o in obs:
        for v in o.bound_box:
            w = o.matrix_world @ Vector(v)
            lo = Vector(map(min, lo, w)); hi = Vector(map(max, hi, w))
    return lo, hi


def aim(obs, d, pad=1.15):
    lo, hi = bounds(obs); c = (lo + hi) / 2; r = (hi - lo).length / 2 + 1e-4
    d = Vector(d).normalized()
    cam.location = c + d * (r * 4 + 1)
    cam.rotation_euler = (-d).to_track_quat("-Z", "Z" if abs(d.z) < 0.99 else "Y").to_euler()
    cam.data.ortho_scale = 2 * r * pad
    cam.data.clip_end = r * 10 + 10


VIEWS = {"iso_FL": (1, -1.2, 0.8), "iso_RR": (-1, 1.2, 0.8), "side_L": (0, -1, 0), "top": (0, 0, 1),
         "front": (1, 0, 0.0001), "rear": (-1, 0, 0.0001), "bottom": (0, 0, -1)}

if mode in ("overview", "all"):
    allobs = list(objs.values())
    kart = [o for o in allobs if o.name not in ("P058", "P059", "P060", "P061", "P062")]
    groups = {"all": allobs, "kart": kart}
    labels = {}
    for gname, obs in groups.items():
        for o in allobs: o.hide_render = o not in obs
        for vn, d in VIEWS.items():
            if gname == "all" and vn not in ("iso_FL", "side_L", "top"): continue
            aim(obs, d)
            fn = f"overview_{gname}_{vn}.png"; scn.render.filepath = os.path.join(out, fn)
            bpy.ops.render.render(write_still=True)
            lab = {}
            for o in obs:
                lo, hi = bounds([o]); cc = (lo + hi) / 2
                p2 = world_to_camera_view(scn, cam, cc); lab[o.name] = [p2.x, 1 - p2.y, p2.z]
            labels[fn] = lab
    json.dump(labels, open(os.path.join(out, "overview_labels.json"), "w"))
    for o in allobs: o.hide_render = False

if mode in ("parts", "all"):
    scn.render.resolution_x, scn.render.resolution_y = 520, 420
    pdir = os.path.join(out, "parts"); os.makedirs(pdir, exist_ok=True)
    kart = [o for o in objs.values() if o.name not in ("P058", "P059", "P060", "P061", "P062")]
    for pid, o in objs.items():
        if only and not any(pid.startswith(x) for x in only): continue
        # 1) 单件近景
        for q in objs.values(): q.hide_render = q is not o
        sh.show_xray = False; sh.color_type = "OBJECT"
        aim([o], VIEWS["iso_FL"], 1.25)
        scn.render.filepath = os.path.join(pdir, f"{pid}_a.png"); bpy.ops.render.render(write_still=True)
        # 2) 整车上下文（X光，高亮）
        ctx = list(objs.values()) if o.name in ("P058", "P059", "P060", "P061", "P062") else kart
        saved = {q.name: tuple(q.color) for q in objs.values()}
        for q in objs.values():
            q.hide_render = q not in ctx
            q.color = (1, 0.15, 0.05, 1) if q is o else (0.82, 0.84, 0.88, 1)
        sh.show_xray = True; sh.xray_alpha = 0.35
        aim(ctx, VIEWS["iso_FL"], 1.05)
        scn.render.filepath = os.path.join(pdir, f"{pid}_b.png"); bpy.ops.render.render(write_still=True)
        for q in objs.values(): q.color = saved[q.name]
        sh.show_xray = False
print("DONE")
