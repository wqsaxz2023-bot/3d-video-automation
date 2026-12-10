#!/usr/bin/env python3
"""上盖外壳 g71（黑色亮面）与内衬 g79（白色）有大面积重合面（g71 顶点 67% 与 g79 重合，≤0.05mm），渲染时互相穿插成黑白斑纹。

处理（只写派生副本 build/edits/g71.obj、g79.obj，原始 OBJ 不动）：
  g71 朝下的面（关盖时法线 y < −0.3，开盖后朝向观者的盖内侧）全部去掉 → 盖内侧只有 g79 白色（产品图开盖图）；
  g79 中贴着 g71 表面（0.3mm 内）的顶面/侧面去掉 → 盖外侧只有 g71 黑色亮面（主图定稿）。
用法: clip-python -I tools/fix_lid_overlap.py   （随后 build_base_obj.py + run_base.sh 重建所在批次）
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FLOOR = -289.252
Q = 0.05
G = {g["id"]: g for g in json.load(open(ROOT / "build/groups.json"))}


def read(gid):
    g = G[gid]
    with open(ROOT / "build/segmented.obj", "rb") as f:
        f.seek(g["start"]); lines = f.read(g["end"] - g["start"]).decode().splitlines()
    V, F, M, mats, cur = [], [], [], [], None
    for l in lines:
        if l.startswith("v "):
            V.append([float(t) for t in l.split()[1:4]])
        elif l.startswith("usemtl"):
            cur = l.split()[1]; mats.append(cur) if cur not in mats else None
        elif l.startswith("f "):
            F.append([int(t) - g["vertex_start"] for t in l.split()[1:4]]); M.append(mats.index(cur))
    return np.array(V), np.array(F), np.array(M), mats


def write(gid, V, F, M, mats):
    out = ROOT / f"build/edits/g{gid}.obj"; out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as o:
        o.write(f"g c{gid}\n"); o.write("".join(f"v {p[0]:.4f} {p[1]:.4f} {p[2]:.4f}\n" for p in V))
        for mi, n in enumerate(mats):
            sel = F[M == mi]
            if len(sel):
                o.write(f"usemtl {n}\n"); o.write("".join(f"f {a + 1} {b + 1} {c + 1}\n" for a, b, c in sel))
    return out


def main():
    A = read(71); B = read(79)
    keyA = np.round(A[0] / Q).astype(np.int64); keyB = np.round(B[0] / Q).astype(np.int64)
    setA = set(map(tuple, keyA)); setB = set(map(tuple, keyB))
    inB = np.array([tuple(k) in setB for k in keyA]); inA = np.array([tuple(k) in setA for k in keyB])

    def ny(V, F):  # 产品坐标法线 y（= obj y）
        P = V[F]; n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); return n[:, 1] / (np.linalg.norm(n, axis=1) + 1e-12)

    covA = inB[A[1]].all(1); covB = inA[B[1]].all(1)
    downA = ny(A[0], A[1]) < -0.3; downB = ny(B[0], B[1]) < -0.3
    # 网格划分不同、抽稀后顶点也会移动 → 按“离 g71 表面 0.3mm 以内”判断重合（g71 三角面重心/顶点/边中点采样，0.3mm 体素 + 1 格膨胀）
    PA = A[0][A[1]]
    samp = np.concatenate([PA.reshape(-1, 3), PA.mean(1), (PA[:, 0] + PA[:, 1]) / 2, (PA[:, 1] + PA[:, 2]) / 2, (PA[:, 2] + PA[:, 0]) / 2])
    H = 0.3
    kk = np.floor(samp / H).astype(np.int64)
    near = set()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                near |= set(map(tuple, kk + np.array([dx, dy, dz])))
    PB = B[0][B[1]]
    cB = np.floor(PB.mean(1) / H).astype(np.int64)
    nearB = np.array([tuple(k) in near for k in cB])
    keepA = ~downA                     # g71：朝下的面全部去掉（盖内侧只留 g79 白色）
    keepB = ~(nearB & ~downB)          # g79：贴着 g71 的朝上/侧向面去掉（盖外侧只留 g71 黑色）
    rep = {"g71_faces": [int(len(A[1])), int(keepA.sum())], "g79_faces": [int(len(B[1])), int(keepB.sum())],
           "g71_overlap_faces": int(covA.sum()), "g79_overlap_faces": int(covB.sum()), "g79_near_g71_faces": int(nearB.sum())}
    write(71, A[0], A[1][keepA], A[2][keepA], A[3]); write(79, B[0], B[1][keepB], B[2][keepB], B[3])
    (ROOT / "build/lid_overlap_fix.json").write_text(json.dumps(rep, indent=1))
    print(rep)


if __name__ == "__main__":
    main()
