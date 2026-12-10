import glob, os, json
os.environ.setdefault('HF_HUB_OFFLINE','1')
from faster_whisper import WhisperModel
here=os.path.dirname(os.path.abspath(__file__))
res={}
for size in ['small','base']:
    snap=glob.glob(os.path.expanduser(f'~/Desktop/川科特视频剪辑/runtime/whisper-cache/hub/models--Systran--faster-whisper-{size}/snapshots/*'))[0]
    m=WhisperModel(snap,device='cpu',compute_type='int8')
    for wav in sorted(glob.glob(os.path.join(here,'C14a_*.wav'))):
        name=os.path.basename(wav)[:-4]; target={'C14a_A':'上回就瞅见了','C14a_B':'上回就看见了'}[name]
        out={}
        for mode,prompt in [('无提示','以下是普通话对白，简体中文。'),('有提示','以下是普通话对白，简体中文。台词：'+target+'。')]:
            segs,_=m.transcribe(wav,language='zh',beam_size=5,initial_prompt=prompt,word_timestamps=True)
            segs=list(segs)
            out[mode]=(''.join(s.text for s in segs), [(w.word,round(w.probability,2)) for s in segs for w in (s.words or [])])
        res[f'{size}:{name}']=out
        print(size,name,'| 无提示:',out['无提示'][0],'| 有提示:',out['有提示'][0],flush=True)
json.dump(res,open(os.path.join(here,'verify.json'),'w'),ensure_ascii=False,indent=1)
print('DONE')
