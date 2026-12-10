#!/usr/bin/env python3
"""Playwright 无头 Chromium 打开 web/render.html，按 config/layers.json 渲染 3D 图层 PNG（分块、可任意分辨率）。

用法:
  render_layers.py [--spec web/config/layers.json] [--only name1,name2] [--scale 0.25] [--outdir web/layers]
  --scale 预览缩放（尺寸乘以该系数，审核时快速出图；正式图 1.0）
每个图层写 <outdir>/<name>.png，投影点（spec.project）写 <outdir>/<name>.json。
"""
import argparse
import base64
import functools
import http.server
import json
import os
import socketserver
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Server(socketserver.ThreadingTCPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=str(WEB / "config/layers.json"))
    ap.add_argument("--only", default="")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--outdir", default=str(WEB / "layers"))
    a = ap.parse_args()
    specs = json.load(open(a.spec))
    if isinstance(specs, dict):
        specs = [dict(v, name=k) for k, v in specs.items() if not k.startswith("_")]
    only = [s for s in a.only.split(",") if s]
    if only:
        specs = [s for s in specs if s["name"] in only]
    od = Path(a.outdir); od.mkdir(parents=True, exist_ok=True)
    httpd = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    t0 = time.time()
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True, args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
        pg = br.new_page(viewport={"width": 640, "height": 640})
        logs = []
        pg.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        pg.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
        pg.goto(f"http://127.0.0.1:{port}/render.html")
        try:
            pg.wait_for_function("window.STILL_READY === true", timeout=180_000, polling=300)
        except Exception:
            print("\n".join(logs[-40:])); raise
        print("WebGL:", pg.evaluate("(() => { const g = window.STILL.renderer.getContext(); const d = g.getExtension('WEBGL_debug_renderer_info'); return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : '?'; })()"), f"加载 {time.time()-t0:.1f}s")
        for s in specs:
            s = dict(s)
            if a.scale != 1.0:
                s["size"] = [max(8, round(v * a.scale)) for v in s["size"]]
            t1 = time.time()
            r = pg.evaluate("(s) => window.STILL.render(s)", s)
            out = od / f"{s['name']}.png"
            out.write_bytes(base64.b64decode(r["url"].split(",", 1)[1]))
            if r.get("proj"):
                (od / f"{s['name']}.json").write_text(json.dumps({"size": s["size"], "points": r["proj"], "labels": s.get("project_labels")}, ensure_ascii=False))
            print(f"  {s['name']}: {s['size'][0]}×{s['size'][1]}  {time.time()-t1:.1f}s  tris {r['tris']}", flush=True)
        errs = [l for l in logs if "error" in l.lower() or "warn" in l.lower()]
        if errs:
            print("浏览器日志：\n" + "\n".join(errs[:20]))
        br.close()
    httpd.shutdown()
    print(f"完成 {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
