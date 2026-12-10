"""关键帧拼图：把目录里 t*.png 按时间排序拼成一张（ffmpeg tile），每格左上角标时间。用法：python3 sheet.py <目录> [列数] [格宽]"""
import sys, os, re, subprocess, tempfile, shutil
D = sys.argv[1]; cols = int(sys.argv[2]) if len(sys.argv) > 2 else 6; cw = int(sys.argv[3]) if len(sys.argv) > 3 else 270
FF = "$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg"
fs = sorted([f for f in os.listdir(D) if re.match(r"t[\d_]+\.(png|jpg)$", f)], key=lambda f: float(f[1:].rsplit(".", 1)[0].replace("_", ".")))
tmp = tempfile.mkdtemp(dir=D)
for i, f in enumerate(fs):
    t = f[1:].rsplit(".", 1)[0].replace("_", ".")
    subprocess.run([FF, "-v", "error", "-y", "-i", os.path.join(D, f), "-vf", f"scale={cw}:-1,drawtext=text='{t}s':x=6:y=6:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.55", os.path.join(tmp, f"s_{i:03d}.png")], check=True)
rows = (len(fs) + cols - 1) // cols
subprocess.run([FF, "-v", "error", "-y", "-i", os.path.join(tmp, "s_%03d.png"), "-vf", f"tile={cols}x{rows}:padding=4", "-frames:v", "1", os.path.join(D, "sheet.jpg")], check=True)
shutil.rmtree(tmp); print(os.path.join(D, "sheet.jpg"), len(fs))
