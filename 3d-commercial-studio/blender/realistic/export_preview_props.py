"""把写实版场景里的道具（毛巾、扫描藤篮/盆栽/花瓶、按压瓶、纱帘、晾衣杆等）按 Cycles 同一构建器导出为 glTF（应用修改器，不含毛发），
供 Three.js 编辑器预览加载：轮廓、体积、位置与 Cycles 完全一致（glTF Y 上 = Studio 产品坐标，无需再变换）。只构建、不渲染。
  Blender -b --factory-startup --python blender/realistic/export_preview_props.py -- --config library/scenes/realistic/room-c_realistic-v2.json --out library/scenes/realistic/preview_props/room-c_realistic-v2.glb
"""
import bpy, sys, json
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
argv = sys.argv[sys.argv.index("--") + 1:]
arg = lambda k: argv[argv.index(k) + 1]
ROOT = HERE.parents[1]
cfg = json.load(open(ROOT / arg("--config")))
bpy.ops.wm.read_factory_settings(use_empty=True)
mod = __import__(cfg["builder"]); mod.build(cfg)
PRE = ("towel", "dispenser", "pump_", "wicker_basket", "potted_plant", "ceramic_vase", "voile", "rack", "hanger", "curtain_track")
keep = [o for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith(PRE) or (o.parent and o.parent.name.startswith(("wicker_basket", "potted_plant", "ceramic_vase"))))]
for o in keep:
    for m in list(o.modifiers):
        if m.type == "PARTICLE_SYSTEM": o.modifiers.remove(m)   # 毛发绒面不导出（预览不需要）
    if o.name.startswith(("towel", "voile")):   # 预览用：减面（轮廓不变），控制文件体积
        d = o.modifiers.new("preview_decimate", "DECIMATE"); d.ratio = 0.2
# 织物材质：Cycles 里是“贴图明度 × 指定底色”，glTF 只会导出原贴图（蓝/黄）→ 换成同底色的简单材质给预览
flat = {}
for o in keep:
    for i, m in enumerate(o.data.materials):
        if m and m.name.split(".")[0].startswith(("terry_", "hem_", "waffle_")):
            if m.name not in flat:
                tint = next((n.inputs[6].default_value[:] for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeMix" and n.blend_type == "MULTIPLY" and not n.inputs[6].is_linked), (0.8, 0.8, 0.8, 1))
                fm = bpy.data.materials.new("pv_" + m.name); fm.use_nodes = True; b = fm.node_tree.nodes["Principled BSDF"]
                b.inputs["Base Color"].default_value = tint; b.inputs["Roughness"].default_value = 0.95; flat[m.name] = fm
            o.data.materials[i] = flat[m.name]
bpy.ops.object.select_all(action="DESELECT")
for o in keep: o.select_set(True)
out = ROOT / arg("--out"); out.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(out), use_selection=True, export_apply=True, export_yup=True, export_format="GLB", export_image_format="JPEG", export_jpeg_quality=80)
print("EXPORTED", len(keep), "objects ->", out, round(out.stat().st_size / 1e6, 2), "MB")
