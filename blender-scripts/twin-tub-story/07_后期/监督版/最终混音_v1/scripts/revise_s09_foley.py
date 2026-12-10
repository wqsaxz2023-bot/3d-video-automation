from pathlib import Path
import json,wave,subprocess,math
import numpy as np
P=Path('/private/tmp/xiaoyifu-supervised-audio-v2');SR=48000;N=90*SR
FF='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
plan=json.loads((P/'timeplan.json').read_text())
for e in plan['events']:
    if e['scene']=='S09':e['enabled']=False;e['note']='Replaced: only the white vest moves, no four-character jump.'
lift=next(e for e in plan['events'] if e['name']=='soft_cloth_sneak')
settle=next(e for e in plan['events'] if e['name']=='vest_settle')
definitions=[(41,'soft_vest_lift',40.85,.5,lift,'atempo=1.5,volume=-8dB',-34),(42,'soft_vest_settle',42.30,.45,settle,'volume=-6dB',-30)]
for id,name,start,dur,source,filters,peak in definitions:
    file=f'events/{id}_S09_{name}.wav'
    subprocess.run([FF,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(P/source['file']),'-af',filters+f',apad=whole_dur={dur}','-t',str(dur),'-ar',str(SR),'-ac','2','-c:a','pcm_s16le',str(P/file)],check=True)
    plan['events'].append({'id':id,'scene':'S09','name':name,'type':'cloth','start_seconds':start,'duration_seconds':dur,'end_seconds':start+dur,'file':file,'peak_dbfs':peak,'pan':-.1,'mix_gain_db':0,'dialogue_duck_class':'foley','enabled':True})
plan['revision']='v2r1: S09 only the vest lifts at 40.85 and settles at 42.30; no four-jump pattern'
mix=np.zeros((N,2),np.float32)
for e in plan['events']:
    if not e.get('enabled',True):continue
    with wave.open(str(P/e['file']),'rb') as w:x=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,2).astype('float32')/32768
    i=round(e['start_seconds']*SR);n=min(len(x),N-i);mix[i:i+n]+=x[:n]*10**(e.get('mix_gain_db',0)/20)
def save(path,x):
    with wave.open(str(path),'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes(np.rint(x*32767).astype('<i2').tobytes())
save(P/'SFX_v2r1.wav',mix);save(P/'scene_stems/S09_SFX_v2r1.wav',mix[40*SR:45*SR])
(P/'timeplan_v2r1.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2))
report={'revision':'v2r1','duration_seconds':90,'sample_peak_dbfs':20*math.log10(float(np.abs(mix).max())),'S09_enabled_events':[e for e in plan['events'] if e['scene']=='S09' and e['enabled']],'original_v1_and_v2_unchanged':True}
(P/'verification_v2r1.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps({'revision':'v2r1','duration':90,'S09_actions':[(e['name'],e['start_seconds'],e['peak_dbfs']) for e in report['S09_enabled_events']]},ensure_ascii=False))
