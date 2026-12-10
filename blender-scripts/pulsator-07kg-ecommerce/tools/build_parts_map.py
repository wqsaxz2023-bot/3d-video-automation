#!/usr/bin/env python3
"""生成 web/config/parts_map.json（0.7kg 波轮 · 上开盖 · 新版 OBJ 2026-10-12，电商图工程）：零件材质角色、上盖铰链、内桶竖直转轴、隐藏件。

产品坐标：Y 上、正面 +Z（出水嘴/开盖凹口一侧）、观者右 +X、米；= (-obj_z, obj_y+289.252, obj_x)/1000（tools/build_base_obj.py）。
零件 id 沿用旧版编号（tools/export_segmented.py 按包围盒对应）：新版删除了盖内圆形内板 72、盖内格栅 73，74 并入 77，8/10/12/14 并入 9/11/13/15。
核验状态：geometry = 脚本验证；photo = 产品图/实拍；user = 用户确认；inferred = 推定。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASKET_Y = 0.196   # 内桶 g36 包围盒中心高度；轴 = 竖直 Y，过 (0, z=0)

S = {
    "body": [61], "base": [52], "trim_ring_spout": [60],
    "lid_glass": [70], "lid_frame": [71], "lid_inner_shell": [79], "lid_pcb": [75],
    "lid_bumpers": [62, 88, 89, 90, 91, 92, 93], "lid_pins": [94, 95, 76, 78],
    "dry_fan": [80], "dry_ptc": [82], "dry_ptc_housing": [84, 85], "dry_flaps": [83, 86], "dry_sensor": [81],
    "hinge": [50, 87], "front_catch": [51],
    "tub_top_rings": [77], "outer_tub": [0], "corner_blocks": [6, 46, 47, 48],
    "basket": [36], "basket_top_ring": [34], "basket_cap": [38, 35], "drive_coupling": [68, 69, 96],
    "motor_shaft": [18], "drive_flange": [17],
    "water_heater": [3], "water_heater_seal": [1],
    "suspension": [7, 9, 11, 13, 15, 37, 40, 41, 42, 43, 44, 45],
    "feet": [28, 29, 30, 31, 39, 57, 58, 59], "screws_bosses": [53, 54, 55, 56],
    "inlet_elbow": [16], "inlet_valve": [27], "level_tube": [26], "hose_j": [33], "drain_bellows": [21, 32],
    "drain_valve_group": [19, 20, 22, 63, 64, 65, 66], "control_box": [49], "rear_cord": [23, 24], "sensor": [25],
    "misc": [2, 4, 5, 67, 97, 98],
}
ids = sorted({i for v in S.values() for i in v})
NEW = sorted(g["id"] for g in json.load(open(ROOT / "build/groups.json")))
assert ids == NEW, (set(NEW) - set(ids), set(ids) - set(NEW))

LID = (S["lid_glass"] + S["lid_frame"] + S["lid_inner_shell"] + S["lid_pcb"] + S["lid_bumpers"] + S["lid_pins"]
       + S["dry_fan"] + S["dry_ptc"] + S["dry_ptc_housing"] + S["dry_flaps"] + S["dry_sensor"])
doors = {"lid": {
    "parts": LID, "hinge": [0.0, 0.3173, -0.1156], "axis": [1, 0, 0], "open_sign": -1, "max_deg": 100,
    "ghost_hide": S["lid_pcb"] + S["dry_fan"] + S["dry_ptc"] + S["dry_ptc_housing"] + S["dry_flaps"] + S["dry_sensor"],  # 盖体透视（洗涤/脱水）时不显示盖内部件
    "status": {"axis_position": "geometry(销孔拟合)", "angle": "photo(产品图开盖约 95–100°)+tools/hinge_sweep.py"},
    "evidence": "后侧铰链 g50 R2.0 销柱与 g87 R2.5 销孔同心：(y 317.3, z −115.6) mm，轴沿 X；g50/g87 与机身口沿接触多于盖框，作机身侧静止件；"
                "盖沿缓冲垫 62/88–93、前角销 94/95、76/78、面板电路板 75 与烘干模块 80–86 与盖框相连，随盖转动",
}}
drums = {"basket": {
    "center": [0, BASKET_Y, 0], "axis": [0, 1, 0],
    "parts": S["basket"] + S["basket_top_ring"] + S["basket_cap"] + S["drive_coupling"],
    "status": "geometry", "evidence": "内桶 g36（Ø198、桶底波轮筋与桶体为同一连通分量）+ 顶部平衡圈 g34 + 中心盖帽 g38/g35 + 联轴件，绕竖直轴 (x 0, z 0)",
}}
roles = {
    "bodyGraphite": {"ids": S["body"], "status": "photo+user(主图)", "note": "石墨灰细腻金属漆"},
    "baseBlack": {"ids": S["base"] + S["feet"], "status": "photo", "note": "黑色哑光底座与脚垫"},
    "trimGrey": {"ids": S["trim_ring_spout"], "status": "user(口沿颜色实拍)", "note": "浅灰哑光塑料，不是镀铬/银色"},
    "lidGlass": {"ids": S["lid_glass"], "status": "photo", "note": "黑色钢化玻璃，面板图案代码绘制（UI 贴纸核对）"},
    "lidEdge": {"ids": S["lid_frame"], "status": "photo", "note": "黑色亮面盖沿（外壳 g71）"},
    "tubWhite": {"ids": S["lid_inner_shell"] + S["tub_top_rings"] + S["basket_top_ring"] + S["dry_ptc_housing"] + S["dry_flaps"],
                 "status": "photo", "note": "开盖可见：上盖内衬 g79 白色（新版 OBJ 删除圆形内板后露出椭圆凸台与格栅，与实拍上盖内侧一致），桶口白色圈 + 内桶顶部带长方格孔的白色平衡圈 g34（用户内桶实拍）"},
    "steelDiamond": {"ids": S["basket"], "status": "photo+user(内桶实拍 2026-10-09)", "note": "不锈钢内桶：侧壁菱形压纹（法线贴图，CAD 为光面多孔）；桶底/桶口水平面自动拆为抛光不锈钢"},
    "rubber": {"ids": S["lid_bumpers"], "status": "inferred", "note": "盖沿缓冲垫"},
    "hingeDark": {"ids": S["hinge"] + S["front_catch"] + S["lid_pins"], "status": "inferred", "note": "黑色塑料铰链/卡扣"},
}
out = {
    "version": 1, "product": "0.7kg 波轮洗衣机（桌面洗衣机_stp）",
    "glb": [f"assets/base/base{i}.glb" for i in range(3)], "part_count": 92, "detail": [],
    "glb_source": "assets/桌面洗衣机_stp.obj（新版 2026-10-12，只读副本）→ 连通分量（92）→ tools/export_segmented.py（旧编号）→ build_base_obj.py + blender_base.py（不抽稀），约 76 万三角面",
    "frame": "product = (-obj_z, obj_y+289.252, obj_x)/1000；GLB = product 绕 Y 180°",
    "recompute_normals": True, "normal_crease_deg": 30, "smooth_top_normals": S["lid_glass"],
    "shadow_size": [0.46, 0.46], "label": "0.7kg 波轮",
    "corrections": [], "doors": doors, "drums": drums, "roles": roles,
    "steel_env_intensity": {"steelDiamond": 2.2, "steelPolished": 1.6},  # 内桶实拍为亮银色（场景环境里没有桶内互反射，需提高）
    "hide_unless_focus": S["dry_ptc"] + S["dry_sensor"],  # 盖内 PTC/传感器导线穿出白色内衬表面（用户实拍上盖内侧无此线）→ 只在烘干 X 光时显示
    "hidden": {"ids": [], "reason": ""},
    "panel": {"type": "lid07", "glass_part": 70, "center_mm": [0, 329, -5], "size_mm": 240, "up": "-z", "status": "user(UI 贴纸功能键核对，主图工程)"},
    "functions_geometry": {
        "drying": "上盖内：风机 g80（盖后半部）→ PTC 加热块 g82（带散热片，罩 g84/g85）→ 挡片 g83/g86 → g84 底部格栅出风口 → 向下吹入内桶 → 回到上盖（推定为循环风）",
        "heatwash": "外桶底部右侧：加热器 g3（44×54×90mm，跑道形密封圈 g1），45℃ 加热洗 / 95℃ 除菌洗（产品图配置表）",
        "rear": "背面接口（产品图）：排水口（x≈+41mm，排水软管 g32）、电源线（x≈0，g23/g24 线卡）、进水口（x≈−42mm，进水阀 g27）",
    },
    "groups": S,
}
p = ROOT / "web/config/parts_map.json"
p.write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("写入", p, "角色", {k: len(v["ids"]) for k, v in roles.items()}, "上盖零件", len(LID))
