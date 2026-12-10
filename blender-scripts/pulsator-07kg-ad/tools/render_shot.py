#!/usr/bin/env python3
"""渲染 60 秒母版的一个新镜头：config/shots/<id>.json →（面板序列）→ build_scene → pipeline 附加脚本 → 渲染帧到 build/shots/<id>/。
用法: python3 tools/render_shot.py E_detergent [--frames 1,60,120] [--outdir build/shots/E_test] [--skip-build] [--quality preview|final]
"""
import argparse, json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
B = "$HOME/Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an/work/电商图片/Blender.app/Contents/MacOS/Blender"
PY = "$HOME/Documents/Codex/抖音工作流/bin/python"
ap = argparse.ArgumentParser(); ap.add_argument("shot"); ap.add_argument("--frames", default=""); ap.add_argument("--outdir", default="")
ap.add_argument("--skip-build", action="store_true"); ap.add_argument("--quality", default="preview"); ap.add_argument("--samples", default="")
a = ap.parse_args()
cfgp = ROOT / f"config/shots/{a.shot}.json"; cfg = json.load(open(cfgp))
W = ROOT / "build/shots"; W.mkdir(parents=True, exist_ok=True)
tag = a.shot if a.quality == "preview" else f"{a.shot}_{a.quality}"
log = open(W / f"{tag}.log", "a")
def run(cmd, what):
    t0 = time.time(); print(f"[{a.shot}] {what} …", flush=True)
    r = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if r.returncode: print(f"[{a.shot}] {what} 失败（见 {log.name}）", flush=True); sys.exit(1)
    print(f"[{a.shot}] {what} 完成 {time.time() - t0:.0f}s", flush=True)
blend = W / f"{tag}_base.blend"
if not a.skip_build:
    if cfg.get("panel_seq_dir"):
        run([PY, "tools/panel_seq.py", "--config", str(cfgp), "--outdir", str(ROOT / cfg["panel_seq_dir"]), "--px", str(cfg["panel"].get("px", 2048))], "面板序列")
    run([B, "-b", "--factory-startup", "--python", "blender/build_scene.py", "--", "--config", str(cfgp), "--variant", "07kg_graphite", "--aspect", "9x16", "--quality", a.quality, "--out", str(blend)], "搭场景")
    for step in cfg.get("pipeline", []):
        nxt = W / f"{tag}_{step}.blend"
        run([B, "-b", "--factory-startup", str(blend), "--python", f"blender/{step}.py", "--", "--config", str(cfgp), "--out", str(nxt)], step)
        blend = nxt
    (W / f"{tag}.blend.txt").write_text(str(blend))
else:
    blend = Path((W / f"{tag}.blend.txt").read_text())
od = a.outdir or str(W / tag)
cmd = [B, "-b", str(blend), "--python", "blender/render_frames.py", "--", "--outdir", od, "--samples", a.samples or str(cfg.get("samples", 16))]
if a.frames: cmd += ["--frames", a.frames]
run(cmd, "渲染")
