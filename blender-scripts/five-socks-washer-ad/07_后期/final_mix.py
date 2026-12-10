#!/usr/bin/env python3
"""云端最终混音：body.mp4 + 音效/画外音 + 字卡 + 淡出 + 响度标准化。
用法：python3 final_mix.py <工作目录> <edl.json> <输出.mp4>
工作目录里需要：body.mp4、durations.txt、sfx/*.wav、slogan.png、以及 EDL 里引用的画外音片段（按文件名放在 vo/ 下）
"""
import subprocess, sys, json, os
W, EDLF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
E = json.load(open(EDLF))
names = [s['name'] for s in E['segments']]
durs = [float(l.split()[1]) for l in open(f'{W}/durations.txt') if l.strip()]
assert len(durs) == len(names), (len(durs), len(names))
starts, t = {}, 0.0
for n, d in zip(names, durs):
    starts[n] = t; t += d
total = t
def resolve(p):
    b = os.path.basename(p)
    for d in ('sfx', 'vo'):
        if os.path.exists(f'{W}/{d}/{b}'): return f'{W}/{d}/{b}'
    raise FileNotFoundError(b)
inputs = ['-i', f'{W}/body.mp4',
          '-f', 'lavfi', '-t', f'{total:.3f}', '-i', 'anoisesrc=c=pink:a=0.003:r=48000,lowpass=f=1200']
fl = ['[0:a]aresample=48000,aformat=channel_layouts=stereo[a0]', '[1:a]aformat=channel_layouts=stereo,volume=0.8[rt]']
labels = ['[a0]', '[rt]']; k = 2
for fx in E.get('audio', []):
    at = fx['at']; pos = starts[at] + fx.get('offset', 0) if isinstance(at, str) else at
    src = resolve(fx['file'])
    if 'in' in fx: inputs += ['-ss', str(fx['in']), '-t', str(fx['out'] - fx['in']), '-i', src]
    else: inputs += ['-i', src]
    ms = int(pos * 1000)
    fl.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.02,volume={fx.get('gain',0)}dB,adelay={ms}|{ms}[f{k}]")
    labels.append(f'[f{k}]'); k += 1
fl.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0,atrim=0:{total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
# 字幕/标签：渲染 PNG 后按时间叠加
from PIL import Image, ImageDraw, ImageFont
FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
def render(text, style, path):
    img = Image.new('RGBA', (1080, 1920), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    if style == 'big':
        f = ImageFont.truetype(FB, 420); w = d.textlength(text, font=f)
        d.text(((1080 - w) / 2, 620), text, font=f, fill=(255, 255, 255, 235), stroke_width=14, stroke_fill=(0, 0, 0, 200))
    elif style == 'label':
        f = ImageFont.truetype(FB, 64); w = d.textlength(text, font=f)
        x0 = (1080 - w) / 2; d.rounded_rectangle([x0 - 40, 300, x0 + w + 40, 410], radius=55, fill=(242, 184, 114, 230))
        d.text((x0, 314), text, font=f, fill=(40, 30, 20, 255))
    else:
        f = ImageFont.truetype(FB, 60 if len(text) <= 14 else 52); w = d.textlength(text, font=f)
        d.text(((1080 - w) / 2, 1500), text, font=f, fill=(255, 255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0, 220))
    img.save(path)
subs = []
for j, sb in enumerate(E.get('subs', [])):
    p = f'{W}/sub_{j:02d}.png'; render(sb['text'], sb.get('style', 'sub'), p)
    t0 = starts[sb['at']] + sb.get('offset', 0); subs.append((p, t0, t0 + sb['dur']))
sl = E['slogan']; s0 = starts[sl['at']] + sl.get('offset', 0)
inputs += ['-loop', '1', '-t', f'{total:.3f}', '-i', f'{W}/slogan.png']
fl.append(f"[{k}:v]format=rgba,fade=t=in:st={s0:.2f}:d=0.5:alpha=1[sl]")
k += 1
prev = '[0:v]'
for j, (p, a, b) in enumerate(subs):
    inputs += ['-loop', '1', '-t', f'{total:.3f}', '-i', p]
    fl.append(f"{prev}[{k}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[v{j}]"); prev = f'[v{j}]'; k += 1
fl.append(f"{prev}[sl]overlay=0:0:enable='gte(t,{s0:.2f})',fade=t=out:st={total-0.6:.2f}:d=0.6,format=yuv420p[vout]")
cmd = ['ffmpeg', '-v', 'error', '-y'] + inputs + ['-filter_complex', ';'.join(fl), '-map', '[vout]', '-map', '[aout]',
       '-t', f'{total:.3f}', '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-c:a', 'aac', '-b:a', '192k',
       '-movflags', '+faststart', OUT]
r = subprocess.run(cmd, capture_output=True, text=True)
if r.returncode: print(r.stderr[-3000:]); sys.exit(1)
print('ok', OUT, round(total, 2))
for n in names: print(f'{starts[n]:6.2f} {n}')
