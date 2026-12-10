#!/usr/bin/env python3
"""单筒几何核验（产品坐标，毫米：X 观者右、Y 上、Z 正面）：
  1) 全部 60 个零件的产品坐标包围盒 → build/parts_product.json
  2) 门铰链销轴：门壳 / 铰链支架 / 嵌件上竖直方向的小圆孔（Hough，R 1.5–4mm），找各件共有的同一圆心
  3) 提升筋相对滚筒轴的方位角与半径、桶壁圆度
用法: clip-python -I tools/analyze_single.py [铰链候选零件 id ...]
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FLOOR = -171.713
GROUPS = {g["id"]: g for g in json.load(open(ROOT / "build/groups.json"))}


def load(gid, faces=False):
    g = GROUPS[gid]
    with open(ROOT / "build/segmented.obj", "rb") as f:
        f.seek(g["start"]); data = f.read(g["end"] - g["start"])
    V, F = [], []
    for line in data.splitlines():
        if line.startswith(b"v "):
            V.append(line.split()[1:4])
        elif faces and line.startswith(b"f "):
            F.append([int(t) for t in line.split()[1:4]])
    V = np.array(V, dtype=float)
    P = np.stack([V[:, 2], V[:, 0] - FLOOR, V[:, 1]], 1)  # 产品坐标 mm
    if faces:
        return P, np.array(F) - g["vertex_start"]
    return P


def hough_vertical_holes(P, radii, cell=0.1, top=6):
    """竖直(Y)孔：XZ 平面投影的圆。返回 [(score, x, z, r)]"""
    out = []
    xz = P[:, [0, 2]]
    xz = np.unique(np.round(xz / 0.02) * 0.02, axis=0)  # 去掉同一投影点的重复（圆柱沿 Y 的多层顶点）
    ang = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    lo = xz.min(0) - 5
    for r in radii:
        acc = {}
        cx = (xz[:, None, 0] + r * np.cos(ang)[None]).ravel()
        cz = (xz[:, None, 1] + r * np.sin(ang)[None]).ravel()
        ix = np.round((cx - lo[0]) / cell).astype(np.int64); iz = np.round((cz - lo[1]) / cell).astype(np.int64)
        key = ix * 100000 + iz
        u, c = np.unique(key, return_counts=True)
        for k in np.argsort(-c)[:top]:
            out.append((int(c[k]), round(lo[0] + (u[k] // 100000) * cell, 2), round(lo[1] + (u[k] % 100000) * cell, 2), r))
    return sorted(out, reverse=True)


def main():
    parts = {}
    for gid in GROUPS:
        P = load(gid)
        parts[gid] = {"min": P.min(0).round(2).tolist(), "max": P.max(0).round(2).tolist(),
                      "center": ((P.min(0) + P.max(0)) / 2).round(2).tolist(), "size": (P.max(0) - P.min(0)).round(2).tolist(),
                      "faces": GROUPS[gid]["faces"], "materials": [m.replace("____stp_2", "") for m in GROUPS[gid]["materials"]]}
    (ROOT / "build/parts_product.json").write_text(json.dumps(parts, ensure_ascii=False, indent=1))
    print("零件包围盒（产品坐标 mm）→ build/parts_product.json")

    # 铰链：门侧/支架侧候选
    cands = [int(a) for a in sys.argv[1:]] or [21, 33, 32, 18]
    radii = [1.5, 2.0, 2.5, 3.0, 3.5, 4.0]
    res = {}
    for gid in cands:
        P = load(gid)
        P = P[P[:, 0] < -60]  # 只看观者左侧（铰链侧）
        if not len(P):
            continue
        h = hough_vertical_holes(P, radii)
        res[gid] = h[:8]
        print(f"g{gid} 左侧竖直孔候选（票数, x, z, r）:", h[:8])
    # 提升筋方位
    yc = -FLOOR  # 滚筒轴 y = obj_x 0 → 产品 171.713
    for gid in (14, 24, 25):
        P = load(gid)
        c = P.mean(0)
        ang = np.degrees(np.arctan2(c[1] - yc, c[0])) % 360
        r = np.hypot(P[:, 0], P[:, 1] - yc)
        print(f"提升筋 g{gid}: 方位 {ang:.1f}°  半径 {r.min():.1f}–{r.max():.1f}mm  Z {P[:,2].min():.1f}–{P[:,2].max():.1f}")
    P = load(26)
    r = np.hypot(P[:, 0], P[:, 1] - yc)
    print(f"桶壁 g26: 半径 {np.percentile(r,1):.2f}–{r.max():.2f}mm  Z {P[:,2].min():.1f}–{P[:,2].max():.1f}  中心偏差 x {P[:,0].mean():.2f} y {P[:,1].mean()-yc:.2f}")
    (ROOT / "build/hinge_holes.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
