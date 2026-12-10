"""Blender 后台：渲染指定帧（审核静帧）或整段帧序列。
用法: Blender -b <scene.blend> --python blender/render_frames.py -- [--frames 60,135,300] [--outdir build/stills/x] [--pct 50] [--samples N]
不给 --frames 则渲染全部帧到场景里设定的 build/frames/<tag>/（已存在的帧跳过，可断点续渲）。
"""
import bpy, sys, time
from pathlib import Path
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
sc = bpy.context.scene
if arg("--pct"): sc.render.resolution_percentage = int(arg("--pct"))
if arg("--shutter"): sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = float(arg("--shutter"))
if arg("--samples"):
    if sc.render.engine == "CYCLES": sc.cycles.samples = int(arg("--samples"))
    else: sc.eevee.taa_render_samples = int(arg("--samples"))
if sc.render.engine == "CYCLES":
    pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "METAL"; pr.get_devices()
    for d in pr.devices: d.use = d.type == "METAL"
frames = [int(x) for x in arg("--frames").split(",") if x.strip()] if arg("--frames") else list(range(sc.frame_start, sc.frame_end + 1))
od = Path(arg("--outdir")) if arg("--outdir") else Path(sc.render.filepath).parent
od.mkdir(parents=True, exist_ok=True)
t0 = time.time()
for i, f in enumerate(frames):
    out = od / f"f_{f:04d}.png"
    if out.exists() and out.stat().st_size > 0 and not arg("--frames"): continue
    sc.frame_set(f); sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    if i % 10 == 0 or arg("--frames"): print(f"  帧 {f}  ({i + 1}/{len(frames)})  {time.time() - t0:.0f}s", flush=True)
print(f"完成 {len(frames)} 帧 {time.time() - t0:.0f}s", flush=True)
