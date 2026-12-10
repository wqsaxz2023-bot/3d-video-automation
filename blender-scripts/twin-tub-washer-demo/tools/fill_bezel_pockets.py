#!/usr/bin/env python3
"""去掉面框上的两个圆形凸台/凹坑（用户 2026-10-09 要求：“这两个圆坑不需要”）。

只处理 build/detail_src 下由 extract_parts_obj.py 抽出的批次副本，原始 OBJ 不动。
做法：删除凸台面（全部顶点距凸台中心 < 10.1mm，凸台本体外缘 9.42mm），
剩余网格在该处留下一个闭合边界环（实测全部位于面框平面 z=-183.55mm），
用扇形三角面以边界环自身高度封口 → 与周围面框平面齐平。绕向沿用相邻面，法线方向一致。
用法: clip-python tools/fill_bezel_pockets.py
"""
import json
import shutil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build/detail_src"
YC = {"upper": 0.501553, "lower": 0.177606}
TARGETS = {"front_upper": ("g34", YC["upper"]), "front_lower": ("g96", YC["lower"])}
# 凸台中心（GLB 坐标，面框未旋转前）：x=±102.6mm，门心下方 22.8mm（来自圆片 38/51/101/121 的位置）
POCKETS_X = (-0.1026, 0.1026)
DY = -0.0228
R_CUT = 0.0101


def process(batch, gid, yc):
    path = SRC / f"{batch}.obj"
    orig = SRC / f"{batch}.unfilled.obj"
    if not orig.exists():
        shutil.copyfile(path, orig)
    lines = orig.read_text().splitlines()
    # 定位目标对象的 v / f 行区间
    objs, cur = {}, None
    vcount = 0
    for i, l in enumerate(lines):
        if l.startswith("o "):
            cur = l.split()[1]; objs[cur] = {"start": i, "v0": vcount, "vlines": [], "flines": []}
        elif l.startswith("v "):
            objs[cur]["vlines"].append(i); vcount += 1
        elif l.startswith("f "):
            objs[cur]["flines"].append(i)
    o = objs[gid]
    V = np.array([lines[i].split()[1:4] for i in o["vlines"]], float)
    F = np.array([lines[i].split()[1:4] for i in o["flines"]], int) - 1 - o["v0"]
    keep = np.ones(len(F), bool)
    caps, new_verts, rep = [], [], []
    for px in POCKETS_X:
        d = np.hypot(V[:, 0] - px, V[:, 1] - (yc + DY))
        inside = (d[F] < R_CUT).all(1)
        keep &= ~inside
        rem = F[keep]
        # 剩余面中只出现一次、且靠近凸台的有向边 = 孔边界
        e = np.concatenate([rem[:, [0, 1]], rem[:, [1, 2]], rem[:, [2, 0]]])
        key = np.sort(e, 1)
        u, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
        once = cnt[inv.ravel()] == 1
        near = (d[e] < 0.012).all(1)
        be = e[once & near]
        bz = V[np.unique(be), 2]
        center = np.array([px, yc + DY, bz.mean()])
        ci = len(V) + len(new_verts)
        new_verts.append(center)
        for a, b in be:  # 相邻面里是 a→b，封口用 b→a→center，绕向一致
            caps.append([b, a, ci])
        rep.append({"pocket_x_mm": px * 1000, "removed_faces": int(inside.sum()), "boundary_edges": int(len(be)),
                    "boundary_z_mm": [round(float(bz.min()) * 1000, 3), round(float(bz.max()) * 1000, 3)],
                    "cap_faces": int(len(be))})
    newF = np.concatenate([F[keep], np.array(caps)])
    allV = np.concatenate([V, np.array(new_verts)])
    added = len(new_verts)
    # 重写：目标对象顶点+新顶点、面；其后对象的面索引整体 +added
    out = []
    target_v_end = o["vlines"][-1]
    after = False
    first_f = min(o_set_f)
    for i, l in enumerate(lines):
        if i == first_f:  # 在原第一条面（usemtl 之后）的位置写入新面集
            out.extend("f " + " ".join(str(int(k) + 1 + o["v0"]) for k in f) for f in newF)
        if i in o_set_f:
            continue
        if l.startswith("f ") and after:
            idx = [int(t) + added for t in l.split()[1:]]
            out.append("f " + " ".join(map(str, idx)))
            continue
        out.append(l)
        if i == target_v_end:
            for v in new_verts:
                out.append(f"v {v[0]:.7f} {v[1]:.7f} {v[2]:.7f}")
        if l.startswith("o ") and lines[i].split()[1] != gid and i > o["start"]:
            after = True
    path.write_text("\n".join(out) + "\n")
    return {"object": gid, "faces_before": int(len(F)), "faces_after": int(len(newF)), "pockets": rep}


if __name__ == "__main__":
    report = {}
    for batch, (gid, yc) in TARGETS.items():
        lines_tmp = (SRC / f"{batch}.unfilled.obj") if (SRC / f"{batch}.unfilled.obj").exists() else (SRC / f"{batch}.obj")
        # 记录目标对象的面行号，重写时跳过（由新面替换）
        cur = None; o_set_f = set()
        for i, l in enumerate(lines_tmp.read_text().splitlines()):
            if l.startswith("o "): cur = l.split()[1]
            elif l.startswith("f ") and cur == gid: o_set_f.add(i)
        report[batch] = process(batch, gid, yc)
        print(batch, json.dumps(report[batch], ensure_ascii=False))
    (ROOT / "build/bezel_fill_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
