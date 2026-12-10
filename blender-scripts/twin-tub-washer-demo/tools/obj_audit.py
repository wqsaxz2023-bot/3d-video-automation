#!/usr/bin/env python3
"""只读流式审查原始 OBJ（约 700MB），8GB 内存可运行。

输出 build/obj_audit.json：
  - 文件 SHA256 / 大小（证明原件未改动）
  - 每个 g 组：顶点数、三角面数、使用的 MTL 材质、顶点包围盒
  - 每个 (组, 材质) 的面包围盒与面数（用来定位 MTL 中红色/银色等历史色值落在哪些零件）

坐标保持 OBJ 原生毫米，不做任何变换。
用法: python3 tools/obj_audit.py assets/洗衣机-0611-改_x_t.obj build/obj_audit.json
"""
import hashlib
import json
import sys
import time
from array import array
from pathlib import Path

INF = float("inf")


def sha256(path, chunk=8 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def new_box():
    return [INF, INF, INF, -INF, -INF, -INF]


def grow(box, x, y, z):
    if x < box[0]: box[0] = x
    if y < box[1]: box[1] = y
    if z < box[2]: box[2] = z
    if x > box[3]: box[3] = x
    if y > box[4]: box[4] = y
    if z > box[5]: box[5] = z


def parse_mtl(path):
    mats, cur = {}, None
    for line in Path(path).read_text(errors="replace").splitlines():
        w = line.split()
        if not w:
            continue
        if w[0] == "newmtl":
            cur = w[1]
            mats[cur] = {}
        elif cur and w[0] in ("Kd", "Ka", "Ks"):
            mats[cur][w[0]] = [float(v) for v in w[1:4]]
        elif cur and w[0] in ("Ns", "Tr", "d", "illum"):
            mats[cur][w[0]] = float(w[1])
    return mats


def main():
    obj = Path(sys.argv[1])
    out = Path(sys.argv[2])
    mtl = obj.with_suffix(".mtl")
    t0 = time.time()
    verts = array("f")  # 全局顶点表（float32，约 100MB 以内）
    groups = []
    cur = None
    mat = None
    lines = 0
    with open(obj, "rb") as f:
        for line in f:
            lines += 1
            c = line[:2]
            if c == b"v ":
                _, x, y, z = line.split()[:4]
                x, y, z = float(x), float(y), float(z)
                verts.append(x); verts.append(y); verts.append(z)
                cur["vertices"] += 1
                grow(cur["vbox"], x, y, z)
            elif c == b"f ":
                idx = [int(t.split(b"/")[0]) for t in line.split()[1:]]
                n = len(verts) // 3
                pm = cur["per_mat"].setdefault(mat, {"faces": 0, "box": new_box()})
                pm["faces"] += max(1, len(idx) - 2)
                cur["faces"] += max(1, len(idx) - 2)
                box = pm["box"]
                for i in idx:
                    i = i - 1 if i > 0 else n + i
                    grow(box, verts[3 * i], verts[3 * i + 1], verts[3 * i + 2])
            elif c == b"g ":
                w = line.decode("utf-8", "replace").split()
                cur = {"id": len(groups), "name": w[-1], "vertices": 0, "faces": 0,
                       "vbox": new_box(), "per_mat": {}}
                groups.append(cur)
            elif line.startswith(b"usemtl"):
                mat = line.split()[1].decode("utf-8", "replace")
            if lines % 5_000_000 == 0:
                print(f"  {lines/1e6:.0f}M 行, {len(groups)} 组, {time.time()-t0:.0f}s", flush=True)

    mats = parse_mtl(mtl)
    rnd = lambda b: [round(v, 3) for v in b]
    res_groups = []
    for g in groups:
        res_groups.append({
            "id": g["id"], "name": g["name"], "vertices": g["vertices"], "triangles": g["faces"],
            "min": rnd(g["vbox"][:3]), "max": rnd(g["vbox"][3:]),
            "size_mm": rnd([g["vbox"][3 + i] - g["vbox"][i] for i in range(3)]),
            "materials": {m: {"triangles": v["faces"], "min": rnd(v["box"][:3]), "max": rnd(v["box"][3:]),
                              "Kd": mats.get(m, {}).get("Kd")}
                          for m, v in g["per_mat"].items()},
        })
    allbox = new_box()
    for g in groups:
        grow(allbox, *g["vbox"][:3]); grow(allbox, *g["vbox"][3:])
    mat_usage = {}
    for g in res_groups:
        for m, v in g["materials"].items():
            u = mat_usage.setdefault(m, {"Kd": mats.get(m, {}).get("Kd"), "groups": [], "triangles": 0})
            u["groups"].append(g["id"]); u["triangles"] += v["triangles"]
    result = {
        "source_obj": str(obj), "source_mtl": str(mtl),
        "obj_bytes": obj.stat().st_size, "mtl_bytes": mtl.stat().st_size,
        "obj_sha256": sha256(obj), "mtl_sha256": sha256(mtl),
        "units": "mm (OBJ header: File units = millimeters)",
        "lines": lines, "groups_count": len(groups), "vertices": len(verts) // 3,
        "triangles": sum(g["triangles"] for g in res_groups),
        "overall_min": rnd(allbox[:3]), "overall_max": rnd(allbox[3:]),
        "overall_size_mm": rnd([allbox[3 + i] - allbox[i] for i in range(3)]),
        "mtl_materials": mats, "material_usage": mat_usage,
        "groups": res_groups, "seconds": round(time.time() - t0, 1),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print("完成", out, result["groups_count"], "组", result["vertices"], "顶点", result["triangles"], "三角面",
          result["overall_size_mm"], "mm", result["seconds"], "s")


if __name__ == "__main__":
    main()
