#!/usr/bin/env python3
"""0.7kg 洗烘版：从已核验的电商图工程缓存生成本平台的「部件映射」与「上盖重合面编辑层」。

输入（只读）：
  ../波轮洗衣机0.7kg_电商图/build/obj_v.npy, obj_f.npy, comp_of_vertex.npy, groups.json  （新版 OBJ 2026-10-12 的连通分量与旧编号对应）
输出：
  library/products/07kg-xihong/partmap.json        每个连通分量（按最小顶点序号排序编号）→ 已核验零件编号 + 面数/顶点数/包围盒，供浏览器加载 OBJ 后逐项核对
  library/products/07kg-xihong/edits/lid_overlap.json  上盖外壳 g71 / 内衬 g79 重合面的删除清单（全局面序号区间），算法与 fix_lid_overlap.py 相同；原 OBJ 不改
用法: clip-python -I tools/build_partmap.py
"""
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT.parent / "波轮洗衣机0.7kg_电商图" / "build"
OUT = ROOT / "library/products/07kg-xihong"
OBJ = OUT / "model/桌面洗衣机_stp.obj"


def ranges(idx):
    idx = np.sort(np.asarray(idx, np.int64))
    if not len(idx):
        return []
    br = np.where(np.diff(idx) != 1)[0]
    starts = np.r_[idx[0], idx[br + 1]]; ends = np.r_[idx[br], idx[-1]] + 1
    return [[int(a), int(b)] for a, b in zip(starts, ends)]


def main():
    V = np.load(SRC / "obj_v.npy").astype(np.float64)
    F = np.load(SRC / "obj_f.npy").astype(np.int64)
    comp = np.load(SRC / "comp_of_vertex.npy").astype(np.int64)
    groups = json.load(open(SRC / "groups.json"))
    sha = hashlib.sha256(OBJ.read_bytes()).hexdigest()
    fc = comp[F[:, 0]]
    comps = []
    for g in sorted(groups, key=lambda g: g["new_component"]):
        c = g["new_component"]
        vi = np.where(comp == c)[0]
        comps.append({"c": c, "id": g["id"], "faces": int((fc == c).sum()), "vertices": int(len(vi)),
                      "min": V[vi].min(0).round(3).tolist(), "max": V[vi].max(0).round(3).tolist()})
    assert all(a["faces"] == g["faces"] for a, g in zip(comps, sorted(groups, key=lambda g: g["new_component"])))
    partmap = {
        "_doc": "连通分量编号 c = 按分量最小顶点序号升序排列的序号（与 numpy 标签传播 + np.unique 相同）；id = 已核验零件编号（沿用功能演示/主图工程旧编号）。浏览器加载 OBJ 后逐项核对 faces/vertices，不一致则报“映射失效”。",
        "obj": "model/桌面洗衣机_stp.obj", "objSha256": sha,
        "vertexCount": int(len(V)), "faceCount": int(len(F)), "componentCount": len(comps),
        "source": "波轮洗衣机0.7kg_电商图 tools/components.py + export_segmented.py（新旧版按包围盒一一对应，误差 ≤0.08mm）",
        "components": comps,
    }
    (OUT / "partmap.json").write_text(json.dumps(partmap, ensure_ascii=False, indent=1))

    # ---- 上盖重合面（与 fix_lid_overlap.py 相同判据）----
    cid = {g["id"]: g["new_component"] for g in groups}
    def part(gid):
        fi = np.where(fc == cid[gid])[0]
        return fi, F[fi]
    fa, A = part(71); fb, B = part(79)
    def ny(Fs):
        P = V[Fs]; n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); return n[:, 1] / (np.linalg.norm(n, axis=1) + 1e-12)
    downA = ny(A) < -0.3; downB = ny(B) < -0.3
    PA = V[A]
    samp = np.concatenate([PA.reshape(-1, 3), PA.mean(1), (PA[:, 0] + PA[:, 1]) / 2, (PA[:, 1] + PA[:, 2]) / 2, (PA[:, 2] + PA[:, 0]) / 2])
    H = 0.3
    kk = np.floor(samp / H).astype(np.int64)
    near = set()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                near |= set(map(tuple, kk + np.array([dx, dy, dz])))
    cB = np.floor(V[B].mean(1) / H).astype(np.int64)
    nearB = np.array([tuple(k) in near for k in cB])
    removeA = fa[downA]; removeB = fb[nearB & ~downB]
    edit = {
        "_doc": "非破坏性编辑层：浏览器加载原始 OBJ 后不显示这些面（全局面序号，0 起，[起,止) 区间）。g71 黑色外壳朝下的面去掉（开盖时盖内只见白色内衬 g79）；g79 贴着 g71 表面 0.3mm 内的朝上/侧向面去掉（盖外只见黑色亮面 g71）。与 波轮洗衣机0.7kg_电商图/tools/fix_lid_overlap.py 判据一致。",
        "objSha256": sha,
        "parts": {"71": {"faces": int(len(fa)), "removed": int(len(removeA))}, "79": {"faces": int(len(fb)), "removed": int(len(removeB))}},
        "removeFaces": ranges(np.r_[removeA, removeB]),
    }
    (OUT / "edits/lid_overlap.json").write_text(json.dumps(edit, ensure_ascii=False))
    print("components", len(comps), "faces", len(F), "verts", len(V), "lid remove", len(removeA), len(removeB), "ranges", len(edit["removeFaces"]))


if __name__ == "__main__":
    main()
