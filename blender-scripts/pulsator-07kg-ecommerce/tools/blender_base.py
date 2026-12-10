"""Blender 后台：单筒零件批次 → 抽稀 + 高模法线传递 → 基础 GLB（节点 extras 带 source_group_id / source_material_labels）。

不改变形状来源（几何全部来自用户 OBJ），只降低面数；法线取自原始高模，避免旧轻量模型的条纹/孔洞变形。
用法: Blender -b --factory-startup --python tools/blender_detail.py -- <batch.obj> <out.glb> <ratios.json> <report.json>
"""
import json
import sys
import time

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT, RATIOS, REPORT = argv[:4]
ratios = json.load(open(RATIOS))
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=SRC, forward_axis="NEGATIVE_Z", up_axis="Y")
rep = {"source": SRC, "parts": {}}
src_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for hi in src_objs:
    gid = hi.name.split(".")[0]
    ratio = float(ratios.get(gid[1:], 0.15))
    n_hi = len(hi.data.polygons)
    bpy.ops.object.select_all(action="DESELECT")
    hi.select_set(True)
    bpy.context.view_layer.objects.active = hi
    bpy.ops.object.shade_smooth_by_angle(angle=0.5236, keep_sharp_edges=True)  # 30°：CAD 硬边保持锐利
    for m in list(hi.modifiers):
        hi.modifiers.remove(m)
    lo = hi.copy(); lo.data = hi.data.copy(); lo.name = gid + "_lo"
    bpy.context.collection.objects.link(lo)
    bpy.ops.object.select_all(action="DESELECT")
    lo.select_set(True); bpy.context.view_layer.objects.active = lo
    for m in list(lo.modifiers):
        lo.modifiers.remove(m)
    if ratio < 0.999:  # 新版 OBJ 默认不抽稀
        dec = lo.modifiers.new("dec", "DECIMATE"); dec.decimate_type = "COLLAPSE"; dec.ratio = ratio; dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier="dec")
        dt = lo.modifiers.new("nrm", "DATA_TRANSFER"); dt.object = hi
        dt.use_loop_data = True; dt.data_types_loops = {"CUSTOM_NORMAL"}; dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier="nrm")
    n_lo = len(lo.data.polygons)
    rep["parts"][gid] = {"source_polys": n_hi, "detail_tris": n_lo, "ratio": ratio,
                         "materials": [s.material.name if s.material else None for s in lo.material_slots]}
    bpy.data.objects.remove(hi, do_unlink=True)
    lo.name = gid
    lo["source_group_id"] = int(gid[1:])
    lo["source_material_labels"] = [s.material.name if s.material else "" for s in lo.material_slots]
    print(f"  {gid}: {n_hi} → {n_lo}  ({time.time()-t0:.0f}s)", flush=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=False, export_apply=False,
                          export_normals=True, export_texcoords=False, export_materials="EXPORT",
                          export_yup=True, export_extras=True, export_animations=False)
rep["seconds"] = round(time.time() - t0, 1)
json.dump(rep, open(REPORT, "w"), ensure_ascii=False, indent=1)
print("导出", OUT, rep["seconds"], "s")
