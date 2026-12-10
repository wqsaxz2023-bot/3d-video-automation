#!/usr/bin/env python3
"""Render source-time edits of real animation; no loop/hold/reverse/synthetic motion."""
import argparse, hashlib, json, shutil, subprocess
from pathlib import Path

FF = '$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
FP = '$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
FONT = Path('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/37618f984b05fb22375ca0987912653aba363389.asset/AssetData/WawaSC-Regular.otf')
p = argparse.ArgumentParser()
p.add_argument('--plan', required=True)
p.add_argument('--out', required=True)
p.add_argument('--mix-report')
p.add_argument('--mix')
a = p.parse_args()
plan = json.loads(Path(a.plan).read_text())
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
(out/'segments').mkdir(exist_ok=True)
def run(args, name):
    r = subprocess.run(args, capture_output=True, text=True)
    (out/(name+'.log')).write_text(r.stderr)
    if r.returncode: raise RuntimeError(r.stderr[-2400:])
    return r
def probe(path):
    return json.loads(subprocess.check_output([FP,'-v','error','-show_streams','-show_format','-of','json',str(path)]))
segments = []; manifest = []; cursor=0
for s in plan['shots']:
    src = Path(s['source'])
    if not src.is_file(): raise ValueError('Missing video '+str(src))
    inf = probe(src)
    dur = float(inf['format']['duration'])
    begin=float(s['in']); end=float(s['out'])
    if begin<0 or end<=begin or end>dur+.05: raise ValueError('Invalid source range '+s['id'])
    nframes = round((end-begin)*24)
    settings = json.dumps(s,sort_keys=True)+str(src.stat().st_size)+str(src.stat().st_mtime_ns)
    key = hashlib.sha256(settings.encode()).hexdigest()[:10]
    dst = out/'segments'/(s['id']+'_'+key+'.mp4')
    filters = []
    if s.get('crop'): filters.append('crop='+s['crop'])
    filters += ['scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos','crop=1080:1920','setsar=1','fps=24','format=yuv420p']
    if not dst.exists():
        run([FF,'-hide_banner','-nostdin','-y','-threads','2','-ss',str(begin),'-i',str(src),'-an','-vf',','.join(filters),'-frames:v',str(nframes),'-filter_threads','1','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(dst)],s['id'])
    actual = float(probe(dst)['format']['duration'])
    if abs(actual-nframes/24)>.05: raise ValueError('Segment duration differs '+s['id'])
    manifest.append({**s,'timeline_start':cursor,'timeline_end':cursor+actual,'rendered':str(dst),'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'real_motion_source':True})
    cursor+=actual; segments.append(dst)
if abs(cursor-plan['duration'])>.05: raise ValueError(f'Plan {plan["duration"]} vs cuts {cursor}')
(out/'edit_manifest.json').write_text(json.dumps({'duration':cursor,'shots':manifest,'note':'All cuts use consecutive source frames; no loops, still substitutions, reverse or image-plane translation.'},ensure_ascii=False,indent=2))
lst=out/'concat.txt'
lst.write_text(''.join("file '"+str(x).replace("'","'\\''")+"'\n" for x in segments))
silent=out/'picture_edit.mp4'
run([FF,'-hide_banner','-nostdin','-y','-f','concat','-safe','0','-i',str(lst),'-c','copy','-an','-movflags','+faststart',str(silent)],'concat')
if not (a.mix_report and a.mix):
    print(json.dumps({'picture':str(silent),'duration':cursor,'shots':len(manifest)},ensure_ascii=False));raise SystemExit
report=json.loads(Path(a.mix_report).read_text())
rows=report['lines']
groups={}
for r in rows:
    key=r.get('caption_group') or r['id']
    st=r.get('actual_start',r.get('start')); en=r.get('actual_end',r.get('end'))
    if st is None or en is None: raise ValueError('Missing actual speech timing')
    if key not in groups: groups[key]={'text':r['text'],'start':st,'end':en,'y':r.get('caption_y',1715),'ids':[r['id']]}
    else:
        g=groups[key]
        if g['text']!=r['text']:raise ValueError('Caption group text mismatch')
        g['start']=min(g['start'],st);g['end']=max(g['end'],en);g['ids'].append(r['id'])
cues=sorted(groups.values(),key=lambda x:x['start'])
for c in cues: c['start']=max(0,c['start']-.04);c['end']=min(cursor,c['end']+.16)
for left,right in zip(cues,cues[1:]):
    if left['end']>right['start']:left['end']=right['start']-.01
def stamp(t,srt=False):
    unit=1000 if srt else 100; x=round(t*unit)
    return f'{x//(3600*unit):02d}:{x//(60*unit)%60:02d}:{x//unit%60:02d}'+(',' if srt else '.')+f'{x%unit:0{3 if srt else 2}d}'
header='''[Script Info]
Title: 小衣服搬家记·动画重制·娃娃体字幕
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cute,Wawati SC,76,&H00E8F7FF,&H00E8F7FF,&H00253450,&H700D1726,0,0,0,0,100,100,1.2,0,1,4.5,2,2,85,85,190,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
breaks={'又……要跟臭球鞋一起洗啦……':'又……要跟臭球鞋\\N一起洗啦……','两间房，住得下我们四个？':'两间房，\\N住得下我们四个？','开工咯，把脏东西赶跑！':'开工咯，\\N把脏东西赶跑！'}
events=[];srts=[]
for i,c in enumerate(cues,1):
    t=breaks.get(c['text'],c['text']);c['display_text']=t.replace('\\N','\n')
    events.append(f'Dialogue: 0,{stamp(c["start"])},{stamp(c["end"])},Cute,,0,0,0,,{{\\an2\\pos(540,{c["y"]})\\fad(50,80)}}{t}')
    srts.append(f'{i}\n{stamp(c["start"],True)} --> {stamp(c["end"],True)}\n{c["display_text"]}\n')
ass=out/'captions.ass';ass.write_text(header+'\n'.join(events)+'\n')
(out/'captions.srt').write_text('\n'.join(srts))
(out/'caption_timing.json').write_text(json.dumps(cues,ensure_ascii=False,indent=2))
fonts=out/'fonts';fonts.mkdir(exist_ok=True);shutil.copyfile(FONT,fonts/FONT.name)
final=out/'小衣服搬家记_动画重制_v3_可爱字幕.mp4'
run([FF,'-hide_banner','-nostdin','-y','-threads','2','-i',str(silent),'-i',a.mix,'-vf',f"ass=filename='{ass}':fontsdir='{fonts}'",'-filter_threads','1','-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','fast','-crf','18','-c:a','aac','-b:a','192k','-ar','48000','-ac','2','-t',str(cursor),'-movflags','+faststart',str(final)],'subtitle_render')
run([FF,'-v','error','-nostdin','-i',str(final),'-f','null','-'],'full_decode')
print(json.dumps({'final':str(final),'duration':cursor,'shots':len(manifest),'captions':len(cues),'decode':'passed'},ensure_ascii=False))
