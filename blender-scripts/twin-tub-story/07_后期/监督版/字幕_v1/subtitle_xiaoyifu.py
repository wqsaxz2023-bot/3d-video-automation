import json,struct,shutil,subprocess,hashlib
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
O=Path('/private/tmp/xiaoyifu_subtitles_v1');O.mkdir(exist_ok=True)
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
VIDEO=B/'08_成片/监督版/双桶_小衣服搬家记_90秒_监督版_v1.mp4'
FONT=Path('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/37618f984b05fb22375ca0987912653aba363389.asset/AssetData/WawaSC-Regular.otf')
data=FONT.read_bytes();nt=struct.unpack_from('>H',data,4)[0]
tables={}
for i in range(nt):
 tag,check,off,size=struct.unpack_from('>4sIII',data,12+i*16);tables[tag]=(off,size)
off,size=tables[b'name']; fmt,count,strings=struct.unpack_from('>HHH',data,off)
names={}
for i in range(count):
 platform,enc,lang,nid,length,offset=struct.unpack_from('>HHHHHH',data,off+6+i*12)
 raw=data[off+strings+offset:off+strings+offset+length]
 try:s=raw.decode('utf-16-be' if platform in [0,3] else 'mac_roman')
 except UnicodeDecodeError:continue
 names.setdefault(nid,[]).append(s)
family=next((s for s in names.get(1,[]) if s=='Wawati SC'),None)
assert family,(names.get(1),names.get(4))
fontdir=O/'fonts';fontdir.mkdir(exist_ok=True);shutil.copyfile(FONT,fontdir/FONT.name)
mix=json.loads((B/'07_后期/监督版/最终混音_v1/mix_verification.json').read_text())
groups={}
for row in mix['lines']:
 key=(row['shot'],row['text']) if row['chorus'] else (row['id'],row['text'])
 if key not in groups:
  groups[key]={'ids':[],'shot':row['shot'],'text':row['text'],'actual_start':row['actual_start'],'actual_end':row['actual_end']}
 g=groups[key];g['ids'].append(row['id']);g['actual_start']=min(g['actual_start'],row['actual_start']);g['actual_end']=max(g['actual_end'],row['actual_end'])
cues=sorted(groups.values(),key=lambda x:x['actual_start'])
for c in cues:
 shot=int(c['shot'][1:]);c['start']=max((shot-1)*5,c['actual_start']-.04);c['end']=min(shot*5-.02,c['actual_end']+.18)
for left,right in zip(cues,cues[1:]):
 if left['end']>right['start']:
  boundary=(left['actual_end']+right['actual_start'])/2
  left['end']=boundary;right['start']=boundary

def ass_time(t):
 cs=round(t*100);return f'{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}'
def srt_time(t):
 ms=round(t*1000);return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'
breaks={
 '又……要跟臭球鞋一起洗啦……':'又……要跟臭球鞋\\N一起洗啦……',
 '贴身的在上，袜子在下。':'贴身的在上，\\N袜子在下。',
}
header='''[Script Info]
Title: 小衣服搬家记·娃娃体字幕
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
events=[];srts=[]
for i,c in enumerate(cues,1):
 text=breaks.get(c['text'],c['text']);c['display_text']=text.replace('\\N','\n')
 assert text.replace('\\N','')==c['text']
 y=1470 if c['shot'] in ['S10','S11'] else 1715
 c['position']=[540,y]
 events.append(f"Dialogue: 0,{ass_time(c['start'])},{ass_time(c['end'])},Cute,,0,0,0,,{{\\an2\\pos(540,{y})\\fad(60,80)}}{text}")
 srts.append(f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['display_text']}\n")
(O/'小衣服搬家记_娃娃体字幕_v1.ass').write_text(header+'\n'.join(events)+'\n')
(O/'小衣服搬家记_字幕_v1.srt').write_text('\n'.join(srts))
(O/'字幕时间与样式_v1.json').write_text(json.dumps({'source_video':str(VIDEO),'font_family':family,'font_source':str(FONT),'font_sha256':hashlib.sha256(data).hexdigest(),'font_names':{str(k):list(dict.fromkeys(v)) for k,v in names.items() if k in [1,2,4,6]},'font_size':76,'position':[540,1715],'stroke_px':4.5,'dialogue_count':27,'merged_caption_count':len(cues),'cues':cues},ensure_ascii=False,indent=2))
ass=str(O/'小衣服搬家记_娃娃体字幕_v1.ass')
flt=f"ass=filename='{ass}':fontsdir='{fontdir}'"
for t in [7,46.5,52.5,61.0,86.2,89.0]:
 target=O/f'preview_final_{t}.png'
 if target.exists():continue
 run=subprocess.run([F,'-hide_banner','-loglevel','info','-n','-threads','2','-filter_threads','1','-i',str(VIDEO),'-ss',str(t),'-vf',flt,'-frames:v','1','-update','1',str(target)],capture_output=True,text=True)
 (O/f'preview_final_{t}.log').write_text(run.stderr)
 assert run.returncode==0,run.stderr[-2000:]
 print(t, '\n'.join(line for line in run.stderr.splitlines() if 'fontselect' in line or 'Glyph' in line),flush=True)
print(json.dumps({'font':family,'captions':len(cues),'ass':ass,'srt':str(O/'小衣服搬家记_字幕_v1.srt')},ensure_ascii=False))
