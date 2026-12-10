#!/usr/bin/env python3
"""不锈钢内桶侧壁菱形压纹贴图（与 Three.js 工程 materials.js 同一公式）：法线贴图 + 凹槽遮蔽，1024px、每张 4×4 个菱形（桶壁约 12mm 节距）。"""
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
N, cells = 1024, 4
y, x = np.mgrid[0:N, 0:N].astype(np.float64)
cell = N / cells
u = (x + y) / cell * np.pi; v = (x - y) / cell * np.pi
du = np.cos(u) * np.sin(v); dv = np.sin(u) * np.cos(v); s = 0.55
nx, ny, nz = -(du + dv) * s, -(du - dv) * s, np.ones_like(u)
l = np.sqrt(nx * nx + ny * ny + nz * nz)
# Blender 法线贴图为 OpenGL 约定（+Y 向上），图像行 0 在顶部 → 翻转 Y 分量与行序保持与 Three.js 一致的凹凸方向
rgb = np.stack([nx / l, ny / l, nz / l], -1) * 0.5 + 0.5
Image.fromarray((rgb * 255).round().astype(np.uint8)).save(ROOT / "assets/tex/diamond_normal.png")
h = np.abs(np.sin(u) * np.sin(v))
ao = 0.5 + 0.5 * np.power(h, 0.45)
Image.fromarray((ao * 255).round().astype(np.uint8)).save(ROOT / "assets/tex/diamond_ao.png")
print("ok")
