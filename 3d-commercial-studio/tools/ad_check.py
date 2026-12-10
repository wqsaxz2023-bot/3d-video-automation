"""成片（整条广告 MP4）技术检查：
- 闪烁：逐帧平均亮度二阶差、分块运动补偿残差（30px 块 @1/4 分辨率，±2px 匀速搜索），切点 / 叠化窗口排除在外
- 意外闪帧：非转场处相邻帧差 > 4×中位数
- 分镜头色彩：每个镜头的平均亮度、近中性中间调 R/B（色温代理）、灰世界 R/B → 同渲染器镜头之间是否跳色
- 转场图：每个硬切前后逐帧条带 + 轮廓叠加；每个叠化的条带 + 首尾轮廓叠加（红=离场末帧，青=入场首帧，看重影 / 错位）
- 每秒一帧接触表
用法：clip-python tools/ad_check.py <mp4> <输出目录> --cuts 10,16,22 --fades 4,7,12,18,27 [--fadelen 12] [--job data/jobs/<id>.json（标注字幕淡变帧）]
渲染闪烁请对各镜头底片（cache/plates/<key>.mp4，无字幕叠加层）单独跑本工具（不给 --cuts/--fades）。
"""
import sys, os, json, subprocess, glob
import numpy as np
from PIL import Image, ImageDraw

mp4, out = sys.argv[1], sys.argv[2]
arg = lambda k, d: sys.argv[sys.argv.index("--" + k) + 1] if "--" + k in sys.argv else d
cuts = [float(x) for x in arg("cuts", "").split(",") if x]
fades = [float(x) for x in arg("fades", "").split(",") if x]
flen = int(arg("fadelen", "12"))
os.makedirs(out, exist_ok=True)
cdir = glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "node_modules", "@remotion", "compositor-darwin-arm64"))[0]
env = {**os.environ, "DYLD_LIBRARY_PATH": cdir}
st = json.loads(subprocess.run([os.path.join(cdir, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", mp4], env=env, capture_output=True, text=True).stdout)["streams"][0]
W, H = st["width"], st["height"]; num, den = map(int, st["r_frame_rate"].split("/")); fps = num / den
w, h = W // 4, H // 4
raw = subprocess.run([os.path.join(cdir, "ffmpeg"), "-v", "error", "-i", mp4, "-vf", f"scale={w}:{h}:flags=area", "-f", "image2pipe", "-c:v", "rawvideo", "-pix_fmt", "rgb24", "-"], env=env, capture_output=True).stdout
F = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3); n = len(F)
assert n > 10, "解码失败"
G = (F.astype(np.float32) @ np.array([0.2126, 0.7152, 0.0722], np.float32))

cutF = [int(round(t * fps)) for t in cuts]; fadeF = [int(round(t * fps)) for t in fades]
excl = set()
for f in cutF: excl.update(range(f - 1, f + 2))
for f in fadeF: excl.update(range(f - 1, f + flen + 2))
# --job <任务 JSON>：字幕淡入淡出（各 0.3 s）是叠加层变化，不是渲染闪烁 → 这些帧另行标注、不计入“干净”统计
capWin = set()
if arg("job", ""):
    proj = json.load(open(arg("job", "")))["project"]
    for tr in proj["tracks"]:
        if tr["type"] != "caption": continue
        for c in tr["clips"]:
            for a, b in ((c["start"], c["start"] + 0.3), (c["end"] - 0.3, c["end"])):
                capWin.update(range(int(a * fps) - 1, int(np.ceil(b * fps)) + 2))
bounds = sorted([0] + cutF + fadeF + [n])
shot_of = np.zeros(n, int)
for i in range(len(bounds) - 1): shot_of[bounds[i]:bounds[i + 1]] = i + 1

# 1. 平均亮度二阶差
m = G.mean(axis=(1, 2))
d2 = {k: abs(m[k] - (m[k - 1] + m[k + 1]) / 2) for k in range(1, n - 1) if k not in excl}
flick = sorted([(round(float(v), 3), k, "字幕淡变" if k in capWin else "") for k, v in d2.items() if v > 0.5], reverse=True)
d2clean = [v for k, v in d2.items() if k not in capWin]
# 2. 意外闪帧
dp = np.abs(np.diff(G, axis=0)).mean(axis=(1, 2)); med = float(np.median(dp))
spikes = [(int(k + 1), "字幕淡变" if (k + 1) in capWin else "") for k, v in enumerate(dp) if v > 4 * med and (k + 1) not in excl]
# 3. 分块运动补偿残差
T, R = 30, 2; ty, tx = h // T, w // T
res = np.full((n, ty, tx), np.nan, np.float32)
for k in range(1, n - 1):
    if k in excl: continue
    a, p, q = G[k], G[k - 1], G[k + 1]
    best = np.full((ty, tx), 1e9, np.float32)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            pp = np.roll(np.roll(p, dy, 0), dx, 1); qq = np.roll(np.roll(q, -dy, 0), -dx, 1)
            e = np.abs(a - (pp + qq) / 2)[R:ty * T - R, R:tx * T - R]
            e = np.pad(e, R, mode="edge")[: ty * T, : tx * T].reshape(ty, T, tx, T).mean(axis=(1, 3))
            best = np.minimum(best, e)
    res[k] = best
flat = res.reshape(n, -1); valid = ~np.isnan(flat[:, 0])
cleanRows = np.array([valid[k] and k not in capWin for k in range(n)])
mx = np.nanmax(res, axis=0)
order = np.argsort(-mx.reshape(-1))[:10]
worst = [{"tile": [int(i // tx), int(i % tx)], "maxResidual": round(float(np.nanmax(flat[:, i])), 3), "atFrame": int(np.nanargmax(flat[:, i])), "atSec": round(float(np.nanargmax(flat[:, i])) / fps, 2),
          "shot": int(shot_of[int(np.nanargmax(flat[:, i]))]), "median": round(float(np.nanmedian(flat[:, i])), 3)} for i in order]
hm = (np.clip(mx / max(1e-3, float(np.nanmax(mx))), 0, 1) * 255).astype(np.uint8)
Image.fromarray(hm).resize((tx * 30, ty * 30), Image.NEAREST).save(os.path.join(out, "分块残差热力图_全片.png"))
# 4. 分镜头色彩
X = F.astype(np.float32) / 255
shots = []
for s in range(1, len(bounds)):
    idx = [k for k in range(bounds[s - 1], bounds[s]) if k not in excl]
    if not idx: continue
    x = X[idx]; Y = 0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]
    mxc, mnc = x.max(-1), x.min(-1); neu = (Y > 0.15) & (Y < 0.85) & ((mxc - mnc) < 0.25 * np.maximum(mxc, 1e-3))
    shots.append({"shot": s, "from_s": round(bounds[s - 1] / fps, 2), "to_s": round(bounds[s] / fps, 2), "Y": round(float(Y.mean()) * 255, 1),
                  "RB_neutral": round(float(x[..., 0][neu].mean() / max(1e-4, x[..., 2][neu].mean())), 4) if neu.sum() > 500 else None,
                  "RB_grayworld": round(float(x[..., 0].mean() / max(1e-4, x[..., 2].mean())), 4), "clipHi%": round(float((mxc > 0.985).mean()) * 100, 3),
                  "tileResidual_p99": round(float(np.nanpercentile(flat[[k for k in idx if valid[k]]], 99)), 3) if any(valid[k] for k in idx) else None})


def edges(img):
    g = img.astype(np.float32).mean(-1)
    e = np.hypot(np.abs(np.diff(g, axis=1, prepend=g[:, :1])), np.abs(np.diff(g, axis=0, prepend=g[:1])))
    return e > np.percentile(e, 92)


def overlay(a, b):
    ea, eb = edges(a), edges(b); ov = np.zeros_like(a); ov[ea] = (255, 70, 70); ov[eb] = (60, 230, 255); ov[ea & eb] = (255, 255, 255); return ov


def strip(frames, labels, path):
    tw, th = w, h
    im = Image.new("RGB", (len(frames) * (tw + 4), th + 22), "white"); d = ImageDraw.Draw(im)
    for i, (f, t) in enumerate(zip(frames, labels)): im.paste(Image.fromarray(f), (i * (tw + 4), 22)); d.text((i * (tw + 4) + 4, 5), t, fill="black")
    im.save(path, quality=90)


td = os.path.join(out, "转场"); os.makedirs(td, exist_ok=True)
for t, f in zip(cuts, cutF):
    idx = list(range(f - 2, f + 2))
    strip([F[i] for i in idx] + [overlay(F[f - 1], F[f])], [f"f{i} {i / fps:.2f}s" for i in idx] + ["red=out cyan=in"], os.path.join(td, f"硬切_{t:05.2f}s.jpg"))
for t, f in zip(fades, fadeF):
    idx = [f - 1, f + 2, f + 5, f + 8, f + 11, f + flen]
    strip([F[i] for i in idx] + [overlay(F[f - 1], F[f + flen])], [f"f{i} {i / fps:.2f}s" for i in idx] + ["red=out end cyan=in start"], os.path.join(td, f"叠化_{t:05.2f}s.jpg"))
# 5. 接触表（每秒 1 帧）
sel = list(range(0, n, int(round(fps)))); cols = 10
sheet = Image.new("RGB", (cols * w, ((len(sel) + cols - 1) // cols) * (h + 16)), "white"); d = ImageDraw.Draw(sheet)
for i, k in enumerate(sel):
    x0, y0 = (i % cols) * w, (i // cols) * (h + 16); sheet.paste(Image.fromarray(F[k]), (x0, y0 + 16)); d.text((x0 + 3, y0 + 2), f"{k / fps:.0f}s", fill="black")
sheet.save(os.path.join(out, "接触表_每秒.jpg"), quality=85)
rep = {"file": mp4, "frames": n, "fps": fps, "size": [W, H], "cuts_s": cuts, "fades_s": fades, "fadeFrames": flen, "excludedFrames": len(excl),
       "captionWindowFrames": len(capWin),
       "meanLuma2ndDiff_max": round(float(max(d2.values())), 3), "meanLuma2ndDiff_max_excl_captions": round(float(max(d2clean)), 3) if d2clean else None,
       "flickerFrames(>0.5)": flick[:20],
       "diffPrev_median": round(med, 3), "unexpectedSpikeFrames": spikes,
       "tileResidual": {"p50": round(float(np.nanpercentile(flat[valid], 50)), 3), "p99": round(float(np.nanpercentile(flat[valid], 99)), 3), "max": round(float(np.nanmax(flat[valid])), 3)},
       "tileResidual_excl_captions": {"p50": round(float(np.nanpercentile(flat[cleanRows], 50)), 3), "p99": round(float(np.nanpercentile(flat[cleanRows], 99)), 3), "max": round(float(np.nanmax(flat[cleanRows])), 3)} if cleanRows.any() else None,
       "worstTiles": worst, "shots": shots,
       "note": "残差单位为灰阶（0–255，1/4 分辨率）。转场窗口（切点 ±1 帧、叠化全程 ±1 帧）不计入闪烁统计。数值只是技术检查，视觉验收以人工为准。"}
json.dump(rep, open(os.path.join(out, "成片检查.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in rep.items() if k not in ("worstTiles",)}, ensure_ascii=False, indent=1))
print("worst:", json.dumps(worst[:5], ensure_ascii=False))
