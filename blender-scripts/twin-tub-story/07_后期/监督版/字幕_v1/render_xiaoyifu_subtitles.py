import json,subprocess,hashlib
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
O=Path('/private/tmp/xiaoyifu_subtitles_v1')
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
P='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
src=B/'08_成片/监督版/双桶_小衣服搬家记_90秒_监督版_v1.mp4'
dst=O/'双桶_小衣服搬家记_90秒_可爱字幕版_v2.mp4'
ass=O/'小衣服搬家记_娃娃体字幕_v1.ass'
flt=f"ass=filename='{ass}':fontsdir='{O/'fonts'}'"
if not dst.exists():
 result=subprocess.run([F,'-hide_banner','-n','-threads','2','-filter_threads','1','-i',str(src),'-map','0:v:0','-map','0:a:0','-vf',flt,'-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-r','24','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:a','copy','-movflags','+faststart',str(dst)],capture_output=True,text=True)
 (O/'render.log').write_text(result.stderr)
 assert result.returncode==0,result.stderr[-2000:]
 log=result.stderr
else: log=(O/'render.log').read_text()
assert 'DFWaWaSC-W5' in log
assert 'Glyph 0x' not in log and 'Error' not in log
meta=json.loads(subprocess.check_output([P,'-v','error','-show_entries','format=duration,size:stream=codec_type,codec_name,width,height,nb_frames,r_frame_rate,sample_rate,channels','-of','json',str(dst)]))
v=next(x for x in meta['streams'] if x['codec_type']=='video')
assert v['nb_frames']=='2160' and v['width']==1080 and v['height']==1920
assert abs(float(meta['format']['duration'])-90)<.01
def audio_hash(p):
 return subprocess.check_output([F,'-v','error','-i',str(p),'-map','0:a:0','-c:a','copy','-f','hash','-hash','sha256','-'],text=True).strip()
ah0=audio_hash(src);ah1=audio_hash(dst);assert ah0==ah1
dec=subprocess.run([F,'-v','error','-threads','2','-i',str(dst),'-f','null','-'],capture_output=True,text=True)
assert dec.returncode==0 and not dec.stderr.strip(),dec.stderr
captions=json.loads((O/'字幕时间与样式_v1.json').read_text())
assert captions['merged_caption_count']==21
for x,y in zip(captions['cues'],captions['cues'][1:]):assert x['end']<=y['start']+.001
report={'output':str(dst),'metadata':meta,'font_selected':'DFWaWaSC-W5 (Wawati SC)','font_fallback_missing_glyphs':False,'captions':21,'dialogue_lines':27,'audio_original_hash':ah0,'audio_output_hash':ah1,'audio_bitstream_unchanged':True,'decode_errors':dec.stderr,'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'output_sha256':hashlib.sha256(dst.read_bytes()).hexdigest()}
(O/'字幕版验证_v2.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps({'file':str(dst),'seconds':meta['format']['duration'],'font':report['font_selected'],'captions':21,'audio_bitstream_unchanged':True,'bytes':dst.stat().st_size},ensure_ascii=False))
