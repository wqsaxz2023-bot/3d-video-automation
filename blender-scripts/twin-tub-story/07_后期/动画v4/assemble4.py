#!/usr/bin/env python3
# 《小衣服搬家记》v4 剪辑脚本：镜头统一 -> 拼接 -> ASS 字幕/字卡 -> 音乐音效 -> 对白混音
# 用法: python3 assemble4.py edit_v4.json [shots|video|audio|mix|all]
import subprocess, sys, os, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
os.chdir(ROOT)
E = json.load(open(os.path.join(HERE, sys.argv[1]), encoding="utf-8"))
step = sys.argv[2] if len(sys.argv) > 2 else "all"
W = "07_后期/动画v4"; SD = f"{W}/shots"; os.makedirs(SD, exist_ok=True)
FONTDIR = f"{W}/fonts"
VF = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=24,format=yuv420p"
DLG = E["dialogue_dirs"]
def run(c): subprocess.check_call(c)
def dur(p): return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).decode().strip())
def find_line(lid):
    for d in DLG:
        p = os.path.join(d, f"{lid}.wav")
        if os.path.exists(p): return p
    raise FileNotFoundError(lid)
def shot_path(s):
    key = {k: s.get(k) for k in ("src","still","ss","dur","speed","zoom","fx","fy","tail")}
    return f"{SD}/{s['id']}_{hashlib.md5(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]}.mp4"
def make_shot(s):
    out = shot_path(s)
    if os.path.exists(out): return out
    if "still" in s:
        n = int(s["dur"]*24); z = s.get("zoom",1.04)
        run(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-i",s["still"],"-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t",str(s["dur"]),
             "-vf",f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,zoompan=z='1+({z}-1)*on/{n}':x='(iw-iw/zoom)*{s.get('fx',0.5)}':y='(ih-ih/zoom)*{s.get('fy',0.5)}':d={n}:s=1080x1920:fps=24,format=yuv420p",
             "-c:v","libx264","-preset","veryfast","-crf","17","-c:a","aac","-b:a","128k","-shortest",out])
    else:
        sp = s.get("speed",1.0)
        tail = s.get("tail", 0)  # 末尾冻结帧秒数（只在动作已完成时用来给台词留空）
        vf = f"setpts=PTS/{sp},{VF}" + (f",tpad=stop_mode=clone:stop_duration={tail}" if tail else "")
        af = f"atempo={sp},aresample=48000,volume={s.get('amb',0.15)}" + (f",apad=pad_dur={tail}" if tail else "")
        run(["ffmpeg","-nostdin","-v","error","-y","-ss",str(s.get("ss",0)),"-t",str(s["dur"]*sp),"-i",s["src"],
             "-vf",vf,"-af",af,"-ac","2","-t",str(s["dur"]+tail),"-c:v","libx264","-preset","veryfast","-crf","17","-c:a","aac","-b:a","128k",out])
    return out
shots = E["shots"]
if step in ("shots","all"):
    for s in shots: print(make_shot(s))
    if step == "shots": sys.exit()
paths = [shot_path(s) for s in shots]
starts, t = [], 0.0
for p in paths: starts.append(t); t += dur(p)
total = t
def ts(x):
    h = int(x//3600); m = int(x%3600//60); s = x%60
    return f"{h}:{m:02d}:{s:05.2f}"
# ---------- 字幕 / 字卡 (ASS) ----------
ev = []; duck = []; lines_in = []
for s, a, p in zip(shots, starts, paths):
    b = a + dur(p)
    for ln in s.get("lines", []):
        f = find_line(ln["id"]); st = a + ln.get("at", 0.3); d = dur(f)
        lines_in.append((f, st, ln.get("gain", 1.0))); duck.append([st, st+d])
        if ln.get("text"): ev.append(("Sub", st, min(st+d+0.35, b-0.05), ln["text"]))
    if s.get("card"): ev.append(("Card", a+0.3, b-0.1, s["card"]))
    for c in s.get("endcards", []): ev.append((c.get("style","End"), a+c["at"], total, c["text"]))
# 同一时间只显示一条对白字幕：前一条在后一条出现前结束
subs = sorted([e for e in ev if e[0] == "Sub"], key=lambda e: e[1])
for i in range(len(subs) - 1):
    if subs[i][2] > subs[i+1][1] - 0.05:
        subs[i] = (subs[i][0], subs[i][1], subs[i+1][1] - 0.05, subs[i][3])
ev = [e for e in ev if e[0] != "Sub"] + subs
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{E.get('font','Wawati SC')},74,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.2,0,1,4.5,2,2,80,80,230,1
Style: Card,{E.get('font','Wawati SC')},60,&H00FFFFFF,&H00FFFFFF,&H00253450,&H80253450,0,0,0,0,100,100,1.5,0,3,14,0,8,80,80,170,1
Style: End,{E.get('font','Wawati SC')},84,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.5,0,1,5,2,8,60,60,150,1
Style: EndBig,{E.get('font','Wawati SC')},120,&H0060D8FF,&H0060D8FF,&H00253450,&H700D1726,0,0,0,0,100,100,2,0,1,6,3,8,60,60,260,1
Style: EndSmall,{E.get('font','Wawati SC')},54,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.5,0,1,4,2,8,60,60,420,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
for st, a, b, txt in ev:
    fad = "{\\fad(150,150)}" if st != "Sub" else "{\\fad(80,80)}"
    ass += f"Dialogue: 0,{ts(a)},{ts(b)},{st},,0,0,0,,{fad}{txt}\n"
ASS = f"{W}/captions_{E['ver']}.ass"; open(ASS, "w", encoding="utf-8").write(ass)
VID = f"{W}/_video_{E['ver']}.mp4"; AMB = f"{W}/_amb_{E['ver']}.wav"
if step in ("video","all"):
    ins = []
    for p in paths: ins += ["-i", p]
    fc = "".join(f"[{i}:v][{i}:a]" for i in range(len(paths))) + f"concat=n={len(paths)}:v=1:a=1[v0][a0];[v0]ass=filename={ASS}:fontsdir={FONTDIR}[v]"
    run(["ffmpeg","-nostdin","-v","error","-y"]+ins+["-filter_complex",fc,"-map","[v]","-an","-c:v","libx264","-preset","veryfast","-crf","18",VID,
         "-map","[a0]","-c:a","pcm_s16le",AMB])
    print("video", round(dur(VID),2))
if step in ("audio","all"):
    sfx = []
    for s, a in zip(shots, starts):
        for e in s.get("sfx", []): sfx.append({"t": round(a+e["at"],2), "type": e["type"], "gain": e.get("gain",1.0)})
    ids = [s["id"] for s in shots]
    mk = {m: starts[ids.index(E["marks"][m])] for m in ("dawn","drum","dry")}
    plan = {"total": round(total,2), **mk, "duck": duck, "sfx": sfx}
    pp = f"{W}/audio_plan_{E['ver']}.json"; json.dump(plan, open(pp,"w",encoding="utf-8"), ensure_ascii=False)
    run(["python3","07_后期/make_audio.py", os.path.relpath(pp, "07_后期")])
    os.replace("07_后期/bgm.wav", f"{W}/bgm_{E['ver']}.wav"); os.replace("07_后期/sfx.wav", f"{W}/sfx_{E['ver']}.wav")
if step in ("mix","all"):
    ins = ["-i",VID,"-i",AMB,"-i",f"{W}/bgm_{E['ver']}.wav","-i",f"{W}/sfx_{E['ver']}.wav"]
    fc = f"[2:a]volume={E.get('bgm',0.85)}[m];[3:a]volume={E.get('sfxvol',0.8)}[x];"; mix = ["[1:a]","[m]","[x]"]; n = 4
    for f, st, g in lines_in:
        ins += ["-i", f]; d = int(st*1000)
        fc += f"[{n}:a]aresample=48000,pan=stereo|c0=c0|c1=c0,adelay={d}|{d},volume={1.5*g}[n{n}];"; mix.append(f"[n{n}]"); n += 1
    fc += "".join(mix) + f"amix=inputs={len(mix)}:normalize=0,alimiter=limit=0.95[a]"
    out = f"08_成片/动画v4/小衣服搬家记_动画{E['ver']}_1080x1920.mp4"
    run(["ffmpeg","-nostdin","-v","error","-y"]+ins+["-filter_complex",fc,"-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart","-t",f"{total:.2f}",out])
    print(out, round(dur(out),2)); print(json.dumps({s["id"]: round(a,2) for s, a in zip(shots, starts)}))
