#!/usr/bin/env python3
"""新版 OBJ（2026-10-12）按连通分量分组 → build/segmented.obj + groups.json，零件编号沿用旧版（功能演示/主图工程已核对的编号）。

新版 92 个分量与旧版 99 个按包围盒一一对应（tools/compare_old.py，误差 ≤0.08mm），表面差异见 tools/diff_geometry.py：
  旧 72（盖内圆形内板）、73（盖内格栅）已删除；旧 74 并入 77（桶口圈）；旧 8/10/12/14 并入 9/11/13/15（减振弹簧上下段相连）。
  新 69、71 为两个同位置的前角销 → 旧 76、78。
输入 build/obj_v.npy、obj_f.npy、comp_of_vertex.npy、segments.json、old_new_match.json
用法: clip-python -I tools/export_segmented.py
"""
import json
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "build"
FIX = {71: 78}  # 同包围盒的重复件：按旧版编号分开


def main():
    t0 = time.time()
    V = np.load(B / "obj_v.npy").astype(np.float64)
    F = np.load(B / "obj_f.npy").astype(np.int64)
    comp = np.load(B / "comp_of_vertex.npy").astype(np.int64)
    seg = json.load(open(B / "segments.json"))["segments"]
    match = {m["new"]: m["old"] for m in json.load(open(B / "old_new_match.json"))["matched"]}
    match.update(FIX)
    assert len(set(match.values())) == len(match), "旧编号重复"
    face_mtl = np.zeros(len(F), np.int32)
    mats = []
    for s in seg:
        if s["mtl"] not in mats:
            mats.append(s["mtl"])
        face_mtl[s["face_start"]:s["face_end"]] = mats.index(s["mtl"])
    nc = int(comp.max()) + 1
    fc = comp[F[:, 0]]
    vsort = np.argsort(comp, kind="stable"); fsort = np.argsort(fc, kind="stable")
    vb = np.searchsorted(comp[vsort], np.arange(nc + 1)); fb = np.searchsorted(fc[fsort], np.arange(nc + 1))
    local = np.empty(len(V), np.int64)
    groups = []
    with open(B / "segmented.obj", "wb") as o:
        o.write("# 0.7kg 波轮 新版 桌面洗衣机_stp.obj 按连通分量分组，编号沿用旧版（tools/export_segmented.py）\nmtllib 桌面洗衣机_stp.mtl\n".encode())
        vcount = 0
        for c in sorted(range(nc), key=lambda c: match[c]):
            gid = match[c]
            vi = vsort[vb[c]:vb[c + 1]]; fi = fsort[fb[c]:fb[c + 1]]
            local[vi] = np.arange(len(vi))
            start = o.tell()
            o.write(f"g c{gid}\n".encode())
            P = V[vi]
            o.write("".join(f"v {p[0]:.4f} {p[1]:.4f} {p[2]:.4f}\n" for p in P).encode())
            ff = local[F[fi]] + vcount + 1
            fm = face_mtl[fi]
            used, out, last = [], [], -1
            for (a, b_, d), m in zip(ff.tolist(), fm.tolist()):
                if m != last:
                    out.append(f"usemtl {mats[m]}\n"); last = m
                    if mats[m] not in used:
                        used.append(mats[m])
                out.append(f"f {a} {b_} {d}\n")
            o.write("".join(out).encode())
            groups.append({"id": gid, "new_component": c, "name": f"c{gid}", "start": start, "end": o.tell(), "vertex_start": vcount + 1,
                           "vertices": int(len(vi)), "faces": int(len(fi)), "materials": used,
                           "min": P.min(0).round(3).tolist(), "max": P.max(0).round(3).tolist()})
            vcount += len(vi)
    (B / "groups.json").write_text(json.dumps(groups, ensure_ascii=False, indent=1))
    print("零件", nc, "面", int(len(F)), "最低点 y", round(float(V[:, 1].min()), 3), "缺少的旧编号", sorted(set(range(99)) - set(match.values())), f"{time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
