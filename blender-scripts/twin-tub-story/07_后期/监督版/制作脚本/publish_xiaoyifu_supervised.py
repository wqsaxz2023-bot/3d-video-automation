import hashlib,json,shutil,subprocess
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
T=Path('/private/tmp/xiaoyifu_final')
final=T/'双桶_小衣服搬家记_90秒_监督版_v1.mp4'
assert final.exists(), 'Final video has not been rendered'
out=B/'08_成片/监督版';out.mkdir(parents=True,exist_ok=True)
shots=B/'06_视频片段/监督版/入选定稿';shots.mkdir(parents=True,exist_ok=True)
scripts=B/'07_后期/监督版/制作脚本';scripts.mkdir(parents=True,exist_ok=True)
notes=B/'00_剧本/监督版';notes.mkdir(parents=True,exist_ok=True)
repairs=B/'06_视频片段/监督版/剪辑修复';repairs.mkdir(parents=True,exist_ok=True)
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
copied=[]
def cp(src,dest):
 src=Path(src);dest=Path(dest)
 if dest.exists():
  assert digest(src)==digest(dest), f'Refusing to overwrite {dest}'
 else:shutil.copy2(src,dest)
 assert digest(src)==digest(dest)
 copied.append({'path':str(dest),'sha256':digest(dest),'bytes':dest.stat().st_size})
 return str(dest)

manifest=json.loads((T/'selected_shots.json').read_text())
for row in manifest:
 row['delivered_clip']=cp(row['normalized'],shots/(row['shot']+'.mp4'))
 source=Path(row['source'])
 if str(source).startswith('/private/tmp/'):
  row['source']=cp(source,repairs/source.name)
 row.pop('normalized',None)
video=cp(final,out/final.name)
cp(T/'VISUAL_90s_breeze_720x1280.mp4',out/'画面无声_90秒_v1.mp4')
for name in ['render_xiaoyifu_editorial.py','render_xiaoyifu_control.py','render_xiaoyifu_breeze.py','assemble_xiaoyifu_supervised.py','publish_xiaoyifu_supervised.py','verify_xiaoyifu_final.py']:
 cp(Path('/private/tmp')/name,scripts/name)
cp('/private/tmp/xiaoyifu-production-notes.md',notes/'制作记录_v1.md')
cp(T/'final_verification.json',out/'成片验证_v1.json')
P='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffprobe'
meta=json.loads(subprocess.check_output([P,'-v','error','-show_entries','format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels','-of','json',video]))
delivery={'video':video,'video_metadata':meta,'shots':manifest,'copied_files':copied,'status':'监督试看版；见制作记录的动作简化和听感验收边界'}
p=out/'交付清单_v1.json'
if p.exists():raise RuntimeError(f'Refusing to overwrite {p}')
p.write_text(json.dumps(delivery,ensure_ascii=False,indent=2))
print(json.dumps({'video':video,'files_verified':len(copied),'duration':meta['format']['duration'],'delivery_manifest':str(p)},ensure_ascii=False))
