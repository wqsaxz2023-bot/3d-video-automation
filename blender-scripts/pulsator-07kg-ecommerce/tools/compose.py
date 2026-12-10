#!/usr/bin/env python3
"""Playwright 截图 web/layout.html?page=ID → 电商图（DPR 2 = 3840 宽 PNG + JPG；另存平台上传尺寸 800/790 宽）。

用法:
  compose.py [--pages M1,M2,...] [--dpr 2] [--L layers] [--out output] [--web]
  预览：compose.py --dpr 0.5 --L layers_prev --out build/preview
"""
import argparse
import functools
import http.server
import os
import socketserver
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MAIN = ["M1", "M2", "M3", "M4", "M5"]
DETAIL = [f"D{i:02d}" for i in range(1, 16)]
NAMES = {**{m: f"主图{i + 1}" for i, m in enumerate(MAIN)}, **{d: f"详情{i + 1:02d}" for i, d in enumerate(DETAIL)}}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Server(socketserver.ThreadingTCPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default=",".join(MAIN + DETAIL))
    ap.add_argument("--dpr", type=float, default=2.0)
    ap.add_argument("--L", default="layers")
    ap.add_argument("--out", default=str(ROOT / "output"))
    ap.add_argument("--web", action="store_true", help="另存平台上传尺寸（主图 800×800，详情 790 宽）")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    httpd = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True, args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
        for pid in [p for p in a.pages.split(",") if p]:
            t0 = time.time()
            ctx = br.new_context(viewport={"width": 1920, "height": 1200}, device_scale_factor=a.dpr)
            pg = ctx.new_page(); logs = []
            pg.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
            pg.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
            pg.goto(f"http://127.0.0.1:{port}/layout.html?page={pid}&L={a.L}")
            try:
                pg.wait_for_function("window.LAYOUT_READY", timeout=120_000)
            except Exception:
                print("\n".join(logs[-20:])); raise
            info = pg.evaluate("window.LAYOUT_READY")
            pg.set_viewport_size({"width": info["w"], "height": info["h"]})
            pg.wait_for_timeout(300)
            sub = "主图" if pid in MAIN else "详情"
            (out / sub).mkdir(exist_ok=True)
            png = out / sub / f"{NAMES.get(pid, pid)}.png"
            pg.locator("#page").screenshot(path=str(png), type="png")
            ctx.close()
            im = Image.open(png).convert("RGB")
            im.save(png.with_suffix(".jpg"), quality=94, subsampling=0, optimize=True)
            if a.web:
                (out / "上传尺寸" / sub).mkdir(parents=True, exist_ok=True)
                w = 800 if pid in MAIN else 790
                im.resize((w, round(im.height * w / im.width)), Image.LANCZOS).save(out / "上传尺寸" / sub / f"{NAMES.get(pid, pid)}.jpg", quality=92, optimize=True)
            errs = [l for l in logs if "error" in l.lower()]
            print(f"  {pid} → {png.name} {im.size[0]}×{im.size[1]}  {time.time() - t0:.1f}s" + (f"  缺图 {info['missing']}" if info["missing"] else "") + (f"  错误 {errs[:3]}" if errs else ""), flush=True)
        br.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
