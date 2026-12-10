#!/usr/bin/env python3
"""卖点字卡（无解说，只用画面文字提示）：读 config 的 "cards" → ASS 字幕文件（兰亭黑，竖屏上方居中，淡入淡出）。
用法: python3 tools/cards.py --config config/pilot_wash350.json --size 540x960 --out build/cards_wash350.ass
"""
import argparse, json
ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True); ap.add_argument("--size", default="1080x1920"); ap.add_argument("--out", required=True)
a = ap.parse_args(); c = json.load(open(a.config)); W, H = map(int, a.size.split("x"))
def ts(s): return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"
fs = round(min(W, H) * 0.085); fs2 = round(min(W, H) * 0.042); y = round(H * 0.14)
L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "", "[V4+ Styles]",
     "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
     f"Style: T,Lantinghei SC,{fs},&H00FFFFFF,&H00FFFFFF,&H80000000,&H00000000,1,0,0,0,100,100,2,0,1,0,{max(1, fs // 30)},5,20,20,0,1",
     f"Style: S,Lantinghei SC,{fs2},&H00FFE7B3,&H00FFFFFF,&H80000000,&H00000000,0,0,0,0,100,100,1,0,1,0,1,5,20,20,0,1", "", "[Events]",
     "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
for k in c.get("cards", []):
    L.append(f"Dialogue: 0,{ts(k['t0'])},{ts(k['t1'])},T,,0,0,0,,{{\\an5\\pos({W // 2},{y})\\fad(200,200)}}{k['title']}")
    if k.get("sub"): L.append(f"Dialogue: 0,{ts(k['t0'])},{ts(k['t1'])},S,,0,0,0,,{{\\an5\\pos({W // 2},{y + round(fs * 1.05)})\\fad(250,200)}}{k['sub']}")
open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n"); print("写入", a.out)
