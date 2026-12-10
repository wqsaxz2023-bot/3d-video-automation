#!/usr/bin/env python3
"""把外部可见零件按材质角色导出为网页用二进制（只读原始 OBJ 的解析缓存，不改原件）。

角色与依据（零件号 = tools/components.py 的连通分量号，核验图见 build/review/）：
  body       61        机身外壳（石墨灰金属漆，实拍 02_产品图片）
  base       52        底座（黑色哑光塑料）
  lid_glass  70        上盖面板（黑色钢化玻璃，面板图案按实拍视频代码绘制）
  lid_edge   79 71     上盖侧沿（黑色亮面塑料）
  trim       60        口沿圈 + 出水嘴（亮银镀铬，实拍主图）
  dark       其余可见分量（脚垫、铰链、后部接口等，深色塑料/橡胶）
隐藏分量（visibility.json 中 73 个方向都看不到的内部件）不导出。
输出 build/web/product.bin + product.json（米，Y 上；正面=出水嘴方向=+X）
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "build"
ROLES = {"body": [61], "base": [52], "lid_glass": [70], "lid_edge": [79, 71], "trim": [60]}


def main():
    v = np.load(B / "obj_v.npy")
    f = np.load(B / "obj_f.npy")
    comp = np.load(B / "comp_of_vertex.npy")
    counts = np.array(json.load(open(B / "visibility.json"))["counts"])
    visible = set(np.nonzero(counts)[0].tolist())
    assigned = {c for cs in ROLES.values() for c in cs}
    roles = dict(ROLES)
    roles["dark"] = sorted(visible - assigned)
    fcomp = comp[f[:, 0]]
    meta = {"units": "m", "up": "Y", "front": "+X", "roles": {}}
    off = 0
    with open(B / "web/product.bin", "wb") as o:
        for role, cs in roles.items():
            faces = f[np.isin(fcomp, cs)]
            used, inv = np.unique(faces, return_inverse=True)
            pos = (v[used] / 1000.0).astype(np.float32)
            idx = inv.reshape(-1, 3).astype(np.uint32)
            o.write(pos.tobytes()); o.write(idx.tobytes())
            meta["roles"][role] = {"components": [int(c) for c in cs], "pos_offset": off, "nverts": int(len(pos)),
                                   "idx_offset": off + pos.nbytes, "ntris": int(len(idx)),
                                   "min": pos.min(0).round(5).tolist(), "max": pos.max(0).round(5).tolist()}
            off += pos.nbytes + idx.nbytes
            print(role, len(cs), "分量", len(idx), "三角面")
    meta["bytes"] = off
    (B / "web/product.json").write_text(json.dumps(meta, indent=1))
    print("写入 product.bin", f"{off/1e6:.0f}MB")


if __name__ == "__main__":
    main()
