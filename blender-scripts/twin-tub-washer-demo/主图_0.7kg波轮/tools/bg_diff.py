#!/usr/bin/env python3
"""背景层与参考图（去掉文字后的背景）按网格比色，输出每格平均色差，指导 layout.json 背景参数微调。
产品区域与底栏不参与比较。用法: bg_diff.py build/bg.png"""
import sys
import numpy as np
from PIL import Image
ref = np.asarray(Image.open("build/ref_bg_only.png").convert("RGB")).astype(float)
me = np.asarray(Image.open(sys.argv[1]).convert("RGB").resize((1265, 1265), Image.LANCZOS)).astype(float)
mask = np.ones((1265, 1265), bool)
mask[1115:] = False
yy, xx = np.mgrid[0:1265, 0:1265]
mask &= ~(((xx > 615) & (xx < 1135) & (yy > 245) & (yy < 1105)))  # 参考产品
G = 11
cell = 1265 // G
print("每格 我方-参考 平均亮度差 (正=我方偏亮)，'..' = 不比较")
tot = []
for gy in range(G):
    row = []
    for gx in range(G):
        sl = (slice(gy * cell, (gy + 1) * cell), slice(gx * cell, (gx + 1) * cell))
        m = mask[sl]
        if m.mean() < 0.3:
            row.append("  .. "); continue
        d = (me[sl][m] - ref[sl][m]).mean(0)
        tot.append(np.abs(d).mean())
        row.append(f"{d.mean():+5.0f}")
    print(f"y{gy*cell:4d} " + " ".join(row))
print("平均绝对色差", round(float(np.mean(tot)), 2))
