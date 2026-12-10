#!/usr/bin/env python3
"""单组 OBJ → 按连通分量拆成零件（每个 CAD 实体为一个闭合壳）。原始 OBJ 只读。

输出：
  build/segmented.obj   每个分量一个 g 组（g c{id}），各自 v 块 + usemtl/f 块（索引重排），坐标不变（毫米）
  build/groups.json     每组字节区间/顶点起点/面数/包围盒/材质（供 extract_parts_obj.py、obj_audit 复用）
算法：顶点并查集（向量化“挂接 + 指针跳跃”），分量按首个面在原文件中的顺序编号。
用法: clip-python tools/segment_obj.py assets/洗衣机_stp_2.obj
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def main():
    src = Path(sys.argv[1])
    t0 = time.time()
    V, F, M, mats = [], [], [], []
    cur = -1
    with open(src, "rb") as f:
        for line in f:
            c = line[:2]
            if c == b"v ":
                V.append(line[2:].split()[:3])
            elif c == b"f ":
                F.append([int(t.split(b"/")[0]) for t in line[2:].split()[:3]])
                M.append(cur)
            elif line.startswith(b"usemtl"):
                name = line.split()[1].decode()
                if name not in mats:
                    mats.append(name)
                cur = mats.index(name)
    V = np.array(V, dtype=np.float64); F = np.array(F, dtype=np.int64) - 1; M = np.array(M, dtype=np.int16)
    print(f"读入 {len(V)} 顶点 {len(F)} 面 {time.time()-t0:.0f}s", flush=True)
    n = len(V)
    parent = np.arange(n, dtype=np.int64)
    eu = np.concatenate([F[:, 0], F[:, 0]]); ev = np.concatenate([F[:, 1], F[:, 2]])
    it = 0
    while True:
        it += 1
        pu, pv = parent[eu], parent[ev]
        lo, hi = np.minimum(pu, pv), np.maximum(pu, pv)
        m = lo != hi
        if not m.any():
            break
        np.minimum.at(parent, hi[m], lo[m])
        while True:  # 指针跳跃
            pp = parent[parent]
            if np.array_equal(pp, parent):
                break
            parent = pp
    print(f"并查集收敛 {it} 轮 {time.time()-t0:.0f}s", flush=True)
    comp_v = parent
    comp_f = comp_v[F[:, 0]]
    # 按首个面顺序编号
    uniq, first = np.unique(comp_f, return_index=True)
    order = uniq[np.argsort(first)]
    cid = {int(r): i for i, r in enumerate(order)}
    comp_id_f = np.vectorize(cid.get)(comp_f) if len(order) < 50000 else None
    lut = np.full(n, -1, dtype=np.int64)
    for r, i in cid.items():
        lut[r] = i
    comp_id_f = lut[comp_f]
    comp_id_v = lut[comp_v]
    nc = len(order)
    print(f"分量 {nc} 个", flush=True)
    out = ROOT / "build/segmented.obj"
    mtl = src.with_suffix(".mtl")
    groups = []
    fsort = np.argsort(comp_id_f, kind="stable")
    vsort = np.argsort(comp_id_v, kind="stable")
    fb = np.searchsorted(comp_id_f[fsort], np.arange(nc + 1))
    vb = np.searchsorted(comp_id_v[vsort], np.arange(nc + 1))
    with open(out, "wb") as o:
        o.write(f"# 由 {src.name} 按连通分量拆分（tools/segment_obj.py）\nmtllib {mtl.name}\n".encode())
        vcount = 0
        for c in range(nc):
            vi = vsort[vb[c]:vb[c + 1]]
            fi = fsort[fb[c]:fb[c + 1]]
            remap = np.full(0, 0)
            local = {int(v): k for k, v in enumerate(vi)}
            start = o.tell()
            o.write(f"g c{c}\n".encode())
            P = V[vi]
            o.write("".join(f"v {p[0]:.6f} {p[1]:.6f} {p[2]:.6f}\n" for p in P).encode())
            lastm = None
            used = []
            for k in fi:
                if M[k] != lastm:
                    lastm = M[k]; o.write(f"usemtl {mats[lastm]}\n".encode())
                    if mats[lastm] not in used:
                        used.append(mats[lastm])
                a, b, d = F[k]
                o.write(f"f {local[int(a)] + vcount + 1} {local[int(b)] + vcount + 1} {local[int(d)] + vcount + 1}\n".encode())
            end = o.tell()
            groups.append({"id": c, "name": f"c{c}", "start": start, "end": end, "vertex_start": vcount + 1,
                           "vertices": int(len(vi)), "faces": int(len(fi)), "materials": used,
                           "min": P.min(0).round(3).tolist(), "max": P.max(0).round(3).tolist()})
            vcount += len(vi)
            if c % 200 == 0:
                print(f"  写出 {c}/{nc}  {time.time()-t0:.0f}s", flush=True)
    (ROOT / "build/groups.json").write_text(json.dumps(groups, ensure_ascii=False, indent=1))
    print("完成", out, nc, "组", f"{time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
