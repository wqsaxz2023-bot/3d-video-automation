#!/usr/bin/env python3
"""Publish reviewed v3 outputs without replacing pre-existing unequal files."""
from pathlib import Path
import hashlib,json,shutil,subprocess
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
R=Path('/private/tmp/xiaoyifu_v3_render')
M=Path('/private/tmp/xiaoyifu_v3_mix_lead')
O=B/'08_成片/动画重制_v3'
P=B/'07_后期/动画重制_v3/交付_45秒_v1'
S=B/'00_剧本/动画重制_v3'
FP='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
copied=[]
def put(src,dest):
    src=Path(src);dest=Path(dest)
    if not src.is_file():raise FileNotFoundError(src)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():
        if sha(dest)!=sha(src):raise RuntimeError('Refusing overwrite '+str(dest))
    else:shutil.copyfile(src,dest)
    if sha(src)!=sha(dest):raise RuntimeError('Hash mismatch '+str(dest))
    copied.append({'path':str(dest),'bytes':dest.stat().st_size,'sha256':sha(dest)})
final=O/'双桶_小衣服搬家记_45秒_动画重制_v3.mp4'
put(R/'小衣服搬家记_动画重制_v3_可爱字幕.mp4',final)
put('/private/tmp/xiaoyifu_v3_delivery_notes.md',O/'交付说明.md')
put('/private/tmp/xiaoyifu_v3_delivery_notes.md',S/'导演执行稿_v3_45秒定剪.md')
for name in ['MIX.wav','DIALOGUE.wav','BGM.wav','SFX.wav','report.json']:
    put(M/name,P/'声音'/name)
for name in ['edit_manifest.json','captions.ass','captions.srt','caption_timing.json']:
    put(R/name,P/name)
put('/private/tmp/xiaoyifu_v3_edit.json',P/'剪辑与声音时间表.json')
put('/private/tmp/xiaoyifu_v3_audio_catalog.json',P/'音频素材目录.json')
for src in ['/private/tmp/render_xiaoyifu_v3.py','/private/tmp/plan_xiaoyifu_v3.py','/private/tmp/mix_xiaoyifu_v3.py','/private/tmp/publish_xiaoyifu_v3.py']:
    put(src,P/'复现脚本'/Path(src).name)
for src in ['/private/tmp/xiaoyifu_v3_caption_contact.jpg','/private/tmp/xiaoyifu-v3-finalranges-review/独立剪段复核.md','/private/tmp/xiaoyifu-v3-finalranges-review/D01_独立目视结论.md','/private/tmp/xiaoyifu_batchD_audit/report.md','/private/tmp/xiaoyifu-v3-final-film-review/45秒成片_独立视觉验收.md']:
    if Path(src).is_file():put(src,P/'验收'/Path(src).name)
if Path('/private/tmp/xiaoyifu_v3_product_final_qc/report.md').is_file():
    put('/private/tmp/xiaoyifu_v3_product_final_qc/report.md',P/'验收/成片产品与字幕复核.md')
for src,dest in [('/private/tmp/xiaoyifu_v3_audio_review.md','初版混音复核_已修正合句.md'),('/private/tmp/xiaoyifu_v3_lead_tail_audit/review.md','末句主声版复核.md'),('/private/tmp/xiaoyifu_v3_lead_tail_audit/tail_asr.json','末句ASR_无效回显记录.json')]:
    if Path(src).is_file():put(src,P/'验收'/dest)
probe=json.loads(subprocess.check_output([FP,'-v','error','-show_streams','-show_format','-of','json',str(final)]))
video=next(x for x in probe['streams'] if x['codec_type']=='video')
audio=next(x for x in probe['streams'] if x['codec_type']=='audio')
assert video['width']==1080 and video['height']==1920 and video['avg_frame_rate']=='24/1'
assert abs(float(probe['format']['duration'])-45)<.05
assert audio['sample_rate']=='48000' and audio['channels']==2
report={'final':str(final),'duration_seconds':float(probe['format']['duration']),'video':{k:video.get(k) for k in ['codec_name','width','height','avg_frame_rate','nb_frames']},'audio':{k:audio.get(k) for k in ['codec_name','sample_rate','channels']},'all_published_files_hash_verified':True,'files':copied}
target=O/'交付文件核验.json'
if target.exists():raise RuntimeError('Existing publication manifest; verify before new publication')
target.write_text(json.dumps(report,ensure_ascii=False,indent=2))
assert json.loads(target.read_text())['final']==str(final)
print(json.dumps({k:v for k,v in report.items() if k!='files'},ensure_ascii=False))
