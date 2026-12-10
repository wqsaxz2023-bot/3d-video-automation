#!/usr/bin/env python3
"""商业短视频：按镜头逐帧渲染 3D 画面（无损 PNG）+ 导出标注锚点屏幕坐标，再编码为 Remotion 用的镜头素材。

  capture_commercial.py frames --aspect v916 [--shots S03,S07] [--scale 1]
      → build/frames/commercial_<aspect>/<S>/f_00000.png（镜头内局部帧号）
      → build/commercial/anchors_<aspect>.json（逐帧锚点坐标，像素，按输出分辨率）
  capture_commercial.py stills --aspect v916 --spec '[["S03", 2.5], ...]' --outdir build/commercial/stills
  capture_commercial.py encode --aspect v916 --dest <Remotion public/clips/v916>
  4K：frames/encode 加 --scale 2 --tag 4k（版面尺寸不变、设备像素比 2 → 2160×3840 / 3840×2160；
       帧写入 commercial_<aspect>_4k/，不重写锚点文件——锚点按 1080P 版面像素，Remotion 4K 合成按比例放大）
      → <S>.mp4：H.264 CRF 10、yuv420p、BT.709、GOP 15（中间素材，供 Remotion 精确取帧）

时间轴来自 make_storyboard_commercial.py 生成的 shots_manifest.json；3D 引擎与审核预览完全相同（web/index.html?board=...）。
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import serve, open_page, sync_playwright  # noqa: E402  复用既有渲染入口

ROOT = Path(__file__).resolve().parents[1]
MAN = json.loads((ROOT / "build/commercial/shots_manifest.json").read_text())
FF = "$HOME/Documents/Codex/抖音工作流/bin/ffmpeg"

PROJECT_JS = """async (anchors) => {
  const THREE = await import('/vendor/three/three.module.js');
  const D = window.DEMO, P = D.product, cam = D.camera, r = D.renderer.domElement.getBoundingClientRect();
  const out = {};
  for (const a of anchors) {
    let v;
    if (typeof a.at === 'string') v = new THREE.Box3().setFromObject(P.parts.get(+a.at.slice(5))).getCenter(new THREE.Vector3());
    else v = P.root.localToWorld(new THREE.Vector3(...a.at));
    const p = v.clone().project(cam);
    out[a.id] = [+((p.x * 0.5 + 0.5) * r.width).toFixed(1), +((-p.y * 0.5 + 0.5) * r.height).toFixed(1), p.z > 1 ? 1 : 0];
  }
  return out;
}"""


def shots_sel(arg):
    rows = MAN["shots"]
    if not arg:
        return rows
    want = set(arg.split(","))
    return [r for r in rows if r["id"] in want]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["frames", "stills", "encode"])
    ap.add_argument("--aspect", required=True, choices=["v916", "h169"])
    ap.add_argument("--shots", default="")
    ap.add_argument("--scale", type=float, default=1)
    ap.add_argument("--spec", default="[]")
    ap.add_argument("--outdir", default="")
    ap.add_argument("--dest", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--crf", default="10")
    a = ap.parse_args()
    w, h = MAN["sizes"][a.aspect]
    fps = MAN["fps"]
    fdir = f"commercial_{a.aspect}" + (f"_{a.tag}" if a.tag else "")
    if a.mode == "encode":
        dest = Path(a.dest); dest.mkdir(parents=True, exist_ok=True)
        for r in shots_sel(a.shots):
            src = ROOT / f"build/frames/{fdir}/{r['id']}"
            n = len(list(src.glob("f_*.png")))
            assert n == r["clip_frames"], (r["id"], n, r["clip_frames"])
            out = dest / f"{r['id']}.mp4"
            subprocess.run([FF, "-v", "error", "-y", "-framerate", str(fps), "-i", str(src / "f_%05d.png"),
                            "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
                            "-c:v", "libx264", "-preset", "slow" if not a.tag else "medium", "-crf", a.crf, "-g", "15", "-bf", "0", "-profile:v", "high",
                            "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                            "-movflags", "+faststart", "-r", str(fps), str(out)], check=True)
            print("编码", out, n, "帧")
        return
    httpd, port = serve()
    extra = f"&variant=vertical&board={MAN['boards'][a.aspect]}"
    with sync_playwright() as pw:
        browser, page, logs = open_page(pw, port, w, h, extra, a.scale)
        board = page.evaluate("window.DEMO.board")
        anchors = board.get("exportAnchors", [])
        t_start = time.time()
        if a.mode == "stills":
            od = Path(a.outdir); od.mkdir(parents=True, exist_ok=True)
            for sid, local in json.loads(a.spec):
                r = next(x for x in MAN["shots"] if x["id"] == sid)
                t = r["board_start"] + local
                page.evaluate("([t]) => window.DEMO.seek(t, {review: 'normal', labels: false})", [t])
                f = od / f"{a.aspect}_{sid}_{local:.2f}.png"
                page.locator("#stage").screenshot(path=str(f), type="png")
                print("静帧", f)
        else:
            ap_path = ROOT / f"build/commercial/anchors_{a.aspect}.json"
            store = json.loads(ap_path.read_text()) if ap_path.exists() else {}
            store["_size"] = [w, h]; store["_fps"] = fps
            for r in shots_sel(a.shots):
                od = ROOT / f"build/frames/{fdir}/{r['id']}"; od.mkdir(parents=True, exist_ok=True)
                active = [x for x in anchors if x["t1"] > r["board_start"] and x["t0"] < r["board_end"]]
                track = {"anchors": {x["id"]: {"text": x["text"], "f0": round((x["t0"] - r["board_start"]) * fps), "f1": round((x["t1"] - r["board_start"]) * fps)} for x in active}, "frames": []}
                for i in range(r["clip_frames"]):
                    t = r["board_start"] + i / fps
                    page.evaluate("([t]) => window.DEMO.seek(t, {review: 'normal', labels: false})", [t])
                    f = od / f"f_{i:05d}.png"
                    page.locator("#stage").screenshot(path=str(f), type="png")
                    if active and not a.tag:
                        track["frames"].append(page.evaluate(PROJECT_JS, active))
                store[r["id"]] = track
                print(f"  {r['id']} {r['clip_frames']} 帧  累计 {time.time() - t_start:.0f}s", flush=True)
            if not a.tag:
                ap_path.write_text(json.dumps(store, ensure_ascii=False))
        errs = [l for l in logs if "error" in l.lower()]
        if errs:
            print("浏览器错误：\n" + "\n".join(errs[:20]))
        print(f"耗时 {time.time() - t_start:.1f}s")
        browser.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
