#!/usr/bin/env python3
"""按共享顶点求连通分量（numpy 标签传播 + 指针跳跃），并导出浏览器可直接读取的二进制。

输入 build/obj_v.npy / obj_f.npy（parse_obj.py 生成）
输出
  build/comp_of_vertex.npy  uint32 (N,) 每个顶点所属分量
  build/components.json     每个分量：三角面数、包围盒、所属材质段
  build/web/full.bin        [Float32 pos N*3][Uint32 idx M*3][Uint32 comp N]（坐标已换成米，Y 上）
用法: clip-python -I tools/components.py
"""
import json
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "build"


def main():
    t0 = time.time()
    v = np.load(B / "obj_v.npy")
    f = np.load(B / "obj_f.npy").astype(np.int64)
    n = len(v)
    lab = np.arange(n, dtype=np.int64)
    for it in range(200):
        m = np.minimum(np.minimum(lab[f[:, 0]], lab[f[:, 1]]), lab[f[:, 2]])
        old = lab.copy()
        for k in range(3):
            np.minimum.at(lab, f[:, k], m)
        while True:  # 指针跳跃
            nl = lab[lab]
            if np.array_equal(nl, lab):
                break
            lab = nl
        if np.array_equal(old, lab):
            break
    roots, comp = np.unique(lab, return_inverse=True)
    comp = comp.astype(np.uint32)
    print(f"迭代 {it+1} 次，分量 {len(roots)}，{time.time()-t0:.1f}s", flush=True)
    np.save(B / "comp_of_vertex.npy", comp)

    seg = json.load(open(B / "segments.json"))["segments"]
    face_seg = np.zeros(len(f), np.int32)
    for s in seg:
        face_seg[s["face_start"]:s["face_end"]] = s["id"]
    fc = comp[f[:, 0]]
    tris = np.bincount(fc, minlength=len(roots))
    # 每个分量的包围盒
    mn = np.full((len(roots), 3), np.inf, np.float32)
    mx = np.full((len(roots), 3), -np.inf, np.float32)
    for k in range(3):
        np.minimum.at(mn[:, k], comp, v[:, k])
        np.maximum.at(mx[:, k], comp, v[:, k])
    # 分量 → 材质段（取面数最多的段）
    order = np.lexsort((face_seg, fc))
    comps = []
    fc_s, fs_s = fc[order], face_seg[order]
    bounds = np.searchsorted(fc_s, np.arange(len(roots) + 1))
    mtl_of_seg = [s["mtl"] for s in seg]
    for c in range(len(roots)):
        a, b = bounds[c], bounds[c + 1]
        if b > a:
            u, cnt = np.unique(fs_s[a:b], return_counts=True)
            sid = int(u[cnt.argmax()])
        else:
            sid = -1
        comps.append({"id": c, "tris": int(tris[c]), "seg": sid, "mtl": mtl_of_seg[sid] if sid >= 0 else None,
                      "min": mn[c].round(2).tolist(), "max": mx[c].round(2).tolist()})
    (B / "components.json").write_text(json.dumps(comps))

    # 浏览器二进制：OBJ(mm, Y 上) → 米；Three.js 默认 Y 上，直接沿用
    (B / "web").mkdir(exist_ok=True)
    with open(B / "web/full.bin", "wb") as o:
        o.write((v / 1000.0).astype(np.float32).tobytes())
        o.write(f.astype(np.uint32).tobytes())
        o.write(comp.tobytes())
    (B / "web/full.json").write_text(json.dumps({"vertices": int(n), "triangles": int(len(f)), "components": int(len(roots))}))
    big = sorted(comps, key=lambda c: -c["tris"])[:15]
    for c in big:
        print(c["id"], c["tris"], c["mtl"], c["min"], c["max"])
    print(f"完成 {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
