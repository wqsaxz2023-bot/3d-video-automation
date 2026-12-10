#!/usr/bin/env python3
"""无头 Chromium 打开 web/index.html，按参数渲染主图并无损导出 PNG（不调用任何生成式模型/外部服务）。

示例：
  render.py --out 1265 --ss 1 --save build/preview.png            # 快速预览（与参考图同尺寸）
  render.py --out 3840 --ss 2 --save output/主图_4K.png --jpg     # 正式 4K（2×2 超采样）
  render.py --out 1265 --layer bg,text --save build/bg_text.png    # 只出背景+文字层核对版式
"""
import argparse
import base64
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=int, default=1265)
    ap.add_argument("--ss", type=int, default=1)
    ap.add_argument("--layer", default="all")
    ap.add_argument("--cmp", default="")
    ap.add_argument("--extra", default="", help="附加 URL 参数，如 &envOff=1,3")
    ap.add_argument("--save", required=True)
    ap.add_argument("--jpg", action="store_true", help="另存一份高质量 JPG（电商平台上传用）")
    a = ap.parse_args()
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    t0 = time.time()
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True, args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
        pg = br.new_page(viewport={"width": 1000, "height": 1000})
        logs = []
        pg.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        pg.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
        url = f"http://127.0.0.1:{port}/web/index.html?capture=1&out={a.out}&ss={a.ss}&layer={a.layer}" + (f"&cmp={a.cmp}" if a.cmp else "") + a.extra
        pg.goto(url)
        try:
            pg.wait_for_function("window.MAIN_READY === true", timeout=900_000, polling=500)
        except Exception:
            print("\n".join(logs[-40:]))
            raise
        info = pg.evaluate("({info: window.MAIN.info, text: window.MAIN.textReport, ms: window.MAIN.ms})")
        gl = pg.evaluate("window.PRODUCT ? (() => { const g = window.PRODUCT.renderer.getContext(); const d = g.getExtension('WEBGL_debug_renderer_info'); return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : '?'; })() : '-'")
        data = pg.evaluate("window.MAIN.png()")
        out = Path(a.save)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(data.split(",", 1)[1]))
        errs = [l for l in logs if "error" in l.lower() or "warn" in l.lower()]
        if errs:
            print("浏览器日志：\n" + "\n".join(errs[:15]))
        br.close()
    httpd.shutdown()
    if a.jpg:
        from PIL import Image
        Image.open(out).convert("RGB").save(out.with_suffix(".jpg"), quality=95, subsampling=0, optimize=True)
    print("WebGL:", gl)
    print(json.dumps(info, ensure_ascii=False)[:1500])
    print(f"写入 {out}  ({out.stat().st_size/1e6:.1f}MB)  耗时 {time.time()-t0:.1f}s")


if __name__ == "__main__":
    sys.exit(main())
