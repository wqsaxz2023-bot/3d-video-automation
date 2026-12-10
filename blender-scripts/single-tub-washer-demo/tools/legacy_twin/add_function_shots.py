#!/usr/bin/env python3
"""在竖版分镜中加入 S7 加热洗（巴氏除菌）与 S8 烘干，收尾移至 S9（总长 44 秒）。可重复运行。

零件依据（CAD，上桶，机身坐标 = 相对门心）：
  烘干：顶部椭圆进气口(后壳) → 离心风机 g86 → 翅片 PTC g19（罩 g20、框 g147）→ 桶前上进风口 → 45° 吹向门内斜面 → 内桶 → 后壳侧椭圆出风口
  加热洗：桶后壁 PTC g83（凸块伸入桶后壁凹槽）
用法: python3 tools/add_function_shots.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from function_paths import config  # noqa: E402
FPV = config("vertical")

ROOT = Path(__file__).resolve().parents[1]
p = ROOT / "web/config/storyboard.json"
b = json.load(open(p, encoding="utf-8"))
b["duration"] = 44
b["title"] = "双筒洗衣机 功能演示 预览 v2（含加热洗/烘干）"

shots = [s for s in b["shots"] if s["id"] in ("S1", "S2", "S3", "S4", "S5", "S6")]
end = next(s for s in b["shots"] if s["name"] == "收尾")
PANEL_CAM = {"pos": [0.05, 0.514, 0.505], "target": [0.0, 0.494, 0.171], "fov": 28}
shots.append({"id": "S7", "name": "加热洗·巴氏除菌", "start": 27, "end": 34, "camera": {"mode": "keys", "keys": [
    {"t": 27, **PANEL_CAM}, {"t": 27.7, **PANEL_CAM},
    {"t": 28.7, "pos": [0.19, 0.67, 0.76], "target": [0.0, 0.43, -0.03], "fov": 30},
    {"t": 34, "pos": [0.16, 0.64, 0.70], "target": [0.0, 0.43, -0.03], "fov": 30, "ease": "linear"}]}})
shots.append({"id": "S8", "name": "烘干", "start": 34, "end": 41, "camera": {"mode": "keys", "keys": [
    {"t": 34, **PANEL_CAM}, {"t": 34.7, **PANEL_CAM},
    {"t": 35.7, "pos": [0.44, 1.00, 0.84], "target": [0.0, 0.53, 0.02], "fov": 30},
    {"t": 41, "pos": [0.40, 0.96, 0.78], "target": [0.0, 0.53, 0.02], "fov": 30, "ease": "linear"}]}})
end = dict(end); end["id"] = "S9"; end["start"], end["end"] = 41, 44
for k in end["camera"]["keys"]:
    k["t"] = {27: 41, 30: 44}.get(k["t"], k["t"])
shots.append(end)
b["shots"] = shots

T = b["tracks"]
T["productYaw"] = [[0, 0], [5.8, 360], [41, 360], [44, 375]]
T["doorGhost"] = [[0, 1], [15.1, 1], [15.7, 0.12], [22.6, 0.12], [23.1, 1], [27.6, 1], [28.3, 0.1], [33.4, 0.1], [34.0, 1],
                  [34.6, 1], [35.3, 0.1], [40.4, 0.1], [41.0, 1]]
T["drumUpperRpm"] = [[0, 0], [15.7, 0], [16.0, 46], [17.0, 46], [17.3, 0], [17.5, 0], [17.8, -46], [18.8, -46], [19.0, 0], [19.4, 0],
                     [20.6, 160], [21.9, 160], [22.7, 0], [28.8, 0], [29.1, 30], [30.6, 30], [30.8, 0], [31.0, 0], [31.3, -30],
                     [32.9, -30], [33.2, 0], [35.7, 0], [36.1, 40], [40.2, 40], [40.6, 0], [44, 0]]
T["xrayHeat"] = [[0, 0], [27.6, 0], [28.4, 1], [33.3, 1], [33.9, 0]]
T["xrayDry"] = [[0, 0], [34.6, 0], [35.4, 1], [40.3, 1], [40.9, 0]]
T["ptcWaterGlow"] = [[0, 0], [29.0, 0], [29.6, 1], [33.2, 1], [33.8, 0]]
T["ptcDryGlow"] = [[0, 0], [35.2, 0], [35.8, 1], [40.2, 1], [40.8, 0]]
T["waterLevel"] = [[0, 0], [28.2, 0], [29.6, 1], [33.4, 1], [33.9, 0]]
T["waterTemp"] = [[0, 25], [29.6, 25], [33.0, 65], [44, 65]]
T["airTemp"] = [[0, 25], [35.6, 25], [37.0, 45], [44, 45]]

for c in b["captions"]:
    if c["text"].startswith("双筒洗衣机"):
        c["t0"], c["t1"] = 41.2, 43.9
b["captions"] = [c for c in b["captions"] if c["text"] not in ("加热洗 · 巴氏除菌", "烘干")]
b["captions"] += [
    {"t0": 27.9, "t1": 33.9, "text": "加热洗 · 巴氏除菌", "sub": "桶底 PTC 加热洗涤水至约 65℃"},
    {"t0": 34.9, "t1": 40.9, "text": "烘干", "sub": "风机送风 → PTC 加热 · 热风约 45℃ → 经门内斜面导入内桶 → 上方出风口排出"},
]
b["captions"].sort(key=lambda c: c["t0"])
b["badges"] = [x for x in b["badges"] if not x["text"].startswith("示意 · X 光")]


FL = {"风机", "PTC 加热", "进风口", "门内斜面导流", "出风口", "桶内 PTC 加热"}
YU = 0.501553
b["labels"] = [L for L in b["labels"] if L["text"] not in FL]
A = lambda p: [p[0], YU + p[1], p[2]]
LB = FPV["labels"]
b["labels"] += [
    {"t0": 36.0, "t1": 40.4, "anchor": A(LB["风机"]), "text": "风机", "left": True},
    {"t0": 36.4, "t1": 40.4, "anchor": A(LB["PTC 加热"]), "text": "PTC 加热", "left": True},
    {"t0": 36.8, "t1": 40.4, "anchor": A(LB["进风口"]), "text": "进风口"},
    {"t0": 37.2, "t1": 40.4, "anchor": A(LB["门内斜面导流"]), "text": "门内斜面导流"},
    {"t0": 37.8, "t1": 40.4, "anchor": A(LB["出风口"]), "text": "出风口"},
    {"t0": 29.2, "t1": 33.6, "anchor": A(FPV["heater_label"]), "text": "桶内 PTC 加热"},
]

pu = b["panels"]["upper"]
pu["steps"] = [s for s in pu["steps"] if s["t"] < 27]
pu["steps"] += [{"t": 27.25, "lit": ["washing", "lock", "forbid", "sterilizing"]}, {"t": 34.25, "lit": ["drying", "lock", "forbid"]}]
pu["taps"] = [x for x in pu["taps"] if x["t"] < 27] + [{"t": 27.2, "key": "heat"}, {"t": 34.2, "key": "dry"}]

DRY_PATH = FPV["path"]
DRUM_U = [201, 206, 168, 68, 160, 174, 150, 104, 185, 205]
b["functions"] = {
    "_doc": "烘干/加热洗功能动画参数（机身坐标，相对门心）。xray.focus=不透明显示的 CAD 部件；semi=半透明；其余按 alpha_other 透视。",
    "drying": {
        "heater_ids": [19],
        "xray": {"focus": [86, 19, 20, 147], "semi": [161] + DRUM_U, "alpha_semi": 0.25, "alpha_other": 0.07},
        "streams": [{"drum": "upper", "t0": 35.6, "t1": 40.6, "speed": 0.22, "count": 1500, "size": 0.014, "path": DRY_PATH,
                     "colors": [[0, "#3aa6ff"], [1, "#3aa6ff"], [2, "#5cb4ff"], [3, "#ff3d00"], [7, "#ff6a00"], [11, "#ff9a1f"], [13, "#ffb26b"], [16, "#ffd2a8"], [17, "#e2e2e2"]],
                     "spread": [[0, 0.014], [1, 0.008], [3, 0.010], [5, 0.007], [8, 0.016], [11, 0.034], [13, 0.018], [15, 0.008], [17, 0.010]]}],
    },
    "heatwash": {
        "heater_ids": [83],
        "xray": {"focus": [83], "semi": [161] + DRUM_U, "alpha_semi": 0.22, "alpha_other": 0.08},  # 竖版盛水筒 −90° 装配后加热管在桶底
        "water": {"drum": "upper", "t0": 28.2, "t1": 33.9, "down_body": FPV["down"], "radius": 0.118, "depth": 0.19, "z0": -0.035, "level_below_center": 0.03},
        "bubbles": {"drum": "upper", "t0": 29.6, "t1": 33.9, "source": FPV["heater"], "up_body": FPV["up"], "spread": FPV["bubble_spread"], "rise": 0.045, "count": 260},
    },
    "thermos": [{"t0": 29.4, "t1": 33.9, "label": "水温", "track": "waterTemp", "hot": 60},
                {"t0": 35.6, "t1": 40.6, "label": "热风", "track": "airTemp", "hot": 44}],
}
# ---- 成片文案：去掉“示意/代码绘制/预览/待审核/CAD”等制作与审核提示（用户 2026-10-09）----
FINAL_SUB = {
    "360° 产品展示": "上下双筒",
    "双筒前开门": "左侧竖直铰链 · 门向外开启约 100°",
    "内桶：不锈钢": "桶内三条提升筋",
    "洗涤运动示意": None, "洗涤": "内桶正反交替转动",
    "脱水示意": None, "脱水": "单脱程序 · 内桶高速旋转脱水",
    "操作控制区": "上下桶同款触控显示",
    "双筒洗衣机 · 功能演示": None, "双筒洗衣机": "",
}
RENAME = {"洗涤运动示意": "洗涤", "脱水示意": "脱水", "高速旋转示意": "脱水", "双筒洗衣机 · 功能演示": "双筒洗衣机"}
for c in b["captions"]:
    c["text"] = RENAME.get(c["text"], c["text"])
    if FINAL_SUB.get(c["text"]) is not None:
        c["sub"] = FINAL_SUB[c["text"]]
b["badges"] = []
LBL = {"提升筋 ×3 · 机身同色": "提升筋 ×3", "转轴：内桶中心水平轴": "转轴", "选择程序：标准": "选择程序：标准"}
b["labels"] = [dict(L, text=LBL.get(L["text"], L["text"])) for L in b["labels"] if L["text"] != "锁舌对应方口"]
b["title"] = "双筒洗衣机 功能演示"
for s_ in b["shots"]:
    s_["name"] = {"洗涤运动示意": "洗涤", "脱水示意": "脱水"}.get(s_["name"], s_["name"])
json.dump(b, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("写入", p, "镜头", [s["id"] for s in b["shots"]], "时长", b["duration"])
