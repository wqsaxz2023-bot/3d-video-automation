"""把按 30 帧搭好的镜头场景渲染成 4K 60 帧（不重搭场景、不重算布料）：
输出第 j 帧 = 场景时间 (j-1)/60 秒 → 场景帧 1 + 30t（整数帧 + 半帧 subframe）。布料缓存、PC2 点缓存、逐帧关键帧都在半帧处插值；
面板发光序列按整数帧取图。运动模糊快门按 60 帧减半。已存在的帧跳过（可断点续渲）。
用法: Blender -b <scene.blend> --python blender/render_4k60.py -- --outdir build/shots_4k/X --t0 0 --t1 4.0 [--size 2160x3840] [--samples 16] [--frames 1,2,3]
"""
import bpy, math, sys, time
from pathlib import Path
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
sc = bpy.context.scene
W, H = map(int, arg("--size", "2160x3840").split("x"))
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, int(arg("--pct", "100"))
if sc.render.engine != "CYCLES": sc.eevee.taa_render_samples = int(arg("--samples", "16"))
SRC = sc.render.fps; OUT_FPS = int(arg("--fps", "60"))
if sc.render.use_motion_blur: sc.render.motion_blur_shutter *= SRC / OUT_FPS   # 快门以场景帧为单位：60 帧输出时减半
od = Path(arg("--outdir")); od.mkdir(parents=True, exist_ok=True)
if arg("--frames"): J = [int(x) for x in arg("--frames").split(",") if x.strip()]
else: J = list(range(round(float(arg("--t0", "0")) * OUT_FPS) + 1, round(float(arg("--t1")) * OUT_FPS) + 2))
t0 = time.time(); n = 0
for j in J:
    out = od / f"f_{j:04d}.png"
    if out.exists() and out.stat().st_size > 0 and not arg("--frames"): continue
    t = (j - 1) / OUT_FPS; ff = 1 + t * SRC; fi = math.floor(ff + 1e-6); sub = ff - fi
    sc.frame_set(fi, subframe=sub); sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True); n += 1
    if n % 10 == 1: print(f"  帧 {j}（场景帧 {ff:.2f}）{n} 张 {time.time() - t0:.0f}s", flush=True)
print(f"完成 {n} 帧 {time.time() - t0:.0f}s → {od}", flush=True)
