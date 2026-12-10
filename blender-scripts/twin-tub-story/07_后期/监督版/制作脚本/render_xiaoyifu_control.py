import json, subprocess
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
O=Path('/private/tmp/xiaoyifu_control'); O.mkdir(exist_ok=True)
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
base=[F,'-hide_banner','-loglevel','error','-n','-threads','2','-filter_threads','1','-filter_complex_threads','1']
enc=['-an','-c:v','libx264','-preset','medium','-crf','17','-pix_fmt','yuv420p','-r','24','-t','5','-movflags','+faststart']
sc='scale=720:1280:flags=lanczos,setsar=1,fps=24'
def run(name,ins,fil):
 p=O/(name+'.mp4')
 if not p.exists(): subprocess.run(base+ins+['-filter_complex',fil,'-map','[out]']+enc+[str(p)],check=True)
 print(name,p.stat().st_size,flush=True)
src=str(B/'06_视频片段/监督版/S02_v2.mp4')
run('S02_control',['-i',src],f'[0:v]trim=start=0:end=1.25,setpts=PTS-STARTPTS,{sc},split[a][b];[b]reverse,setpts=PTS-STARTPTS[r];[a][r]concat=n=2:v=1:a=0,tpad=stop_mode=clone:stop_duration=2.5[out]')

refs=B/'05_首尾帧_v2/监督版补帧'
ins=['-loop','1','-framerate','24','-i',str(refs/'S07_背景_无角色.png'),'-loop','1','-framerate','24','-i',str(refs/'S07_角色透明层.png')]
# Entire cutout layer is translated rigidly; all garment pixels and ratios stay fixed.
x="-40+48*min(1,max(0,(floor(t*12)/12-0.4)/3.8))"
y="-2*abs(sin(2*PI*(floor(t*12)/12-0.4)*2))*between(t,0.4,4.2)"
# Soft floor-contact shadows, computed once and looped as a video layer.
alpha='+'.join(f'38*exp(-pow((X-{cx})/{rx},2)-pow((Y-979)/9,2))' for cx,rx in [(131,70),(319,76),(530,103),(774,115)])
fil=f"[0:v]format=rgba[bg];[1:v]format=rgba[chars];color=c=black@0:s=941x1672:r=24:d=0.041667,format=rgba,geq=r='0':g='0':b='0':a='{alpha}',loop=loop=-1:size=1:start=0,setpts=N/24/TB[shadow];[bg][shadow]overlay=x='{x}':y=0:format=auto[base];[base][chars]overlay=x='{x}':y='{y}':format=auto,{sc}[out]"
run('S07_control',ins,fil)

for shot,ref in [('S12_control','05_首尾帧_v2/K10_尾帧.png'),('S15_control','05_首帧/C10.png')]:
 run(shot,['-loop','1','-framerate','24','-i',str(B/ref)],f'[0:v]{sc}[out]')

(O/'methods.json').write_text(json.dumps({
 'S02_control':'Audited Muse prefix 0–1.25s, reverse recovery, reaction hold; discards fall/deformation.',
 'S07_control':'Built-in imagegen background plate and transparent garment group, rigid 48-pixel rightward travel, 2-pixel step lift; source bodies never warped; contact shadows are video effects.',
 'S12_control':'Approved lower-drum tail frame holds; entry action omitted to preserve socks and machine.',
 'S15_control':'Approved drying still holds; breeze SFX conveys moment without altered eyes.'},ensure_ascii=False,indent=2))
