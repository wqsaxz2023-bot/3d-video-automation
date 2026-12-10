# 给渲染图加中文标注：标签放在左右留白里，引线指向 anchors.json 里的投影点
# 用法：python3 annotate.py <渲染目录>
import json, os, sys
from PIL import Image, ImageDraw, ImageFont

D = sys.argv[1]
FONTS = ["/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc",
         "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"]
FONT = next(f for f in FONTS if os.path.exists(f))
TITLES = {
    "01_整机三分之四": "G0 单柱试验台 · 整机（3D 模型，按结构简图尺寸）",
    "02_湿端特写": "G0 湿端特写 · 刷头在中段大底，弹簧座由 R 滑台推动",
    "04_两套台架": "G0 两套台架 · 主台架与密封寿命工位并行",
}
meta = json.load(open(os.path.join(D, "anchors.json"), encoding="utf-8"))
for key, title in TITLES.items():
    im = Image.open(os.path.join(D, f"{key}.png")).convert("RGB")
    w, h = im.size
    TOP = int(h * 0.07)
    fs = max(22, int(w / 66)); f = ImageFont.truetype(FONT, fs); ft = ImageFont.truetype(FONT, int(fs * 1.3))
    pts = [a for a in meta[key]["anchors"] if a["depth"] > 0 and 0 <= a["u"] <= 1 and 0 <= a["v"] <= 1]
    probe = ImageDraw.Draw(im)
    widest = lambda side: max([probe.textlength(a["label"], font=f) for a in pts if (a["u"] < 0.5) == (side == "L")] or [0])
    ML = int(widest("L") + fs * 2); MR = int(widest("R") + fs * 2)
    M = ML
    canvas = Image.new("RGB", (w + ML + MR, h + TOP), (247, 248, 250))
    canvas.paste(im, (ML, TOP))
    dr = ImageDraw.Draw(canvas)
    dr.text((ML, int(TOP * 0.25)), title, font=ft, fill=(29, 35, 48))
    for side in ("L", "R"):
        group = sorted([a for a in pts if (a["u"] < 0.5) == (side == "L")], key=lambda a: a["v"])
        if not group: continue
        gap = fs * 2.3
        ys = []
        for a in group:
            y = TOP + a["v"] * h
            if ys and y < ys[-1] + gap: y = ys[-1] + gap
            ys.append(y)
        over = ys[-1] - (TOP + h - fs * 1.5)
        if over > 0: ys = [y - over for y in ys]
        for a, y in zip(group, ys):
            ax, ay = M + a["u"] * w, TOP + a["v"] * h
            tw = dr.textlength(a["label"], font=f)
            if side == "L":
                tx = M - tw - fs * 0.8; ex = M - fs * 0.4
            else:
                tx = M + w + fs * 0.8; ex = M + w + fs * 0.4
            dr.line([(ax, ay), (ex, y), (ex + (-fs * 0.3 if side == "L" else fs * 0.3), y)], fill=(31, 78, 158), width=max(2, fs // 12))
            r = max(4, fs // 5)
            dr.ellipse([ax - r, ay - r, ax + r, ay + r], fill=(192, 57, 43), outline="white", width=2)
            dr.text((tx, y - fs * 0.6), a["label"], font=f, fill=(29, 35, 48))
    canvas.save(os.path.join(D, f"{key}_标注.png"))
    print("saved", key)
