import json,re,subprocess
from pathlib import Path
V=Path('/private/tmp/xiaoyifu_final/双桶_小衣服搬家记_90秒_监督版_v1.mp4')
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
P='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
meta=json.loads(subprocess.check_output([P,'-v','error','-show_entries','format=duration,size:stream=index,codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels','-of','json',str(V)]))
video=next(s for s in meta['streams'] if s['codec_type']=='video')
audio=next(s for s in meta['streams'] if s['codec_type']=='audio')
assert video['width']==1080 and video['height']==1920 and video['nb_frames']=='2160'
assert video['r_frame_rate']=='24/1' and abs(float(meta['format']['duration'])-90)<.05
assert audio['codec_name']=='aac' and audio['sample_rate']=='48000' and audio['channels']==2
assert len(meta['streams'])==2
decode=subprocess.run([F,'-hide_banner','-v','error','-threads','2','-i',str(V),'-f','null','-'],capture_output=True,text=True)
assert decode.returncode==0 and not decode.stderr.strip(),decode.stderr
scan=subprocess.run([F,'-hide_banner','-threads','2','-i',str(V),'-vf','blackdetect=d=0.1:pix_th=0.02:pic_th=0.98','-af','loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True)
assert scan.returncode==0,scan.stderr[-2000:]
blocks=re.findall(r'\{\s*"input_i".*?\}',scan.stderr,re.S)
assert blocks,scan.stderr[-2000:]
levels=json.loads(blocks[-1])
blacks=[line for line in scan.stderr.splitlines() if 'black_start:' in line]
assert not blacks,blacks
assert float(levels['input_tp'])<=-1.0,levels
result={'file':str(V),'metadata':meta,'decode_errors':decode.stderr,'black_intervals':blacks,'encoded_audio_loudness':levels,'checks_pass':True,'review_scope':'Container/decode/black-frame/audio levels; visual review separately sampled, five voice lines pending listening.'}
(V.parent/'final_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps({'duration':meta['format']['duration'],'resolution':[1080,1920],'frames':2160,'audio_lufs':levels['input_i'],'audio_true_peak_dbtp':levels['input_tp'],'black_intervals':blacks,'decode_errors':decode.stderr,'bytes':V.stat().st_size},ensure_ascii=False))
