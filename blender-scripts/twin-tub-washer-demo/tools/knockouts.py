#!/usr/bin/env python3
"""后壳出风口“挡片”（敲落孔）按安装方式剪除（用户 2026-10-09：组装好后上方位置的挡片剪下）。

后壳有 4 个 25×66mm 胶囊形敲落孔（build/rear_slots.json 聚类所得，GLB 坐标，CAD 原始方向）：
  K_A_u (0.0966, 0.5016) / K_A_l (0.0967, 0.1776)：竖长，位于各桶盖 CAD +x 侧 → 横版的“上方”
  K_B_u (0.0, 0.4048) / K_B_l (0.0, 0.0808)：横长，位于各桶 CAD −z 侧 → 竖版后壳 180° 后为“上方”
横版剪除 K_A_*，竖版剪除 K_B_*；其余敲落孔保持封闭。只改抽取副本，原始 OBJ 不变。

孔边处理（2026-10-09 修正）：
  - 三顶点都在孔内的面：删除（挡片、连接筋）
  - 跨越孔轮廓的“背板平面”三角面（|n_z|>0.6）：沿胶囊轮廓精确裁剪，只保留孔外部分 → 孔边干净、无楔形/细缝
  - 跨越轮廓的侧壁面：质心在孔内则删除
用法: clip-python tools/knockouts.py   → build/detail_src/rear_shell_h.obj、rear_shell_v.obj
"""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build/detail_src/rear_shell.obj"
K = {
    "K_A_u": ((0.0966, 0.5016), (0.0251, 0.0658)), "K_A_l": ((0.0967, 0.1776), (0.0251, 0.0658)),
    "K_B_u": ((-0.0002, 0.4048), (0.0658, 0.0251)), "K_B_l": ((0.0, 0.0808), (0.0658, 0.0252)),
}
VARIANT = {"h": ["K_A_u", "K_A_l"], "v": ["K_B_u", "K_B_l"]}
Z_BAND = (0.0725, 0.0830)   # 后壳背板（含加强筋）厚度范围
INSET = 0.0004               # 孔轮廓 = 外槽壁内缩 0.4mm（保留外槽壁作为孔边）


def pill_polygon(c, size, n_arc=16):
    """胶囊轮廓（凸多边形，逆时针）"""
    a, b = size[0] / 2 - INSET, size[1] / 2 - INSET
    r = min(a, b) * 0.95
    hx, hy = a - r, b - r
    pts = []
    for cx, cy, a0 in ((hx, hy, 0), (-hx, hy, 90), (-hx, -hy, 180), (hx, -hy, 270)):
        for i in range(n_arc + 1):
            t = math.radians(a0 + 90 * i / n_arc)
            pts.append((c[0] + cx + r * math.cos(t), c[1] + cy + r * math.sin(t)))
    return np.array(pts)


def inside_poly(p, poly):
    """点是否在凸多边形内（逆时针）"""
    e = np.roll(poly, -1, 0) - poly
    d = p[None, :] - poly
    return np.all(e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0] > 0)


def clip_halfplane(poly, a, b, keep_left):
    """Sutherland–Hodgman：保留直线 a→b 左侧(keep_left) 或右侧；poly 为 (x,y,z) 列表"""
    def side(p):
        s = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        return s if keep_left else -s
    out = []
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        sp, sq = side(p), side(q)
        if sp >= 0:
            out.append(p)
        if (sp >= 0) != (sq >= 0):
            t = sp / (sp - sq)
            out.append(tuple(p[k] + (q[k] - p[k]) * t for k in range(3)))
    return out


def subtract_convex(tri, poly):
    """三角形 − 凸多边形 = ⋃_i (T ∩ 前 i−1 条边内侧 ∩ 第 i 条边外侧)，各块为凸多边形"""
    pieces, rest = [], [tuple(v) for v in tri]
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        outside = clip_halfplane(rest, a, b, keep_left=False)
        if len(outside) >= 3:
            pieces.append(outside)
        rest = clip_halfplane(rest, a, b, keep_left=True)
        if len(rest) < 3:
            break
    return pieces


def main():
    lines = SRC.read_text().splitlines()
    V = np.array([l.split()[1:4] for l in lines if l.startswith("v ")], float)
    nv0 = len(V)
    rep = {}
    for tag, keys in VARIANT.items():
        polys = {k: pill_polygon(*K[k]) for k in keys}
        new_v, weld, action = [], {}, {}  # action[行号] = None(删除) 或 [替换面行]
        stat = {k: {"deleted": 0, "clipped": 0, "pieces": 0} for k in keys}
        def vid(p, P, idx):
            for j in range(3):  # 原顶点直接复用
                if abs(p[0] - P[j][0]) < 1e-12 and abs(p[1] - P[j][1]) < 1e-12 and abs(p[2] - P[j][2]) < 1e-12:
                    return idx[j] + 1
            key = (round(p[0], 7), round(p[1], 7), round(p[2], 7))  # 相邻面在同一条边上的交点焊接为同一顶点
            if key not in weld:
                weld[key] = nv0 + len(new_v) + 1; new_v.append(p)
            return weld[key]
        area2 = lambda Q: abs((Q[1][0] - Q[0][0]) * (Q[2][1] - Q[0][1]) - (Q[2][0] - Q[0][0]) * (Q[1][1] - Q[0][1]))
        poly_area = lambda pc: abs(sum(pc[i][0] * pc[(i + 1) % len(pc)][1] - pc[(i + 1) % len(pc)][0] * pc[i][1] for i in range(len(pc))))
        for li, l in enumerate(lines):
            if not l.startswith("f "):
                continue
            idx = [int(t) - 1 for t in l.split()[1:]]
            P = V[idx]
            if not ((P[:, 2] > Z_BAND[0]) & (P[:, 2] < Z_BAND[1])).any():
                continue
            for k in keys:
                c, sz = K[k]
                if P[:, 0].max() < c[0] - sz[0] / 2 or P[:, 0].min() > c[0] + sz[0] / 2 or P[:, 1].max() < c[1] - sz[1] / 2 or P[:, 1].min() > c[1] + sz[1] / 2:
                    continue
                n = np.cross(P[1] - P[0], P[2] - P[0]); n /= (np.linalg.norm(n) + 1e-15)
                if abs(n[2]) < 0.6:  # 侧壁：质心在孔内则删
                    if inside_poly(P.mean(0)[:2], polys[k]):
                        stat[k]["deleted"] += 1; action[li] = None
                    break
                pieces = subtract_convex(P, polys[k])
                kept = sum(poly_area(pc) for pc in pieces)
                full = area2(P)
                if kept >= full * (1 - 1e-6):
                    break  # 与孔不相交，保留原面
                if kept <= full * 1e-6:
                    stat[k]["deleted"] += 1; action[li] = None; break
                reps = []
                for pc in pieces:  # 裁剪保持原环绕方向 → 扇形三角化保持绕向
                    ids = [vid(p, P, idx) for p in pc]
                    reps += ["f %d %d %d" % (ids[0], ids[j], ids[j + 1]) for j in range(1, len(ids) - 1) if len({ids[0], ids[j], ids[j + 1]}) == 3]
                    stat[k]["pieces"] += 1
                stat[k]["clipped"] += 1
                action[li] = reps
                break
        first_f = next(i for i, l in enumerate(lines) if l.startswith("f "))
        final = []
        for li, l in enumerate(lines):
            if li == first_f:
                final += [f"v {x:.7f} {y:.7f} {z:.7f}" for x, y, z in new_v]
            if li in action:
                if action[li]:
                    final += action[li]  # 原位替换，保持所属材质段
                continue
            final.append(l)
        dst = SRC.with_name(f"rear_shell_{tag}.obj")
        dst.write_text("\n".join(final) + "\n")
        rep[tag] = stat
        print(dst.name, stat)
    (ROOT / "build/knockouts_report.json").write_text(json.dumps({"knockouts": K, "result": rep}, indent=1))


if __name__ == "__main__":
    main()
