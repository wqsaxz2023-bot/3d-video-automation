#!/usr/bin/env python3
# v2 剪辑：读 edit.json -> 统一各镜头 -> 拼接+字幕+字卡 -> 合成音乐/音效/旁白。用法: python3 assemble2.py edit_v2.json [step]
# step: shots | video | audio | mix | all（8GB 机器/单次调用限时，可分步跑；已生成的镜头会跳过）
import subprocess, sys, os, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); os.chdir(ROOT)
E = json.load(open(os.path.join(HERE, sys.argv[1]), encoding="utf-8")); step = sys.argv[2] if len(sys.argv) > 2 else "all"
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SD = "07_后期/shots2"; os.makedirs(SD, exist_ok=True); os.makedirs("07_后期/txt", exist_ok=True)
VF = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=24,format=yuv420p"
def run(c): subprocess.check_call(c)
def dur(p): return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).decode().strip())
def shot_path(s):
    h = hashlib.md5(json.dumps({k:s.get(k) for k in ("src","still","ss","dur","speed","zoom","fx","fy","rev")}, sort_keys=True).encode()).hexdigest()[:8]
    return f"{SD}/{s['id']}_{h}.mp4"
def make_shot(s):
    out = shot_path(s)
    if os.path.exists(out): return out
    if "still" in s:
        n = int(s["dur"]*24); z = s.get("zoom",1.05); fx = s.get("fx",0.5); fy = s.get("fy",0.5)
        run(["ffmpeg","-nostdin","-v","error","-y","-loop","1","-i",s["still"],"-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t",str(s["dur"]),
             "-vf",f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,zoompan=z='1+({z}-1)*on/{n}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d={n}:s=1080x1920:fps=24,format=yuv420p",
             "-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","128k","-shortest",out])
    else:
        sp = s.get("speed",1.0); src_d = s["dur"]*sp
        af = f"atempo={sp},aresample=48000,volume={s.get('amb',0.2)}"
        run(["ffmpeg","-nostdin","-v","error","-y","-ss",str(s.get("ss",0)),"-t",str(src_d),"-i",s["src"],
             "-vf",f"setpts=PTS/{sp},{VF}","-af",af,"-ac","2","-t",str(s["dur"]),
             "-c:v","libx264","-preset","veryfast","-crf","18","-c:a","aac","-b:a","128k",out])
    return out
shots = E["shots"]
if step in ("shots","all"):
    for s in shots: print(make_shot(s))
paths = [shot_path(s) for s in shots]
if step == "shots": sys.exit()
starts, t = [], 0.0
for p in paths: starts.append(t); t += dur(p)
total = t
VID = "07_后期/_v2_video.mp4"; MIX = "07_后期/_v2_amb.wav"
k = 0; vf = []
def dt(text, a, b, size, y, box=False, color="white", x="(w-text_w)/2", border=5):
    global k; k += 1
    p = f"07_后期/txt/v2_{k}.txt"; open(p,"w",encoding="utf-8").write(text)
    f = (f"drawtext=fontfile={FONT}:textfile={p}:fontsize={size}:fontcolor={color}:borderw={border}:bordercolor=black@0.75:"
         f"x={x}:y={y}:enable='between(t,{a:.2f},{b:.2f})'")
    if box: f += ":box=1:boxcolor=black@0.35:boxborderw=24"
    vf.append(f)
duck = []; nar_in = []
for s, a, p in zip(shots, starts, paths):
    b = a + dur(p)
    if s.get("sub"):
        for i, ln in enumerate(s["sub"].split("\n")): dt(ln, a+0.12, b-0.08, 58, f"h*0.78+{i*78}")
    if s.get("card"): dt(s["card"], a+0.35, b-0.15, 62, "h*0.10", box=True)
    for d in s.get("digits", []):  # 面板数字: 后期叠加，保证数值准确
        dt(d["text"], a+d.get("at",0.5), b, d.get("size",120), str(d["y"]), color="0xBFEFFF", x=f"{d['x']}-text_w/2", border=0)
    for i, c in enumerate(s.get("endcards", [])): dt(c["text"], a+c["at"], total, c["size"], c["y"])
    if s.get("nar"):
        w = f"07_后期/旁白/{s['nar']}.wav"; st = a + s.get("nar_at",0.2); nar_in.append((w, st)); duck.append([st, st+dur(w)])
if step in ("video","all"):
    ins = []
    for p in paths: ins += ["-i", p]
    fc = "".join(f"[{i}:v][{i}:a]" for i in range(len(paths))) + f"concat=n={len(paths)}:v=1:a=1[v0][a0];[v0]" + ",".join(vf) + "[v]"
    run(["ffmpeg","-nostdin","-v","error","-y"]+ins+["-filter_complex",fc,"-map","[v]","-an","-c:v","libx264","-preset","veryfast","-crf","19",VID,
         "-map","[a0]","-c:a","pcm_s16le",MIX])
    print("video", round(dur(VID),2))
if step in ("audio","all"):
    sfx = []
    for s, a in zip(shots, starts):
        for e in s.get("sfx", []): sfx.append({"t": round(a+e["at"],2), "type": e["type"], "gain": e.get("gain",1.0)})
    mk = {m: starts[[s["id"] for s in shots].index(E["marks"][m])] for m in ("dawn","drum","dry")}
    plan = {"total": round(total,2), **mk, "duck": duck, "sfx": sfx}
    json.dump(plan, open("07_后期/audio_plan.json","w",encoding="utf-8"), ensure_ascii=False)
    run(["python3","07_后期/make_audio.py","audio_plan.json"])
if step in ("mix","all"):
    ins = ["-i",VID,"-i",MIX,"-i","07_后期/bgm.wav","-i","07_后期/sfx.wav"]; fc = f"[2:a]volume={E.get('bgm',0.9)}[m];[3:a]volume={E.get('sfxvol',0.8)}[x];"; mix = ["[1:a]","[m]","[x]"]; n = 4
    for w, st in nar_in:
        ins += ["-i", w]; d = int(st*1000); fc += f"[{n}:a]aresample=48000,adelay={d}|{d},volume=1.7[n{n}];"; mix.append(f"[n{n}]"); n += 1
    fc += "".join(mix) + f"amix=inputs={len(mix)}:normalize=0,alimiter=limit=0.95[a]"
    out = f"08_成片/小衣服搬家记_双桶竖版_{E['ver']}_1080x1920.mp4"
    run(["ffmpeg","-nostdin","-v","error","-y"]+ins+["-filter_complex",fc,"-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart","-t",f"{total:.2f}",out])
    print(out, round(dur(out),2)); print(json.dumps({s["id"]: round(a,2) for s, a in zip(shots, starts)}))
