import json, glob, os, sys
from faster_whisper import WhisperModel
os.environ.setdefault('HF_HUB_OFFLINE','1')
here = os.path.dirname(os.path.abspath(__file__))
snap = glob.glob(os.path.expanduser('~/Desktop/川科特视频剪辑/runtime/whisper-cache/hub/models--Systran--faster-whisper-small/snapshots/*'))[0]
m = WhisperModel(snap, device='cpu', compute_type='int8')
out = {}
for wav in sorted(glob.glob(os.path.join(here, '*.wav'))):
    segs, info = m.transcribe(wav, language='zh', word_timestamps=True, vad_filter=False, beam_size=5,
                              initial_prompt='以下是普通话对白，简体中文。')
    out[os.path.basename(wav)] = [dict(s=round(s.start,2), e=round(s.end,2), t=s.text,
        w=[(round(w.start,2), round(w.end,2), w.word, round(w.probability,2)) for w in (s.words or [])]) for s in segs]
    print(os.path.basename(wav), [x['t'] for x in out[os.path.basename(wav)]], flush=True)
json.dump(out, open(os.path.join(here, 'asr_result.json'), 'w'), ensure_ascii=False, indent=1)
print('DONE')
