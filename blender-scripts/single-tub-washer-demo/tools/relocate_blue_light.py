#!/usr/bin/env python3
"""蓝光模块 g48 改装位置（用户 2026-10-09：原在门内壳孔位，洗涤时有漏水隐患 → 已改到盛水筒上方风机旁，见 reference/用户标注_蓝光新位置_红点.png）。

红点位置：在 36.5s 烘干镜头（960×540）像素 (637,189) 处做射线投射，命中外桶 g53 外表面
产品坐标 (48.2, 269.0, −3.5) mm（build/raycast_dot.py）。
刚体变换（不改顶点）：
  原出光方向 −Z（门内壳孔 → 内桶）→ 新出光方向 = 指向滚筒轴的径向 −n
  原长边（两安装耳，X）→ 沿桶轴 Z；出光端面贴在外桶外表面（下沉 1mm）。
输出 build/blue_light_relocation.json（4×4 行主序矩阵，米）+ 与外桶/风机/机壳/出风格栅的体素干涉检查。
用法: clip-python -I tools/relocate_blue_light.py
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_single import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
YC = 171.713
HIT = np.array([48.2, 269.0, -3.5])   # 红点射线命中外桶表面（mm）
SINK = 1.0

P48 = load(48)
mn, mx = P48.min(0), P48.max(0)
c0 = (mn + mx) / 2
half_depth = (mx[2] - mn[2]) / 2
th = np.arctan2(HIT[1] - YC, HIT[0])
r_s = np.hypot(HIT[0], HIT[1] - YC)
n = np.array([np.cos(th), np.sin(th), 0.0])
ex, ez = np.array([0, 0, 1.0]), n
ey = np.cross(ez, ex)
R = np.stack([ex, ey, ez], 1)          # 列 = 原 X/Y/Z 轴的新方向
c1 = np.array([0, YC, HIT[2]]) + n * (r_s + half_depth - SINK)
t = c1 - R @ c0
M = np.eye(4); M[:3, :3] = R; M[:3, 3] = t / 1000.0  # 米
Q = (R @ (P48 - c0).T).T + c1

vox = {}
for gid in (53, 6, 0, 37, 27, 28):
    S = load(gid)
    S = S[np.linalg.norm(S - c1, axis=1) < 40]
    vox[gid] = set(map(tuple, np.floor(S).astype(np.int64)))
qk = set(map(tuple, np.floor(Q).astype(np.int64)))
clash = {gid: len(qk & v) for gid, v in vox.items()}
fan = load(6)
gap_fan = float(np.min(np.linalg.norm(fan[np.linalg.norm(fan - c1, axis=1) < 60][:, None, :] - Q[::50][None], axis=2))) if len(fan) else None
out = {"source_part": 48, "hit_mm": HIT.tolist(), "angle_deg": round(float(np.degrees(th)), 2), "tub_surface_r_mm": round(float(r_s), 2),
       "old_center_mm": c0.round(2).tolist(), "new_center_mm": c1.round(2).tolist(),
       "new_bbox_mm": [Q.min(0).round(1).tolist(), Q.max(0).round(1).tolist()],
       "emit_dir": (-n).round(4).tolist(), "emit_point_mm": (c1 - n * half_depth).round(2).tolist(),
       "matrix_row_major_m": M.round(7).ravel().tolist(), "voxel_clash_1mm": clash, "min_gap_to_fan_mm": round(gap_fan, 2) if gap_fan else None}
(ROOT / "build/blue_light_relocation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False))
