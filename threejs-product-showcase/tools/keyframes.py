#!/usr/bin/env python3
"""按时间轴渲染每镜若干关键帧并拼接触表：keyframes.py A [--size 540x960] [--per 3]"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
k = sys.argv[1]; size = sys.argv[sys.argv.index("--size") + 1] if "--size" in sys.argv else "540x960"
per = int(sys.argv[sys.argv.index("--per") + 1]) if "--per" in sys.argv else 3
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else f"review/keys_{size}"
T = json.loads((ROOT / f"web/config/timeline_{k}.json").read_text())
frames = []
for s in T["shots"]:
    n = s["durationFrames"]
    fr = [s["start"] + round(n * (i + 0.5) / per) for i in range(per)] if per > 1 else [s["start"] + n // 2]
    for v in s.get("views", [])[1:]: fr[0] = s["start"] + max(0, v["frame"] - 6)
    frames += fr
py = sys.executable
subprocess.check_call([py, str(ROOT / "tools/capture.py"), "keys", "--product", k, "--size", size, "--frames", ",".join(map(str, frames)), "--outdir", str(ROOT / out)])
files = []
for f in frames:
    files += sorted((ROOT / out).glob(f"{k}_*_f{f:04d}.png"))
sys.path.insert(0, str(ROOT / "tools")); from sheet import sheet
print(sheet(str(ROOT / f"{out}/{k}_sheet.jpg"), 9 if per == 3 else 6, 300 if per == 3 else 320, [str(x) for x in files]))
