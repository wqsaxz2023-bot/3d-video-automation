#!/usr/bin/env python3
"""批量出片：variants × aspects → 搭场景（.blend）→ 逐帧渲染（可断点续渲）→ FFmpeg 编码 MP4。

用法（系统 python3 即可，只调用 Blender / FFmpeg 子进程）：
  tools/batch.py                                   # 全部变体 × 16x9，预览质量
  tools/batch.py --variants 07kg_graphite --aspects 16x9,1x1,9x16 --quality final
  tools/batch.py --quality final --engine BLENDER_EEVEE_NEXT   # 指定引擎（默认 预览=EEVEE，正式=Cycles）
输出：renders/<variant>/<variant>_<aspect>_<quality>.mp4；帧缓存 build/frames/<variant>_<aspect>_<quality>/
面板发光序列（tools/panel_seq.py）与压纹贴图（tools/make_textures.py）只依赖时间轴，改了 config/ad_15s.json 的 panel 段后需重跑 panel_seq.py。
"""
import argparse
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLENDER = "$HOME/Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an/work/电商图片/Blender.app/Contents/MacOS/Blender"
VPY = "$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python"


def run(cmd, log=None):
    print("  $", " ".join(str(c) for c in cmd[:6]), "…", flush=True)
    with open(log, "a") if log else open("/dev/null", "w") as lf:
        subprocess.run([str(c) for c in cmd], check=True, stdout=lf, stderr=subprocess.STDOUT)


def main():
    ap = argparse.ArgumentParser()
    cfg = json.load(open(ROOT / "config/ad_15s.json")); vars_ = json.load(open(ROOT / "config/variants.json"))["variants"]
    ap.add_argument("--variants", default=",".join(v["id"] for v in vars_))
    ap.add_argument("--aspects", default="16x9")
    ap.add_argument("--quality", default="preview", choices=["preview", "final"])
    ap.add_argument("--engine", default="")
    ap.add_argument("--skip-panel", action="store_true")
    a = ap.parse_args()
    if not a.skip_panel and not (ROOT / "build/panel_seq/range.json").exists():
        run([VPY, ROOT / "tools/panel_seq.py"])
    if not (ROOT / "assets/tex/diamond_normal.png").exists():
        run(["$HOME/Documents/Codex/抖音工作流/bin/clip-python", ROOT / "tools/make_textures.py"])
    for vid in a.variants.split(","):
        for asp in a.aspects.split(","):
            t0 = time.time(); tag = f"{vid}_{asp}_{a.quality}"
            log = ROOT / f"build/{tag}.log"; log.write_text("")
            blend = ROOT / f"build/scene_{tag}.blend"
            print(f"[{tag}] 搭建场景", flush=True)
            run([BLENDER, "-b", "--factory-startup", "--python", ROOT / "blender/build_scene.py", "--", "--variant", vid, "--aspect", asp, "--quality", a.quality,
                 "--out", blend] + (["--engine", a.engine] if a.engine else []), log)
            print(f"[{tag}] 渲染帧", flush=True)
            run([BLENDER, "-b", blend, "--python", ROOT / "blender/render_frames.py"], log)
            out = ROOT / f"renders/{vid}/{tag}.mp4"; out.parent.mkdir(parents=True, exist_ok=True)
            run([ROOT / "tools/encode.sh", ROOT / f"build/frames/{tag}", out, "16" if a.quality == "final" else "20"], log)
            print(f"[{tag}] 完成 → {out}  {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
