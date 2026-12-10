#!/usr/bin/env python3
"""只读解析 GLB（不依赖 three/trimesh），输出每个节点的世界包围盒、三角面数、材质、extras。

用法: clip-python tools/glb_audit.py <in.glb> build/glb_audit.json [--dump-npz build/glb_geom.npz]
--dump-npz 额外保存每个节点的世界坐标顶点/索引，供后续零件几何分析（提升筋、转轴等）。
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(path):
    data = Path(path).read_bytes()
    magic, ver, length = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, "不是 GLB"
    off = 12
    js, binc = None, None
    while off < length:
        cl, ct = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + cl]
        if ct == 0x4E4F534A:
            js = json.loads(chunk)
        elif ct == 0x004E4942:
            binc = chunk
        off += 8 + cl
    return js, binc, data


def accessor(js, binc, i):
    a = js["accessors"][i]
    bv = js["bufferViews"][a["bufferView"]]
    dt = CT[a["componentType"]]
    n = NC[a["type"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride")
    item = np.dtype(dt).itemsize * n
    if stride and stride != item:
        raw = np.frombuffer(binc, dtype=np.uint8, count=stride * a["count"], offset=start).reshape(a["count"], stride)
        arr = raw[:, :item].copy().view(dt).reshape(a["count"], n)
    else:
        arr = np.frombuffer(binc, dtype=dt, count=a["count"] * n, offset=start).reshape(a["count"], n)
    return arr


def quat_to_mat(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=float).reshape(4, 4).T
    m = np.eye(4)
    s = np.array(n.get("scale", [1, 1, 1]), float)
    r = quat_to_mat(n.get("rotation", [0, 0, 0, 1]))
    m[:3, :3] = r * s
    m[:3, 3] = n.get("translation", [0, 0, 0])
    return m


def main():
    src = sys.argv[1]
    out = Path(sys.argv[2])
    dump = sys.argv[sys.argv.index("--dump-npz") + 1] if "--dump-npz" in sys.argv else None
    js, binc, raw = load_glb(src)
    world = {}

    def walk(i, parent):
        m = parent @ node_matrix(js["nodes"][i])
        world[i] = m
        for c in js["nodes"][i].get("children", []):
            walk(c, m)

    for r in js["scenes"][js.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))

    nodes = []
    geom = {}
    allmin, allmax = np.full(3, np.inf), np.full(3, -np.inf)
    for i, n in enumerate(js["nodes"]):
        if "mesh" not in n:
            continue
        m = world[i]
        prims = []
        P, I = [], []
        base = 0
        for p in js["meshes"][n["mesh"]]["primitives"]:
            pos = accessor(js, binc, p["attributes"]["POSITION"]).astype(np.float64)
            wp = pos @ m[:3, :3].T + m[:3, 3]
            idx = accessor(js, binc, p["indices"]).reshape(-1) if "indices" in p else np.arange(len(pos))
            prims.append({"material": p.get("material"),
                          "material_name": js["materials"][p["material"]]["name"] if "material" in p else None,
                          "triangles": int(len(idx) // 3),
                          "min": wp.min(0).round(5).tolist(), "max": wp.max(0).round(5).tolist()})
            P.append(wp.astype(np.float32)); I.append(idx.astype(np.int64) + base); base += len(pos)
        allp = np.concatenate(P)
        mn, mx = allp.min(0), allp.max(0)
        allmin, allmax = np.minimum(allmin, mn), np.maximum(allmax, mx)
        ex = n.get("extras", {})
        nodes.append({"node": i, "name": n.get("name"), "source_group_id": ex.get("source_group_id"),
                      "source_triangle_count": ex.get("source_triangle_count"),
                      "source_material_labels": ex.get("source_material_labels"),
                      "has_correction": [k for k in ex if "correction" in k],
                      "local_translation": n.get("translation"), "local_rotation": n.get("rotation"),
                      "triangles": sum(p["triangles"] for p in prims),
                      "min": mn.round(5).tolist(), "max": mx.round(5).tolist(),
                      "size_mm": ((mx - mn) * 1000).round(2).tolist(),
                      "center": ((mn + mx) / 2).round(5).tolist(), "primitives": prims})
        if dump:
            geom[f"p{i}"] = allp
            geom[f"i{i}"] = np.concatenate(I).astype(np.int32)
            geom[f"m{i}"] = np.concatenate([np.full(pr["triangles"], -1 if pr["material"] is None else pr["material"], np.int16) for pr in prims])
    res = {"source": src, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
           "generator": js.get("asset", {}).get("generator"), "materials": js.get("materials"),
           "node_count": len(nodes), "triangles": sum(n["triangles"] for n in nodes),
           "overall_min": allmin.round(5).tolist(), "overall_max": allmax.round(5).tolist(),
           "overall_size_mm": ((allmax - allmin) * 1000).round(2).tolist(), "nodes": nodes}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    if dump:
        np.savez_compressed(dump, **geom)
    print("GLB", res["node_count"], "节点", res["triangles"], "三角面", res["overall_size_mm"], "mm")


if __name__ == "__main__":
    main()
