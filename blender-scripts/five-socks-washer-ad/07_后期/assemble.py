#!/usr/bin/env python3
"""《五双袜子》成片合成脚本（ffmpeg）。
用法：python3 assemble.py [版本号]   在 07_后期/ 目录下运行。
每段先规范成 1080x1920 / 24fps / 48k 立体声，再拼接，再叠音效、画外音、字卡。
"""
import subprocess, os, sys, json

ROOT = os.path.expanduser('~/mnt/Documents/ClaudeCodeProjects/五双袜子_小洗衣机广告')
CLIPS = f'{ROOT}/06_视频片段'
POST = f'{ROOT}/07_后期'
VER = sys.argv[1] if len(sys.argv) > 1 else 'v1'
TMP = f'{POST}/tmp_{VER}'
os.makedirs(TMP, exist_ok=True)

def ai(c, v='v1'):
    return f'{CLIPS}/{c}/{c}_{v}.mp4'

# (名称, 源文件, 入点, 出点, 选项)
# 选项：audio=True 保留原声；speed=慢放倍数(>1 变慢)；
EDL = json.load(open(f'{POST}/edl_{VER}.json'))

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(' '.join(cmd)); print(r.stderr[-2000:]); sys.exit(1)

def dur(f):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f]).decode().strip())

VF_AI = "scale=1080:1920:flags=lanczos,unsharp=5:5:0.6:5:5:0.0,eq=saturation=1.03"
VF_REAL = "eq=saturation=1.05:gamma=0.98,colorbalance=rs=0.04:gs=0.01:bs=-0.04:rm=0.03:bm=-0.03"

seg_files = []
t = 0.0
timeline = []
for i, s in enumerate(EDL['segments']):
    name, src, a, b = s['name'], s['src'].replace('{CLIPS}', CLIPS).replace('{POST}', POST), s['in'], s['out']
    speed = s.get('speed', 1.0)
    keep_audio = s.get('audio', False)
    kind = s.get('kind', 'ai')
    out = f'{TMP}/{i:02d}_{name}.mp4'
    length = (b - a) * speed
    vf = [f"setpts={speed}*(PTS-STARTPTS)", "fps=24"]
    vf.append(VF_AI if kind == 'ai' else ("scale=1080:1920" if kind == 'still' else VF_REAL))
    vf.append("format=yuv420p")
    cmd = ['ffmpeg','-v','error','-y','-ss',str(a),'-t',str(b-a),'-i',src]
    if keep_audio:
        af = f"atempo={1/speed}," if speed != 1.0 else ""
        af += (f"volume={s['gain']}dB," if s.get('gain') else "") + "aresample=48000,aformat=channel_layouts=stereo,apad"
        cmd += ['-filter_complex', f"[0:v]{','.join(vf)}[v];[0:a]{af}[a]", '-map','[v]','-map','[a]']
    else:
        cmd += ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
                '-filter_complex', f"[0:v]{','.join(vf)}[v]", '-map','[v]','-map','1:a']
    cmd += ['-t', f'{length:.3f}', '-c:v','libx264','-crf','16','-preset','veryfast','-c:a','aac','-b:a','192k', out + '.part.mp4']
    if not (os.path.exists(out) and os.path.getsize(out) > 0):
        run(cmd)
        os.replace(out + '.part.mp4', out)
    if os.environ.get('SEG_ONLY') and i + 1 == len(EDL['segments']):
        print('segments done'); sys.exit(0)
    seg_files.append(out)
    timeline.append((name, round(t, 2), round(t + length, 2)))
    t += length

with open(f'{TMP}/list.txt','w') as f:
    for s in seg_files: f.write(f"file '{s}'\n")
body = f'{TMP}/body.mp4'
run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',f'{TMP}/list.txt','-c','copy',body])
total = dur(body)

# 音效 / 画外音：{"file":..., "at": 段名 或 秒数, "offset": 段内偏移, "gain": dB}
starts = {n: (s, e) for n, s, e in timeline}
inputs = ['-i', body]
amix = ['[0:a]volume=1.0[a0]']
labels = ['[a0]']
rt = f'{POST}/sfx/roomtone.wav'
inputs += ['-i', rt]
amix.append(f'[1:a]atrim=0:{total:.3f},volume=1.0[rt]'); labels.append('[rt]')
k = 2
for fx in EDL.get('audio', []):
    at = fx['at']
    pos = starts[at][0] + fx.get('offset', 0) if isinstance(at, str) else at
    src = fx['file'].replace('{CLIPS}', CLIPS).replace('{POST}', POST)
    if 'in' in fx:
        inputs += ['-ss', str(fx['in']), '-t', str(fx['out'] - fx['in']), '-i', src]
    else:
        inputs += ['-i', src]
    ms = int(pos * 1000)
    amix.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume={fx.get('gain',0)}dB,adelay={ms}|{ms}[f{k}]")
    labels.append(f'[f{k}]'); k += 1
amix.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0,atrim=0:{total:.3f}[amx]")
amix.append("[amx]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

# 字卡 + 结尾淡出
sl = EDL['slogan']
s0 = starts[sl['at']][0] + sl.get('offset', 0)
inputs += ['-loop','1','-i', f'{POST}/slogan.png']
vfx = (f"[{k}:v]format=rgba,fade=t=in:st={s0:.2f}:d=0.5:alpha=1[sl];"
       f"[0:v][sl]overlay=0:0:enable='gte(t,{s0:.2f})':shortest=1,"
       f"fade=t=out:st={total-0.6:.2f}:d=0.6,format=yuv420p[vout]")
final = f'{POST}/五双袜子_成片_{VER}.mp4'
cmd = ['ffmpeg','-v','error','-y'] + inputs + ['-filter_complex', ';'.join(amix) + ';' + vfx,
       '-map','[vout]','-map','[aout]','-t',f'{total:.3f}','-c:v','libx264','-crf','17','-preset','medium',
       '-c:a','aac','-b:a','192k','-movflags','+faststart', final]
run(cmd)
json.dump(timeline, open(f'{POST}/timeline_{VER}.json','w'), ensure_ascii=False, indent=1)
print('done', final, round(total, 2))
for n, s, e in timeline: print(f'{s:6.2f}-{e:6.2f} {n}')
