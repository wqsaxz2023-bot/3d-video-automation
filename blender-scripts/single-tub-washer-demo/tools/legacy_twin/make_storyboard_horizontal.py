#!/usr/bin/env python3
"""由竖版分镜生成横版分镜：时间轴/门/转速/显示界面/字幕沿用竖版，只替换机位、标注锚点与少量文案。

横版世界坐标：机身绕正面轴 −90° 落地，左右双筒；CAD“上桶”在观者右（世界 x≈+0.162），“下桶”在左（x≈−0.162），
门心高度 y≈0.159，门前沿 z≈0.171（已含 productOffset）。标注锚点使用机身（产品）坐标。
用法: python3 tools/make_storyboard_horizontal.py
"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = json.load(open(ROOT / "web/config/storyboard.json", encoding="utf-8"))
b = copy.deepcopy(src)
b["title"] = "双筒洗衣机 功能演示 · 横版"
R, Lx, Y = 0.162, -0.162, 0.159  # 右桶(CAD 上桶)、左桶(CAD 下桶) 门心 x；门心高度


def keys(*ks):
    return [{"t": t, "pos": p, "target": g, "fov": f, **({"ease": e} if e else {})} for t, p, g, f, e in ks]


cam = {
    "S1": keys((0, [0.70, 0.46, 1.62], [0, 0.16, 0], 27, None), (6, [0.64, 0.43, 1.52], [0, 0.16, 0], 27, "linear")),
    "S2": keys((6, [0.80, 0.50, 1.62], [-0.05, 0.17, 0.10], 27, None), (10, [0.66, 0.44, 1.36], [-0.04, 0.17, 0.10], 27, "linear")),
    "S3": keys((10, [R + 0.30, Y + 0.12, 0.88], [R - 0.02, Y - 0.01, 0.02], 28, None),
               (14, [R + 0.13, Y + 0.043, 0.43], [R - 0.015, Y - 0.0016, -0.05], 32, "inOut")),
    "S4": keys((14, [R + 0.30, Y + 0.06, 0.95], [R, Y - 0.03, 0.06], 28, None), (15.2, [R + 0.10, Y + 0.018, 0.98], [R, Y - 0.007, 0.06], 28, None),
               (19, [R + 0.08, Y + 0.013, 0.90], [R, Y - 0.006, 0.06], 28, "linear")),
    "S5": keys((19, [R + 0.08, Y + 0.013, 0.90], [R, Y - 0.006, 0.06], 28, None), (23, [R + 0.05, Y + 0.008, 0.80], [R, Y - 0.002, 0.06], 28, "linear")),
    "S6": keys((23, [0.30, 0.34, 1.50], [0, 0.16, 0.08], 27, None), (24.2, [0.27, 0.33, 1.42], [0, 0.16, 0.08], 27, "linear"),
               (24.95, [R + 0.055, Y + 0.0154, 0.53], [R, Y - 0.0076, 0.171], 28, None), (27, [R + 0.05, Y + 0.0124, 0.505], [R, Y - 0.0076, 0.171], 28, "linear")),
    "S7": keys((27, [R + 0.05, Y + 0.0124, 0.505], [R, Y - 0.0076, 0.171], 28, None), (27.7, [R + 0.05, Y + 0.0124, 0.505], [R, Y - 0.0076, 0.171], 28, None),
               (28.7, [R + 0.20, 0.36, 0.72], [R, 0.10, -0.03], 30, None), (34, [R + 0.17, 0.33, 0.66], [R, 0.10, -0.03], 30, "linear")),
    "S8": keys((34, [R + 0.05, Y + 0.0124, 0.505], [R, Y - 0.0076, 0.171], 28, None), (34.7, [R + 0.05, Y + 0.0124, 0.505], [R, Y - 0.0076, 0.171], 28, None),
               (35.7, [R + 0.46, 0.64, 0.74], [R - 0.01, 0.20, 0.0], 32, None), (41, [R + 0.42, 0.60, 0.70], [R - 0.01, 0.20, 0.0], 32, "linear")),
    "S9": keys((41, [0.82, 0.48, 1.72], [0, 0.16, 0], 27, None), (44, [0.68, 0.42, 1.48], [0, 0.17, 0], 27, "out")),
}
for s in b["shots"]:
    s["camera"] = {"mode": "keys", "keys": cam[s["id"]]}

YU = 0.501553
anchors = {  # 机身坐标（横版：门系统为 CAD 原始方向）
    "左侧铰链": [0, YU - 0.108, 0.2136],
    "不锈钢内桶": [-0.0634, YU + 0.07, 0.07],
    "选择程序：标准": [-0.0031, YU - 0.0458, 0.2410],
}
for L in b["labels"]:
    if L["text"] in anchors:
        L["anchor"] = anchors[L["text"]]
for c in b["captions"]:
    if c["text"] == "360° 产品展示":
        c["sub"] = "左右双筒"
    if c["text"] == "双筒前开门":
        c["sub"] = "左侧竖直铰链 · 门向外开启约 100°"
    if c["text"].startswith("双筒洗衣机"):
        c["text"] = "双筒洗衣机"; c["sub"] = ""
# 横版：CAD 原始方向（烘干模块在上、桶内加热管在下）——功能坐标取 function_paths.config("horizontal")
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from function_paths import config  # noqa: E402
FH = config("horizontal")
fx = b["functions"]
fx["drying"]["streams"][0]["path"] = FH["path"]
fx["heatwash"]["water"]["down_body"] = FH["down"]
fx["heatwash"]["bubbles"].update(source=FH["heater"], up_body=FH["up"], spread=FH["bubble_spread"])
A = lambda p: [p[0], YU + p[1], p[2]]
for L in b["labels"]:
    if L["text"] in FH["labels"]:
        L["anchor"] = A(FH["labels"][L["text"]])
    if L["text"] == "桶内 PTC 加热":
        L["anchor"] = A(FH["heater_label"])
out = ROOT / "web/config/storyboard_horizontal.json"
out.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
print("写入", out)
