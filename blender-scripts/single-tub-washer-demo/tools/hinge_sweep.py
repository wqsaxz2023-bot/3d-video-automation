#!/usr/bin/env python3
"""单筒门铰链扫描：门零件绕销轴（竖直 Y）旋转 0–105°，统计门顶点落入机身静止件体素(1mm)的数量（扣除 0° 已接触的基线）。
用法: clip-python -I tools/hinge_sweep.py  → build/hinge_sweep.json
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_single import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
pm = json.load(open(ROOT / "web/config/parts_map.json"))
door = pm["doors"]["main"]
hx, hy, hz = [v * 1000 for v in door["hinge"]]
hidden = set(pm["hidden"]["ids"])
door_ids = [i for i in door["parts"] if i not in hidden]
static_ids = [0, 19, 5, 11, 33, 32, 35]
D = np.concatenate([load(i) for i in door_ids])
D = D[:: max(1, len(D) // 400000)]
S = np.concatenate([load(i) for i in static_ids])
vox = set(map(tuple, np.floor(S / 1.0).astype(np.int64)))
print("门顶点", len(D), "静止件体素", len(vox))


def hits(deg):
    a = np.radians(deg) * door["open_sign"]
    x, z = D[:, 0] - hx, D[:, 2] - hz
    # 绕 +Y 旋转：x' = x cos a + z sin a, z' = −x sin a + z cos a
    X = np.stack([hx + x * np.cos(a) + z * np.sin(a), D[:, 1], hz - x * np.sin(a) + z * np.cos(a)], 1)
    k = np.floor(X / 1.0).astype(np.int64)
    return {tuple(r) for r in k if tuple(r) in vox}


base = hits(0)
res = {}
for deg in range(0, 106, 5):
    h = hits(deg)
    res[deg] = {"contacts": len(h), "new": len(h - base)}
    print(f"{deg:3d}°  接触体素 {len(h):5d}  新增 {len(h - base):5d}")
(ROOT / "build/hinge_sweep.json").write_text(json.dumps({"hinge_mm": [hx, hy, hz], "door_parts": door_ids, "static_parts": static_ids, "sweep": res}, indent=1))
