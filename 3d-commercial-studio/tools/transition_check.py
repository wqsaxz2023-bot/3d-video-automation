"""跨渲染器镜头衔接检查（Cycles ↔ Three.js）：
- 逐帧：亮度均值 / 分位、削顶与死黑占比、色温代理（近中性中间调的 R/B 比与灰世界 R/B）、相邻帧差
- 衔接点前后 3 帧对比 vs 镜头内部逐帧变化（跳变要和镜头内的正常变化比，不能只看墙面 RGB）
- 意外闪帧：非衔接点处相邻帧差 > 4×中位数
- 图：衔接点附近逐帧条带（标帧号）；叠化时离场末帧（红）与入场首帧（青）轮廓叠加，看重影 / 产品大小与位置错位
用法：clip-python tools/transition_check.py <mp4> <输出目录> --at <衔接点秒，相对片段起点> --kind cut|fade [--len 12]
"""
import sys, os, json, subprocess, glob
import numpy as np
from PIL import Image, ImageDraw

mp4, out = sys.argv[1], sys.argv[2]
arg = lambda k, d: sys.argv[sys.argv.index("--" + k) + 1] if "--" + k in sys.argv else d
at, kind, flen = float(arg("at", "1.0")), arg("kind", "cut"), int(arg("len", "12"))
os.makedirs(out, exist_ok=True)
cdir = glob.glob(os.path.join(os.path.dirname(__file__), "..", "node_modules", "@remotion", "compositor-darwin-arm64"))[0]
FF, env = os.path.join(cdir, "ffmpeg"), {**os.environ, "DYLD_LIBRARY_PATH": cdir}
probe = subprocess.run([os.path.join(cdir, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", mp4], env=env, capture_output=True, text=True)
st = json.loads(probe.stdout)["streams"][0]; W, H = st["width"], st["height"]; num, den = map(int, st["r_frame_rate"].split("/")); fps = num / den
w, h = W // 2, H // 2
raw = subprocess.run([FF, "-v", "error", "-i", mp4, "-vf", f"scale={w}:{h}:flags=area", "-f", "image2pipe", "-c:v", "rawvideo", "-pix_fmt", "rgb24", "-"], env=env, capture_output=True).stdout
F = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
assert len(F) > 3, "解码失败：" + mp4
n = len(F); cutF = int(round(at * fps))
rows = []
for i in range(n):
    x = F[i].astype(np.float32) / 255
    Y = 0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]
    mx, mn = x.max(-1), x.min(-1)
    neu = (Y > 0.15) & (Y < 0.85) & ((mx - mn) < 0.25 * np.maximum(mx, 1e-3))
    rb_neu = float(x[..., 0][neu].mean() / max(1e-4, x[..., 2][neu].mean())) if neu.sum() > 500 else None
    rows.append({"f": i, "t": round(i / fps, 3), "Y": round(float(Y.mean()) * 255, 2), "Yp2": round(float(np.percentile(Y, 2)) * 255, 1), "Yp98": round(float(np.percentile(Y, 98)) * 255, 1),
                 "clipHi%": round(float((mx > 0.985).mean()) * 100, 3), "crushLo%": round(float((mx < 0.012).mean()) * 100, 3),
                 "RB_neutral": None if rb_neu is None else round(rb_neu, 4), "RB_grayworld": round(float(x[..., 0].mean() / max(1e-4, x[..., 2].mean())), 4),
                 "diffPrev": None if i == 0 else round(float(np.abs(F[i].astype(np.int16) - F[i - 1]).mean()), 3)})
d = np.array([r["diffPrev"] for r in rows[1:]], float); med = float(np.median(d))
expected = set(range(cutF, cutF + (flen + 1 if kind == "fade" else 1)))
spikes = [r["f"] for r in rows[1:] if r["diffPrev"] > 4 * med and r["f"] not in expected]


def side(a, b):
    sel = rows[a:b]
    g = lambda k: [r[k] for r in sel if r[k] is not None]
    return {k: round(float(np.mean(g(k))), 4) for k in ("Y", "Yp98", "clipHi%", "RB_neutral", "RB_grayworld") if g(k)}


pre_end = cutF if kind == "cut" else cutF
post_start = cutF if kind == "cut" else cutF + flen
pre, post = side(max(0, pre_end - 3), pre_end), side(post_start, min(n, post_start + 3))
within = [abs(rows[i]["Y"] - rows[i - 1]["Y"]) for i in range(1, n) if i not in expected]
rep = {"file": mp4, "frames": n, "fps": fps, "kind": kind, "at_s": at, "cutFrame": cutF, "fadeFrames": flen if kind == "fade" else 0,
       "pre3": pre, "post3": post,
       "jump": {"Y": round(post["Y"] - pre["Y"], 2), "Y_%": round((post["Y"] / pre["Y"] - 1) * 100, 1),
                "RB_neutral_%": round((post["RB_neutral"] / pre["RB_neutral"] - 1) * 100, 1) if "RB_neutral" in pre and "RB_neutral" in post else None,
                "RB_grayworld_%": round((post["RB_grayworld"] / pre["RB_grayworld"] - 1) * 100, 1)},
       "withinShot_Ystep_max": round(max(within), 2) if within else None, "diffPrev_median": round(med, 3),
       "unexpectedSpikeFrames(diff>4x median)": spikes,
       "note": "RB_neutral = 近中性中间调像素的 R/B 均值比（色温代理，越大越暖）；跳变是入场前 3 帧均值相对离场末 3 帧。不同镜头内容不同，数值跳变需结合条带目检判断是否属于内容差异。",
       "perFrame": rows}
json.dump(rep, open(os.path.join(out, "衔接检查.json"), "w"), ensure_ascii=False, indent=1)
# 条带：衔接点附近
lo, hi = (cutF - 3, cutF + 3) if kind == "cut" else (cutF - 2, cutF + flen + 2)
idx = [i for i in range(max(0, lo), min(n, hi + 1))]
if kind == "fade" and len(idx) > 9: idx = idx[::2]
tw, th = w // 2, h // 2
strip = Image.new("RGB", (len(idx) * (tw + 6), th + 34), "white")
dr = ImageDraw.Draw(strip)
for k, i in enumerate(idx):
    strip.paste(Image.fromarray(F[i]).resize((tw, th)), (k * (tw + 6), 34))
    dr.text((k * (tw + 6) + 6, 8), f"f{i} {i / fps:.2f}s" + (" <cut" if i == cutF and kind == "cut" else ""), fill="black")
strip.save(os.path.join(out, "衔接点逐帧条带.jpg"), quality=90)


def edges(img):
    g = img.astype(np.float32).mean(-1)
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1])); gy = np.abs(np.diff(g, axis=0, prepend=g[:1]))
    e = np.hypot(gx, gy); return e > np.percentile(e, 93)


if kind == "fade":
    a, b = F[cutF - 1], F[min(n - 1, cutF + flen)]
    ea, eb = edges(a), edges(b)
    ov = np.zeros((h, w, 3), np.uint8); ov[ea] = (255, 70, 70); ov[eb] = (60, 230, 255); ov[ea & eb] = (255, 255, 255)
    mid = F[cutF + flen // 2]
    Image.fromarray(np.concatenate([a, mid, b, ov], 1)).save(os.path.join(out, "叠化_离场末帧_叠化中帧_入场首帧_轮廓叠加.jpg"), quality=90)
else:
    a, b = F[cutF - 1], F[cutF]
    ea, eb = edges(a), edges(b)
    ov = np.zeros((h, w, 3), np.uint8); ov[ea] = (255, 70, 70); ov[eb] = (60, 230, 255); ov[ea & eb] = (255, 255, 255)
    Image.fromarray(np.concatenate([a, b, ov], 1)).save(os.path.join(out, "切点_前帧_后帧_轮廓叠加.jpg"), quality=90)
# 曲线：亮度与色温代理
cw, ch = 900, 300
cv = Image.new("RGB", (cw, ch), "white"); dc = ImageDraw.Draw(cv)
ys = [r["Y"] for r in rows]; rb = [r["RB_neutral"] or r["RB_grayworld"] for r in rows]
def plot(vals, col, lo_, hi_):
    pts = [(int(20 + i * (cw - 40) / max(1, n - 1)), int(ch - 20 - (v - lo_) / max(1e-6, hi_ - lo_) * (ch - 40))) for i, v in enumerate(vals)]
    dc.line(pts, fill=col, width=2)
plot(ys, (30, 30, 30), min(ys) - 2, max(ys) + 2); plot(rb, (220, 110, 20), min(rb) - 0.02, max(rb) + 0.02)
xc = int(20 + cutF * (cw - 40) / max(1, n - 1)); dc.line([(xc, 10), (xc, ch - 10)], fill=(40, 120, 255), width=1)
dc.text((24, 6), "black=mean luma  orange=R/B warmth proxy  blue=transition", fill="black")
cv.save(os.path.join(out, "亮度与色温曲线.png"))
print(json.dumps({k: v for k, v in rep.items() if k != "perFrame"}, ensure_ascii=False, indent=1))
