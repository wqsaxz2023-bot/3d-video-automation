#!/usr/bin/env python3
"""生成 web/config/parts_map.json：零件角色、刚体校正、门铰链与滚筒转轴分组。

产品坐标系：Y 向上、正面 +Z、米 = GLB 绕 Y 旋转 180°。门轴心 (0, y_c)，滚筒轴 = Z。
每一项都写明依据和核验状态：
  geometry  = 本工程脚本对 OBJ/GLB 几何直接验证
  photo     = 与实拍照片/视频帧对照
  user      = 用户明确说明（含 2026-10-06/07 已确认的校正）
  inferred  = 推定，需人工核对
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
obj = json.load(open(ROOT / "build/obj_audit.json"))
YC = {"upper": 0.501553, "lower": 0.177606}

U, L = "upper", "lower"
S = {  # 每桶对应的源零件 id（由 build/obj_audit.json 几何定位，见审查报告）
    "drum_wall": {U: [201], L: [61]},
    "drum_back": {U: [206], L: [170]},
    "drum_rim": {U: [168], L: [39]},
    "drum_spider": {U: [68], L: [97]},
    "spider_screws": {U: [160, 174, 150], L: []},
    "lifters": {U: [104, 185, 205], L: [50, 169, 209]},
    "lifter_clips": {U: [42, 49, 216, 72, 106, 109, 127, 162, 175, 196, 198, 217],
                     L: [90, 190, 71, 114, 210, 100, 155, 37, 125, 178, 59, 166]},
    "gasket": {U: [63], L: [130]},
    "gasket_screws": {U: [126, 132, 139, 142, 149, 157, 164, 171], L: [180, 186, 193, 199, 207, 212, 214, 219]},
    "bezel": {U: [34], L: [96]},
    "bezel_screws": {U: [143, 151, 158, 165, 172], L: [181, 187, 194, 200, 211]},
    "bezel_discs": {U: [38, 51], L: [101, 121]},
    "door_core": {U: [21, 75, 52], L: [238, 239, 123]},
    "door_fasteners": {U: [40, 57, 67, 82], L: [107, 124, 133, 145]},
    "latch_wire": {U: [80], L: [141]},
    "hinge_block": {U: [30], L: [237]},
    "hinge_insert": {U: [89], L: [148]},
    "hinge_screws": {U: [32, 47, 66, 73], L: [92, 115, 131, 138]},
}


def both(k):
    return S[k][U] + S[k][L]


# ---- 竖版：每桶的“盛水筒组件”整体 −90° 装配（用户 2026-10-09：竖桶时内部盛水筒转过组装，烘干模块位于内桶上方）----
CABINET = {0, 235, 22, 23, 24, 25, 26, 27}          # 机身前面板、后壳、角部导轨
already = set()
for k in ("door_core", "door_fasteners", "latch_wire", "hinge_block", "hinge_insert", "hinge_screws", "bezel", "bezel_screws", "bezel_discs"):
    already |= set(S[k][U] + S[k][L])
TUB_ASM = {U: [], L: []}
SHARED = []
for g in obj["groups"]:
    gid = g["id"]
    if gid in CABINET or gid in already:
        continue
    zc = (g["min"][2] + g["max"][2]) / 2
    if abs(zc + 162) < 25:            # 两桶之间的共用件（排水泵、控制盒及其螺钉，|z+162|<25mm）保持随机身
        SHARED.append(gid)
    elif zc > -162:
        TUB_ASM[U].append(gid)
    else:
        TUB_ASM[L].append(gid)
corrections = []
for d in (U, L):
    c = [0.0, YC[d], 0.0]
    corrections += [
        {"id": f"tub_assembly_{d}", "type": "rotate_z", "deg": -90, "center": c, "ids": TUB_ASM[d],
         "reason": "竖版内部盛水筒组件（外桶、内桶、提升筋、烘干风机/PTC/风道、桶内加热管、配重、电机、管路等）整体转 −90° 装配，烘干模块位于内桶上方",
         "status": "user", "evidence": "用户 2026-10-09 说明；与门系统 −90° 校正一致（横版即 CAD 原始方向）"},
    ]
    corrections += [
        {"id": f"door_fasteners_{d}", "type": "rotate_z", "deg": -90, "center": c,
         "ids": S["door_fasteners"][d] + S["latch_wire"][d],
         "reason": "门圈紧固件与锁扣铁丝未随 2026-10-06 门盖 -90° 校正一起转动，补同一刚体校正",
         "status": "user+geometry", "evidence": "door_assembly.json(2026-10-07 用户授权); 本工程 rig_analysis.json: -90° 后与门体最近距离一致(≈8.3mm, 铁丝 0.75mm)"},
        {"id": f"hinge_block_{d}", "type": "rotate_z", "deg": -90, "center": c,
         "ids": S["hinge_block"][d] + S["hinge_insert"][d] + S["hinge_screws"][d],
         "reason": "铰链支架+嵌件+螺钉在 CAD 原方向位于门下方(与门锁相对)。竖版门系统整体 -90° 后位于观者左侧；支架固定在面框上，不随门转动",
         "status": "photo+inferred", "evidence": "实拍 02_双筒开门结构.jpg / IMG_5949: 门左缘透明铰链块内含金属件; 几何: g30/g89 位于门壳体积内(半径 94.5–115mm)、与门锁 52 相对 180°"},
        {"id": f"bezel_latch_slot_{d}", "type": "rotate_z", "deg": -90, "center": c,
         "ids": S["bezel"][d] + S["bezel_screws"][d] + S["bezel_discs"][d],
         "reason": "面框上的门锁方口在 CAD 中位于开口上方，应与门右侧透明锁舌 52 对应 → 面框同门系统 -90°，方口转到右侧",
         "status": "user+photo", "evidence": "用户 2026-10-09 指出“上方口要改位置，与透明件对应”并附照片; 实拍 IMG_5949 方口位于开口右侧"},
        {"id": f"bezel_discs_inward_{d}", "type": "translate", "offset": [0, 0, -0.0053], "ids": S["bezel_discs"][d],
         "reason": "内部圆片向内 5.3mm（2026-10-07 用户判定为内部配件、不应外露）", "status": "user",
         "evidence": "door_assembly.json internal_relocations"},
    ]

hinge_r, hinge_z = 0.1080, 0.2136  # 铰链销轴：g21 门壳与 g30 支架共有 R2.5mm 整圆孔（Hough 拟合，build/hinge_pin 分析）
hinge_x = -hinge_r
doors = {d: {
    "parts": S["door_core"][d] + S["door_fasteners"][d] + S["latch_wire"][d],
    "hinge": [hinge_x, YC[d], hinge_z], "axis": [0, 1, 0], "open_sign": -1, "max_deg": 105,
    "status": {"side": "photo(观者左侧竖直铰链)", "angle": "photo(约 100–110°)", "axis_position": "geometry(销孔拟合) + user photo"},
    "evidence": "门壳 g21 与铰链支架 g30 在同一位置各有 R2.5mm 360° 圆孔 = Ø5 销轴（门心下 108.0mm、深 213.6mm，CAD 原始方向）；支架 g30 由 4 颗螺钉固定在面框上，属机身侧不随门转（用户 2026-10-09 铰链实拍）；build/hinge_sweep_pin.json：绕此轴 10–110° 无新增接触",
} for d in (U, L)}

drums = {d: {
    "center": [0, YC[d], 0], "axis": [0, 0, 1],
    "parts": S["drum_wall"][d] + S["drum_back"][d] + S["drum_rim"][d] + S["drum_spider"][d] + S["spider_screws"][d] +
             S["lifters"][d] + S["lifter_clips"][d],
    "status": "geometry", "evidence": "rig_analysis.json: 桶壁半径 95.2mm、偏心 <0.35mm; 三条提升筋半径 87.4mm、间隔 120.0°",
} for d in (U, L)}

roles = {
    "steelDiamond": {"ids": both("drum_wall"), "status": "photo", "note": "不锈钢侧壁；菱形压纹为法线贴图(CAD 为光面多孔圆柱)"},
    "steelPolished": {"ids": both("drum_back") + both("drum_rim") + both("drum_spider"), "status": "photo", "note": "桶底/口沿/三叉支架抛光不锈钢"},
    "screw": {"ids": both("spider_screws") + both("lifter_clips") + both("gasket_screws") + both("door_fasteners") + both("hinge_screws") + both("bezel_screws"), "status": "inferred"},
    "lifter": {"ids": both("lifters"), "status": "user+photo", "note": "硬约束：与机身同色（MTL 历史值为纯红 Kd 1,0,0；旧 GLB 为灰金属，均不采用）"},
    "rubber": {"ids": both("gasket"), "status": "photo"},
    "body": {"ids": both("bezel"), "status": "photo", "note": "开口外圈白色面框"},
    "hingeClear": {"ids": [52, 123], "status": "user", "note": "透明塑料门锁舌（用户照片 2026-10-09）"},
    "hingeWhite": {"ids": both("hinge_block") + both("hinge_insert"), "status": "user", "note": "铰链支架/嵌件：白色不透明塑料（用户铰链实拍 2026-10-09，忽略色差）"},
    "hingeMetal": {"ids": both("latch_wire"), "status": "photo", "note": "锁扣铁丝（已按用户要求隐藏）"},
    "interior": {"ids": both("bezel_discs"), "status": "user"},
}
mtl_kd = {k: v.get("Kd") for k, v in obj["mtl_materials"].items()}
out = {
    "version": 1,
    "glb": "assets/washer_base.glb",
    "detail": [f"assets/detail/{b}.glb" for b in ("drum_upper", "drum_lower", "front_upper", "front_lower", "rear_shell_v")],
    "knockouts": "竖版后壳剪除 K_B_*、横版剪除 K_A_* 敲落孔（上方出风口挡片，用户 2026-10-09），tools/knockouts.py",
    "recompute_normals": True,
    "normal_crease_deg": 30,
    "detail_note": "tools/extract_parts_obj.py + tools/blender_detail.py：原始 OBJ 零件适度抽稀(6–30%)并传递高模法线",
    "glb_source": "2026-10-06 由用户 OBJ 轻量化（240 零件，610,907 三角面），原件只读",
    "frame": "product = GLB 绕 Y 180° = (-obj_x, obj_z+501.553, obj_y)/1000；Y 上、正面 +Z、观者右 = +X",
    "door_y": YC, "corrections": corrections, "doors": doors, "drums": drums, "roles": roles,
    "hidden": {"ids": both("bezel_discs") + both("latch_wire"), "status": "user",
               "reason": "用户 2026-10-09：①面框上“这两个圆坑不需要”——凸台/凹坑由 tools/fill_bezel_pockets.py 在细节几何中封平，坑内圆片 38/51/101/121 隐藏；②“隐藏掉这个方形直角铁丝件”——锁扣方形铁丝 80/141 隐藏"},
    "geometry_edits": [{"ids": both("bezel"), "tool": "tools/fill_bezel_pockets.py", "status": "user",
                        "what": "删除面框 4 处圆形凸台(每处 23,167 面)并按边界高度封平；仅作用于细节层副本，原始 OBJ 不变"}],
    "panel": {"radius_m": 0.065, "offset_m": [0, 0], "doors": ["upper", "lower"], "status": "user",
              "size": "用户 2026-10-09：操作界面做到直径 13cm（按显示贴外圆 Ø130mm，发光外圈约 Ø113mm）；去掉两侧黄点；位置居门玻璃中心（推定）",
              "source": "用户 2026-10-09 提供显示贴设计稿「戴森滚筒显示贴 2050100277」与启动实拍；上下桶同一界面（用户确认）",
              "note": "CAD 无面板图案，界面以代码绘制在门玻璃前表面(实测穹面轮廓)，加法混合模拟透光显示，不含实拍倒影"},
    "variants": {
        "horizontal": {
            "label": "横版（左右双筒）",
            "detail": [f"assets/detail/{b}.glb" for b in ("drum_upper", "drum_lower", "front_upper", "front_lower", "rear_shell_h")],
            "storyboard": "config/storyboard_horizontal.json",
            "status": "inferred+photo",
            "evidence": "CAD 原始门系统为“铰链在门下、锁舌/方口在门上”，整机绕正面轴 −90°（CAD 顶→观者右）后即为左右双筒、铰链在左、锁舌与方口在右，与用户横放参考图（把手在右）一致。竖版的门盖 −90°、后壳 180° 校正在横版中撤销；铰链块/面框/紧固件的竖版校正不使用。待用户横版实拍视频核对。",
            "exclude_corrections": [c["id"] for c in corrections if not c["id"].startswith("bezel_discs_inward")],
            "corrections": [
                {"id": "undo_door_core_upper", "type": "rotate_z", "deg": 90, "center": [0, YC[U], 0], "ids": S["door_core"][U],
                 "reason": "撤销 2026-10-06 为竖版做的门盖 −90°，回到 CAD 原始（横版）方向", "status": "geometry"},
                {"id": "undo_door_core_lower", "type": "rotate_z", "deg": 90, "center": [0, YC[L], 0], "ids": S["door_core"][L],
                 "reason": "同上（下门）", "status": "geometry"},
                {"id": "undo_rear_shell", "type": "rotate_z", "deg": 180, "center": [0, 0.339576, 0], "ids": [235],
                 "reason": "撤销竖版后壳 180°，回到 CAD 原始方向（接口凹位随整机转到观者右端）", "status": "inferred"},
            ],
            "doors": {d: {
                "parts": doors[d]["parts"], "hinge": [0, YC[d] - hinge_r, hinge_z], "axis": [1, 0, 0], "open_sign": 1, "max_deg": 105,
                "status": "geometry", "evidence": "同竖版销轴（CAD 原始方向：门心下 108mm）；整机 −90° 后为门左侧竖直轴"} for d in (U, L)},
            "panel": {"rotation_deg": 90},
            "frame": {"rotate_z_deg": -90, "position": [-0.339576, 0.159163, 0],
                      "note": "机身绕正面 Z 轴 −90°：CAD 顶(+Y)→观者右；机身 +X 侧着地；高约 318mm、宽约 679mm"},
            "shadow_size": [0.86, 0.5],
        }
    },
    "tub_assembly": {"upper": TUB_ASM[U], "lower": TUB_ASM[L], "shared_static": SHARED},
    "groups": S, "mtl_kd": mtl_kd,
}
p = ROOT / "web/config/parts_map.json"
p.write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("写入", p, "校正", len(corrections), "角色", {k: len(v["ids"]) for k, v in roles.items()})
