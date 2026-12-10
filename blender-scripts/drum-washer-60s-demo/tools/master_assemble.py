#!/usr/bin/env python3
"""拼接 60 秒母版：按 config/master_60s.json 的段落顺序取各镜头帧（缩放到输出尺寸、交叉淡化）→ 原始帧流送入 FFmpeg，
叠加字卡 / 接口标注 / 片尾文字（ASS，兰亭黑）与代码合成的音乐音效（tools/master_audio.py），响度 -16 LUFS。
用法: python tools/master_assemble.py [--config config/master_60s.json] [--out renders/preview/xxx.mp4] [--size 540x960] [--fps 30]
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools")); import master_audio
FF = "$HOME/Documents/Codex/抖音工作流/bin/ffmpeg"
ap = argparse.ArgumentParser(); ap.add_argument("--config", default=str(ROOT / "config/master_60s.json")); ap.add_argument("--out", default="")
ap.add_argument("--size", default=""); ap.add_argument("--fps", type=int, default=0); ap.add_argument("--work", default=str(ROOT / "build/master")); ap.add_argument("--reuse-audio", action="store_true"); ap.add_argument("--sharpen", action="store_true")
a = ap.parse_args()
C = json.load(open(a.config)); W, H = map(int, a.size.split("x")) if a.size else C["size"]; FPS = a.fps or C["fps"]
work = Path(a.work); work.mkdir(parents=True, exist_ok=True)
out = Path(a.out) if a.out else ROOT / "renders/preview/0.7kg波轮_60秒功能演示_预览.mp4"

# ---------------- 时间线 ----------------
segs = C["segments"]; t = 0.0; TL = {}
for i, s in enumerate(segs):
    if i: t -= s.get("xf", 0.0)
    s["start"] = t; TL[s["id"]] = t; t += s["dur"]
total = C.get("total", t)
if segs[-1].get("hold") == "fill": segs[-1]["hold_dur"] = max(0.0, total - t)
else: total = t + segs[-1].get("hold", 0.0); segs[-1]["hold_dur"] = segs[-1].get("hold", 0.0)
(work / "timeline.json").write_text(json.dumps({"total": total, "segments": [{"id": s["id"], "name": s.get("name", ""), "start": round(s["start"], 3), "dur": s["dur"]} for s in segs]}, ensure_ascii=False, indent=1))
print(f"时间线 {len(segs)} 段，总长 {total:.2f}s", flush=True)
for s in segs: print(f"  {s['start']:6.2f}s  {s['id']:12s} {s['dur']:.2f}s  {s.get('name', '')}")

# ---------------- 声音 ----------------
wav = work / "audio.wav"
if not (a.reuse_audio and wav.exists()): master_audio.build(TL, C, wav, total)
print("声音", wav, flush=True)

# ---------------- 字幕（字卡 / 标注 / 片尾）----------------
def ts(x): x = max(0.0, x); return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
fs, fs2, fl = round(W * 0.085), round(W * 0.042), round(W * 0.040)
L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
     "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
     f"Style: T,Lantinghei SC,{fs},&H00FFFFFF,&H00FFFFFF,&H90000000,&H80000000,1,0,0,0,100,100,2,0,1,{max(1.5, fs / 22):.1f},{max(1, fs // 30)},5,20,20,0,1",
     f"Style: S,Lantinghei SC,{fs2},&H00FFE7B3,&H00FFFFFF,&H90000000,&H80000000,0,0,0,0,100,100,1,0,1,{max(1.2, fs2 / 14):.1f},1,5,20,20,0,1",
     f"Style: TA,Lantinghei SC,{round(fs * 1.12)},&H00FFD933,&H00FFFFFF,&H90000000,&H80000000,1,0,0,0,100,100,2,0,1,{max(1.5, fs / 20):.1f},{max(1, fs // 28)},5,20,20,0,1",
     f"Style: SA,Lantinghei SC,{round(fs2 * 1.35)},&H00FFFFFF,&H00FFFFFF,&H90000000,&H80000000,1,0,0,0,100,100,1,0,1,{max(1.4, fs2 / 12):.1f},1,5,20,20,0,1",
     f"Style: L,Lantinghei SC,{fl},&H00FFFFFF,&H00FFFFFF,&H96000000,&H00000000,0,0,0,0,100,100,1,0,1,{max(1, fl // 14)},0,5,10,10,0,1",
     f"Style: D,Lantinghei SC,{fl},&H00FFE7B3,&H00FFE7B3,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
     f"Style: DK,Lantinghei SC,{fl},&H30302A26,&H30302A26,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
     f"Style: LB,Lantinghei SC,{round(W * 0.042)},&H00FFFFFF,&H00FFFFFF,&H7A1E1A16,&H7A1E1A16,1,0,0,0,100,100,1,0,3,{max(2, round(W * 0.012))},0,5,10,10,0,1",
     f"Style: E,Lantinghei SC,{round(W * 0.15)},&H00FFFFFF,&H00FFFFFF,&H80000000,&H00000000,1,0,0,0,100,100,2,0,1,0,{max(1, W // 300)},5,40,40,0,1",
     f"Style: ES,Lantinghei SC,{round(W * 0.036)},&H00E6E6E6,&H00FFFFFF,&H80000000,&H00000000,0,0,0,0,100,100,1,0,1,0,1,5,40,40,0,1",
     "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
ty = round(H * 0.14); CARD_SPANS = []
for k in C.get("cards", []):
    t0 = TL[k["seg"]] + k["t0"]; t1 = TL[k.get("seg1", k["seg"])] + k["t1"]
    st_t, st_s = ("TA", "SA") if k.get("accent") else ("T", "S")   # accent：重点提示（5ml 用量），青色大字，与量杯 5ml 刻度同色
    L.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},{st_t},,0,0,0,,{{\\an5\\pos({W // 2},{ty})\\fad(200,200)}}{k['title']}")
    if k.get("sub"): L.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},{st_s},,0,0,0,,{{\\an5\\pos({W // 2},{ty + round(fs * (1.2 if k.get('accent') else 1.05))})\\fad(250,200)}}{k['sub']}")
    CARD_SPANS.append((t0, t1))
for g in C.get("labels", []):   # 标注：锚点小圆点 + 细引线 + 文字（逐个淡入）
    P = json.load(open(ROOT / g["file"]))[g["group"]]
    for j, it in enumerate(g["items"]):
        if it["key"] not in P: continue
        if isinstance(P[it["key"]], dict):   # 带时间与起止位置的标注（跟随镜头推近移动，随对象消散淡出）
            q = P[it["key"]]; t0 = TL[g["seg"]] + q["t0"]; t1 = TL[g["seg"]] + q["t1"]; r = max(2, W // 160)
            (x0, y0), (x1, y1) = q["a"], q["b"]; a0, b0, a1, b1 = x0 * W, y0 * H, x1 * W, y1 * H
            vx, vy = it.get("dx", 0) * W, it.get("dy", 0) * H; n_ = max(1e-6, (vx * vx + vy * vy) ** 0.5); px, py = -vy / n_ * 0.9, vx / n_ * 0.9
            mv = lambda ox, oy: f"\\move({a0 + ox:.0f},{b0 + oy:.0f},{a1 + ox:.0f},{b1 + oy:.0f})"
            light = g.get("theme") == "light"   # 浅色背景（微距面料）：深色引线 + 半透明深色底框文字
            dst, lst = ("DK", "LB") if light else ("D", "L"); lw_ = 1.4 * W / 540 if light else 0.9
            px, py = px / 0.9 * lw_, py / 0.9 * lw_
            L.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},{dst},,0,0,0,,{{\\an7{mv(-r, -r)}\\fad(200,300)\\p1}}m 0 {r} b 0 0 {2 * r} 0 {2 * r} {r} b {2 * r} {2 * r} 0 {2 * r} 0 {r}{{\\p0}}")
            L.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},{dst},,0,0,0,,{{\\an7{mv(0, 0)}\\fad(200,300)\\p1}}m {px:.1f} {py:.1f} l {vx + px:.1f} {vy + py:.1f} {vx - px:.1f} {vy - py:.1f} {-px:.1f} {-py:.1f}{{\\p0}}")
            al = {"left": 4, "right": 6}.get(it.get("align", "center"), 2); pad = (W * 0.02 if light else 8); off = {4: (pad, 0), 6: (-pad, 0), 2: (0, -6)}[al]
            L.append(f"Dialogue: 2,{ts(t0)},{ts(t1)},{lst},,0,0,0,,{{\\an{al}{mv(vx + off[0], vy + off[1])}\\fad(200,300)}}{it['text']}")
            continue
        x, y = P[it["key"]]; ax_, ay_ = x * W, y * H; lx, ly = (x + it.get("dx", 0)) * W, (y + it.get("dy", 0)) * H
        t0 = TL[g["seg"]] + g["t0"] + 0.15 * j; t1 = TL[g["seg"]] + g["t1"]
        r = max(2, W // 160)
        L.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},D,,0,0,0,,{{\\an7\\pos({ax_ - r:.0f},{ay_ - r:.0f})\\fad(150,150)\\p1}}m 0 {r} b 0 0 {2 * r} 0 {2 * r} {r} b {2 * r} {2 * r} 0 {2 * r} 0 {r}{{\\p0}}")
        vx, vy = lx - ax_, ly - ay_; n_ = max(1e-6, (vx * vx + vy * vy) ** 0.5); px, py = -vy / n_ * 0.8, vx / n_ * 0.8   # 引线（细四边形）
        L.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},D,,0,0,0,,{{\\an7\\pos(0,0)\\fad(150,150)\\p1}}m {ax_ + px:.1f} {ay_ + py:.1f} l {lx + px:.1f} {ly + py:.1f} {lx - px:.1f} {ly - py:.1f} {ax_ - px:.1f} {ay_ - py:.1f}{{\\p0}}")
        al = {"left": 4, "right": 6}.get(it.get("align", "center"), 2)
        off = {4: (6, 0), 6: (-6, 0), 2: (0, -4)}[al]
        L.append(f"Dialogue: 2,{ts(t0)},{ts(t1)},L,,0,0,0,,{{\\an{al}\\pos({lx + off[0]:.0f},{ly + off[1]:.0f})\\fad(150,150)}}{it['text']}")
ET = C.get("end_title")
if ET:
    e0 = TL[ET["seg"]] + ET["t0"]
    L.append(f"Dialogue: 1,{ts(e0)},{ts(total)},E,,0,0,0,,{{\\an5\\pos({W // 2},{round(H * 0.19)})\\fad(500,0)}}{ET['title']}")
    L.append(f"Dialogue: 1,{ts(e0 + 0.15)},{ts(total)},ES,,0,0,0,,{{\\an5\\pos({W // 2},{round(H * 0.19 + W * 0.15)})\\fad(600,0)}}{ET['sub']}")
ass = work / f"subs_{W}x{H}.ass"; ass.write_text("\n".join(L) + "\n", encoding="utf-8")

# ---------------- 画面：逐帧取源 → 缩放 → 交叉淡化 → 送入 FFmpeg ----------------
_cache = {}
def src_frame(s, tr):
    d = ROOT / s["src"]; f = int(round((s["in"] + min(tr, s["dur"] - 1e-6)) * s["src_fps"])) + 1
    for k in range(6):   # 源帧缺失时向前找最近一帧
        p = d / f"f_{f - k:04d}.png"
        if p.exists(): break
    else: raise FileNotFoundError(f"{s['id']} 缺帧 {d}/f_{f:04d}.png")
    if p in _cache: return _cache[p]
    im = Image.open(p).convert("RGB")
    if im.size != (W, H):
        fx_, fy_ = im.size[0] / W, im.size[1] / H
        im = im.reduce(int(fx_)) if fx_ == fy_ and fx_.is_integer() and fx_ > 1 else im.resize((W, H), Image.LANCZOS)
        if im.size != (W, H): im = im.resize((W, H), Image.LANCZOS)
    arr = np.asarray(im, np.uint8); _cache.clear(); _cache[p] = arr; return arr
NF = int(round(total * FPS))
yy = np.arange(H) / H; GRAD = 1 - np.clip(yy / 0.30, 0, 1) ** 1.6; GRAD = GRAD * GRAD * (3 - 2 * GRAD); ROWS = int(H * 0.31)
cmd = [FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav),
       "-vf", ("unsharp=5:5:0.45:5:5:0," if a.sharpen else "") + f"ass={ass}:fontsdir={ROOT / 'assets/fonts'}", "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "48000",
       "-c:v", "libx264", "-preset", "medium", "-crf", "18" if W < 1500 else "16", "-pix_fmt", "yuv420p"]
if W >= 2000:   # 4K 成片：与 15 秒广告成片同样的编码参数（High@5.2、BT.709 标记、AAC 256k）
    cmd += ["-profile:v", "high", "-level:v", "5.2", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709"]
cmd += ["-c:a", "aac", "-b:a", "256k" if W >= 2000 else "192k", "-shortest", "-movflags", "+faststart", str(out)]
out.parent.mkdir(parents=True, exist_ok=True)
pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for i in range(NF):
    tt = i / FPS; act = [s for s in segs if s["start"] - 1e-9 <= tt < s["start"] + s["dur"] + (s.get("hold_dur", 0) if s is segs[-1] else 0)]
    if not act: act = [segs[-1]]
    if len(act) >= 2:   # 交叉淡化：后一段开头与前一段末尾重叠
        s0, s1 = act[-2], act[-1]; k = np.clip((tt - s1["start"]) / max(1e-6, s1.get("xf", 0.0)), 0, 1)
        fr = (src_frame(s0, tt - s0["start"]).astype(np.float32) * (1 - k) + src_frame(s1, tt - s1["start"]).astype(np.float32) * k).astype(np.uint8)
    else:
        s = act[0]; fr = src_frame(s, tt - s["start"])
    ca = max([float(np.clip(min((tt - c0) / 0.25, (c1 - tt) / 0.25), 0, 1)) for c0, c1 in CARD_SPANS] + [0.0])
    if ca > 0:   # 字卡出现时画面上方压暗一条柔和渐变带（浅色背景上也读得清）；只处理上方 30% 的行
        fr = fr.copy(); fr[:ROWS] = (fr[:ROWS].astype(np.float32) * (1 - 0.42 * ca * GRAD[:ROWS])[:, None, None]).astype(np.uint8)
    pr.stdin.write(np.ascontiguousarray(fr).tobytes())
    if i % 300 == 0: print(f"  帧 {i}/{NF}", flush=True)
pr.stdin.close(); pr.wait()
print("输出", out, "退出码", pr.returncode, flush=True)
