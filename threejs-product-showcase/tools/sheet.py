#!/usr/bin/env python3
"""把若干张图拼成接触表：sheet.py out.jpg cols thumb_w img1 img2 ... （文件名作标注）"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def sheet(out, cols, tw, files, labels=None):
    ims = [Image.open(f).convert("RGB") for f in files]
    th = max(int(im.height * tw / im.width) for im in ims)
    rows = (len(ims) + cols - 1) // cols
    pad, lab = 8, 26
    W = cols * tw + (cols + 1) * pad; H = rows * (th + lab) + (rows + 1) * pad
    S = Image.new("RGB", (W, H), (24, 25, 27)); d = ImageDraw.Draw(S)
    try: font = ImageFont.truetype("/System/Library/Fonts/PingFang.ttc", 16)
    except Exception: font = ImageFont.load_default()
    for i, im in enumerate(ims):
        r, c = divmod(i, cols); x = pad + c * (tw + pad); y = pad + r * (th + lab + pad)
        t = im.resize((tw, int(im.height * tw / im.width)), Image.LANCZOS); S.paste(t, (x, y))
        d.text((x + 2, y + th + 3), (labels[i] if labels else Path(files[i]).stem)[:60], fill=(215, 218, 222), font=font)
    S.save(out, quality=90); return out

if __name__ == "__main__":
    out, cols, tw = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); print(sheet(out, cols, tw, sys.argv[4:]))
