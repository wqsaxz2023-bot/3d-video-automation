#!/usr/bin/env python3
"""把 config/master_<kind>.json 里的占位（画质 / 帧率 / 尺寸）填好，交给 tools/master_assemble.py（0.7kg 母版同一套拼接、字卡、音乐音效、-16 LUFS）。
用法: clip-python tools/assemble.py single preview|final [--out renders/xxx.mp4]
"""
import json, sys, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
kind, q = sys.argv[1], sys.argv[2]
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else ""
fps, size = (30, [540, 960]) if q == "preview" else (60, [2160, 3840])
c = json.load(open(ROOT / f"config/master_{kind}.json"))
c["fps"] = fps; c["size"] = size
for s in c["segments"]:
    s["src"] = s["src"].replace("{Q}", q); s["src_fps"] = fps
p = ROOT / f"build/master_{kind}_{q}.json"; p.write_text(json.dumps(c, ensure_ascii=False, indent=1))
name = {"single": "0.9kg单滚筒洗衣机", "twin": "上下双筒洗衣机", "twin_h": "左右双筒洗衣机"}[kind]
out = out or str(ROOT / ("renders/preview" if q == "preview" else "renders/final") / f"{name}_60秒功能演示_{'预览_540x960' if q == 'preview' else '9x16_4K60'}.mp4")
cmd = [sys.executable, str(ROOT / "tools/master_assemble.py"), "--config", str(p), "--out", out, "--work", str(ROOT / f"build/assemble_{kind}_{q}")] + (["--sharpen"] if q == "final" else [])
print(" ".join(cmd), flush=True); sys.exit(subprocess.call(cmd))
