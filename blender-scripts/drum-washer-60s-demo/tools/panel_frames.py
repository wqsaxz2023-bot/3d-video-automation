#!/usr/bin/env python3
"""门玻璃触控显示：用滚筒工程里用户已确认的 panel.js（按显示贴设计稿「戴森滚筒显示贴 2050100277」代码绘制）逐状态出图。
按 config/board_<kind>.json 的 panel 时间轴（steps 状态切换 + taps 触控涟漪）求每一帧（60fps）的状态，去重后只画不同的状态：
  build/panel/<kind>_<门>/s_###.png（2048²，黑底，Blender 里按“加法发光”叠在门玻璃上）
  build/panel/<kind>_<门>/map.json：frames[i] = [状态号, 亮度]（亮度 = 开机 0.45 秒渐亮）
用法: python3 tools/panel_frames.py single|twin
"""
import json, sys, re, base64
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
KIND = sys.argv[1]
B = json.load(open(ROOT / f"config/board_{KIND}.json")); FPS = B["fps"]; NF = int(B["duration"] * FPS)

def state_at(track, t):
    st, onT = {"on": False}, -1
    for s in track.get("steps", []):
        if s["t"] > t: break
        if s.get("on") and not st.get("on"): onT = s["t"]
        st = {**st, **s}
    out = {"on": bool(st.get("on")), "digits": st.get("digits"), "colon": bool(st.get("colon")), "lit": st.get("lit", [])}
    level = min(1.0, (t - onT) / 0.45) if st.get("on") else 0.0
    for e in track.get("taps", []):
        if e["t"] <= t < e["t"] + 0.6:
            out["ripple"] = {"key": e["key"], "phase": round(round((t - e["t"]) / 0.6 * 20) / 20, 2)}
            break
    return out, round(level, 3)

src = (ROOT / "tools/panel_twin.js").read_text()
src = src.replace("import * as THREE from 'three';", "")
src = src.split("// 玻璃前表面轮廓")[0].replace("export ", "")
font = base64.b64encode((ROOT / "assets/fonts/LantingheiSC-Demibold.ttf").read_bytes()).decode()
html = f"""<html><head><style>@font-face {{ font-family: 'PingFang SC'; src: url(data:font/ttf;base64,{font}); }} body{{margin:0;background:#000}}</style></head>
<body><canvas id=c width=2048 height=2048></canvas><script>{src}
window.draw = (st) => {{ const c = document.getElementById('c'); const g = c.getContext('2d'); drawPanel(g, st, 0);
  const o = document.createElement('canvas'); o.width = o.height = 2048; const q = o.getContext('2d'); q.fillStyle = '#000'; q.fillRect(0, 0, 2048, 2048); q.drawImage(c, 0, 0);
  return o.toDataURL('image/png'); }};
</script></body></html>"""
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={"width": 600, "height": 600})
    pg.set_content(html); pg.wait_for_timeout(300)
    pg.evaluate("document.fonts.load(\"400 64px 'PingFang SC'\")"); pg.wait_for_timeout(300)
    for door, track in B["panel"].items():
        od = ROOT / f"build/panel/{KIND}_{door}"; od.mkdir(parents=True, exist_ok=True)
        uniq, frames = {}, []
        for i in range(NF):
            st, lv = state_at(track, i / FPS)
            if not st["on"]: frames.append([-1, 0.0]); continue
            k = json.dumps(st, sort_keys=True)
            if k not in uniq:
                n = len(uniq); uniq[k] = n
                url = pg.evaluate("st => window.draw(st)", st)
                (od / f"s_{n:03d}.png").write_bytes(base64.b64decode(url.split(",", 1)[1]))
            frames.append([uniq[k], lv])
        json.dump({"frames": frames, "states": {v: json.loads(k) for k, v in uniq.items()}}, open(od / "map.json", "w"), ensure_ascii=False)
        print(KIND, door, "状态", len(uniq))
    br.close()
