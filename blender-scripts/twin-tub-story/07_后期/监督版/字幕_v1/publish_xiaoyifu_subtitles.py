import hashlib,json,shutil,subprocess
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
T=Path('/private/tmp/xiaoyifu_subtitles_v1')
V=B/'08_成片/监督版'
S=B/'07_后期/监督版/字幕_v1';S.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def copy(src,dst):
 if dst.exists():assert sha(src)==sha(dst),f'Refusing overwrite: {dst}'
 else:shutil.copy2(src,dst)
 assert sha(src)==sha(dst)
 return {'path':str(dst),'sha256':sha(dst),'bytes':dst.stat().st_size}
name='双桶_小衣服搬家记_90秒_可爱字幕版_v2.mp4'
items=[copy(T/name,V/name)]
for f in ['小衣服搬家记_娃娃体字幕_v1.ass','小衣服搬家记_字幕_v1.srt','字幕时间与样式_v1.json','字幕版验证_v2.json']:
 items.append(copy(T/f,S/f))
for f in ['subtitle_xiaoyifu.py','render_xiaoyifu_subtitles.py','publish_xiaoyifu_subtitles.py']:
 items.append(copy(Path('/private/tmp')/f,S/f))
P='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
probe=json.loads(subprocess.check_output([P,'-v','error','-show_entries','format=duration,size:stream=codec_type,codec_name,width,height,nb_frames,r_frame_rate,sample_rate,channels','-of','json',str(V/name)]))
assert probe['format']['duration']=='90.000000'
manifest=S/'字幕交付清单_v1.json'
if not manifest.exists():manifest.write_text(json.dumps({'output':str(V/name),'font':'Wawati SC / 娃娃体','captions':21,'source_dialogue_lines':27,'files':items,'target_probe':probe,'audio_bitstream_unchanged':True},ensure_ascii=False,indent=2))
print(json.dumps({'video':str(V/name),'verified_files':len(items),'seconds':probe['format']['duration'],'subtitle_directory':str(S)},ensure_ascii=False))
