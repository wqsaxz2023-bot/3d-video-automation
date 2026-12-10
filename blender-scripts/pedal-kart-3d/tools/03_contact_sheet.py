import sys, json, os
from PIL import Image, ImageDraw, ImageFont
src = sys.argv[1]; ids = sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[2] else None
parts = {p["id"]: p for p in json.load(open(os.path.join(src, "parts.json")))}
rd = os.path.join(src, "render", "parts"); od = os.path.join(src, "render", "sheets"); os.makedirs(od, exist_ok=True)
font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
keys = ids or list(parts)
W, H = 520, 420; cols, rows = 2, 4
for s in range(0, len(keys), cols * rows):
    sheet = Image.new("RGB", (cols * W * 2, rows * (H + 34)), "white"); d = ImageDraw.Draw(sheet)
    for k, pid in enumerate(keys[s:s + cols * rows]):
        c, r = k % cols, k // cols; x, y = c * W * 2, r * (H + 34)
        for j, suf in enumerate("ab"):
            im = Image.open(os.path.join(rd, f"{pid}_{suf}.png")).convert("RGB"); sheet.paste(im, (x + j * W, y + 34))
        p = parts[pid]
        d.text((x + 6, y + 6), f"{pid}  {p['bbox_mm']}mm  wall~{p['wall_mm']}  vol {p['volume_cm3']}cm3", fill="black", font=font)
        d.rectangle([x, y, x + 2 * W - 1, y + H + 33], outline="#888")
    sheet.save(os.path.join(od, f"sheet_{s // (cols * rows) + 1:02d}.jpg"), quality=85)
print("ok")
