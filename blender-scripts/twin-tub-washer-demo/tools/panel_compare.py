#!/usr/bin/env python3
"""门玻璃显示界面：设计稿 vs 代码绘制（全部点亮、8:88）平面对照，用于核对版式。
用法: venv/bin/python tools/panel_compare.py  → review/stills/C02_显示界面_设计稿与代码对照.jpg
"""
import base64
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "reference/显示贴设计稿_戴森滚筒显示贴_2050100277.jpg"
OUT = ROOT / "review/stills/C02_显示界面_设计稿与代码对照.jpg"
JS = """(async () => { const m = await import('./js/panel.js'); const c = document.createElement('canvas'); c.width = c.height = 2048;
  const g = c.getContext('2d'); g.fillStyle = '#000'; g.fillRect(0, 0, 2048, 2048);
  const t = document.createElement('canvas'); t.width = t.height = 2048;
  m.drawPanel(t.getContext('2d'), {on: true, digits: '888', colon: true,
    lit: ['forbid','washing','lock','drying','canopen','hosting','sterilizing','wifi']}, 0);
  g.drawImage(t, 0, 0); return c.toDataURL('image/png'); })()"""

httpd, port = capture.serve()
with sync_playwright() as pw:
    b, page, _ = capture.open_page(pw, port, 800, 600)
    code = Image.open(io.BytesIO(base64.b64decode(page.evaluate(JS).split(",")[1]))).convert("RGB")
    b.close()
httpd.shutdown()
a = Image.open(ART).convert("RGB").crop((0, 15, 1280, 1295)).resize((900, 900))  # 设计稿：圆心(640,655) 外圆 625px
s = int(1000 * 640 / 625)
c = code.crop((1024 - s, 1024 - s, 1024 + s, 1024 + s)).resize((900, 900))
out = Image.new("RGB", (1830, 980), (255, 255, 255)); out.paste(a, (0, 80)); out.paste(c, (930, 80))
d = ImageDraw.Draw(out); f = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 34)
d.text((16, 22), "显示贴设计稿（用户提供）", fill=(20, 20, 20), font=f)
d.text((946, 22), "代码绘制界面（全部点亮 · 8:88 测试）", fill=(20, 20, 20), font=f)
out.save(OUT, quality=90)
print("写入", OUT)
