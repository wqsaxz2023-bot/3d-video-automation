import argparse,json,subprocess,hashlib
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
O=Path('/private/tmp/xiaoyifu_final'); O.mkdir(exist_ok=True)
N=O/'normalized';N.mkdir(exist_ok=True)
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
P='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
ap=argparse.ArgumentParser();ap.add_argument('--audio');ap.add_argument('--breeze',action='store_true');a=ap.parse_args()
E=Path('/private/tmp/xiaoyifu_editorial'); C=Path('/private/tmp/xiaoyifu_control'); M=B/'06_视频片段/监督版/受控合成'
selected={
 'S01':E/'S01_editorial.mp4','S02':C/'S02_control.mp4','S03':E/'S03_editorial.mp4','S04':E/'S04_editorial.mp4',
 'S05':M/'S05_control.mp4','S06':E/'S06_editorial.mp4','S07':C/'S07_control.mp4','S08':E/'S08_editorial.mp4',
 'S09':E/'S09_editorial.mp4','S10':M/'S10_control.mp4','S11':M/'S11_control.mp4','S12':C/'S12_control.mp4',
 'S13':M/'S13_control.mp4','S14':M/'S14_control.mp4','S15':C/('S15_breeze_v4.mp4' if a.breeze else 'S15_control.mp4'),
 'S16':E/'S16_editorial.mp4','S17':E/'S17_editorial.mp4','S18':C/'S18_control.mp4'}
methods={
 'S01':'Muse generated reusable clip','S02':'Muse stable prefix + reverse and hold','S03':'Intentional map still dialogue shot',
 'S04':'Muse generated reusable map clip','S05':'Muse controlled garment-layer rise','S06':'Muse generated reusable cat clip',
 'S07':'Imagegen alpha layers + rigid travel','S08':'Approved still focus dissolve','S09':'Muse stable prefix + reverse return',
 'S10':'Approved upper-drum still','S11':'Approved open/closed hard cut at 51.0s','S12':'Approved lower-drum still',
 'S13':'Muse controlled steam overlay','S14':'Muse controlled bubble overlay','S15':'Rigid breeze alpha animation' if a.breeze else 'Approved drying still',
 'S16':'Muse opening callback','S17':'Approved product still','S18':'Approved closing product still'}
def run(args):
 subprocess.run([F,'-hide_banner','-loglevel','error','-n','-threads','2','-filter_threads','1']+args,check=True)
manifest=[]
for i,(shot,src) in enumerate(selected.items()):
 assert src.exists(),src
 dest=N/(shot+('_breeze' if shot=='S15' and a.breeze else '')+'.mp4')
 h=hashlib.sha256(src.read_bytes()).hexdigest()
 stamp=dest.with_suffix('.source')
 if dest.exists() and stamp.exists() and stamp.read_text()!=h: raise RuntimeError(f'Selection changed: {shot}, use a fresh normalized directory')
 if not dest.exists():
  run(['-i',str(src),'-vf','scale=720:1280:flags=lanczos,setsar=1,fps=24','-an','-t','5','-c:v','libx264','-preset','medium','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(dest)])
  stamp.write_text(h)
 info=json.loads(subprocess.check_output([P,'-v','error','-show_entries','format=duration:stream=width,height,r_frame_rate,nb_frames,codec_type','-of','json',str(dest)]))
 assert abs(float(info['format']['duration'])-5)<.01,info
 assert info['streams'][0]['nb_frames']=='120',info
 manifest.append({'shot':shot,'start':i*5,'end':i*5+5,'source':str(src),'source_sha256':h,'normalized':str(dest),'method':methods[shot]})
 print(shot,'verified',flush=True)
(O/'selected_shots.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
concat=O/('concat_breeze.txt' if a.breeze else 'concat.txt');concat.write_text(''.join("file '"+row['normalized']+"'\n" for row in manifest))
visual=O/('VISUAL_90s_breeze_720x1280.mp4' if a.breeze else 'VISUAL_90s_720x1280.mp4')
if not visual.exists():run(['-f','concat','-safe','0','-i',str(concat),'-c','copy','-movflags','+faststart',str(visual)])
print('VISUAL',visual,flush=True)
if a.audio:
 audio=Path(a.audio);assert audio.exists()
 final=O/'双桶_小衣服搬家记_90秒_监督版_v1.mp4'
 if not final.exists():
  run(['-i',str(visual),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-vf','scale=1080:1920:flags=lanczos,setsar=1','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-r','24','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:a','aac','-b:a','256k','-ar','48000','-ac','2','-t','90','-movflags','+faststart',str(final)])
 print('FINAL',final,flush=True)
