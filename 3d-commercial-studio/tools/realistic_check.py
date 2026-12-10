"""写实版逐帧检查（无损 PNG 源帧）：
- 闪烁：全画面与若干区域的逐帧平均亮度、时间二阶差分（|f_k − (f_{k−1}+f_{k+1})/2|），报告最大值/95 分位与超阈帧号
- 降噪游动：对静态纹理区域按相机运动做最近整像素平移对齐后再算残差（剩下的低频起伏 = 游动/闪烁），并导出放大后的时间差分条带供目检
- 首/中/尾帧、每 N 帧缩略接触表
用法：clip-python tools/realistic_check.py <帧目录> <输出目录> [--every 10]
"""
import sys, json, glob, os
import numpy as np
from PIL import Image

src, out = sys.argv[1], sys.argv[2]
every = int(sys.argv[sys.argv.index("--every") + 1]) if "--every" in sys.argv else 10
os.makedirs(out, exist_ok=True)
fs = sorted(glob.glob(os.path.join(src, sys.argv[sys.argv.index("--glob") + 1] if "--glob" in sys.argv else "f_*.png")))   # 服务器 Cycles 帧为 f00000.png：--glob "f?????.png"
assert len(fs) >= 3, "帧数不足"
W, H = Image.open(fs[0]).size
small = lambda f: np.asarray(Image.open(f).convert("L").resize((W // 4, H // 4), Image.BILINEAR), float)
L = [small(f) for f in fs]
h, w = L[0].shape
regions = {"full": (0, h, 0, w), "top": (0, h // 3, 0, w), "mid": (h // 3, 2 * h // 3, 0, w), "bottom": (2 * h // 3, h, 0, w)}


def shift_align(a, b, r=3):
    """b 相对 a 的最佳整像素平移（±r），返回对齐后的 b 与残差"""
    best = None
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            bb = np.roll(np.roll(b, dy, 0), dx, 1)
            e = np.abs(a[r:-r, r:-r] - bb[r:-r, r:-r]).mean()
            if best is None or e < best[0]: best = (e, dy, dx, bb)
    return best


rep = {"frames": len(fs), "size": [W, H], "regions": {}}
for name, (y0, y1, x0, x1) in regions.items():
    mean = [float(f[y0:y1, x0:x1].mean()) for f in L]
    d2 = [float(np.abs(L[k][y0:y1, x0:x1] - (L[k - 1][y0:y1, x0:x1] + L[k + 1][y0:y1, x0:x1]) / 2).mean()) for k in range(1, len(L) - 1)]
    d2m = [abs(mean[k] - (mean[k - 1] + mean[k + 1]) / 2) for k in range(1, len(mean) - 1)]
    rep["regions"][name] = {"meanLuma": [round(min(mean), 1), round(max(mean), 1)], "pix2ndDiff_p95": round(float(np.percentile(d2, 95)), 3), "pix2ndDiff_max": round(max(d2), 3),
                            "meanLuma2ndDiff_max": round(max(d2m), 3), "flickerFrames(meanLuma2ndDiff>0.5)": [k + 1 for k, v in enumerate(d2m, 1) if v > 0.5]}
# 运动补偿残差（相邻帧对齐后）：游动/噪声的度量
res = []
for k in range(1, len(L)):
    e, dy, dx, _ = shift_align(L[k - 1], L[k])
    res.append(round(float(e), 3))
rep["motionCompResidual"] = {"median": round(float(np.median(res)), 3), "p95": round(float(np.percentile(res, 95)), 3), "max": max(res), "maxAt": int(np.argmax(res)) + 2}
json.dump(rep, open(os.path.join(out, "逐帧检查.json"), "w"), ensure_ascii=False, indent=1)
# 首/中/尾帧
for tag, i in (("首帧", 0), ("中帧", len(fs) // 2), ("尾帧", len(fs) - 1)):
    Image.open(fs[i]).convert("RGB").save(os.path.join(out, f"{tag}_f{i + 1:04d}.png"))
# 接触表
sel = fs[::every]; tw, th = W // 6, H // 6; cols = 6
sheet = Image.new("RGB", (cols * tw, ((len(sel) + cols - 1) // cols) * th), "black")
for i, f in enumerate(sel):
    sheet.paste(Image.open(f).convert("RGB").resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
sheet.save(os.path.join(out, "接触表_每%d帧.jpg" % every), quality=88)
# 时间差分条带（中间 8 帧，放大 6 倍的相邻帧差，目检闪烁/游动）
mid = len(fs) // 2; strip = []
for k in range(mid - 4, mid + 4):
    a = np.asarray(Image.open(fs[k]).convert("L"), float); b = np.asarray(Image.open(fs[k + 1]).convert("L"), float)
    strip.append(Image.fromarray(np.clip(128 + 6 * (b - a), 0, 255).astype(np.uint8)).resize((W // 4, H // 4)))
st = Image.new("L", (len(strip) * (W // 4), H // 4))
for i, im in enumerate(strip): st.paste(im, (i * (W // 4), 0))
st.save(os.path.join(out, "相邻帧差x6_中段.png"))
print(json.dumps(rep, ensure_ascii=False, indent=1))
