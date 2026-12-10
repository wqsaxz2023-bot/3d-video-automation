"""已烘焙布料的试验片场景（scene_pilot_cloth.blend）改用新的透明上盖做法（blender/xray_lid.py），不重算布料：
撤掉旧的 Blended 混合 → 原零件 Dithered 淡出 + 玻璃边缘光外壳淡入；X 光推迟到 3.9–4.6 秒（先看到亮着的面板再变透明）；面板换成 panel_H 序列。
用法: Blender -b build/scene_pilot_cloth.blend --python blender/fix_pilot_xray.py -- --out build/scene_pilot_fix.blend [--panel build/shots/panel_H] [--xray '[[0,0],[3.9,0],[4.6,0.95],[10,0.95]]']
"""
import bpy, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "blender")); import xray_lid
argv = sys.argv[sys.argv.index("--") + 1:]
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
sc = bpy.context.scene
n0 = xray_lid.unwrap_all()
keys = json.loads(arg("--xray", "[[0,0],[3.9,0],[4.6,0.95],[10,0.95]]"))
n1 = xray_lid.apply(sc, bpy.data.objects["LID_HINGE"], keys, float(arg("--rim", "0.9")))
pdir = ROOT / arg("--panel", "build/shots/panel_H"); rng = json.load(open(pdir / "range.json")); k = 0
for m in bpy.data.materials:
    if not m.name.startswith("lid_glass_panel") or not m.use_nodes: continue
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and n.image.source == "SEQUENCE":
            im = bpy.data.images.load(str(pdir / f"p_{rng['first']:04d}.png")); im.source = "SEQUENCE"; im.colorspace_settings.name = "sRGB"
            n.image = im; iu = n.image_user; iu.frame_start = rng["first"]; iu.frame_duration = rng["last"] - rng["first"] + 1
            iu.frame_offset = rng["first"] - 1; iu.use_auto_refresh = True; iu.use_cyclic = False; k += 1
bpy.ops.wm.save_as_mainfile(filepath=arg("--out"))
print(f"FIX 撤掉旧 X 光 {n0} 个材质，外壳 {n1} 个，面板序列 {k} 处 → {arg('--out')}", flush=True)
