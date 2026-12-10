#!/usr/bin/env python3
"""新版 OBJ（2026-10-12）与旧版（2026-10-09 工程用的 421MB 版）按连通分量包围盒对照，找出改动的零件。
旧版分量缓存：~/Documents/ClaudeCodeProjects/波轮洗衣机0.7kg_功能演示/build/components.json（99 个，编号 = 功能演示/主图工程零件号）
输出 build/old_new_match.json
"""
import json
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
OLD = Path.home() / "Documents/ClaudeCodeProjects/波轮洗衣机0.7kg_功能演示/build/components.json"
old = json.load(open(OLD)); new = json.load(open(ROOT / "build/components.json"))
def box(c): return np.array(c["min"]), np.array(c["max"])
res = {"matched": [], "new_only": [], "old_only": []}
used = set()
for n in new:
    a, b = box(n); best = None
    for o in old:
        oa, ob = box(o)
        d = max(np.abs(a - oa).max(), np.abs(b - ob).max())
        if best is None or d < best[0]: best = (d, o["id"])
    res["matched"].append({"new": n["id"], "old": best[1], "box_diff_mm": round(float(best[0]), 2), "tris_new": n["tris"],
                           "tris_old": old[best[1]]["tris"], "mtl_new": n["mtl"], "mtl_old": old[best[1]]["mtl"], "min": n["min"], "max": n["max"]})
cnt = {}
for m in res["matched"]: cnt.setdefault(m["old"], []).append(m["new"])
for m in sorted(res["matched"], key=lambda m: -m["box_diff_mm"]):
    flag = "  <-- 改动?" if m["box_diff_mm"] > 0.2 else ""
    print(f'new {m["new"]:3d} -> old {m["old"]:3d} diff {m["box_diff_mm"]:7.2f}mm tris {m["tris_new"]:6d}/{m["tris_old"]:7d} {m["mtl_new"]}/{m["mtl_old"]} {m["min"]} {m["max"]}{flag}')
res["old_only"] = [o["id"] for o in old if o["id"] not in cnt]
res["old_multi"] = {k: v for k, v in cnt.items() if len(v) > 1}
print("old 未匹配:", res["old_only"]); print("old 被多个 new 匹配:", res["old_multi"])
for i in res["old_only"]: print("  old", i, old[i]["tris"], old[i]["mtl"], old[i]["min"], old[i]["max"])
(ROOT / "build/old_new_match.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
