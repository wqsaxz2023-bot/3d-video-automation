#!/usr/bin/env python3
"""生成 web/config/parts_map.json（单筒）：零件材质角色、门铰链与滚筒转轴分组、隐藏件。

产品坐标系：Y 上、正面 +Z、观者右 +X、米；= (obj_z, obj_x+171.713, obj_y)/1000（见 tools/build_base_obj.py）。
单筒 CAD 的门系统已是正确装配方向（铰链在观者左、锁舌与面框方口在右、烘干模块在内桶上方），不需要刚体校正。
零件 id = build/segmented.obj 的连通分量编号（tools/segment_obj.py），几何依据见 build/parts_product.json 与审查报告。
核验状态：geometry = 脚本直接验证；user = 用户在双筒工程中明确的同款要求；inferred = 推定，需人工核对。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
audit = json.load(open(ROOT / "build/obj_audit.json"))
YC = 0.171713  # 滚筒轴高度 = obj_x 0（桶壁 g26 半径 94.68–95.52mm、偏心 <0.05mm）

S = {
    "cabinet": [0], "front_panel": [19], "bezel": [5], "bezel_ring_inner": [11],
    "drum_wall": [26], "drum_back": [13], "drum_rim": [4], "drum_spider": [17], "drum_shaft": [51, 57],
    "lifters": [14, 24, 25], "gasket": [35], "outer_tub": [53],
    "door_housing": [21], "door_front": [18], "door_display_disc": [36], "door_inner": [22, 12, 54],
    "latch_tongue": [46], "latch_wire": [34], "hinge_block": [33], "hinge_insert": [32],
    "fan": [6], "ptc_cover": [27], "ptc_block": [30], "ptc_elbow": [28], "ptc_plate": [29], "inlet_flange": [31],
    "outlet_grille": [37], "water_ptc": [20], "water_ptc_seal": [15],
    "feet": [42, 43, 44, 45], "control_box": [3, 49], "motor": [7, 56, 58, 8], "bearings": [1, 2, 23],
    "pump": [10], "valve": [16], "hoses": [38, 39], "blocks": [40, 41, 50], "bracket_bottom": [9],
    "misc": [47, 52, 55, 59], "blue_light": [48],
}
ids = sorted({i for v in S.values() for i in v})
assert ids == list(range(60)), set(range(60)) - set(ids)

blue = json.load(open(ROOT / "build/blue_light_relocation.json"))  # tools/relocate_blue_light.py
corrections = [{
    "id": "blue_light_relocated", "type": "matrix", "m": blue["matrix_row_major_m"], "ids": S["blue_light"],
    "reason": "蓝光模块 g48 原装在门内壳孔位（门心上方 30mm，与 g21 R4.75 孔同轴），洗涤时有漏水隐患，已改到盛水筒上方风机旁；出光面朝向内桶（径向向内），安装耳沿桶轴",
    "status": "user", "evidence": f"用户 2026-10-09 标注图 reference/用户标注_蓝光新位置_红点.png；红点射线命中外桶外表面 {blue['hit_mm']} mm（方位 {blue['angle_deg']}°），新中心 {blue['new_center_mm']} mm，与外桶/风机/机壳 1mm 体素无干涉，距风机 {blue['min_gap_to_fan_mm']}mm",
}]
hinge = [-0.10777, YC, 0.20450]  # 门壳 g21 R2.60 整圆孔 与 支架 g33 R2.42 销柱同心（tools/analyze_single.py 精修）
doors = {"main": {
    "parts": S["door_housing"] + S["door_front"] + S["door_display_disc"] + S["door_inner"] + S["latch_tongue"] + S["latch_wire"],
    "hinge": hinge, "axis": [0, 1, 0], "open_sign": -1, "max_deg": 105,
    "status": {"side": "geometry(铰链支架 g33/g32 在观者左、锁舌 g46 在右)", "axis_position": "geometry(销孔拟合)", "angle": "inferred(沿用双筒约 100°)"},
    "evidence": "门壳 g21 在 (x −107.81, z 204.50) 有 R2.60mm 360° 圆孔，白色支架 g33 在 (−107.72, 204.50) 有 R2.42mm 销柱 → Ø5 销轴，距门心 107.8mm（双筒同款 108.0mm）；支架 g33+嵌件 g32 为机身侧，不随门转（双筒用户铰链实拍 2026-10-09）",
}}
drums = {"main": {
    "center": [0, YC, 0], "axis": [0, 0, 1],
    "parts": S["drum_wall"] + S["drum_back"] + S["drum_rim"] + S["drum_spider"] + S["drum_shaft"] + S["lifters"],
    "status": "geometry", "evidence": "桶壁 g26 半径 94.68–95.52mm、偏心 <0.05mm；三条提升筋 g14/g24/g25 方位 90°/210°/330°（间隔 120.0°）、半径 79.9–96.5mm",
}}
roles = {
    "steelDiamond": {"ids": S["drum_wall"], "status": "photo(双筒实拍)", "note": "不锈钢侧壁；菱形压纹为法线贴图（CAD 为光面多孔圆柱）"},
    "steelPolished": {"ids": S["drum_back"] + S["drum_rim"] + S["drum_spider"] + S["drum_shaft"], "status": "photo(双筒实拍)", "note": "桶底/口沿/三叉支架/转轴：抛光不锈钢"},
    "lifter": {"ids": S["lifters"], "status": "user", "note": "硬约束：与机身同色（MTL 历史值 Material1 为蓝灰色，不采用；不得为红/银）"},
    "rubber": {"ids": S["gasket"] + S["feet"], "status": "photo+inferred", "note": "门封黑色橡胶；4 个吸盘脚按黑色橡胶处理（推定）"},
    "body": {"ids": S["cabinet"] + S["front_panel"] + S["bezel"] + S["door_housing"] + S["outlet_grille"], "status": "photo(双筒实拍)+inferred",
             "note": "瓷白机身、前面板、开口外圈面框、门内侧壳体；后部上方出风格栅 g37 同机身色（推定）"},
    "blueLightModule": {"ids": S["blue_light"], "status": "user+inferred", "note": "蓝光抑菌模块（外壳按白色塑料，出光时发蓝光）"},
    "doorGlass": {"ids": S["door_front"] + S["door_display_disc"], "status": "photo(双筒实拍)", "note": "黑色玻璃门面（显示界面另以代码绘制）"},
    "hingeClear": {"ids": S["latch_tongue"], "status": "user(双筒同款)", "note": "透明塑料门锁舌，与面框右侧方口对应"},
    "hingeWhite": {"ids": S["hinge_block"] + S["hinge_insert"], "status": "user(双筒同款)", "note": "铰链支架/嵌件：白色不透明塑料"},
    "hingeMetal": {"ids": S["latch_wire"], "status": "photo", "note": "锁扣方形铁丝（按用户双筒要求隐藏）"},
}
mtl_kd = {k: v.get("Kd") for k, v in audit["mtl_materials"].items()}
out = {
    "version": 1,
    "product": "单筒洗衣机（洗衣机_stp_2）",
    "glb": [f"assets/base/base{i}.glb" for i in range(4)],
    "part_count": 60,
    "detail": [],
    "glb_source": "assets/洗衣机_stp_2.obj（只读）→ tools/segment_obj.py 连通分量拆件 60 个 → tools/build_base_obj.py + tools/blender_base.py 抽稀(4–30%)并传递高模法线，合计约 101.6 万三角面",
    "frame": "product = (obj_z, obj_x+171.713, obj_y)/1000；GLB = product 绕 Y 180°",
    "recompute_normals": True, "normal_crease_deg": 30,
    "shadow_size": [0.40, 0.42], "label": "单筒",
    "corrections": corrections, "doors": doors, "drums": drums, "roles": roles,
    "hidden": {"ids": S["latch_wire"] + S["door_display_disc"], "status": "user",
               "reason": "①锁扣方形铁丝 g34：沿用用户在双筒中的要求“隐藏掉这个方形直角铁丝件”；②CAD 显示片 g36 带凸起文字（版式与显示贴设计稿不完全一致），会与代码绘制的界面重影 → 隐藏，门前盖 g18 本身为完整黑玻璃面（build/cmp_door36.jpg 对照）"},
    "geometry_edits": [{"ids": S["door_housing"], "tool": "tools/fill_door_hole.py", "status": "user",
                        "what": "门内壳 g21 原蓝光孔（R4.75mm，门心上方 30mm）删除孔壁并两侧封平（用户 2026-10-09：已补上）；只作用于派生副本 build/edits/g21.obj，原始 OBJ 不变"}],
    "panel": {"radius_m": 0.065, "offset_m": [0, 0], "rotation_deg": 0,
              "glass_profile_mm": [[0, 224.61], [25, 224.5], [35, 224.2], [45, 223.7], [60, 222.99], [70, 222.08], [85, 220.98], [100, 219.46]],
              "status": "user(双筒同款)", "size": "Ø13cm（与双筒同款显示贴），去掉两侧黄点，居门玻璃中心",
              "note": "门玻璃前表面轮廓由 g18/g36 实测（r→z）；CAD 显示片 g36 已隐藏，界面以代码绘制在 g18 黑玻璃前表面"},
    "functions_geometry": {
        "drying": "风机 g6（顶部后方）→ PTC 加热块 g30（推定，位于风机出口与弯头之间，罩 g27）→ 弯头风道 g28（内有隔板 g29）→ 法兰 g31 → 外桶顶部前方矩形进风口 → 门内侧 → 内桶 → 外桶后上方风道 → 后壳上方出风格栅 g37",
        "heatwash": "外桶后壁下方矩形窗口装 PTC 加热器 g20（密封圈 g15），加热块伸入内桶后方",
        "bluelight": f"蓝光模块 g48 位于盛水筒（外桶）上方风机旁，出光点 {blue['emit_point_mm']} mm，出光方向 {blue['emit_dir']}（指向滚筒轴）",
    },
    "groups": S, "mtl_kd": mtl_kd,
}
p = ROOT / "web/config/parts_map.json"
p.write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("写入", p, "角色", {k: len(v["ids"]) for k, v in roles.items()}, "隐藏", out["hidden"]["ids"])
