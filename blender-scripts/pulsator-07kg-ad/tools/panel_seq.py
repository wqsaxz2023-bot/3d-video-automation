#!/usr/bin/env python3
"""导出上盖面板贴图：暗丝印 assets/tex/panel_print.png + 发光序列 build/panel_seq/p_####.png（帧号 = 视频帧，1 起）。
沿用 web/js/panel07.js（功能键已按 UI 贴纸核对），时间轴读 config/ad_15s.json → panel。
用法: venv-python tools/panel_seq.py [--px 3072]
"""
import argparse, base64, functools, http.server, json, os, socketserver, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--px", type=int, default=0); ap.add_argument("--fps", type=int, default=0)
    ap.add_argument("--config", default=str(ROOT / "config/ad_15s.json")); ap.add_argument("--outdir", default=""); a = ap.parse_args()
    cfg = json.load(open(a.config)); S = cfg["panel"]; fps = a.fps or cfg["fps"]
    px = a.px or S["px"]
    od = Path(a.outdir) if a.outdir else ROOT / ("build/panel_seq" if fps == cfg["fps"] else f"build/panel_seq_{fps}"); od.mkdir(parents=True, exist_ok=True)
    for f in list(od.glob("p_*.png")) + list(od.glob("black.png")): f.unlink()
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True); pg = br.new_page()
        logs = []; pg.on("pageerror", lambda e: logs.append(str(e)))
        cfg_url = "../" + str(Path(a.config).resolve().relative_to(ROOT))
        pg.goto(f"http://127.0.0.1:{httpd.server_address[1]}/web/panel_seq.html?px={px}&cfg={cfg_url}")
        try: pg.wait_for_function("window.PANELSEQ_READY === true", timeout=60_000)
        except Exception: print(logs); raise
        save = lambda url, p: p.write_bytes(base64.b64decode(url.split(",", 1)[1]))
        (ROOT / "assets/tex").mkdir(parents=True, exist_ok=True)
        if not a.outdir: save(pg.evaluate("window.PANELSEQ.print()"), ROOT / "assets/tex/panel_print.png")
        f0, f1 = round(S["seq_t0"] * fps) + 1, round(S["seq_t1"] * fps) + 1
        for f in range(f0, f1 + 1):
            save(pg.evaluate("(t) => window.PANELSEQ.frame(t)", (f - 1) / fps), od / f"p_{f:04d}.png")
        br.close()
    httpd.shutdown()
    # 补齐整段视频帧号（Blender 图像序列超出范围会显示缺图洋红）：之前 = 关机黑屏，之后 = 保持最后一帧
    from PIL import Image
    Image.new("RGB", (px, px), (0, 0, 0)).save(od / "black.png")
    nf = round(cfg["duration"] * fps)
    for f in range(1, nf + 1):
        p = od / f"p_{f:04d}.png"
        if not p.exists():
            p.symlink_to("black.png" if f < f0 else f"p_{f1:04d}.png")
    (od / "range.json").write_text(json.dumps({"first": 1, "last": nf, "lit_first": f0, "lit_last": f1, "px": px}))
    print("面板序列", f0, "→", f1, f"{f1 - f0 + 1} 帧", px, "px", logs[:3])

if __name__ == "__main__":
    main()
