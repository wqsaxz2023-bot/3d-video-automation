#!/usr/bin/env python3
"""驱动 web/review.html（无头 Chromium）：
  vis   多方向 ID 渲染 → build/visibility.json（每个分量的外部可见像素）
  shot  按 JSON 规格出核验静帧：review.py shot --spec '[{"name":..,"az":..,"el":..,"hi":..}]'
用法: venv/bin/python tools/review.py vis
"""
import argparse
import functools
import http.server
import json
import os
import socketserver
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["vis", "shot"])
    ap.add_argument("--spec", default="[]")
    ap.add_argument("--outdir", default=str(ROOT / "build/review"))
    ap.add_argument("--size", default="1200x1200")
    a = ap.parse_args()
    w, h = map(int, a.size.split("x"))
    httpd, port = serve()
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True, args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
        pg = br.new_page(viewport={"width": w, "height": h})
        logs = []
        pg.on("console", lambda m: logs.append(m.text))
        pg.on("pageerror", lambda e: logs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/web/review.html?w={w}&h={h}")
        try:
            pg.wait_for_function("window.READY === true", timeout=180_000)
        except Exception:
            print("\n".join(logs[-30:]))
            raise
        if a.mode == "vis":
            views = [[az, el] for el in (-5, 10, 25, 40, 55, 70) for az in range(0, 360, 30)] + [[0, 89.9]]
            res = pg.evaluate("v => window.API.vis(v)", views)
            res["meta"] = pg.evaluate("window.API.meta")
            (ROOT / "build/visibility.json").write_text(json.dumps(res))
            vis = sum(1 for c in res["counts"] if c > 0)
            print("可见分量", vis, "/", len(res["counts"]))
        else:
            od = Path(a.outdir); od.mkdir(parents=True, exist_ok=True)
            for s in json.loads(Path(a.spec).read_text() if a.spec.endswith(".json") else a.spec):
                pg.evaluate("s => window.API.shot(s)", s)
                pg.screenshot(path=str(od / f"{s['name']}.png"))
                print("写入", od / f"{s['name']}.png")
        errs = [l for l in logs if "rror" in l]
        if errs:
            print("\n".join(errs[:10]))
        br.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
