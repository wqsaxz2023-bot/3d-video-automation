import json, subprocess
from pathlib import Path

B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
O=Path('/private/tmp/xiaoyifu_editorial'); O.mkdir(exist_ok=True)
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
BASE=[F,'-hide_banner','-loglevel','error','-n','-threads','2','-filter_threads','1','-filter_complex_threads','1']
ENC=['-an','-c:v','libx264','-preset','medium','-crf','17','-pix_fmt','yuv420p','-r','24','-t','5','-movflags','+faststart']
SCALE='scale=720:1280:flags=lanczos,setsar=1,fps=24'
manifest=[]
def run(name,inputs,filters,detail,complex=False):
    out=O/(name+'.mp4')
    if not out.exists():
        cmd=BASE+inputs+(['-filter_complex',filters,'-map','[out]'] if complex else ['-vf',filters])+ENC+[str(out)]
        subprocess.run(cmd,check=True)
    manifest.append({'shot':name,'path':str(out),'detail':detail})
    print(name, out.stat().st_size, flush=True)

run('S01_editorial',['-i',str(B/'06_视频片段/搬家记/S01_v2.mp4')],SCALE,'Audited Muse S01_v2, original audio removed.')
run('S03_editorial',['-loop','1','-framerate','24','-i','/private/tmp/twinwasher_video_audit/S04_v4_start.png'],SCALE,'Intentional dialogue hold from S04 actual first frame; exact approved map and garments, no unfolding.')
run('S04_editorial',['-i',str(B/'06_视频片段/搬家记/S04_v4.mp4')],SCALE,'Audited Muse S04_v4; original audio removed.')
run('S06_editorial',['-i',str(B/'06_视频片段/搬家记/S05_v2.mp4')],SCALE,'Audited Muse S05_v2 cat scene; original audio removed.')

first=str(B/'05_首尾帧_v2/K06_首帧.png'); last=str(B/'05_首尾帧_v2/K06_尾帧.png')
fil=f'[0:v]{SCALE},format=yuv420p[a];[1:v]{SCALE},format=yuv420p[b];[a][b]blend=all_expr=\'A*(1-min(1,max(0,(T-1.6)/0.9)))+B*min(1,max(0,(T-1.6)/0.9))\'[out]'
run('S08_editorial',['-loop','1','-framerate','24','-i',first,'-loop','1','-framerate','24','-i',last],fil,'Post-produced 0.9s focus transition between registered approved stills; fixed machine, not generative deformation.',True)

src=str(B/'06_视频片段/监督版/S09_v1.mp4')
fil=f'[0:v]trim=start=0:end=1.25,setpts=PTS-STARTPTS,{SCALE},split[a][b];[b]reverse,setpts=PTS-STARTPTS[r];[a][r]concat=n=2:v=1:a=0,tpad=stop_mode=clone:stop_duration=2.5[out]'
run('S09_editorial',['-i',src],fil,'Uses audited first 1.25s and reverse return, then still reaction hold; only vest makes small lift, no flying.',True)
run('S16_editorial',['-i',str(B/'06_视频片段/搬家记/S01_v2.mp4')],SCALE,'Visual callback to opening washer, shoe speaks off screen without new facial features.')
run('S17_editorial',['-loop','1','-framerate','24','-i',str(B/'05_首尾帧_v2/K14.png')],SCALE,'Intentional locked product shot with voice-over; exact approved still.')
(O/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
