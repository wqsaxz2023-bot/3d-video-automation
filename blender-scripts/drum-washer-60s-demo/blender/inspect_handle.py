"""排查门右侧的半圆形把手：列出门心右侧附近（产品坐标 x 0.06–0.14、门心高度 ±5cm、z 0.15–0.27）的所有零件，含被隐藏的；并渲染门右侧特写。
Blender -b --factory-startup --python blender/inspect_handle.py -- --kind twin|single
"""
import bpy, sys, json, math
from pathlib import Path
from mathutils import Vector
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "blender"))
import product as PR, look as LK
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:]
KIND = argv[argv.index("--kind") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
PM = json.load(open(PR.SRC[KIND]["dir"] / "config/parts_map.json"))
hidden = set(PM.get("hidden", {}).get("ids", []))
# 先把隐藏列表清空，导入全部零件
orig_hidden = PM.get("hidden");
import product
_load = product.load
Pd = PR.load(ROOT, KIND, keep_hidden=True)
door = list(Pd["V"]["doors"].values())[0]; cy = door["hinge"][1]
out = []
for gid, o in Pd["parts"].items():
    a = np.array([o.matrix_world @ Vector(c) for c in o.bound_box])   # Blender 坐标 → 产品 (x, z, -y)
    px = (a[:, 0].min(), a[:, 0].max()); py = (a[:, 2].min(), a[:, 2].max()); pz = (-a[:, 1].max(), -a[:, 1].min())
    if px[1] > 0.06 and px[0] < 0.15 and py[1] > cy - 0.06 and py[0] < cy + 0.06 and pz[1] > 0.15 and pz[0] < 0.28:
        out.append({"id": gid, "roles": Pd["roles"].get(gid), "x": [round(v, 3) for v in px], "y": [round(v, 3) for v in py], "z": [round(v, 3) for v in pz],
                    "tris": len(o.data.polygons), "door_part": gid in door["parts"]})
print("NEAR_HANDLE", json.dumps(out, ensure_ascii=False), flush=True)
print("HIDDEN_IDS", sorted(hidden), flush=True)

# ---- 门右侧特写（实体材质 / doorSurround 标红）----
PR.rig(Pd); M = LK.assign_materials(Pd, ROOT)
LK.stage(Pd); L, wb = LK.lights(Pd); cam, tg = LK.camera(50); LK.render_settings(900, 1200, 16)
od = ROOT / "review/handle"; od.mkdir(parents=True, exist_ok=True)
for name, pos, tgt, lens in (("front", (0.0, cy, 0.75), (0.0, cy, 0.22), 50), ("right_close", (0.16, cy + 0.02, 0.42), (0.10, cy, 0.22), 60)):
    cam.location = PR.P(*pos); tg.location = PR.P(*tgt); cam.data.lens = lens
    for tag, col in (("real", None), ("surround_red", (1, 0, 0, 1))):
        if col: M["doorSurround"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = col
        bpy.context.scene.render.filepath = str(od / f"{KIND}_{name}_{tag}.png"); bpy.ops.render.render(write_still=True)
    M["doorSurround"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.008, 0.009, 0.012, 1)
print("RENDER_OK", flush=True)

# ---- 角色伪彩色（同 Three.js ROLE_REVIEW_COLORS）----
RC = {"body": "#d8d4cc", "lifter": "#ff8a00", "doorGlass": "#1d2a6b", "doorSurround": "#3a3a3a", "chrome": "#9ad0ff", "rubber": "#111111",
      "steelPolished": "#2fb5ff", "steelDiamond": "#00e1c4", "screw": "#7a7aff", "hingeClear": "#e64bff", "hingeWhite": "#f0c0ff", "hingeMetal": "#b000b5", "interior": "#ff3030"}
def hx(h): h = h.lstrip("#"); return [PR.srgb2lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)] + [1]
for r, m in M.items():
    b = m.node_tree.nodes.get("Principled BSDF")
    if b: b.inputs["Base Color"].default_value = hx(RC.get(r, "#ff00ff")); b.inputs["Metallic"].default_value = 0; b.inputs["Roughness"].default_value = 0.6; b.inputs["Coat Weight"].default_value = 0
    try: b.inputs["Transmission Weight"].default_value = 0
    except Exception: pass
bpy.context.scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 3
for name, pos, tgt, lens in (("front", (0.0, cy, 0.75), (0.0, cy, 0.22), 50), ("right_close", (0.16, cy + 0.02, 0.42), (0.10, cy, 0.22), 60)):
    cam.location = PR.P(*pos); tg.location = PR.P(*tgt); cam.data.lens = lens
    bpy.context.scene.render.filepath = str(od / f"{KIND}_{name}_roles.png"); bpy.ops.render.render(write_still=True)
# 门零件逐个列出子网格角色
print("DOOR_ROLES", json.dumps({gid: Pd["roles"].get(gid) for gid in door["parts"]}), flush=True)
print("ROLES_OK", flush=True)
