#!/usr/bin/env python3
"""在用户原图上只改一行字：“专注杀菌” → “一键烘干”。其余像素（背景、产品、其它文字、黄线）保持原样。

步骤：
  1 遮罩：原字形墨迹框内的深色像素（含抗锯齿边）外扩 2px；黄色下划线不进遮罩。
  2 去字：用框外一圈背景像素拟合 3 次多项式渐变（逐通道），按原图噪点强度补回细微颗粒，只填遮罩内。
  3 写字：兰亭黑 SC Heavy，4 倍超采样绘制，墨迹外框对齐原“专注杀菌”实测框 [100,355,427,442]，
     按字高定字号、按宽度横向微调；笔画粗细用原字覆盖率标定（--morph）；边缘轻微柔化；颜色取原字深色均值。
用法: clip-python -I tools/edit_original.py [--text 一键烘干]
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reference/原图_改字用.webp"
FONT = ROOT / "build/fonts/LantingheiSC-Heavy.ttf"
BOX = (100, 355, 427, 442)          # 原“专注杀菌”墨迹框（tools 实测）
REGION = (88, 343, 440, 452)        # 去字处理范围（不碰 y≥457 的黄线）
RING = 26                           # 拟合背景用的外圈宽度


def poly_terms(x, y, deg=3):
    return np.stack([x ** i * y ** j for i in range(deg + 1) for j in range(deg + 1 - i)], -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default="一键烘干")
    ap.add_argument("--soft", type=float, default=0.55, help="字边柔化半径（像素，匹配原图字边）")
    ap.add_argument("--morph", type=int, default=-2, help="4 倍画布上的笔画收放像素：-2 = 每边收细 2px（用原“专注杀菌”覆盖率标定，0.515 对原图 0.506）")
    a = ap.parse_args()

    im = Image.open(SRC).convert("RGB")
    arr = np.asarray(im).astype(np.float64)
    H, W = arr.shape[:2]
    lum = arr.mean(2)
    yellow = (arr[..., 0] > 190) & (arr[..., 1] > 190) & (arr[..., 2] < 200) & (arr[..., 0] - arr[..., 2] > 25)

    # 1 遮罩
    x0, y0, x1, y1 = REGION
    m = np.zeros((H, W), bool)
    sub = lum[y0:y1, x0:x1] < 214
    m[y0:y1, x0:x1] = sub
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    m &= ~yellow
    m[:y0] = m[y1:] = False
    m[:, :x0] = m[:, x1:] = False
    # 原字颜色：遮罩内最暗 30% 的均值
    dark = arr[m & (lum < 80)]
    ink = dark[dark.mean(1) < np.percentile(dark.mean(1), 30)].mean(0)

    # 2 拟合背景（外圈，排除文字/黄线/其它深色）
    yy, xx = np.mgrid[0:H, 0:W]
    ring = (xx >= x0 - RING) & (xx < x1 + RING) & (yy >= y0 - RING) & (yy < y1 + RING) & ~m & ~yellow & (lum > 200)
    ring &= ~((xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1) & (lum < 214))
    cx, cy, s = (x0 + x1) / 2, (y0 + y1) / 2, 200.0
    T = poly_terms((xx[ring] - cx) / s, (yy[ring] - cy) / s)
    out = arr.copy()
    Tm = poly_terms((xx[m] - cx) / s, (yy[m] - cy) / s)
    rng = np.random.default_rng(7)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(T, arr[..., c][ring], rcond=None)
        resid = arr[..., c][ring] - T @ coef
        out[..., c][m] = Tm @ coef + rng.normal(0, resid.std() * 0.8, m.sum())
    # 遮罩边缘 1px 羽化，避免硬接缝
    feather = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))).astype(np.float64) / 255
    feather = np.maximum(feather, m.astype(np.float64))
    clean = arr * (1 - feather[..., None]) + out * feather[..., None]

    # 3 写字（4 倍超采样）
    K = 4
    bx0, by0, bx1, by1 = BOX
    big = ImageFont.truetype(str(FONT), 400)
    probe = Image.new("L", (3000, 700), 0)
    ImageDraw.Draw(probe).text((50, 50), a.text, font=big, fill=255)
    pb = probe.getbbox()
    glyph = probe.crop(pb)
    tw, th = (bx1 - bx0) * K, (by1 - by0) * K
    glyph = glyph.resize((tw, th), Image.LANCZOS)   # 宽高分别对齐实测框（横向缩放量见打印）
    if a.morph < 0:   # 字重匹配：兰亭黑 Heavy 比原字略粗，按标定收细
        glyph = glyph.filter(ImageFilter.MinFilter(-2 * a.morph + 1))
    elif a.morph > 0:
        glyph = glyph.filter(ImageFilter.MaxFilter(2 * a.morph + 1))
    layer = Image.new("L", (W * K, H * K), 0)
    layer.paste(glyph, (bx0 * K, by0 * K))
    alpha = layer.resize((W, H), Image.LANCZOS)
    if a.soft > 0:
        alpha = alpha.filter(ImageFilter.GaussianBlur(a.soft))
    al = np.asarray(alpha).astype(np.float64)[..., None] / 255
    final = clean * (1 - al) + ink[None, None, :] * al
    res = Image.fromarray(np.clip(np.round(final), 0, 255).astype(np.uint8))

    sx = (tw / th) / (pb[2] - pb[0]) * (pb[3] - pb[1])
    print(f"遮罩像素 {m.sum()}，字色 #{''.join(f'{int(v):02x}' for v in ink)}，横向缩放 {sx:.3f}")
    od = ROOT / "output"
    base = od / f"内衣精灵主图_{a.text}_原图版"
    res.save(f"{base}_1265.png")
    res.save(f"{base}_1265.jpg", quality=97, subsampling=0)
    up = res.resize((3840, 3840), Image.LANCZOS)
    up.save(f"{base}_3840.png", optimize=True)
    up.save(f"{base}_3840.jpg", quality=95, subsampling=0)
    # 改动范围核对：与原图逐像素比，变化只应出现在 REGION 内
    diff = np.abs(np.asarray(res).astype(int) - np.asarray(im).astype(int)).max(2) > 0
    ys, xs = np.nonzero(diff)
    print(f"与原图不同的像素范围 x {xs.min()}–{xs.max()}  y {ys.min()}–{ys.max()}（共 {diff.sum()} 个）")
    print("写入", f"{base}_1265.png / .jpg", f"{base}_3840.png / .jpg")


if __name__ == "__main__":
    main()
