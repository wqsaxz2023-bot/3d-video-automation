#!/usr/bin/env python3
"""Playwright 逐帧捕获（无头 Chromium，一次只开一个浏览器）。WebGL 画布与 HTML 字幕在同一张截图里。

  capture.py stills --product A --spec review/audit_A.json --outdir review/stills [--size 1080x1920]
  capture.py frames --product A --range 0:1350 --outdir cache/frames/A_1080 [--size 1080x1920] [--ss 2]
  capture.py verify --product A            # 任意帧确定性：顺序 / 跳帧 / 倒序 的同帧像素对比
  capture.py report --product A --out asset_report_A.json

帧文件 f_00000.png … f_01349.png；manifest.json 记录参数与源码/资产 hash，失配的旧帧不复用。
"""
import argparse, functools, hashlib, http.server, io, json, os, socketserver, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "$HOME/Documents/Codex/抖音工作流/runtime/playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

FPS, NFRAMES = 30, 1350


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


class Server(socketserver.ThreadingTCPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def serve():
    httpd = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def source_hash(product):
    """源码 + 时间轴 + 该产品资产的 hash：帧缓存的身份。"""
    h = hashlib.sha256()
    files = sorted((WEB / "js").rglob("*.js")) + sorted((WEB / "css").glob("*.css")) + [WEB / "index.html"]
    files += sorted((WEB / "config").glob(f"*{product}*.json"))
    for f in files:
        h.update(f.name.encode()); h.update(f.read_bytes())
    for f in sorted((WEB / "assets" / product).rglob("*.glb")):
        st = f.stat(); h.update(f"{f.name}:{st.st_size}:{int(st.st_mtime)}".encode())
    return h.hexdigest()[:16]


class Session:
    def __init__(self, product, w, h, ss=2, mode=None, layout=None, query=""):
        self.product, self.w, self.h, self.ss = product, w, h, ss
        self.logs = []
        self.httpd, port = serve()
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(headless=True, args=[
            "--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--force-color-profile=srgb",
            "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--hide-scrollbars"])
        self.page = self.browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        self.page.on("console", lambda m: self.logs.append(f"[{m.type}] {m.text}"))
        self.page.on("pageerror", lambda e: self.logs.append(f"[pageerror] {e}"))
        self.page.on("requestfailed", lambda r: self.logs.append(f"[requestfailed] {r.url} {r.failure}"))
        extra = (f"&mode={mode}" if mode else "") + (f"&layout={layout}" if layout else "") + (os.environ.get("CAPTURE_QUERY", "") or query)
        self.page.goto(f"http://127.0.0.1:{port}/index.html?capture=1&product={product}&w={w}&h={h}&ss={ss}{extra}")
        try:
            self.report = self.page.evaluate("async () => await window.video.ready", )
        except Exception:
            print("\n".join(self.logs[-40:]), file=sys.stderr)
            self.close(); raise
        self.version = self.browser.version

    def bad_logs(self):
        return [l for l in self.logs if l.startswith(("[error]", "[pageerror]", "[requestfailed]"))]

    def shot(self, path):
        self.page.screenshot(path=str(path), type="png", clip={"x": 0, "y": 0, "width": self.w, "height": self.h})

    def shot_bytes(self):
        return self.page.screenshot(type="png", clip={"x": 0, "y": 0, "width": self.w, "height": self.h})

    def frame(self, i):
        return self.page.evaluate("async (i) => await window.video.renderFrame(i)", i)

    def still(self, spec):
        return self.page.evaluate("async (s) => await window.video.still(s)", spec)

    def close(self):
        try:
            self.browser.close()
        finally:
            self.pw.stop(); self.httpd.shutdown()


def check_png(data, w, h, i):
    """截图必须能完整解码、尺寸正确、不是单色空帧。"""
    from PIL import Image
    im = Image.open(io.BytesIO(data)); im.load()
    if im.size != (w, h): raise RuntimeError(f"帧 {i} 尺寸 {im.size} ≠ {(w, h)}")
    ex = im.convert("RGB").resize((64, 64)).getextrema()
    if all(mx - mn < 2 for mn, mx in ex) and not (i < 2 or i >= NFRAMES - 2):   # 首尾淡入淡出帧允许接近纯色
        raise RuntimeError(f"帧 {i} 为单色空帧")


def parse_size(s):
    w, h = s.lower().split("x"); return int(w), int(h)


def cmd_stills(a):
    w, h = parse_size(a.size)
    spec = json.loads(Path(a.spec).read_text())
    out = Path(a.outdir); out.mkdir(parents=True, exist_ok=True)
    s = Session(a.product, w, h, a.ss, mode="audit")
    try:
        for item in spec:
            s.still(item["state"]); p = out / item["name"]; s.shot(p); print("still", p)
        if a.dump:
            Path(a.dump).write_text(json.dumps(s.page.evaluate(a.dump_js or "() => window.video.report"), ensure_ascii=False, indent=1))
        bad = s.bad_logs()
        if bad: print("PAGE ERRORS:\n" + "\n".join(bad)); sys.exit(2)
    finally:
        s.close()


def cmd_eval(a):
    w, h = parse_size(a.size)
    s = Session(a.product, w, h, 1, mode="audit" if a.audit else None)
    try:
        r = s.page.evaluate(Path(a.js).read_text() if os.path.exists(a.js) else a.js)
        txt = json.dumps(r, ensure_ascii=False, indent=1)
        if a.out: Path(a.out).write_text(txt)
        else: print(txt)
        bad = s.bad_logs()
        if bad: print("PAGE ERRORS:\n" + "\n".join(bad), file=sys.stderr)
    finally:
        s.close()


def cmd_frames(a):
    w, h = parse_size(a.size)
    f0, f1 = [int(x) for x in a.range.split(":")]
    out = Path(a.outdir); out.mkdir(parents=True, exist_ok=True)
    ident = {"product": a.product, "w": w, "h": h, "ss": a.ss, "fps": FPS, "layout": a.layout or "auto", "source": source_hash(a.product)}
    mf = out / "manifest.json"
    man = json.loads(mf.read_text()) if mf.exists() else None
    if man and man.get("ident") != ident:
        print(f"帧缓存身份不匹配，拒绝复用：{mf}\n  已有 {man.get('ident')}\n  当前 {ident}\n请换一个 --outdir（旧帧保留）", file=sys.stderr); sys.exit(3)
    man = man or {"ident": ident, "done": [], "errors": []}
    done = set(man["done"])
    todo = [i for i in range(f0, f1) if not (i in done and (out / f"f_{i:05d}.png").exists())]
    print(f"{a.product} frames {f0}:{f1} todo {len(todo)} pid {os.getpid()}", flush=True)
    if not todo: return
    s = Session(a.product, w, h, a.ss, layout=a.layout)
    man["browser"] = s.version; man["gl"] = s.report.get("gl"); man["pid"] = os.getpid()
    t0 = time.time()
    try:
        for n, i in enumerate(todo):
            path = out / f"f_{i:05d}.png"
            r = s.frame(i)
            if not (r["ready"] and r["frameIndex"] == i and r["width"] == w and r["height"] == h): raise RuntimeError(f"renderFrame 返回异常 {r}")
            data = s.shot_bytes()
            # 先查页面/请求/着色器错误与图像有效性，全部通过才落盘并记入 done；失败帧不标完成
            bad = s.bad_logs()
            if bad: raise RuntimeError(f"帧 {i} 页面错误：" + " | ".join(bad[:5]))
            check_png(data, w, h, i)
            tmp = path.with_suffix(".png.part"); tmp.write_bytes(data); os.replace(tmp, path)
            done.add(i)
            if n % 30 == 29 or n == len(todo) - 1:
                man["done"] = sorted(done); man["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
                mf.write_text(json.dumps(man))
                el = time.time() - t0
                print(f"  {a.product} {n + 1}/{len(todo)} frame {i} shot {r['shotId']} {el / (n + 1):.2f}s/f eta {(len(todo) - n - 1) * el / (n + 1) / 60:.1f}min", flush=True)
    except Exception as e:
        man["errors"].append({"time": time.strftime("%H:%M:%S"), "error": str(e)}); man["done"] = sorted(done); mf.write_text(json.dumps(man)); raise
    finally:
        s.close()


def cmd_verify(a):
    """同一帧在 顺序 / 跳帧 / 倒序 下逐像素一致（同一浏览器、同一配置）。"""
    from PIL import Image, ImageChops
    w, h = parse_size(a.size)
    probes = [int(x) for x in a.frames.split(",")]
    s = Session(a.product, w, h, a.ss)
    res = {"product": a.product, "size": [w, h], "browser": s.version, "gl": s.report.get("gl"), "checks": []}
    try:
        ref = {}
        for i in probes:                     # 直接求值（每帧之前先跳到一个远处的帧，制造“脏”状态）
            s.frame((i + 677) % NFRAMES); s.frame(i); ref[i] = s.shot_bytes()
        seqs = {"sequence_0_900_120_900": [0, 900, 120, 900], "reverse": sorted(probes, reverse=True), "forward": sorted(probes)}
        for name, seq in seqs.items():
            for i in seq:
                s.frame(i); b = s.shot_bytes()
                if i not in ref: s.frame((i + 677) % NFRAMES); s.frame(i); ref[i] = s.shot_bytes(); s.frame(i); b = s.shot_bytes()
                same = b == ref[i]
                diff = 0
                if not same:
                    d = ImageChops.difference(Image.open(io.BytesIO(b)).convert("RGB"), Image.open(io.BytesIO(ref[i])).convert("RGB"))
                    diff = max(mx for _, mx in d.getextrema())
                res["checks"].append({"order": name, "frame": i, "identical": same, "max_abs_diff": diff})
        res["page_errors"] = s.bad_logs()
        res["warnings"] = [l for l in s.logs if l.startswith("[warning]")][:20]
        res["pixel_pass"] = bool(res["checks"]) and all(c["max_abs_diff"] == 0 for c in res["checks"])
        # 页面错误 / 失败请求 / 着色器编译错误（three 经 console.error 报出）必须为空，像素一致才算通过
        res["pass"] = res["pixel_pass"] and not res["page_errors"]
    except Exception as e:
        res["pass"] = False; res["exception"] = str(e); res["page_errors"] = s.bad_logs()
    finally:
        s.close()
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps({"pass": res["pass"], "pixel_pass": res.get("pixel_pass"), "n": len(res["checks"]), "page_errors": res.get("page_errors"), "exception": res.get("exception"), "fail": [c for c in res["checks"] if c["max_abs_diff"]]}, ensure_ascii=False))
    sys.exit(0 if res["pass"] else 4)


def cmd_keys(a):
    """从时间轴直接渲染指定帧（关键帧静帧，与成片同一条路径）。"""
    w, h = parse_size(a.size)
    out = Path(a.outdir); out.mkdir(parents=True, exist_ok=True)
    s = Session(a.product, w, h, a.ss, layout=a.layout)
    try:
        for i in [int(x) for x in a.frames.split(",")]:
            r = s.frame(i); p = out / f"{a.prefix or a.product}_{r['shotId']}_f{i:04d}.png"; s.shot(p); print("key", p)
        bad = s.bad_logs()
        if bad: print("PAGE ERRORS:\n" + "\n".join(bad)); sys.exit(2)
    finally:
        s.close()


def cmd_textinfo(a):
    """每条字幕在其显示区间中点帧的屏幕矩形与颜色（QA 对比度检查用）。"""
    w, h = parse_size(a.size)
    T = json.loads((WEB / "config" / f"timeline_{a.product}.json").read_text())
    s = Session(a.product, w, h, 1, layout=a.layout); out = []
    try:
        seen = set()
        for sh in T["shots"]:
            for t in sh.get("text", []):
                f = sh["start"] + (t["startFrame"] + t["endFrame"]) // 2
                if f in seen: continue
                seen.add(f); s.frame(f)
                for item in s.page.evaluate("() => window.video.textInfo()"): out.append({"frame": f, **item})
        bad = s.bad_logs()
        if bad: print("PAGE ERRORS:\n" + "\n".join(bad)); sys.exit(2)
    finally:
        s.close()
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1)); print("textinfo", a.out, len(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in [("stills", cmd_stills), ("frames", cmd_frames), ("verify", cmd_verify), ("keys", cmd_keys), ("eval", cmd_eval), ("textinfo", cmd_textinfo)]:
        p = sub.add_parser(name); p.set_defaults(fn=fn)
        p.add_argument("--product", required=True, choices=["A", "B", "C"]); p.add_argument("--size", default="1080x1920"); p.add_argument("--ss", type=float, default=2)
        p.add_argument("--layout", default=None)
    sub.choices["stills"].add_argument("--spec", required=True); sub.choices["stills"].add_argument("--outdir", required=True)
    sub.choices["stills"].add_argument("--dump"); sub.choices["stills"].add_argument("--dump-js", dest="dump_js")
    sub.choices["frames"].add_argument("--range", default=f"0:{NFRAMES}"); sub.choices["frames"].add_argument("--outdir", required=True)
    sub.choices["verify"].add_argument("--frames", default="0,89,90,209,210,359,360,1349"); sub.choices["verify"].add_argument("--out", required=True)
    sub.choices["keys"].add_argument("--frames", required=True); sub.choices["keys"].add_argument("--outdir", required=True); sub.choices["keys"].add_argument("--prefix")
    sub.choices["eval"].add_argument("--js", required=True); sub.choices["eval"].add_argument("--out"); sub.choices["eval"].add_argument("--audit", action="store_true")
    sub.choices["textinfo"].add_argument("--out", required=True)
    a = ap.parse_args(); a.fn(a)
