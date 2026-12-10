#!/usr/bin/env python3
# 《小衣服搬家记》v5 剪辑：Seedance 分组片段（自带对口型对白）→ 统一 1080x1920 → 组间交叉转场
# → ASS 字幕/字卡 → 合成配乐音效（对白处自动压低）→ 混音成片
# 用法: python3 assemble5.py edit_v5.json [shots|video|audio|mix|all]
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
os.chdir(ROOT)
E = json.load(open(os.path.join(HERE, sys.argv[1]), encoding="utf-8"))
step = sys.argv[2] if len(sys.argv) > 2 else "all"
W = "07_后期/动画v5"
SD = f"{W}/shots"
os.makedirs(SD, exist_ok=True)
os.makedirs("08_成片/动画v5", exist_ok=True)
FONTDIR = "07_后期/动画v4/fonts"
VF = ("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,"
      "unsharp=5:5:0.45:5:5:0.0,fps=24,format=yuv420p")


def run(c):
    subprocess.check_call(c)


def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", p]).decode().strip())


def shot_path(s):
    key = {k: s.get(k) for k in ("src", "ss", "dur", "speed", "tail", "amb")}
    return f"{SD}/{s['id']}_{hashlib.md5(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]}.mp4"


def make_shot(s):
    out = shot_path(s)
    if os.path.exists(out):
        return out
    sp = s.get("speed", 1.0)
    tail = s.get("tail", 0)
    vf = f"setpts=PTS/{sp},{VF}" + (f",tpad=stop_mode=clone:stop_duration={tail}" if tail else "")
    af = f"atempo={sp},aresample=48000,volume={s.get('amb', 1.0)}" + (f",apad=pad_dur={tail}" if tail else "")
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(s.get("ss", 0)), "-t", str(s["dur"] * sp), "-i", s["src"],
         "-vf", vf, "-af", af, "-ac", "2", "-t", str(s["dur"] + tail), "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "16", "-c:a", "aac", "-b:a", "192k", out])
    return out


shots = E["shots"]
if step in ("shots", "all"):
    for s in shots:
        print(make_shot(s))
    if step == "shots":
        sys.exit()
paths = [shot_path(s) for s in shots]
lens = [dur(p) for p in paths]
# 每个镜头进入下一个镜头的转场时长（最后一个没有）
xds = [s.get("xd", E.get("xd", 0.3)) if i < len(shots) - 1 else 0 for i, s in enumerate(shots)]
starts, t = [], 0.0
for i, L in enumerate(lens):
    starts.append(t)
    t += L - xds[i]
total = t


def ts(x):
    h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


ev, duck = [], []
for i, (s, a) in enumerate(zip(shots, starts)):
    b = a + lens[i]
    for ln in s.get("lines", []):
        st, en = a + ln["at"], a + ln["end"]
        duck.append([st, en])
        ev.append(("Sub", st, min(en + 0.25, b - 0.05), ln["text"]))
    for c in s.get("cards", []):
        ev.append(("Card", a + c["at"], a + c["end"], c["text"]))
    for c in s.get("endcards", []):
        ev.append((c.get("style", "End"), a + c["at"], total, c["text"]))
subs = sorted([e for e in ev if e[0] == "Sub"], key=lambda e: e[1])
for i in range(len(subs) - 1):
    if subs[i][2] > subs[i + 1][1] - 0.05:
        subs[i] = (subs[i][0], subs[i][1], subs[i + 1][1] - 0.05, subs[i][3])
ev = [e for e in ev if e[0] != "Sub"] + subs
F = E.get("font", "Wawati SC")
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{F},74,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.2,0,1,4.5,2,2,80,80,230,1
Style: Card,{F},60,&H00FFFFFF,&H00FFFFFF,&H00253450,&H80253450,0,0,0,0,100,100,1.5,0,3,14,0,8,80,80,170,1
Style: End,{F},84,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.5,0,1,5,2,8,60,60,150,1
Style: EndBig,{F},120,&H0060D8FF,&H0060D8FF,&H00253450,&H700D1726,0,0,0,0,100,100,2,0,1,6,3,8,60,60,260,1
Style: EndSmall,{F},54,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.5,0,1,4,2,8,60,60,420,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
for st, a, b, txt in ev:
    fad = "{\\fad(80,80)}" if st == "Sub" else "{\\fad(150,150)}"
    ass += f"Dialogue: 0,{ts(a)},{ts(b)},{st},,0,0,0,,{fad}{txt}\n"
ASS = f"{W}/captions_{E['ver']}.ass"
open(ASS, "w", encoding="utf-8").write(ass)
VID = f"{W}/_video_{E['ver']}.mp4"
AMB = f"{W}/_amb_{E['ver']}.wav"
if step in ("video", "all"):
    ins = []
    for p in paths:
        ins += ["-i", p]
    fc, vl, al, off = "", "[0:v]", "[0:a]", 0.0
    for i in range(1, len(paths)):
        off += lens[i - 1] - xds[i - 1]
        tr = shots[i - 1].get("xf", E.get("xf", "fade"))
        d = max(0.04, xds[i - 1])
        fc += f"{vl}[{i}:v]xfade=transition={tr}:duration={d}:offset={off:.3f}[v{i}];"
        fc += f"{al}[{i}:a]acrossfade=d={d}:c1=tri:c2=tri[a{i}];"
        vl, al = f"[v{i}]", f"[a{i}]"
    fc += f"{vl}ass=filename={ASS}:fontsdir={FONTDIR}[v]"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y"] + ins + ["-filter_complex", fc, "-map", "[v]", "-an", "-c:v", "libx264",
         "-preset", "medium", "-crf", "17", VID, "-map", al, "-c:a", "pcm_s16le", AMB])
    print("video", round(dur(VID), 2), "total", round(total, 2))
if step in ("audio", "all"):
    sfx = []
    for s, a in zip(shots, starts):
        for e in s.get("sfx", []):
            sfx.append({"t": round(a + e["at"], 2), "type": e["type"], "gain": e.get("gain", 1.0)})
    ids = [s["id"] for s in shots]
    mk = {m: starts[ids.index(E["marks"][m])] for m in ("dawn", "drum", "dry")}
    plan = {"total": round(total, 2), **mk, "duck": duck, "sfx": sfx}
    pp = f"{W}/audio_plan_{E['ver']}.json"
    json.dump(plan, open(pp, "w", encoding="utf-8"), ensure_ascii=False)
    run(["python3", "07_后期/make_audio.py", os.path.relpath(pp, "07_后期")])
    os.replace("07_后期/bgm.wav", f"{W}/bgm_{E['ver']}.wav")
    os.replace("07_后期/sfx.wav", f"{W}/sfx_{E['ver']}.wav")
if step in ("mix", "all"):
    ins = ["-i", VID, "-i", AMB, "-i", f"{W}/bgm_{E['ver']}.wav", "-i", f"{W}/sfx_{E['ver']}.wav"]
    fc = (f"[1:a]volume={E.get('dlg', 1.6)}[d];[2:a]volume={E.get('bgm', 0.6)}[m];[3:a]volume={E.get('sfxvol', 0.6)}[x];"
          f"[d][m][x]amix=inputs=3:normalize=0,alimiter=limit=0.95[a]")
    out = f"08_成片/动画v5/小衣服搬家记_动画{E['ver']}_1080x1920.mp4"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y"] + ins + ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{total:.2f}", out])
    print(out, round(dur(out), 2))
    print(json.dumps({s["id"]: round(a, 2) for s, a in zip(shots, starts)}))
