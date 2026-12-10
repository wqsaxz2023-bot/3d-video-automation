"""局部闪烁 / 降噪游动检查（分块、运动补偿）：帧缩到 1/4，按 30×30 像素块，对每帧 k 在 ±2px 内搜索使
|f_k − (f_{k−1}(−d) + f_{k+1}(+d))/2| 最小的位移 d（匀速运镜假设），剩下的残差 = 该块的时间噪声 / 闪烁 / 游动。
输出：每块全片最大残差的热力图（越亮问题越大）、最差 10 个块（帧号、位置）、残差分布。
用法：clip-python tools/realistic_tiles.py <帧目录> <输出目录>
"""
import sys, glob, os, json
import numpy as np
from PIL import Image
src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
fs = sorted(glob.glob(os.path.join(src, sys.argv[sys.argv.index("--glob") + 1] if "--glob" in sys.argv else "f_*.png")))   # 服务器 Cycles 帧为 f00000.png：--glob "f?????.png"
L = [np.asarray(Image.open(f).convert("L").resize((270, 480), Image.BILINEAR), np.float32) for f in fs]
T, R = 30, 2; h, w = L[0].shape; ty, tx = h // T, w // T
res = np.zeros((len(L), ty, tx), np.float32)
for k in range(1, len(L) - 1):
    a, p, n = L[k], L[k - 1], L[k + 1]
    best = np.full((ty, tx), 1e9, np.float32)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            pp = np.roll(np.roll(p, -dy, 0), -dx, 1); nn = np.roll(np.roll(n, dy, 0), dx, 1)
            e = np.abs(a - (pp + nn) / 2)[R:ty * T - R, R:tx * T - R]
            e = np.pad(e, R, mode="edge")[: ty * T, : tx * T].reshape(ty, T, tx, T).mean(axis=(1, 3))
            best = np.minimum(best, e)
    res[k] = best
mx = res[1:-1].max(axis=0); flat = res[1:-1].reshape(len(L) - 2, -1)
order = np.argsort(flat.max(axis=0))[::-1][:10]
worst = [{"tile": [int(i // tx), int(i % tx)], "maxResidual": round(float(flat[:, i].max()), 3), "atFrame": int(flat[:, i].argmax()) + 2, "median": round(float(np.median(flat[:, i])), 3)} for i in order]
rep = {"frames": len(L), "tile_px_at_quarter_res": T, "residual_p50": round(float(np.percentile(flat, 50)), 3), "residual_p99": round(float(np.percentile(flat, 99)), 3), "residual_max": round(float(flat.max()), 3), "worstTiles": worst,
       "note": "残差单位：灰阶（0–255，1/4 分辨率）。运动补偿只做整像素平移，剩余值包含亚像素运动与视差，边缘块天然偏高；需结合热力图与对应帧目检"}
hm = (np.clip(mx / max(1e-3, float(mx.max())), 0, 1) * 255).astype(np.uint8)
Image.fromarray(hm).resize((tx * 30, ty * 30), Image.NEAREST).save(os.path.join(out, "分块残差热力图.png"))
json.dump(rep, open(os.path.join(out, "分块局部闪烁检查.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(rep, ensure_ascii=False))
