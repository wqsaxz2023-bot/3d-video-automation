#!/usr/bin/env python3
# 拼接镜头 + 字幕/字卡 + 旁白，输出 08_成片/。用法：python3 assemble.py 版本名
import subprocess, sys, os, json
os.chdir(os.path.dirname(os.path.abspath(__file__)))
ver = sys.argv[1] if len(sys.argv) > 1 else "粗剪v1"
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
shots = ["S01","S02","S03","S04","S05","S06","S07","S08","S09","S10","S11"]
# 镜头 -> (旁白文件, 字幕)
nar = {"S01":("N01","小背心、口水巾和小袜子\n每天都挤在一个篮子里"),
       "S02":("N02","听说阳台上\n有一栋两层的小楼"),
       "S03":("N03","可袜子上的小脏怪\n也能赶走吗？"),
       "S05":("N04","到啦！"),
       "S06":("N05","贴身的，住楼上"),
       "S07":("N06","小袜子，住楼下"),
       "S08":("N07","热水一烫\n小脏怪站不住了"),
       "S09":("N08","蓝光一照\n一个也藏不住"),
       "S10":("N09","干干净净，各住各的"),
       "S11":("N10",None)}
cards = {"S06":"上筒 · 贴身小件","S07":"下筒 · 袜子","S08":"加热洗 · 巴氏除菌","S09":"蓝光抑菌"}
def dur(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).decode().strip())
os.makedirs("txt", exist_ok=True)
starts, t = {}, 0.0
for s in shots:
    starts[s] = t; t += dur(f"shots/{s}.mp4")
total = t
inputs, n = [], 0
for s in shots: inputs += ["-i", f"shots/{s}.mp4"]; n += 1
fc = "".join(f"[{i}:v][{i}:a]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=1[v0][a0];"
vf, k = [], 0
def dt(text, a, b, size, y, box=False):
    global k; k += 1
    p = f"txt/t{k}.txt"; open(p,"w",encoding="utf-8").write(text)
    f = (f"drawtext=fontfile={FONT}:textfile={p}:fontsize={size}:fontcolor=white:borderw=5:bordercolor=black@0.75:"
         f"line_spacing=14:x=(w-text_w)/2:y={y}:enable='between(t,{a:.2f},{b:.2f})'")
    if box: f += ":box=1:boxcolor=black@0.35:boxborderw=24"
    vf.append(f)
for s in shots:
    a = starts[s]; b = a + dur(f"shots/{s}.mp4")
    if s in nar and nar[s][1]:
        lines = nar[s][1].split("\n")
        for i, ln in enumerate(lines): dt(ln, a+0.15, b-0.1, 58, f"h*0.78+{i*78}")
    if s in cards: dt(cards[s], a+0.4, b-0.2, 62, "h*0.10", box=True)
a = starts["S11"]
dt("贴身的在上  袜子在下", a+0.4, total, 76, "h*0.065")
dt("小件分开洗", a+1.6, total, 104, "h*0.115")
dt("上下双筒 · 迷你小件专洗", a+2.6, total, 46, "h*0.19")
fc += "[v0]" + ",".join(vf) + "[v];"
amix = ["[a0]"]
for s in shots:
    if s in nar:
        w = f"旁白/{nar[s][0]}.wav"
        if os.path.exists(w):
            inputs += ["-i", w]
            d = int((starts[s]+0.25)*1000)
            fc += f"[{n}:a]aresample=48000,adelay={d}|{d},volume=1.6[n{n}];"; amix.append(f"[n{n}]"); n += 1
fc += "".join(amix) + f"amix=inputs={len(amix)}:normalize=0,alimiter=limit=0.95[a]"
out = f"../08_成片/小衣服搬家记_双桶竖版_{ver}_1080x1920.mp4"
cmd = ["ffmpeg","-nostdin","-v","error","-y"] + inputs + ["-filter_complex", fc, "-map","[v]","-map","[a]",
       "-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac","-b:a","160k","-movflags","+faststart", out]
subprocess.check_call(cmd)
print(out, round(dur(out),2), "旁白数", len(amix)-1)
print(json.dumps({s: round(starts[s],2) for s in shots}))
