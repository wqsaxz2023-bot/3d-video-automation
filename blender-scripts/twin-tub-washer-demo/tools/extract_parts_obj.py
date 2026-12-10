#!/usr/bin/env python3
"""从原始 OBJ（只读）按零件抽取高精度几何，写成小 OBJ 批次（GLB 坐标：米，Y 上，正面 -Z）。

GLB 坐标 = (obj_x, obj_z + 501.553, -obj_y) / 1000  —— 与 2026-10-06 轻量 GLB 完全一致
（Blender 以默认 forward=-Z / up=Y 导入、导出 glTF 后坐标保持不变）。
零件字节范围来自 2026-10-06 groups.json（本脚本会核对顶点数/三角面数与 build/obj_audit.json 一致）。
用法: clip-python tools/extract_parts_obj.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OBJ = ROOT / "assets/洗衣机-0611-改_x_t.obj"
GROUPS = Path.home() / "Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an-2/outputs/双桶洗衣机_代码视频模板/assets/product/groups.json"
AUDIT = json.load(open(ROOT / "build/obj_audit.json"))
OUT = ROOT / "build/detail_src"

# 批次 → [(零件 id, 抽稀比例)]；比例按可见程度/细节需求设定
BATCHES = {
    "drum_upper": [(201, 0.50), (206, 0.30), (168, 0.15), (68, 0.12), (160, 0.08), (174, 0.08), (150, 0.08),
                   (104, 0.10), (185, 0.10), (205, 0.10)],
    "drum_lower": [(61, 0.50), (170, 0.30), (39, 0.15), (97, 0.12), (50, 0.10), (169, 0.10), (209, 0.10)],
    "front_upper": [(0, 0.15), (21, 0.12), (34, 0.12), (63, 0.20), (30, 0.08), (52, 0.06), (89, 0.15)],
    "front_lower": [(238, 0.12), (96, 0.12), (130, 0.20), (237, 0.08), (123, 0.06), (148, 0.15)],
    "rear_shell": [(235, 0.10)],
}


def main():
    groups = {g["id"]: g for g in json.load(open(GROUPS))}
    audit = {g["id"]: g for g in AUDIT["groups"]}
    OUT.mkdir(parents=True, exist_ok=True)
    mtl = OUT / "source_materials.mtl"
    mtl.write_bytes((ROOT / "assets/洗衣机-0611-改_x_t.mtl").read_bytes())  # 副本，供 Blender 建同名材质
    plan = {}
    with open(OBJ, "rb") as f:
        for batch, items in BATCHES.items():
            path = OUT / f"{batch}.obj"
            vbase = 0
            tri_total = 0
            with open(path, "w") as o:
                o.write(f"mtllib {mtl.name}\n")
                for gid, ratio in items:
                    g = groups[gid]
                    f.seek(g["start"])
                    data = f.read(g["end"] - g["start"]).decode("utf-8", "replace").splitlines()
                    vs0 = g["vertex_start"]
                    nv = nf = 0
                    o.write(f"o g{gid}\n")
                    for line in data:
                        if line.startswith("v "):
                            _, x, y, z = line.split()[:4]
                            o.write(f"v {float(x)/1000:.7f} {(float(z)+501.553)/1000:.7f} {-float(y)/1000:.7f}\n")
                            nv += 1
                        elif line.startswith("f "):
                            idx = [int(t.split("/")[0]) - vs0 for t in line.split()[1:]]
                            assert all(0 <= i < g["vertices"] for i in idx), f"g{gid} 面引用了组外顶点"
                            o.write("f " + " ".join(str(i + 1 + vbase) for i in idx) + "\n")
                            nf += max(1, len(idx) - 2)
                        elif line.startswith("usemtl"):
                            o.write(line.strip() + "\n")
                    assert nv == audit[gid]["vertices"] and nf == audit[gid]["triangles"], (gid, nv, nf)
                    vbase += nv
                    tri_total += nf
            plan[batch] = {"obj": str(path), "parts": {str(g): r for g, r in items}, "source_triangles": tri_total}
            print(batch, tri_total, "三角面 →", path.name, f"{path.stat().st_size/1e6:.0f}MB")
    (OUT / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
