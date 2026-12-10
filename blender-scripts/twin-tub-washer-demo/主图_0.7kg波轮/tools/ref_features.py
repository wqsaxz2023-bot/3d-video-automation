#!/usr/bin/env python3
"""从参考主图量产品特征（像素坐标），供 fit_camera.py 反算相机：
紫色圆环椭圆（中心/半轴/倾角）、出水嘴尖、产品轮廓外框与逐行左右边、玻璃盖范围。输出 build/ref_features.json"""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
ROOT = Path(__file__).resolve().parents[1]
a = np.asarray(Image.open(ROOT / "reference/原图_改字用.webp").convert("RGB")).astype(float)
R, G, B = a[..., 0], a[..., 1], a[..., 2]
lum = a.mean(2)
H, W = lum.shape
yy, xx = np.mgrid[0:H, 0:W]
F = {}
# 1 紫色圆环
ring = (R > 120) & (B > 140) & (G < 0.75 * np.minimum(R, B)) & (xx > 780) & (xx < 1060) & (yy > 300) & (yy < 480)
px, py = xx[ring].astype(float), yy[ring].astype(float)
cx, cy = px.mean(), py.mean()
C = np.cov(np.stack([px - cx, py - cy]))
ev, evec = np.linalg.eigh(C)
# 环带上的点：方差 = 半轴²/2（细环近似）
F["ring"] = {"cx": cx, "cy": cy, "a": float(np.sqrt(2 * ev[1])), "b": float(np.sqrt(2 * ev[0])),
             "angle_deg": float(np.degrees(np.arctan2(evec[1, 1], evec[0, 1]))), "n": int(ring.sum())}
# 2 产品轮廓：背景偏蓝（b-r>7）且较亮；产品为中性灰或深色
prod = ((B - R) < 6) | (lum < 150)
prod &= (xx > 560) & (yy > 230) & (yy < 1118)
m = Image.fromarray((prod * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
prod = np.asarray(m) > 0
rows = {}
for y in range(240, 1118, 10):
    xs = np.nonzero(prod[y])[0]
    if len(xs) > 30:
        rows[y] = [int(xs.min()), int(xs.max())]
F["rows"] = rows
ys, xs = np.nonzero(prod)
F["bbox"] = {"left": int(np.percentile(xs, 0.2)), "right": int(np.percentile(xs, 99.8)), "top": int(np.percentile(ys, 0.1))}
# 3 玻璃盖（很暗的大块）
lid = (lum < 45) & (yy > 250) & (yy < 640) & (xx > 640) & (xx < 1120)
ys, xs = np.nonzero(lid)
F["lid"] = {"left": int(np.percentile(xs, 0.5)), "right": int(np.percentile(xs, 99.5)), "top": int(np.percentile(ys, 0.5)), "bottom": int(np.percentile(ys, 99.5))}
# 4 出水嘴：玻璃盖下方的亮银 V 形，取最低点
sp = (lum > 185) & ((B - R) < 8) & (xx > 760) & (xx < 920) & (yy > 560) & (yy < 700)
ys, xs = np.nonzero(sp)
i = np.argmax(ys)
F["spout"] = {"tip_x": int(xs[i]), "tip_y": int(ys[i]), "left": int(xs.min()), "right": int(xs.max()), "top": int(ys.min())}
# 5 底座底边（黑色底座最低处）
base = (lum < 70) & (yy > 900) & (yy < 1118) & (xx > 600)
ys, xs = np.nonzero(base)
F["base_bottom"] = int(np.percentile(ys, 99.5))
(ROOT / "build/ref_features.json").write_text(json.dumps(F, indent=1, ensure_ascii=False))
print(json.dumps({k: v for k, v in F.items() if k != "rows"}, indent=1, ensure_ascii=False))
# 可视化核对
vis = Image.open(ROOT / "reference/原图_改字用.webp").convert("RGB")
v = np.asarray(vis).copy()
v[ring] = [0, 255, 0]
edge = prod ^ (np.asarray(Image.fromarray((prod * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))) > 0)
v[edge] = [255, 0, 0]
v[max(0, F["spout"]["tip_y"] - 3):F["spout"]["tip_y"] + 4, F["spout"]["tip_x"] - 3:F["spout"]["tip_x"] + 4] = [0, 0, 255]
Image.fromarray(v).save(ROOT / "build/ref_features_vis.png")
