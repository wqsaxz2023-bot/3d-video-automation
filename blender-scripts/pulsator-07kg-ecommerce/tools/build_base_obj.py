#!/usr/bin/env python3
"""build/segmented.obj（0.7kg 波轮新版，92 个零件，编号沿用旧版）→ Blender 批次 OBJ（GLB 坐标：米，Y 上，正面 -Z）。

0.7kg CAD 坐标：Y 上，obj +X = 正面（出水嘴），obj -X = 铰链侧（后）。
产品坐标（Y 上、正面 +Z、观者右 +X）= (-obj_z, obj_y - floor, obj_x) / 1000，floor = 底脚最低点 -289.252 mm。
GLB 坐标 = 产品绕 Y 转 180° = (obj_z, obj_y - floor, -obj_x) / 1000（与双筒/单筒工程的 GLB→产品约定一致，加载器不用改）。
新版 OBJ 只有约 76 万三角面，不抽稀（ratio 1.0），Blender 只做按角度平滑并导出 GLB。
build/edits/g{id}.obj 存在时用它替换该零件（分批仍按 groups.json 原面数，批次划分不变）。
用法: clip-python -I tools/build_base_obj.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEG = ROOT / "build/segmented.obj"
GROUPS = json.load(open(ROOT / "build/groups.json"))
FLOOR = -289.252
OUT = ROOT / "build/base_src"

# 零件 → 抽稀比例（未列出：≤6000 面不抽稀，其余 0.25）
RATIO = {}  # 新版不抽稀
NBATCH = 3


def ratio(g):
    if g["id"] in RATIO:
        return RATIO[g["id"]]
    return 1.0


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mtl = OUT / "source_materials.mtl"
    mtl.write_bytes((ROOT / "assets/桌面洗衣机_stp.mtl").read_bytes())  # 副本，供 Blender 建同名材质
    # 按面数贪心分批，平衡 Blender 单次内存
    batches = [[] for _ in range(NBATCH)]
    load = [0] * NBATCH
    for g in sorted(GROUPS, key=lambda g: -g["faces"]):
        k = load.index(min(load))
        batches[k].append(g)
        load[k] += g["faces"]
    plan = {}
    with open(SEG, "rb") as f:
        for b, items in enumerate(batches):
            name = f"base{b}"
            path = OUT / f"{name}.obj"
            vbase = 0
            with open(path, "w") as o:
                o.write(f"mtllib {mtl.name}\n")
                for g in sorted(items, key=lambda g: g["id"]):
                    edit = ROOT / f"build/edits/g{g['id']}.obj"  # 非破坏性几何修改的派生副本（如 tools/fill_door_hole.py）
                    if edit.exists():
                        data = edit.read_text().splitlines(); vs0 = 1
                        print("  使用修改副本", edit.name)
                    else:
                        f.seek(g["start"])
                        data = f.read(g["end"] - g["start"]).decode().splitlines()
                        vs0 = g["vertex_start"]
                    nv = 0
                    o.write(f"o g{g['id']}\n")
                    for line in data:
                        if line.startswith("v "):
                            _, x, y, z = line.split()[:4]
                            o.write(f"v {float(z)/1000:.7f} {(float(y)-FLOOR)/1000:.7f} {-float(x)/1000:.7f}\n")
                            nv += 1
                        elif line.startswith("f "):
                            idx = [int(t) - vs0 for t in line.split()[1:]]
                            o.write("f " + " ".join(str(i + 1 + vbase) for i in idx) + "\n")
                        elif line.startswith("usemtl"):
                            o.write(line.strip() + "\n")
                    assert edit.exists() or nv == g["vertices"], g["id"]
                    vbase += nv
            plan[name] = {"obj": str(path), "parts": {str(g["id"]): ratio(g) for g in items},
                          "source_triangles": sum(g["faces"] for g in items),
                          "target_triangles": int(sum(g["faces"] * ratio(g) for g in items))}
            print(name, plan[name]["source_triangles"], "→", plan[name]["target_triangles"], path.name, f"{path.stat().st_size/1e6:.0f}MB")
    (OUT / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    print("合计目标三角面", sum(p["target_triangles"] for p in plan.values()))


if __name__ == "__main__":
    main()
