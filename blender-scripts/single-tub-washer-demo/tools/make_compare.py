#!/usr/bin/env python3
"""实拍照片与同角度预览渲染左右对照（审核用）。用法: make_compare.py <photo> <render> <out> <左标题> <右标题>"""
import sys
from PIL import Image, ImageDraw, ImageFont
photo, render, out, lt, rt = sys.argv[1:6]
p = Image.open(photo).convert('RGB'); r = Image.open(render).convert('RGB')
h = 1600
p = p.resize((int(p.width * h / p.height), h), Image.LANCZOS); r = r.resize((int(r.width * h / r.height), h), Image.LANCZOS)
s = Image.new('RGB', (p.width + r.width + 24, h + 80), (255, 255, 255)); s.paste(p, (0, 80)); s.paste(r, (p.width + 24, 80))
d = ImageDraw.Draw(s); f = ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc', 36)
d.text((16, 20), lt, fill=(20, 20, 20), font=f); d.text((p.width + 40, 20), rt, fill=(20, 20, 20), font=f)
s.save(out, quality=90); print(out, s.size)
