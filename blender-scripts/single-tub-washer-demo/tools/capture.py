#!/usr/bin/env python3
"""用 Playwright 无头 Chromium 打开 web/index.html，确定性逐帧截图（无损 PNG）。

示例：
  # 单张审核静帧（可指定机位/门角度/着色模式，JSON 选项见 app.js DEMO.seek）
  capture.py still --t 12 --size 1920x1080 --out review/stills/x.png [--opts '{"review":"roles"}']
  # 批量静帧（JSON 列表：[{name,t,opts,size}]）
  capture.py batch --spec review/still_spec.json --outdir review/stills
  # 帧序列（导出 MP4 前一步）
  capture.py frames --t0 0 --t1 30 --fps 30 --size 1920x1080 --outdir build/frames/test
页面截图包含 DOM 叠加层（字幕/标注/实拍小窗），与浏览器预览完全一致。
"""
import argparse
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
WEB = ROOT / "web"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Server(socketserver.ThreadingTCPServer):
    request_queue_size = 128   # 默认 5：浏览器并发加载资源时会被重置连接（ERR_CONNECTION_RESET）
    daemon_threads = True
    allow_reuse_address = True


def serve():
    handler = functools.partial(Quiet, directory=str(WEB))
    httpd = Server(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def open_page(pw, port, w, h, extra="", scale=1):
    browser = pw.chromium.launch(headless=True, args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
    logs = []
    page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
    page.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
    url = f"http://127.0.0.1:{port}/index.html?capture=1&w={w}&h={h}&dpr={scale}{extra}"
    page.goto(url)
    try:
        page.wait_for_function("window.DEMO_READY === true", timeout=60_000)
    except Exception:
        print("\n".join(logs[-40:]))
        raise
    return browser, page, logs


def shoot(page, t, out, opts=None):
    opts = {"review": "normal", "labels": True, **(opts or {})}  # 每张静帧默认真实材质、显示标注，避免沿用上一张的设置
    page.evaluate("([t, o]) => window.DEMO.seek(t, o)", [t, opts])
    page.locator("#stage").screenshot(path=str(out), type="png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["still", "batch", "frames", "info"])
    ap.add_argument("--t", type=float, default=0)
    ap.add_argument("--t0", type=float, default=0)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--scale", type=float, default=1)
    ap.add_argument("--out")
    ap.add_argument("--outdir")
    ap.add_argument("--spec")
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--extra", default="")
    a = ap.parse_args()
    w, h = map(int, a.size.lower().split("x"))
    httpd, port = serve()
    with sync_playwright() as pw:
        browser, page, logs = open_page(pw, port, w, h, a.extra, a.scale)
        gl = page.evaluate("(() => { const g = window.DEMO.renderer.getContext(); const d = g.getExtension('WEBGL_debug_renderer_info'); return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'unknown'; })()")
        print("WebGL renderer:", gl)
        t_start = time.time()
        if a.mode == "info":
            page.evaluate("window.DEMO.seek(0)")
            print(json.dumps(page.evaluate("window.DEMO.info()"), ensure_ascii=False))
        elif a.mode == "still":
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            shoot(page, a.t, a.out, json.loads(a.opts))
            print("写入", a.out)
        elif a.mode == "batch":
            spec = json.load(open(a.spec))
            od = Path(a.outdir); od.mkdir(parents=True, exist_ok=True)
            for s in spec:
                if s.get("size") and s["size"] != a.size:
                    continue
                shoot(page, s["t"], od / f"{s['name']}.png", s.get("opts"))
                print("写入", od / f"{s['name']}.png")
        elif a.mode == "frames":
            od = Path(a.outdir); od.mkdir(parents=True, exist_ok=True)
            t1 = a.t1 if a.t1 is not None else page.evaluate("window.DEMO.duration")
            n0, n1 = round(a.t0 * a.fps), round(t1 * a.fps)
            for i in range(n0, n1):
                f = od / f"f_{i:05d}.png"
                if f.exists() and f.stat().st_size > 0:
                    continue  # 断点续渲
                shoot(page, i / a.fps, f)
                if (i - n0) % 30 == 0:
                    el = time.time() - t_start
                    print(f"  帧 {i - n0 + 1}/{n1 - n0}  {el:.0f}s", flush=True)
            print("帧序列完成", n1 - n0, "帧", od)
        errs = [l for l in logs if "error" in l.lower()]
        if errs:
            print("浏览器错误：\n" + "\n".join(errs[:20]))
        print(f"耗时 {time.time() - t_start:.1f}s")
        browser.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
