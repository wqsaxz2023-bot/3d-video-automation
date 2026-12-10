# EXR → 线稿 PNG：平涂色 + 轮廓线（物体分界、折边、深度跳变、剖切边界），再 2 倍缩小抗锯齿
# 用法：python3 lineart.py <EXR 目录> <输出目录>
import json, os, sys
import numpy as np
import OpenEXR
from PIL import Image

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
meta = json.load(open(os.path.join(SRC, "views.json"), encoding="utf-8"))
COS_CREASE = np.cos(np.radians(32))

def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)

def edges(idx, n, depth, bf, ppm):
    # 相邻像素比较（右、下）；剖面区内部只按实体分界画线，避免把内壁转角画进剖面
    E = np.zeros(idx.shape, bool)
    thr = 2.5 * 0.001 + 0.0006 / ppm * 6       # 深度跳变阈值（m）
    for ax in (0, 1):
        a = [slice(None)] * 2; b = [slice(None)] * 2
        a[ax] = slice(0, -1); b[ax] = slice(1, None)
        a, b = tuple(a), tuple(b)
        di = idx[a] != idx[b]
        same_solid = (idx[a] == idx[b]) & (idx[a] > 0)
        both_back = (bf[a] > 0.5) & (bf[b] > 0.5)
        mixed = ((bf[a] > 0.5) != (bf[b] > 0.5)) & same_solid
        dot = (n[0][a] * n[0][b] + n[1][a] * n[1][b] + n[2][a] * n[2][b])
        crease = (dot < COS_CREASE) & ~both_back & same_solid
        dj = (np.abs(depth[a] - depth[b]) > thr) & ~both_back & same_solid
        e = di | mixed | crease | dj
        E[a] |= e
    return E

def dilate(E, r):
    out = E.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out |= np.roll(np.roll(E, dy, 0), dx, 1)
    return out

for key, v in meta["views"].items():
    with OpenEXR.File(os.path.join(SRC, f"{key}.exr")) as f:
        ch = f.parts[0].channels
        rgb = ch["VL.Combined"].pixels[..., :3].astype(np.float32)
        idx = np.rint(ch["VL.IndexOB.X"].pixels).astype(np.int32)
        depth = ch["VL.Depth.Z"].pixels.astype(np.float32)
        n = [ch[f"VL.Normal.{c}"].pixels.astype(np.float32) for c in "XYZ"]
        bf = ch["VL.bf.X"].pixels.astype(np.float32)
    depth[idx == 0] = 1e3
    E = dilate(edges(idx, n, depth, bf, v["ppm"]), 1)
    img = (srgb(rgb) * 255).astype(np.uint8)
    img[E] = (28, 30, 34)
    im = Image.fromarray(img, "RGB")
    im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
    im.save(os.path.join(OUT, f"{key}.png"), optimize=True)
    # 记录每个零件在画面里的像素（缩小后），供标注时检查锚点是否落在可见区域
    small = idx[::2, ::2]
    vis = {}
    for i in np.unique(small):
        if i == 0: continue
        ys, xs = np.nonzero(small == i)
        vis[meta["index"][str(i)]] = int(len(xs))
    json.dump(vis, open(os.path.join(OUT, f"{key}_visible.json"), "w", encoding="utf-8"), ensure_ascii=False)
    np.save(os.path.join(OUT, f"{key}_idx.npy"), small.astype(np.int16))
    print("lineart", key, im.size)
json.dump(meta, open(os.path.join(OUT, "views.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
