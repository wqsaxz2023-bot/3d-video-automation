#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bake_09kg_clean_upright_permanent.py
====================================
在 Colab Blender 4.2.3 中一次性把所有已验证的 0.9kg 几何修复永久烘焙回
09kg_drum_washer_clean_upright.obj（并自动备份原 zip 后覆盖写回 Google Drive）：
  1) 整槽剔除 [18, 19, 22, 5]（门锁舌 / 门锁扣手 / 铰链支架 / 凸起功能字嵌件）
  2) 清除 Slot 08 中心区与前门彩屏窗口所有残留旧立体浮雕字子网格（100% 零重影）
  3) 清除右门边 3 点钟方向多出来的竖直细条/铁丝松散件（不动前门玻璃顶点，镜面零波纹）
  4) 清除门内原位旧蓝光模块 g48（Slot 2）
  5) 导出永久纯净版 09kg_drum_washer_clean_upright.obj（+ .mtl），备份旧 zip 并更新 Drive 模型包。
"""
import argparse, importlib.util, os, shutil, sys, time, zipfile
import bpy
import numpy as np

def parse_args(argv):
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-script", required=True, help="render_09kg_full_video_t4_v4_white_r5.py 路径")
    ap.add_argument("--obj-in", required=True, help="当前解压后的 09kg_drum_washer_clean_upright.obj")
    ap.add_argument("--zip-out", required=True, help="Google Drive 上的 09kg_drum_washer_clean_upright.obj.zip 路径")
    ap.add_argument("--work-dir", default="/content/model_baked", help="本地导出临时目录")
    return ap.parse_args(argv)

def main():
    a = parse_args(sys.argv)
    t0 = time.time()
    spec = importlib.util.spec_from_file_location("v4r5", a.render_script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    print(f"[Bake] 导入原模型：{a.obj_in}", flush=True)
    obj = mod.import_obj(a.obj_in, "Z")
    mod.get_slot_ids(obj)
    dummy_args = mod.parse_args(["--", "--obj", a.obj_in, "--clean-upright"])
    mod.normalize_clean(obj, mod.slot_stats(obj), dummy_args)

    # 1) 隐藏/剔除 18, 19, 22, 5
    hide_ids = [18, 19, 22, 5]
    mod.cull_slots(obj, hide_ids)
    # 2) 清除彩屏残留浮雕重影
    mod.cull_slot08_screen_text(obj, dummy_args)
    # 3) 清除右门边竖直铁丝（仅松散件，不动玻璃顶点）
    mod.cull_right_door_wire(obj, dummy_args)

    # 4) 清除门内原位旧蓝光模块 g48（Slot 2）
    ids = mod.get_slot_ids(obj)
    mm = float(obj.get("wm_mm", mod.TARGET_HEIGHT / mod.RAW_HEIGHT_MM))
    co, ls, lt, mi, lv = mod.mesh_arrays(obj.data)
    cen = mod.face_centroids(ls, lt, lv, co)
    idx_of = {s: i for i, s in enumerate(ids) if s is not None}
    if 15 in idx_of and 12 in idx_of and 2 in idx_of:
        rfv, _ = mod._face_loops(ls, lt, lv, np.nonzero(mi == idx_of[15])[0])
        gfv, _ = mod._face_loops(ls, lt, lv, np.nonzero(mi == idx_of[12])[0])
        dcx, dcz, dR = mod.door_circle_xz(np.concatenate([co[np.unique(rfv)], co[np.unique(gfv)]]))
        y_front = float(co[np.unique(gfv), 1].min())
        r_door = np.hypot(cen[:, 0] - dcx, cen[:, 2] - dcz)
        uv_old_mask = (mi == idx_of[2]) & (r_door <= 55.0 * mm) & (cen[:, 1] <= y_front + 80.0 * mm)
        if uv_old_mask.any():
            old = obj.data
            me = mod.build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, ~uv_old_mask, list(old.materials))
            obj.data = me
            bpy.data.meshes.remove(old)
            me.name = "WASHER_MESH"
            print(f"[Bake] 永久剔除旧门内蓝光模块 g48 (Slot 2): {int(uv_old_mask.sum())} 面", flush=True)

    # 5) 导出永久纯净版 OBJ（保持 Z-up / -Y 前朝向，与 clean_upright 规范完全一致）
    os.makedirs(a.work_dir, exist_ok=True)
    out_obj = os.path.join(a.work_dir, "09kg_drum_washer_clean_upright.obj")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.obj_export(
        filepath=out_obj,
        export_selected_objects=True,
        export_materials=True,
        export_normals=True,
        export_uv=False,
        forward_axis="NEGATIVE_Y",
        up_axis="Z",
    )
    out_mtl = out_obj[:-4] + ".mtl"
    assert os.path.isfile(out_obj), "OBJ 导出失败"
    print(f"[Bake] 导出完成：{out_obj} ({os.path.getsize(out_obj)/1024/1024:.1f} MB)", flush=True)

    # 6) 备份原 Google Drive zip（若尚无备份）并原子替换
    bak_zip = a.zip_out + ".bak_pre_v4white"
    if os.path.isfile(a.zip_out) and not os.path.isfile(bak_zip):
        shutil.copy2(a.zip_out, bak_zip)
        print(f"[Bake] 已备份原模型包 → {bak_zip}", flush=True)

    tmp_zip = os.path.join(a.work_dir, "09kg_drum_washer_clean_upright.obj.zip")
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(out_obj, os.path.basename(out_obj))
        if os.path.isfile(out_mtl):
            zf.write(out_mtl, os.path.basename(out_mtl))
    shutil.copy2(tmp_zip, a.zip_out)
    # 同步更新 Colab 本地盘 /content/model 里的 OBJ，后续同会话渲染立即生效
    shutil.copy2(out_obj, a.obj_in)
    if os.path.isfile(out_mtl):
        shutil.copy2(out_mtl, a.obj_in[:-4] + ".mtl")
    print(f"[Bake] ✅ 已永久写回 Google Drive：{a.zip_out} ({os.path.getsize(a.zip_out)/1024/1024:.1f} MB)，耗时 {time.time()-t0:.1f}s", flush=True)

if __name__ == "__main__":
    main()
