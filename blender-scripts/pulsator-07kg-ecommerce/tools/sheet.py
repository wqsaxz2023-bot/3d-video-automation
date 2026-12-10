#!/usr/bin/env python3
"""把目录里的 PNG 拼成审核总览（透明区域垫浅灰棋盘格）。用法: sheet.py <dir> <out.jpg> [cell=480]"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
d = Path(sys.argv[1]); out = sys.argv[2]; cell = int(sys.argv[3]) if len(sys.argv) > 3 else 480
files = sorted(d.glob("*.png"))
cols = 5; rows = (len(files) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cell, rows * (cell + 28)), (40, 40, 40))
dr = ImageDraw.Draw(sheet)
for i, f in enumerate(files):
    im = Image.open(f).convert("RGBA"); im.thumbnail((cell, cell))
    bg = Image.new("RGBA", im.size, (200, 204, 210, 255))
    for y in range(0, im.size[1], 16):
        for x in range(0, im.size[0], 16):
            if (x // 16 + y // 16) % 2: bg.paste((185, 189, 196, 255), (x, y, x + 16, y + 16))
    bg.alpha_composite(im)
    x, y = (i % cols) * cell, (i // cols) * (cell + 28)
    sheet.paste(bg.convert("RGB"), (x + (cell - im.size[0]) // 2, y + 28 + (cell - im.size[1]) // 2))
    dr.text((x + 6, y + 6), f.stem, fill=(255, 255, 255))
sheet.save(out, quality=88)
print(out, sheet.size)
