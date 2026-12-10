#!/usr/bin/env python3
"""铰链轴碰撞扫描（表面采样 + 体素），在“门系统整体 -90° 校正”后的模型上进行。

门系统（随门转动）: 门内壳/黑玻璃门/门锁 + 门圈紧固件 + 铰链块 g30/g89（下门 g237/g148）
机身（静止）     : 前面板 g0、面框 g34/g96（已同样 -90° 校正）、密封圈 g63/g130、其余前部零件
对每个候选竖直轴 (x,z)，门开 10..110°，统计门表面采样点落入机身表面体素（1.5mm）的数量，
减去关门状态的基线接触（设计贴合）。结果写入 build/hinge_sweep.json。
"""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
G = np.load(ROOT / "build/glb_geom.npz")
A = json.load(open(ROOT / "build/glb_audit.json"))
NODE = {n["source_group_id"]: n["node"] for n in A["nodes"]}
DOOR_Y = {"upper": 0.501553, "lower": 0.177606}
DOOR_CORE = {"upper": [21, 75, 52], "lower": [238, 239, 123]}          # GLB 中已校正
DOOR_ADD = {"upper": [40, 57, 67, 82], "lower": [107, 124, 133, 145]}  # 需 -90°（门圈紧固件）
HINGE_BODY = {"upper": [30, 89], "lower": [237, 148]}  # 铰链支架/嵌件：机身侧静止（需 -90°）
BEZEL = {"upper": [34, 38, 51], "lower": [96, 101, 121]}                # 需 -90°
VOX = 0.0015
rng = np.random.default_rng(7)


def tri_samples(gid, density):
    p = G[f"p{NODE[gid]}"].astype(np.float64)
    p = np.stack([-p[:, 0], p[:, 1], -p[:, 2]], 1)
    t = G[f"i{NODE[gid]}"].reshape(-1, 3)
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    n = np.maximum(1, np.round(area * density).astype(int))
    idx = np.repeat(np.arange(len(t)), n)
    u, v = rng.random(len(idx)), rng.random(len(idx))
    m = u + v > 1
    u[m], v[m] = 1 - u[m], 1 - v[m]
    return a[idx] + (b[idx] - a[idx]) * u[:, None] + (c[idx] - a[idx]) * v[:, None]


def rot_z(p, deg, cy):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    q = p.copy(); x, y = p[:, 0], p[:, 1] - cy
    q[:, 0] = x * c - y * s; q[:, 1] = x * s + y * c + cy
    return q


def rot_y(p, deg, hx, hz):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    q = p.copy(); x, z = p[:, 0] - hx, p[:, 2] - hz
    q[:, 0] = x * c + z * s + hx; q[:, 2] = -x * s + z * c + hz
    return q


def keys(p):
    k = np.floor(p / VOX).astype(np.int64)
    return (k[:, 0] + 2000) * 10_000_000_000 + (k[:, 1] + 2000) * 100_000 + (k[:, 2] + 2000)


out = {}
for d in ("upper", "lower"):
    cy = DOOR_Y[d]
    door = np.concatenate([tri_samples(g, 2.0e6) for g in DOOR_CORE[d]] +
                          [rot_z(tri_samples(g, 2.0e6), -90, cy) for g in DOOR_ADD[d]])
    door = door[rng.choice(len(door), min(len(door), 120_000), replace=False)]
    body_ids = [0, 63 if d == "upper" else 130]
    body = [tri_samples(g, 3.0e6) for g in body_ids]
    body += [rot_z(tri_samples(g, 3.0e6), -90, cy) for g in BEZEL[d] + HINGE_BODY[d]]
    body = np.concatenate(body)
    near = (np.abs(body[:, 1] - cy) < 0.17) & (body[:, 2] > 0.12)
    body = body[near]
    occ = np.unique(keys(body))

    def hits(p):
        return int(np.isin(keys(p), occ, assume_unique=False).sum())

    base = hits(door)
    res = []
    for hx in np.arange(-0.120, -0.0959, 0.002):
        for hz in np.arange(0.204, 0.2241, 0.002):
            worst = 0; per = []
            for ang in range(10, 111, 10):
                h = hits(rot_y(door, -ang, hx, hz)) - base
                per.append(h); worst = max(worst, h)
            res.append({"x": round(float(hx), 4), "z": round(float(hz), 4), "worst_new_contacts": worst, "per_10deg": per})
    res.sort(key=lambda r: (r["worst_new_contacts"], -r["z"]))
    prior = None
    for r in res:
        if abs(r["x"] + 0.108) < 1.1e-3 and abs(r["z"] - 0.2136) < 1.1e-3:
            prior = r
    out[d] = {"door_samples": len(door), "body_voxels": int(len(occ)), "closed_baseline_contacts": base,
              "best10": res[:10], "near_pin_axis_(-0.108,0.2136)": prior,
              "zero_new_contact_candidates": [(r["x"], r["z"]) for r in res if r["worst_new_contacts"] == 0][:60]}
    print(d, "baseline", base, "best", res[:5], "prior~", prior)
(ROOT / "build/hinge_sweep_pin.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
