"""横版双筒（左右双筒，桌面款）审核关键帧：0.7kg 波轮配色（石墨灰金属漆机身 #6b6d71、黑玻璃门、浅灰饰圈 #d4d5d7、黑色底脚）。
横版 = parts_map.variants.horizontal：撤销竖版门盖 −90° / 后壳 180°，整机绕正面轴 −90°（铰链在左、把手在右）。
两套配色供审核：A 门圈和半圆把手也用石墨灰；B 门圈和半圆把手用 0.7kg 的浅灰饰圈色。
Blender -b --factory-startup --python blender/keyframe_h.py
"""
import bpy, sys, math, json
from pathlib import Path
from mathutils import Vector
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "blender"))
import product as PR, look as LK
import numpy as np
OD = ROOT / "review/horizontal_keyframe"; OD.mkdir(parents=True, exist_ok=True)

def srgb(h):
    h = h.lstrip("#"); return [PR.srgb2lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]

for pal in ("A", "B"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    Pd = PR.load(ROOT, "twin", variant="horizontal"); PR.rig(Pd); M = LK.assign_materials(Pd, ROOT)
    fr = Pd["V"]["frame"]; root = Pd["root"]
    root.rotation_euler = (0, math.radians(-fr["rotate_z_deg"]), 0); root.location = PR.P(*fr["position"])
    bpy.context.view_layer.update()
    # 0.7kg 配色
    graphite = LK.principled("body_graphite", srgb("#6b6d71"), 0.4, 0.36, 0.45, 0.16)
    trim = LK.principled("trim_light_grey", srgb("#d4d5d7"), 0.0, 0.36, 0.3, 0.3)
    feet = LK.principled("base_black", srgb("#08090a"), 0.0, 0.5, 0.08, 0.4)
    door_ids = {i for d in Pd["V"]["doors"].values() for i in d["parts"]}
    feet_ids = set()
    for gid, o in Pd["parts"].items():
        for sl in o.material_slots:
            m = sl.material
            if m in (M["body"], M["hingeWhite"], M["lifter"]):
                sl.material = trim if (pal == "B" and gid in door_ids and m is M["body"]) else graphite
            elif m is M["rubber"] and gid not in door_ids:
                pass
    # 场景（与 60 秒母版同一套暗场 + 环境反射）
    lo, hi = LK.bbox(Pd); c = (lo + hi) / 2
    ST = LK.stage(Pd, ped_r=(hi.x - lo.x) * 0.72); ST["ring_em"].inputs["Strength"].default_value = 6.0
    L, wb = LK.lights(Pd); cam, tg = LK.camera(50); LK.render_settings(1080, 1920, 32)
    for o_ in L.values(): o_.data.energy *= 1.6
    sc = bpy.context.scene; wt = sc.world.node_tree; N = wt.nodes; Lk_ = wt.links
    tc = N.new("ShaderNodeTexCoord"); sp = N.new("ShaderNodeSeparateXYZ"); Lk_.new(tc.outputs["Generated"], sp.inputs[0])
    def mr(sock, a, b):
        m = N.new("ShaderNodeMapRange"); m.interpolation_type = "SMOOTHSTEP"; m.inputs["From Min"].default_value = a; m.inputs["From Max"].default_value = b; Lk_.new(sock, m.inputs["Value"]); return m.outputs[0]
    def mul(x, y):
        m = N.new("ShaderNodeMath"); m.operation = "MULTIPLY"; Lk_.new(x, m.inputs[0])
        if isinstance(y, float): m.inputs[1].default_value = y
        else: Lk_.new(y, m.inputs[1])
        return m.outputs[0]
    def add(x, y):
        m = N.new("ShaderNodeMath"); m.operation = "ADD"; Lk_.new(x, m.inputs[0]); Lk_.new(y, m.inputs[1]); return m.outputs[0]
    top = mul(mr(sp.outputs["Z"], 0.45, 0.85), 1.6)
    strip = mul(mul(mr(sp.outputs["Y"], -0.15, -0.6), mr(sp.outputs["X"], -0.2, -0.65)), mul(mr(sp.outputs["Z"], -0.15, 0.15), mr(sp.outputs["Z"], 0.65, 0.35)))
    env = add(top, mul(strip, 1.3)); cmb = N.new("ShaderNodeCombineColor"); [Lk_.new(env, cmb.inputs[i]) for i in range(3)]
    Lk_.new(cmb.outputs[0], wb.inputs["Color"]); sc.render.film_transparent = True
    tr_ = sc.node_tree; rl_ = tr_.nodes["Render Layers"]; gl_ = next(n for n in tr_.nodes if n.bl_idname == "CompositorNodeGlare")
    ao_ = tr_.nodes.new("CompositorNodeAlphaOver"); ao_.inputs[1].default_value = (0.0105, 0.0115, 0.0145, 1)
    tr_.links.new(rl_.outputs["Image"], ao_.inputs[2]); tr_.links.new(ao_.outputs[0], gl_.inputs["Image"])
    # 右侧外壳是哪个零件、什么材质
    for gid, o in Pd["parts"].items():
        a_ = np.array([o.matrix_world @ Vector(cc) for cc in o.bound_box])
        if a_[:, 0].max() > hi.x - 0.01: print("RIGHT", pal, gid, [sl.material.name for sl in o.material_slots], flush=True)
    shots = {"01_正面三分之四": (24, 8, 1.3, 50), "02_正面": (0, 4, 1.15, 50), "03_把手特写": (18, 6, 0.42, 50)}
    for name, (az, el, dist, lens) in shots.items():
        t = c.copy()
        if name.startswith("03"): t = Vector((0.27, lo.y, c.z))   # 右门（上桶）门心 x≈0.162，把手在门心右侧约 105mm
        a, e = math.radians(az), math.radians(el)
        tg.location = t; cam.location = t + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist; cam.data.lens = lens
        bpy.context.scene.render.filepath = str(OD / f"横版_配色{pal}_{name}.png"); bpy.ops.render.render(write_still=True)
        print("KEY", pal, name, flush=True)
print("KEY_OK", flush=True)
