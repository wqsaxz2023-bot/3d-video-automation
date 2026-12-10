#!/usr/bin/env python3
"""build/segmented.obj（按连通分量拆好的 60 个零件）→ Blender 批次 OBJ（GLB 坐标：米，Y 上，正面 -Z）。

单筒 CAD 坐标：obj +y = 门/正面，obj +x = 烘干模块（上），obj -x = 底脚（下），obj -z = 铰链侧（观者左）。
产品坐标（Y 上、正面 +Z、观者右 +X）= (obj_z, obj_x - floor, obj_y) / 1000，floor = 底脚最低点 -171.713 mm。
GLB 坐标 = 产品绕 Y 转 180° = (-obj_z, obj_x - floor, -obj_y) / 1000（与双筒工程的 GLB→产品约定一致，加载器不用改）。
抽稀比例按可见程度设定（大面平整零件抽得多，内桶/面框/门保留更多）。
build/edits/g{id}.obj 存在时用它替换该零件（分批仍按 groups.json 原面数，批次划分不变）。
用法: clip-python -I tools/build_base_obj.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEG = ROOT / "build/segmented.obj"
GROUPS = json.load(open(ROOT / "build/groups.json"))
FLOOR = -171.713
OUT = ROOT / "build/base_src"

# 零件 → 抽稀比例（未列出：≤4000 面不抽稀，其余 0.15）
RATIO = {
    0: 0.22, 19: 0.18, 53: 0.10, 26: 0.30, 21: 0.15, 5: 0.15, 14: 0.06, 24: 0.06, 25: 0.06,
    17: 0.10, 36: 0.04, 13: 0.20, 12: 0.10, 54: 0.10, 33: 0.12, 35: 0.20, 46: 0.12, 16: 0.08,
    4: 0.30, 11: 0.25, 18: 0.20, 9: 0.10, 10: 0.10, 38: 0.08, 39: 0.08, 40: 0.08, 41: 0.08, 50: 0.08,
    42: 0.06, 43: 0.06, 44: 0.06, 45: 0.06, 1: 0.10, 34: 0.15, 48: 0.15, 32: 0.20,
}
NBATCH = 4


def ratio(g):
    if g["id"] in RATIO:
        return RATIO[g["id"]]
    return 1.0 if g["faces"] <= 4000 else 0.15


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mtl = OUT / "source_materials.mtl"
    mtl.write_bytes((ROOT / "assets/洗衣机_stp_2.mtl").read_bytes())  # 副本，供 Blender 建同名材质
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
                            o.write(f"v {-float(z)/1000:.7f} {(float(x)-FLOOR)/1000:.7f} {-float(y)/1000:.7f}\n")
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
