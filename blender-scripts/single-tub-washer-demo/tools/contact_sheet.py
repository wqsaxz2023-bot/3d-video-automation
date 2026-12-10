#!/usr/bin/env python3
"""静帧目录 → 2 列联系表（每张 ≤6 幅，带文件名）。用法: clip-python -I tools/contact_sheet.py <目录> <输出前缀>"""
import glob
import sys

from PIL import Image, ImageDraw, ImageFont

fs = sorted(glob.glob(f"{sys.argv[1]}/*.png"))
W, H = 800, 450
f = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 20)
for part in range(0, len(fs), 6):
    chunk = fs[part:part + 6]
    sheet = Image.new("RGB", (W * 2, H * ((len(chunk) + 1) // 2)), "white")
    for i, p in enumerate(chunk):
        im = Image.open(p).convert("RGB").resize((W, H))
        d = ImageDraw.Draw(im); d.rectangle([0, 0, 330, 28], fill=(0, 0, 0)); d.text((6, 3), p.split("/")[-1][:-4], fill="white", font=f)
        sheet.paste(im, ((i % 2) * W, (i // 2) * H))
    sheet.save(f"{sys.argv[2]}_{part // 6}.jpg", quality=88)
    print(f"{sys.argv[2]}_{part // 6}.jpg")
