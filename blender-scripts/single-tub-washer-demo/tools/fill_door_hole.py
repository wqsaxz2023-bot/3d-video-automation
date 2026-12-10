#!/usr/bin/env python3
"""补平门内壳 g21 上原蓝光孔（用户 2026-10-09：“这里已经没有这个洞了，补上了”——蓝光已改到盛水筒上方风机旁）。

孔：R≈4.75mm，轴心 (x −0.015, y 201.709) mm（产品坐标），位于门内壳薄壁 z 158–162mm，与原蓝光模块 g48 同轴。
做法：删除距孔轴 < R_CUT 的全部面（孔壁 + 孔口倒角），剩余网格在两侧壁面各留一个闭合边界环，
以环心扇形封口（绕向沿用相邻面，材质沿用相邻面）→ 与周围壁面齐平。
只写派生副本 build/edits/g21.obj（segmented 组格式，局部 1 起索引），原始 OBJ / segmented.obj 不动；
tools/build_base_obj.py 发现 build/edits/g{id}.obj 时用它替换该零件。
用法: clip-python -I tools/fill_door_hole.py
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FLOOR = -171.713
GID = 21
AXIS = (-0.015, 201.709)   # 产品坐标 x, y（mm）
R_CUT = 5.6
Z_BAND = (155.0, 165.0)


def main():
    g = {x["id"]: x for x in json.load(open(ROOT / "build/groups.json"))}[GID]
    with open(ROOT / "build/segmented.obj", "rb") as f:
        f.seek(g["start"]); lines = f.read(g["end"] - g["start"]).decode().splitlines()
    V, F, M, mats, cur = [], [], [], [], None
    for l in lines:
        if l.startswith("v "):
            V.append([float(t) for t in l.split()[1:4]])
        elif l.startswith("usemtl"):
            cur = l.split()[1]
            if cur not in mats:
                mats.append(cur)
        elif l.startswith("f "):
            F.append([int(t) - g["vertex_start"] for t in l.split()[1:4]]); M.append(mats.index(cur))
    V = np.array(V); F = np.array(F); M = np.array(M)
    P = np.stack([V[:, 2], V[:, 0] - FLOOR, V[:, 1]], 1)
    d = np.hypot(P[:, 0] - AXIS[0], P[:, 1] - AXIS[1])
    inb = (P[:, 2] > Z_BAND[0]) & (P[:, 2] < Z_BAND[1])
    rm = ((d[F] < R_CUT) & inb[F]).all(1)
    keep = ~rm
    K, KM = F[keep], M[keep]
    e = np.concatenate([K[:, [0, 1]], K[:, [1, 2]], K[:, [2, 0]]])
    em = np.concatenate([KM, KM, KM])
    key = np.sort(e, 1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    once = cnt[inv.ravel()] == 1
    near = (d[e] < R_CUT + 1.5).all(1) & inb[e].all(1)
    be, bm = e[once & near], em[once & near]
    # 边界边按连通分量分环
    parent = {}
    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for a, b in be:
        parent[find(a)] = find(b)
    loops = {}
    for (a, b), m in zip(be, bm):
        loops.setdefault(find(a), []).append((a, b, m))
    newV, caps, capM, rep = [], [], [], []
    for edges in loops.values():
        vids = np.unique([a for a, _, _ in edges] + [b for _, b, _ in edges])
        c = V[vids].mean(0)
        ci = len(V) + len(newV); newV.append(c)
        for a, b, m in edges:  # 相邻面中为 a→b，封口用 b→a→c，绕向一致
            caps.append([b, a, ci]); capM.append(m)
        pc = P[vids]
        rep.append({"edges": len(edges), "z_mm": [round(float(pc[:, 2].min()), 2), round(float(pc[:, 2].max()), 2)],
                    "r_mm": [round(float(d[vids].min()), 2), round(float(d[vids].max()), 2)]})
    allV = np.concatenate([V, np.array(newV)])
    allF = np.concatenate([K, np.array(caps)]); allM = np.concatenate([KM, np.array(capM)])
    # 封口后检查：孔附近不应再有只用一次的边
    k2 = np.sort(np.concatenate([allF[:, [0, 1]], allF[:, [1, 2]], allF[:, [2, 0]]]), 1)
    _, c2 = np.unique(k2, axis=0, return_counts=True)
    open_edges_total = int((c2 == 1).sum())
    out = ROOT / "build/edits/g21.obj"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as o:
        o.write(f"g c{GID}\n")
        o.write("".join(f"v {p[0]:.6f} {p[1]:.6f} {p[2]:.6f}\n" for p in allV))
        for mi, name in enumerate(mats):
            sel = allF[allM == mi]
            if len(sel):
                o.write(f"usemtl {name}\n")
                o.write("".join(f"f {a + 1} {b + 1} {c + 1}\n" for a, b, c in sel))
    report = {"part": GID, "axis_mm": AXIS, "r_cut_mm": R_CUT, "removed_faces": int(rm.sum()), "loops": rep,
              "cap_faces": len(caps), "faces_before": int(len(F)), "faces_after": int(len(allF)),
              "open_edges_in_part_after": open_edges_total, "output": str(out)}
    (ROOT / "build/door_hole_fill.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
