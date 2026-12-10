#!/usr/bin/env python3
"""联系表：contact_sheet.py <输出.jpg> <列数> <缩略宽> 图1 图2 ...（文件名作标签）"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
out, cols, tw = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); files = sys.argv[4:]
ims = [Image.open(f).convert("RGB") for f in files]
th = round(tw * ims[0].height / ims[0].width); pad, lab = 8, 26
rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + lab + pad) + pad), (30, 31, 34))
d = ImageDraw.Draw(sheet)
try: font = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 18)
except Exception: font = ImageFont.load_default()
for i, (im, f) in enumerate(zip(ims, files)):
    x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + lab + pad)
    sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y + lab)); d.text((x + 2, y + 3), Path(f).stem, fill=(220, 220, 220), font=font)
sheet.save(out, quality=90); print("联系表", out, sheet.size)
