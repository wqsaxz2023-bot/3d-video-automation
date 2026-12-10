#!/usr/bin/env python3
"""新旧 OBJ 表面差异：两边三角面按面积均匀撒点（约 0.6mm 间距），1mm 体素哈希互查，
找出“新版有、旧版没有”（新增/移动）和“旧版有、新版没有”（删除/移动）的表面，按零件汇总。
输出 build/geom_diff.json + build/geom_diff_pts.npz（差异点，供可视化）
"""
import json
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
OLDB = Path.home() / "Documents/ClaudeCodeProjects/波轮洗衣机0.7kg_功能演示/build"
H = 1.0  # 体素 mm
TOL_VOX = 1  # 邻域 ±1 格 ≈ 1–1.7mm 容差（旧版弦高 0.08mm 级，新版更粗）
rng = np.random.default_rng(0)

def sample(v, f, comp, step=0.6):
    P = v[f]; a = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1) / 2
    n = np.floor(a / (step * step) + rng.random(len(a))).astype(np.int64)
    n = np.maximum(n, 1)
    idx = np.repeat(np.arange(len(f)), n)
    r1 = np.sqrt(rng.random(len(idx))); r2 = rng.random(len(idx))
    pts = P[idx, 0] * (1 - r1)[:, None] + P[idx, 1] * (r1 * (1 - r2))[:, None] + P[idx, 2] * (r1 * r2)[:, None]
    return pts.astype(np.float32), comp[f[idx, 0]]

def keyset(pts):
    k = np.floor(pts / H).astype(np.int64) + 1000
    return np.unique(k[:, 0] * 4_000_000 + k[:, 1] * 2000 + k[:, 2])

def present(pts, ks):
    k = np.floor(pts / H).astype(np.int64) + 1000
    hit = np.zeros(len(pts), bool)
    for dx in range(-TOL_VOX, TOL_VOX + 1):
        for dy in range(-TOL_VOX, TOL_VOX + 1):
            for dz in range(-TOL_VOX, TOL_VOX + 1):
                kk = (k[:, 0] + dx) * 4_000_000 + (k[:, 1] + dy) * 2000 + (k[:, 2] + dz)
                pos = np.searchsorted(ks, kk); pos = np.minimum(pos, len(ks) - 1)
                hit |= ks[pos] == kk
    return hit

vn, fn, cn = np.load(ROOT / "build/obj_v.npy"), np.load(ROOT / "build/obj_f.npy").astype(np.int64), np.load(ROOT / "build/comp_of_vertex.npy")
vo, fo, co = np.load(OLDB / "obj_v.npy"), np.load(OLDB / "obj_f.npy").astype(np.int64), np.load(OLDB / "comp_of_vertex.npy")
pn, pcn = sample(vn, fn, cn); print("new samples", len(pn), flush=True)
po, pco = sample(vo, fo, co); print("old samples", len(po), flush=True)
kn, ko = keyset(pn), keyset(po)
new_missing = ~present(pn, ko)   # 新版表面在旧版找不到
old_missing = ~present(po, kn)   # 旧版表面在新版找不到
rep = {"new_only_by_comp": {}, "old_only_by_comp": {}}
for name, miss, pc, pts in (("new_only_by_comp", new_missing, pcn, pn), ("old_only_by_comp", old_missing, pco, po)):
    tot = np.bincount(pc); bad = np.bincount(pc[miss], minlength=len(tot))
    for c in np.nonzero(bad)[0]:
        frac = bad[c] / tot[c]
        if bad[c] * 0.36 < 20 and frac < 0.02: continue   # <20mm² 且 <2% 视为三角化误差
        sel = pts[miss & (pc == c)]
        rep[name][int(c)] = {"area_mm2": round(float(bad[c] * 0.36), 1), "frac": round(float(frac), 3),
                             "min": sel.min(0).round(1).tolist(), "max": sel.max(0).round(1).tolist()}
for k in rep:
    print(k)
    for c, r in sorted(rep[k].items(), key=lambda x: -x[1]["area_mm2"]): print("  ", c, r)
np.savez_compressed(ROOT / "build/geom_diff_pts.npz", new_only=pn[new_missing], new_only_comp=pcn[new_missing], old_only=po[old_missing], old_only_comp=pco[old_missing])
(ROOT / "build/geom_diff.json").write_text(json.dumps(rep, indent=1))
