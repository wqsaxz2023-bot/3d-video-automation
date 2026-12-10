#!/usr/bin/env python3
"""零件可动性几何核验（只读 GLB 几何快照 build/glb_geom.npz）。

产品坐标系 (product space): Y 向上、正面朝 +Z、米；= GLB 绕 Y 旋转 180°。
  product = (-glb_x, glb_y, -glb_z) = (-obj_x, obj_z + 501.553, obj_y) / 1000

检查项:
 1. 门盖 -90° 刚体校正的方向（锁扣 52/123 应位于观者右侧 = +X）
 2. 铰链轴碰撞扫描：门绕候选竖直轴开启 0..110°，统计侵入机身前脸的深度
 3. 滚筒转轴：桶壁/提升筋相对转轴的径向一致性（三条提升筋 120° 间隔）
 4. 机身侧不对称特征（门锁槽、铰链座）位置
输出 build/rig_analysis.json
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
G = np.load(ROOT / "build/glb_geom.npz")
A = json.load(open(ROOT / "build/glb_audit.json"))
NODE = {n["source_group_id"]: n["node"] for n in A["nodes"]}
DOOR_Y = {"upper": 0.501553, "lower": 0.177606}
DOORS = {"upper": [21, 75, 52], "lower": [238, 239, 123]}
FASTENERS = {"upper": [40, 57, 67, 82, 80], "lower": [107, 124, 133, 145, 141]}
LIFTERS = {"upper": [104, 185, 205], "lower": [50, 169, 209]}


def P(gid):
    p = G[f"p{NODE[gid]}"].astype(np.float64)
    return np.stack([-p[:, 0], p[:, 1], -p[:, 2]], 1)  # GLB -> product


def rot_z(p, deg, cy):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    q = p.copy()
    x, y = p[:, 0], p[:, 1] - cy
    q[:, 0] = x * c - y * s
    q[:, 1] = x * s + y * c + cy
    return q


def rot_y(p, deg, hx, hz):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    q = p.copy()
    x, z = p[:, 0] - hx, p[:, 2] - hz
    q[:, 0] = x * c + z * s + hx
    q[:, 2] = -x * s + z * c + hz
    return q


rep = {}
# ---------- 1. 门盖校正方向 ----------
lock = {}
for d, ids in DOORS.items():
    c = P(ids[2]).mean(0)
    lock[d] = {"lock_center_product": c.round(4).tolist(),
               "side": "viewer-right(+X)" if c[0] > 0.05 else ("viewer-left(-X)" if c[0] < -0.05 else "top/bottom"),
               "rel_door_center_mm": ((c - [0, DOOR_Y[d], c[2]]) * 1000).round(1).tolist()}
    # 未校正的紧固件：应用同样 -90° 后是否与门体贴合（最近距离）
fz = {}
for d in DOORS:
    door_pts = np.concatenate([P(i) for i in DOORS[d]])
    from_door = door_pts[:: max(1, len(door_pts) // 60000)]
    res = {}
    for f in FASTENERS[d]:
        pts = P(f)
        for deg in (0, -90, 90):
            q = rot_z(pts, deg, DOOR_Y[d])
            cen = q.mean(0)
            dist = np.sqrt(((from_door - cen) ** 2).sum(1)).min()
            res.setdefault(str(f), {})[str(deg)] = round(float(dist) * 1000, 2)
    fz[d] = res
rep["door_correction_check"] = {"lock": lock, "fastener_center_to_nearest_door_vertex_mm_by_rotation": fz}

# ---------- 2. 铰链碰撞扫描 ----------
# 机身前脸高度场：除门/门紧固件/滚筒内部外，所有零件在 (x,y) 网格上的最大 z
body_ids = [n["source_group_id"] for n in A["nodes"]
            if n["source_group_id"] not in sum(DOORS.values(), []) + sum(FASTENERS.values(), [])]
cell = 0.002
xs = np.arange(-0.17, 0.17 + 1e-9, cell)
ys = np.arange(0.0, 0.68 + 1e-9, cell)
H = np.full((len(xs), len(ys)), -np.inf)
for gid in body_ids:
    p = P(gid)
    ix = np.clip(((p[:, 0] - xs[0]) / cell).astype(int), 0, len(xs) - 1)
    iy = np.clip(((p[:, 1] - ys[0]) / cell).astype(int), 0, len(ys) - 1)
    np.maximum.at(H, (ix, iy), p[:, 2])
# 填补网格空洞（大面片顶点稀疏）：取 3x3 邻域最大
Hp = np.pad(H, 1, constant_values=-np.inf)
H3 = np.max(np.stack([Hp[i:i + len(xs), j:j + len(ys)] for i in range(3) for j in range(3)]), 0)


def penetration(pts):
    ix = ((pts[:, 0] - xs[0]) / cell).astype(int)
    iy = ((pts[:, 1] - ys[0]) / cell).astype(int)
    ok = (ix >= 0) & (ix < len(xs)) & (iy >= 0) & (iy < len(ys))
    h = H3[ix[ok], iy[ok]]
    dz = h - pts[ok, 2]
    dz = dz[np.isfinite(dz)]
    return float(np.clip(dz, 0, None).max()) if len(dz) else 0.0, int((dz > 0.002).sum())


sweep = {}
for d in DOORS:
    door = np.concatenate([P(i) for i in DOORS[d]])
    door = door[:: max(1, len(door) // 40000)]
    base_pen, base_n = penetration(door)
    best = None
    grid = []
    for hx in np.arange(-0.140, -0.104, 0.002):
        for hz in np.arange(0.200, 0.246, 0.002):
            worst, worst_n = 0.0, 0
            for ang in range(10, 111, 10):
                pen, n = penetration(rot_y(door, -ang, hx, hz))
                worst = max(worst, pen); worst_n = max(worst_n, n)
            grid.append((round(hx, 4), round(hz, 4), round(worst * 1000, 2), worst_n))
            # 偏好：零侵入中离门边最近（铰链紧贴门边）
            key = (worst_n > 0, worst, -hx)
            if best is None or key < best[0]:
                best = (key, hx, hz, worst, worst_n)
    prior = (-0.1245, 0.222)
    pw, pn = 0.0, 0
    per_angle = {}
    for ang in range(0, 111, 5):
        pen, n = penetration(rot_y(door, -ang, *prior))
        per_angle[ang] = [round(pen * 1000, 2), n]
        pw = max(pw, pen); pn = max(pn, n)
    door_x_min = float(door[:, 0].min()); door_z_max = float(door[:, 2].max())
    sweep[d] = {"closed_penetration_mm": round(base_pen * 1000, 2), "closed_points_over_2mm": base_n,
                "door_left_edge_x": round(door_x_min, 4), "door_front_z": round(door_z_max, 4),
                "best_candidate": {"x": round(best[1], 4), "z": round(best[2], 4),
                                   "max_pen_mm": round(best[3] * 1000, 2), "points_over_2mm": best[4]},
                "prior_hinge(-0.1245,0.222)": {"max_pen_mm": round(pw * 1000, 2), "points_over_2mm": pn,
                                               "per_angle_deg": per_angle},
                "zero_penetration_candidates": sum(1 for g in grid if g[3] == 0), "grid_size": len(grid)}
rep["hinge_sweep"] = sweep

# ---------- 3. 滚筒转轴 ----------
drum = {}
for d, lids in LIFTERS.items():
    cy = DOOR_Y[d]
    info = {}
    angs = []
    for l in lids:
        p = P(l)
        c = p.mean(0)
        r = math.hypot(c[0], c[1] - cy)
        a = math.degrees(math.atan2(c[1] - cy, c[0])) % 360
        angs.append(a)
        size = (p.max(0) - p.min(0)) * 1000
        info[str(l)] = {"radius_mm": round(r * 1000, 1), "angle_deg": round(a, 1), "z_range_mm": [round(p[:, 2].min() * 1000, 1), round(p[:, 2].max() * 1000, 1)], "bbox_mm": size.round(1).tolist()}
    angs.sort()
    gaps = [round((angs[(i + 1) % 3] - angs[i]) % 360, 1) for i in range(3)]
    wall = P(201 if d == "upper" else 61)
    r = np.hypot(wall[:, 0], wall[:, 1] - cy)
    cxy = [float(wall[:, 0].mean()), float(wall[:, 1].mean())]
    drum[d] = {"lifters": info, "lifter_angular_gaps_deg": gaps,
               "wall_radius_mm": {"p05": round(float(np.percentile(r, 5)) * 1000, 2), "p50": round(float(np.median(r)) * 1000, 2), "p95": round(float(np.percentile(r, 95)) * 1000, 2)},
               "wall_center_offset_mm": [round(cxy[0] * 1000, 2), round((cxy[1] - cy) * 1000, 2)],
               "wall_z_range_mm": [round(wall[:, 2].min() * 1000, 1), round(wall[:, 2].max() * 1000, 1)]}
rep["drum_axis"] = drum

# ---------- 4. 机身侧不对称特征 ----------
asym = {}
for gid in (34, 96, 30, 237, 89, 148, 38, 51, 101, 121, 63, 130):
    p = P(gid)
    d = "upper" if p[:, 1].mean() > 0.34 else "lower"
    cy = DOOR_Y[d]
    r = np.hypot(p[:, 0], p[:, 1] - cy)
    a = np.degrees(np.arctan2(p[:, 1] - cy, p[:, 0])) % 360
    # 角向直方图：非对称特征在哪个方向（顶点密度最高的 30° 扇区）
    hist, edges = np.histogram(a, bins=12, range=(0, 360))
    c = p.mean(0)
    asym[str(gid)] = {"door": d, "center_rel_mm": [round(c[0] * 1000, 1), round((c[1] - cy) * 1000, 1), round(c[2] * 1000, 1)],
                      "radius_range_mm": [round(r.min() * 1000, 1), round(r.max() * 1000, 1)],
                      "angular_hist_30deg_from_+X_ccw": hist.tolist()}
rep["body_side_features"] = asym
out = ROOT / "build/rig_analysis.json"
out.write_text(json.dumps(rep, ensure_ascii=False, indent=1))
print(json.dumps({k: rep[k] for k in ("door_correction_check",)}, ensure_ascii=False)[:1500])
for d in sweep:
    s = sweep[d]
    print(d, "closed", s["closed_penetration_mm"], "best", s["best_candidate"], "prior", {k: v for k, v in s["prior_hinge(-0.1245,0.222)"].items() if k != "per_angle_deg"}, "zero-cands", s["zero_penetration_candidates"], "/", s["grid_size"])
for d in drum:
    print(d, "gaps", drum[d]["lifter_angular_gaps_deg"], "wall r", drum[d]["wall_radius_mm"], "offset", drum[d]["wall_center_offset_mm"], {k: (v["radius_mm"], v["angle_deg"]) for k, v in drum[d]["lifters"].items()})
for k, v in asym.items():
    print(k, v)
