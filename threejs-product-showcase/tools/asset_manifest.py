#!/usr/bin/env python3
"""生成 asset_manifest.json（文件、大小、SHA256、只读来源及其一致性）与 asset_mapping.json（单位/轴向/变换/零件语义映射）。
来源工程只读：这里只读取并计算 hash，用来证明新工程里的副本与来源逐字节一致。"""
import hashlib, json, subprocess, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = Path("$HOME/Documents/ClaudeCodeProjects")
SRC = {
    "web/assets/A": D / "波轮洗衣机0.7kg_电商图/web/assets/base",
    "web/assets/B": D / "单筒洗衣机_功能演示/web/assets/base",
    "web/assets/C/washer_base.glb": D / "双桶洗衣机_功能演示/web/assets/washer_base.glb",
    "web/assets/C/detail": D / "双桶洗衣机_功能演示/web/assets/detail",
    "web/assets/garments": D / "双桶洗衣机_功能演示/web/assets/garments/sim",
    "web/assets/fonts": D / "波轮洗衣机0.7kg_电商图/web/assets/fonts",
    "web/vendor/three": D / "单筒洗衣机_功能演示/web/vendor/three",
    "web/config/A_parts_map.json": D / "波轮洗衣机0.7kg_电商图/web/config/parts_map.json",
    "web/config/B_parts_map.json": D / "单筒洗衣机_功能演示/web/config/parts_map.json",
    "web/config/C_parts_map.json": D / "双桶洗衣机_功能演示/web/config/parts_map.json",
}
DERIVED = {  # 复制后在新工程里改过的模块（来源只读，不回写）
    "web/js/lib/product.js": (D / "波轮洗衣机0.7kg_电商图/web/js/product.js", "原样复制（三款共用的加载器：多 GLB、矩阵校正、竖直内桶、变体）"),
    "web/js/lib/materials.js": (D / "波轮洗衣机0.7kg_电商图/web/js/materials.js", "原样复制；颜色在 products.js 里按产品覆盖"),
    "web/js/lib/panel07.js": (D / "波轮洗衣机0.7kg_电商图/web/js/panel07.js", "原样复制（A 上盖面板丝印）"),
    "web/js/lib/panel_drum.js": (D / "单筒洗衣机_功能演示/web/js/panel.js", "复制后扩展：长按电源示意、选中程序高亮（DS05）"),
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def main():
    files = []
    for rel, src in SRC.items():
        dst = ROOT / rel
        pairs = [(dst, src)] if dst.is_file() else [(p, src / p.relative_to(dst)) for p in sorted(dst.rglob("*")) if p.is_file() and p.name != ".DS_Store"]
        for d, s in pairs:
            hd = sha(d); hs = sha(s) if s.exists() else None
            files.append({"path": str(d.relative_to(ROOT)), "bytes": d.stat().st_size, "sha256": hd, "source": str(s), "source_exists": s.exists(), "identical_to_source": hs == hd})
    for rel, (src, note) in DERIVED.items():
        d = ROOT / rel; files.append({"path": rel, "bytes": d.stat().st_size, "sha256": sha(d), "source": str(src), "identical_to_source": sha(src) == sha(d), "note": note})
    own = [p for p in sorted((ROOT / "web").rglob("*")) if p.is_file() and p.suffix in (".js", ".html", ".css", ".json") and "vendor" not in p.parts and "lib" not in p.parts and "parts_map" not in p.name and "garments" not in p.parts]
    own += sorted((ROOT / "tools").glob("*.py")) + sorted((ROOT / "tools").glob("*.sh"))
    ff = subprocess.run(["$HOME/Documents/Codex/抖音工作流/bin/ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    man = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "project": str(ROOT),
           "policy": "来源工程与原始 OBJ/GLB 只读；本工程只保存副本、派生代码、缓存与输出。未调用生成式媒体或付费云服务。",
           "big_sources_not_copied": {
               "A 新版 OBJ": {"path": str(D / "川科特_3D_Commercial_Studio/library/products/07kg-xihong/model/桌面洗衣机_stp.obj"), "sha256_recorded": "01f13a196b95da09dcfa0edd32a68fbc8596ce913aae2f3f94d823a96748c008", "note": "GLB 由它派生（原工程 fix_lid_overlap → build_base_obj → blender_base）；未用旧版 421MB OBJ 及其编号"},
               "B 原始高模": str(D / "单筒洗衣机_功能演示/assets/洗衣机_stp_2.obj"), "C 原始 CAD 导出": str(D / "双桶洗衣机_功能演示/assets/洗衣机-0611-改_x_t.obj"),
               "proxy-twin-size": "未使用"},
           "runtime": {"three": "r180（web/vendor/three，本地副本）", "ffmpeg": ff, "python": "$HOME/Documents/Codex/抖音工作流/bin/python (3.13)", "playwright": "1.63.0", "chromium": "PLAYWRIGHT_BROWSERS_PATH=$HOME/Documents/Codex/抖音工作流/runtime/playwright (chromium-1243)", "pillow": "12.3.0", "numpy": "2.5.3"},
           "copied_assets": files, "all_copies_identical": all(f.get("identical_to_source") for f in files if "note" not in f),
           "own_code": [{"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)} for p in own]}
    (ROOT / "asset_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1))

    mapping = {"generated": man["generated"], "note": "语义角色 → parts_map 里的真实零件 ID（GLB 节点 extras.source_group_id）。没有杜撰节点名；加载时引用缺失会直接 reject。", "products": {}}
    for k, name in [("A", "0.7kg 顶开盖波轮机"), ("B", "0.9kg 前开单滚筒"), ("C", "双滚筒")]:
        pm = json.loads((ROOT / f"web/config/{k}_parts_map.json").read_text())
        rp = ROOT / f"logs/report_{k}.json"; rep = json.loads(rp.read_text()) if rp.exists() else {}
        m = {"label": name, "units": "米（GLB）；parts_map 的证据数值为毫米", "axes": "Y 上，正面 +Z，观者右 +X（产品坐标）", "source_frame": pm.get("frame"),
             "glb_to_product": "GLB 正面 −Z → 加载器 GLB_TO_PRODUCT_FRAME 绕 Y 180° 一次（不重复翻转）", "glb": pm.get("glb"), "detail": pm.get("detail"), "part_count": pm.get("part_count", 240),
             "bounds_m": rep.get("box"), "display_parent_matrix": rep.get("display"), "display_note": "展示父组只做落地/抬升/居中；零件相对位置、铰链与桶轴不变",
             "corrections_applied": rep.get("corrections"), "doors": {n: {"parts": d["parts"], "hinge": d["hinge"], "axis": d.get("axis", [0, 1, 0]), "open_sign": d["open_sign"], "max_deg": d["max_deg"], "status": d.get("status")} for n, d in pm["doors"].items()},
             "drums": {n: {"parts": d["parts"], "center": d["center"], "axis": d.get("axis", [0, 0, 1]), "status": d.get("status")} for n, d in pm["drums"].items()},
             "material_roles": {r: {"ids": v["ids"], "status": v.get("status"), "note": v.get("note")} for r, v in pm.get("roles", {}).items()},
             "hidden": pm.get("hidden"), "hide_unless_focus": pm.get("hide_unless_focus"), "geometry_edits": pm.get("geometry_edits"), "functions_geometry": pm.get("functions_geometry"),
             "groups": pm.get("groups"), "adapter": rep.get("adapter"), "triangles": rep.get("triangles")}
        if k == "C": m["horizontal_variant"] = pm["variants"]["horizontal"]
        mapping["products"][k] = m
    (ROOT / "asset_mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=1))
    print("asset_manifest.json", len(files), "copied files; all identical:", man["all_copies_identical"]); print("asset_mapping.json ok")


if __name__ == "__main__":
    main()
