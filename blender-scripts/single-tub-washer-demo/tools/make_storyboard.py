#!/usr/bin/env python3
"""生成 web/config/storyboard.json（单筒，50 秒，10 个分镜，9:16 竖屏；与双筒定稿同一节奏与文案风格，另加蓝光抑菌）。

坐标：产品坐标（米，Y 上，正面 +Z）；productOffset 让体积中心落在转台轴上。
滚筒轴高 YC = 0.171713；门玻璃前表面 z = 0.2246（世界 z = 0.2246 − 0.0636 = 0.161）。
功能路径（相对滚筒轴心，见 parts_map.functions_geometry）由 CAD 零件位置确定：
  风机 g6 (0.018, 0.131, 0.023) → PTC 块 g30 (−0.005, 0.131, 0.076) → 弯头 g28 → 法兰 g31 (0, 0.116, 0.105) → 外桶顶部前方进风口
  → 45° 吹向门内侧 → 内桶 → 外桶后上方 → 出风格栅 g37 (0, 0.096, −0.059)
  桶内 PTC g20 (0, −0.077, −0.041)
  蓝光模块 g48：用户 2026-10-09 改到盛水筒上方风机旁（tools/relocate_blue_light.py → build/blue_light_relocation.json）
用法: clip-python -I tools/make_storyboard.py
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BL = json.load(open(ROOT / "build/blue_light_relocation.json"))
BL_C = [v / 1000 for v in BL["new_center_mm"]]
BL_EMIT = [v / 1000 for v in BL["emit_point_mm"]]
_n = [-v for v in BL["emit_dir"]]  # 外桶外法线（径向）
_k = math.radians(25)               # 出光略向前倾 25°，照入内桶（推定）
BL_DIR = [-_n[0] * math.cos(_k), -_n[1] * math.cos(_k), math.sin(_k)]
YC = 0.171713
GZ = 0.2246            # 门玻璃前表面（产品坐标）
OFF = [0, 0, -0.0636]
WZ = GZ + OFF[2]       # 门玻璃前表面（世界坐标）


def cam(t, pos, target, fov=27, ease=None):
    k = {"t": t, "pos": [round(v, 4) for v in pos], "target": [round(v, 4) for v in target], "fov": fov}
    if ease:
        k["ease"] = ease
    return k


def shot(i, name, t0, t1, keys):
    return {"id": f"S{i}", "name": name, "start": t0, "end": t1, "camera": {"mode": "keys", "keys": keys}}


TW = lambda v: [v[0], v[1] - 0.3299, v[2] - 0.01]  # noqa: E731  双筒上桶机位 → 单筒（滚筒轴 0.5016→0.1717，门面世界 z 0.171→0.161）
C = [0, 0.165, 0]            # 整机取景中心（世界）
D = [0, YC, WZ]              # 门玻璃中心（世界）
PANEL_CAM = TW([0.055, 0.517, 0.53])
PANEL_END = TW([0.05, 0.514, 0.505])
D = TW([0.0, 0.494, 0.171])
shots = [
    shot(1, "360°展示", 0, 6, [cam(0, [0.41, 0.345, 0.86], C), cam(6, [0.385, 0.325, 0.81], C, ease="linear")]),
    shot(2, "开门", 6, 10, [cam(6, [0.5, 0.38, 1.08], [-0.095, 0.165, 0.07], 31), cam(10, [0.46, 0.36, 0.98], [-0.09, 0.165, 0.07], 31, ease="linear")]),
    shot(3, "不锈钢内桶特写", 10, 14, [cam(10, TW([0.42, 0.62, 0.95]), TW([-0.02, 0.49, 0.02]), 28),
                                cam(14, TW([0.13, 0.545, 0.43]), TW([-0.015, 0.5, -0.05]), 32, ease="inOut")]),
    shot(4, "洗涤", 14, 19, [cam(14, TW([0.3, 0.56, 0.95]), TW([0, 0.47, 0.06]), 28), cam(15.2, TW([0.1, 0.52, 0.98]), TW([0, 0.49, 0.06]), 28),
                           cam(19, TW([0.08, 0.515, 0.9]), TW([0, 0.495, 0.06]), 28, ease="linear")]),
    shot(5, "脱水", 19, 23, [cam(19, TW([0.08, 0.515, 0.9]), TW([0, 0.495, 0.06]), 28), cam(23, TW([0.05, 0.51, 0.8]), TW([0, 0.5, 0.06]), 28, ease="linear")]),
    shot(6, "操作控制区", 23, 27, [cam(23, [0.2, 0.23, 0.85], [0, 0.17, 0.04]), cam(24.2, [0.18, 0.225, 0.8], [0, 0.17, 0.04], ease="linear"),
                              cam(24.95, PANEL_CAM, D, 28), cam(27, PANEL_END, D, 28, ease="linear")]),
    shot(7, "加热洗·巴氏除菌", 27, 34, [cam(27, PANEL_END, D, 28), cam(27.7, PANEL_END, D, 28),
                                  cam(28.7, TW([0.19, 0.67, 0.76]), TW([0, 0.43, -0.03]), 30), cam(34, TW([0.16, 0.64, 0.7]), TW([0, 0.43, -0.03]), 30, ease="linear")]),
    shot(8, "烘干", 34, 41, [cam(34, PANEL_END, D, 28), cam(34.7, PANEL_END, D, 28),
                           cam(35.7, [0.58, 0.5, 0.35], [0, 0.21, 0.03], 30), cam(41, [0.54, 0.47, 0.32], [0, 0.21, 0.03], 30, ease="linear")]),
    shot(9, "蓝光抑菌", 41, 47, [cam(41, PANEL_END, D, 28), cam(41.7, PANEL_END, D, 28),
                             cam(42.6, [0.42, 0.45, 0.3], [0.02, 0.215, -0.035], 30), cam(44.6, [0.39, 0.43, 0.27], [0.02, 0.215, -0.035], 30, ease="linear"),
                             cam(45.4, [0.06, 0.21, 0.78], [0, 0.17, 0.0], 28), cam(47, [0.05, 0.205, 0.72], [0, 0.17, 0.0], 28, ease="linear")]),
    shot(10, "收尾", 47, 50, [cam(47, [0.46, 0.34, 0.88], C), cam(50, [0.38, 0.3, 0.73], [0, 0.17, 0], ease="out")]),
]

# 9:16 竖屏取景（竖屏时画面宽度 = 横屏高度的视野）：k = 机位沿视线拉远倍数，dy = 机位与目标一起下移（产品在画面中上移，给底部字幕留位）
PORTRAIT = {"S1": (1.0, -0.03), "S2": (1.0, -0.03), "S3": (1.0, -0.01), "S4": (1.0, -0.02), "S5": (1.0, -0.02), "S6": (1.0, -0.02),
            "S7": (1.12, -0.03), "S8": (1.1, -0.03), "S9": (1.15, -0.03), "S10": (1.0, -0.03)}
PANEL_T = (1.0, -0.012)  # 门玻璃显示特写（S6 末段，S7/S8/S9 开头沿用，保持连续）
FRONT_T = (1.0, -0.02)   # S9 后段正面透视
for sh in shots:
    for k in sh["camera"]["keys"]:
        kk, dy = PANEL_T if k["pos"] == [round(v, 4) for v in PANEL_CAM] or k["pos"] == [round(v, 4) for v in PANEL_END] else PORTRAIT[sh["id"]]
        if sh["id"] == "S9" and k["t"] >= 45.4:
            kk, dy = FRONT_T
        pos = [k["target"][i] + (k["pos"][i] - k["target"][i]) * kk for i in range(3)]
        k["pos"] = [round(pos[0], 4), round(pos[1] + dy, 4), round(pos[2], 4)]
        k["target"] = [k["target"][0], round(k["target"][1] + dy, 4), k["target"][2]]

tracks = {
    "productYaw": [[0, 0], [5.8, 360], [47, 360], [50, 375]],
    "doorMain": [[0, 0], [6.3, 0], [7.8, 100], [13.9, 100], [14.9, 0]],
    "doorGhost": [[0, 1], [15.1, 1], [15.7, 0.12], [22.6, 0.12], [23.1, 1], [27.6, 1], [28.3, 0.1], [33.4, 0.1], [34.0, 1], [34.6, 1], [35.3, 0.1], [40.4, 0.1], [41.0, 1],
                  [41.7, 1], [42.4, 0.1], [44.6, 0.1], [45.4, 0.12], [46.6, 0.12], [47.1, 1]],
    "drumMainRpm": [[0, 0], [15.7, 0], [16.0, 46], [17.0, 46], [17.3, 0], [17.5, 0], [17.8, -46], [18.8, -46], [19.0, 0], [19.4, 0], [20.6, 160], [21.9, 160],
                    [22.7, 0], [28.8, 0], [29.1, 30], [30.6, 30], [30.8, 0], [31.0, 0], [31.3, -30], [32.9, -30], [33.2, 0], [35.7, 0], [36.1, 40], [40.2, 40], [40.6, 0],
                    [42.8, 0], [43.2, 20], [46.4, 20], [46.8, 0], [50, 0]],
    "camLight": [[0, 0], [9.6, 0], [10.4, 1.2], [13.6, 1.2], [14.2, 0], [50, 0]],
    "xrayHeat": [[0, 0], [27.6, 0], [28.4, 1], [33.3, 1], [33.9, 0]],
    "xrayDry": [[0, 0], [34.6, 0], [35.4, 1], [40.3, 1], [40.9, 0]],
    "ptcWaterGlow": [[0, 0], [29.0, 0], [29.6, 1], [33.2, 1], [33.8, 0]],
    "ptcDryGlow": [[0, 0], [35.2, 0], [35.8, 1], [40.2, 1], [40.8, 0]],
    "waterLevel": [[0, 0], [28.2, 0], [29.6, 1], [33.4, 1], [33.9, 0]],
    "waterTemp": [[0, 25], [29.6, 25], [33.0, 65], [50, 65]],
    "airTemp": [[0, 25], [35.6, 25], [37.0, 45], [50, 45]],
    "xrayBlue": [[0, 0], [41.7, 0], [42.4, 1], [44.6, 1], [45.3, 0]],
    "blueGlow": [[0, 0], [42.2, 0], [42.8, 1], [46.6, 1], [47.0, 0]],
    "blueBeam": [[0, 0], [42.4, 0], [43.0, 1], [46.6, 1], [47.0, 0]],
}

captions = [
    {"t0": 0.3, "t1": 5.8, "text": "360° 产品展示", "sub": "单筒滚筒"},
    {"t0": 6.2, "t1": 9.9, "text": "前开门", "sub": "左侧竖直铰链 · 门向外开启约 100°"},
    {"t0": 10.2, "t1": 13.9, "text": "内桶：不锈钢", "sub": "桶内三条提升筋"},
    {"t0": 14.2, "t1": 18.9, "text": "洗涤", "sub": "内桶正反交替转动"},
    {"t0": 19.1, "t1": 22.9, "text": "脱水", "sub": "单脱程序 · 内桶高速旋转脱水"},
    {"t0": 23.2, "t1": 26.9, "text": "操作控制区", "sub": "门玻璃触控显示"},
    {"t0": 27.9, "t1": 33.9, "text": "加热洗 · 巴氏除菌", "sub": "桶内 PTC 加热洗涤水至约 65℃"},
    {"t0": 34.9, "t1": 40.9, "text": "烘干", "sub": "风机送风 → PTC 加热 · 热风约 45℃ → 经门内侧导入内桶 → 上方出风口排出"},
    {"t0": 41.9, "t1": 46.9, "text": "蓝光抑菌", "sub": "盛水筒上方蓝光模块照射桶内衣物"},
    {"t0": 47.2, "t1": 49.9, "text": "单筒洗衣机", "sub": ""},
]
P = lambda x, y, z: [round(x, 4), round(y, 4), round(z, 4)]  # noqa: E731
labels = [
    {"t0": 7.9, "t1": 9.9, "anchor": [-0.10777, YC, 0.2045], "text": "左侧铰链", "left": True},
    {"t0": 11.0, "t1": 13.8, "anchor": "part:24", "text": "提升筋 ×3", "left": True},
    {"t0": 11.4, "t1": 13.8, "anchor": P(-0.07, YC + 0.04, 0.07), "text": "不锈钢内桶"},
    {"t0": 16.0, "t1": 18.8, "anchor": P(0, YC, GZ + 0.03), "text": "转轴"},
    {"t0": 25.05, "t1": 25.7, "anchor": P(-0.0458, YC + 0.0031, GZ), "text": "选择程序：标准", "left": True},
    {"t0": 29.2, "t1": 33.6, "anchor": P(0, 0.095, -0.03), "text": "桶内 PTC 加热"},
    {"t0": 36.0, "t1": 40.4, "anchor": P(0.018, 0.303, 0.023), "text": "风机", "left": True},
    {"t0": 36.4, "t1": 40.4, "anchor": P(-0.005, 0.303, 0.076), "text": "PTC 加热", "left": True},
    {"t0": 36.8, "t1": 40.4, "anchor": P(0, 0.284, 0.105), "text": "进风口"},
    {"t0": 37.2, "t1": 40.4, "anchor": P(0, YC + 0.045, 0.195), "text": "门内侧导流"},
    {"t0": 37.8, "t1": 40.4, "anchor": P(0, 0.268, -0.062), "text": "出风口"},
    {"t0": 42.9, "t1": 44.5, "anchor": P(*BL_C), "text": "蓝光模块"},
    {"t0": 43.2, "t1": 44.5, "anchor": P(0.018, 0.303, 0.023), "text": "风机", "left": True},
]
panels = {
    "_doc": "门玻璃显示时间轴：steps 为状态切换（on/digits/colon/lit 指示灯），taps 为触控反馈涟漪。指示灯 id：forbid 严禁开门 / washing 清洗中 / lock 门锁 / drying 烘干中 / canopen 可以开门 / hosting 托管中 / sterilizing 杀菌中 / wifi",
    "main": {"steps": [{"t": 0, "on": False}, {"t": 23.35, "on": True, "digits": " 35", "colon": False, "lit": ["canopen"]},
                       {"t": 25.75, "lit": ["washing", "lock", "forbid"]}, {"t": 26.55, "digits": " 34"},
                       {"t": 27.25, "lit": ["washing", "lock", "forbid", "sterilizing"]}, {"t": 34.25, "lit": ["drying", "lock", "forbid"]},
                       {"t": 41.25, "lit": ["sterilizing", "lock", "forbid"]}],
             "taps": [{"t": 23.3, "key": "power"}, {"t": 25.05, "key": "standard"}, {"t": 25.7, "key": "start"}, {"t": 27.2, "key": "heat"}, {"t": 34.2, "key": "dry"}]},
}
DRUM_SEMI = [26, 13, 4, 17, 14, 24, 25]
functions = {
    "_doc": "烘干/加热洗功能动画参数（机身坐标，相对滚筒轴心）。xray.focus=不透明显示的 CAD 部件；semi=半透明；其余按 alpha_other 透视。",
    "drying": {
        "heater_ids": [30],
        "xray": {"focus": [6, 27, 30, 28, 29, 31, 37], "semi": DRUM_SEMI, "alpha_semi": 0.25, "alpha_other": 0.07},
        "streams": [{"drum": "main", "t0": 35.6, "t1": 40.6, "speed": 0.22, "count": 1500, "size": 0.009,
                     "path": [[-0.035, 0.14, 0.0], [0.018, 0.131, 0.023], [0.0, 0.131, 0.06], [-0.005, 0.131, 0.08], [0.0, 0.125, 0.099],
                              [0.0, 0.113, 0.106], [0.0, 0.1, 0.122], [0.0, 0.084, 0.148], [0.0, 0.066, 0.172], [0.0, 0.044, 0.19],
                              [-0.004, 0.016, 0.15], [-0.025, -0.025, 0.1], [0.018, -0.04, 0.07], [0.04, 0.0, 0.05], [0.0, 0.036, 0.035],
                              [0.0, 0.062, -0.005], [0.0, 0.088, -0.035], [0.0, 0.096, -0.055], [0.0, 0.096, -0.072], [0.0, 0.096, -0.12]],
                     "colors": [[0, "#3aa6ff"], [1, "#3aa6ff"], [2, "#5cb4ff"], [3, "#ff3d00"], [8, "#ff6a00"], [12, "#ff9a1f"], [14, "#ffb26b"], [17, "#ffd2a8"], [19, "#e2e2e2"]],
                     "spread": [[0, 0.01], [1, 0.006], [3, 0.007], [5, 0.005], [9, 0.011], [12, 0.024], [14, 0.013], [16, 0.006], [19, 0.008]]}],
    },
    "heatwash": {
        "heater_ids": [20],
        "xray": {"focus": [20], "semi": DRUM_SEMI, "alpha_semi": 0.22, "alpha_other": 0.08},
        "water": {"drum": "main", "t0": 28.2, "t1": 33.9, "down_body": [0, -1], "radius": 0.112, "depth": 0.19, "z0": -0.035, "level_below_center": 0.03},
        "bubbles": {"drum": "main", "t0": 29.6, "t1": 33.9, "source": [0.0, -0.075, -0.028], "up_body": [0, 1, 0], "spread": [0.05, 0.02, 0.03], "rise": 0.045, "count": 260},
    },
    "bluelight": {
        "module_ids": [48], "emit_point": [round(v, 5) for v in BL_EMIT], "emit_dir": [round(v, 4) for v in BL_DIR], "color": "#3a6dff",
        "beam": {"length": 0.16, "radius": 0.075, "opacity": 0.6}, "light": {"intensity": 5, "angle_deg": 40, "distance": 0.4},
        "xray": {"focus": [48, 6], "semi": DRUM_SEMI, "alpha_semi": 0.3, "alpha_other": 0.07},
    },
    "thermos": [{"t0": 29.4, "t1": 33.9, "label": "水温", "track": "waterTemp", "hot": 60},
                {"t0": 35.6, "t1": 40.6, "label": "热风", "track": "airTemp", "hot": 44}],
}
board = {
    "title": "单筒洗衣机 功能演示",
    "_doc": "世界坐标：米，Y 上；产品正面朝 +Z；productOffset 让产品体积中心落在转台轴上（门中心世界坐标 ≈ (0, 0.172, 0.161)）。所有时间单位秒。可直接改本文件调整镜头/文案，无需改代码；重新生成：tools/make_storyboard.py",
    "fps": 30, "duration": 50, "productOffset": OFF,
    "shots": shots, "tracks": tracks, "captions": captions, "badges": [], "pips": [], "labels": labels,
    "arrows": [{"drum": "main", "t0": 15.8, "t1": 22.7, "radius": 0.108, "z": 0.178}], "arrowSpinFactor": 0.0,
    "panels": panels, "functions": functions,
}
p = ROOT / "web/config/storyboard.json"
p.write_text(json.dumps(board, ensure_ascii=False, indent=1))
print("写入", p, len(shots), "个分镜", board["duration"], "秒")
