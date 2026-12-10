#!/usr/bin/env python3
"""流式解析原始 OBJ（只读）→ numpy 二进制缓存 + 材质段清单。

原件：桌面素材库（新版 2026-10-12） 途特洗衣机/0.7kg波轮/03_参数资料/桌面洗衣机_stp.obj（单位 mm，Kaydara FBX 导出）
文件结构：一个 g 组，全部 v 在前，随后约 500 段 usemtl + f（只有三角面、无法线/UV）。
输出（build/）：
  obj_v.npy    float32 (N,3)  原始坐标 mm
  obj_f.npy    uint32  (M,3)  0 起始顶点索引
  segments.json 每个 usemtl 段：面区间、材质、MTL 颜色、包围盒、顶点区间
用法: clip-python -I tools/parse_obj.py
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets"  # 素材库原件的只读副本（2026-10-12 新版，SHA256 01f13a19…）
OBJ = SRC / "桌面洗衣机_stp.obj"
MTL = SRC / "桌面洗衣机_stp.mtl"
OUT = ROOT / "build"


def grep_numbers(prefix, dtype):
    """用 grep 只取某类行，numpy 直接按空白解析，避免 Python 逐行循环。"""
    p = subprocess.run(["/usr/bin/grep", "-E", f"^{prefix} ", str(OBJ)], capture_output=True, env={"LC_ALL": "C"}, check=True)
    txt = p.stdout.replace(prefix.encode() + b" ", b" ")
    arr = np.fromstring(txt.decode("ascii"), dtype=dtype, sep=" ")  # 文本模式解析（C 实现，内存友好）
    del txt, p
    return arr


def main():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "obj_f.npy").exists() and "--force" not in sys.argv:  # 已有缓存则复用
        v, f = np.load(OUT / "obj_v.npy"), np.load(OUT / "obj_f.npy")
    else:
        v = grep_numbers("v", np.float64).reshape(-1, 3).astype(np.float32)
        print("v", v.shape, f"{time.time()-t0:.1f}s", flush=True)
        f = (grep_numbers("f", np.int64).reshape(-1, 3) - 1).astype(np.uint32)
        print("f", f.shape, f"{time.time()-t0:.1f}s", flush=True)
        assert f.max() < len(v)
        np.save(OUT / "obj_v.npy", v)
        np.save(OUT / "obj_f.npy", f)

    # 每个 usemtl 段的起始面序号
    awk = subprocess.run(["/usr/bin/awk", "/^usemtl/{print fc+0, $2} /^f /{fc++} END{print fc+0, \"END\"}", str(OBJ)],
                         capture_output=True, text=True, env={"LC_ALL": "C"}, check=True)
    marks = [l.split() for l in awk.stdout.strip().splitlines()]
    marks = [(int(a), b) for a, b in marks]

    colors = {}
    cur = None
    for line in MTL.read_text().splitlines():
        if line.startswith("newmtl"):
            cur = line.split()[1]
        elif line.startswith("Kd") and cur:
            colors[cur] = [float(x) for x in line.split()[1:4]]

    segs = []
    for i in range(len(marks) - 1):
        a, mat = marks[i]
        b = marks[i + 1][0]
        if b <= a:
            continue
        idx = f[a:b]
        vi = np.unique(idx)
        p = v[vi]
        segs.append({
            "id": len(segs), "face_start": a, "face_end": b, "tris": b - a, "mtl": mat,
            "kd": colors.get(mat), "vmin": int(vi.min()), "vmax": int(vi.max()), "nverts": int(len(vi)),
            "bbox_min": p.min(0).round(3).tolist(), "bbox_max": p.max(0).round(3).tolist(),
        })
    (OUT / "segments.json").write_text(json.dumps({"source": str(OBJ), "units": "mm", "vertices": len(v), "triangles": len(f),
                                                   "bbox_min": v.min(0).round(3).tolist(), "bbox_max": v.max(0).round(3).tolist(),
                                                   "segments": segs}, ensure_ascii=False, indent=1))
    print("segments", len(segs), "bbox", v.min(0), v.max(0), f"{time.time()-t0:.1f}s")


if __name__ == "__main__":
    sys.exit(main())
