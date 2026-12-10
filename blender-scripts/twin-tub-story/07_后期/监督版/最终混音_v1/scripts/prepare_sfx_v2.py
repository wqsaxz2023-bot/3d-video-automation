#!/usr/bin/env python3
"""Align foley to the supervised edit, preserving the original audio delivery."""
from pathlib import Path
import json,shutil,wave,subprocess,math
import numpy as np
SRC=Path('/private/tmp/xiaoyifu-supervised-audio')
DST=Path('/private/tmp/xiaoyifu-supervised-audio-v2')
FF='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
SR=48000;N=90*SR
DST.mkdir(exist_ok=True);(DST/'events').mkdir(exist_ok=True);(DST/'scene_stems').mkdir(exist_ok=True)
shutil.copy2(SRC/'BGM.wav',DST/'BGM.wav')
plan=json.loads((SRC/'timeplan.json').read_text())
for e in plan['events']:
    shutil.copy2(SRC/e['file'],DST/e['file'])
    e['enabled']=True
    if e['scene']=='S05':
        e['start_seconds']=22.20;e['mix_gain_db']=-5
        e['note']='Very soft rim touch at the end of the upward peek, not a landing.'
    if e['scene']=='S07':
        k=int(e['name'].split('_')[-1])-1
        e['start_seconds']=[30.40,31.25,32.15,33.00,33.90][k]
    if e['scene']=='S09':
        k=int(e['name'].split('_')[-1])-1
        e['start_seconds']=41.80+k*.06
    if e['scene']=='S11':
        e['start_seconds']=51.00;e['mix_gain_db']=2;e['dialogue_duck_db']=4
        e['note']='Latch synchronized to exact 51.00 s hard-cut closure; speech still takes priority.'
    if e['scene'] in ['S10','S12']:
        e['enabled']=False;e['note']='Static seated-in-drum shot; no fictional tugging, seat impact or landing.'
    e['end_seconds']=e['start_seconds']+e['duration_seconds']
clothsrc=next(SRC/e['file'] for e in plan['events'] if e['name']=='basket_cloth_rustle')
clothdst=DST/'events'/'40_S05_soft_cloth_rise.wav'
subprocess.run([FF,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(clothsrc),'-af','atempo=1.5,volume=-3dB,afade=t=in:d=0.10,afade=t=out:st=1.60:d=0.20,apad=whole_dur=1.8','-t','1.8','-ar',str(SR),'-ac','2','-c:a','pcm_s16le',str(clothdst)],check=True)
plan['events'].append({'id':40,'scene':'S05','name':'soft_cloth_rise','type':'cloth','start_seconds':20.50,'duration_seconds':1.8,'end_seconds':22.30,'file':'events/40_S05_soft_cloth_rise.wav','peak_dbfs':-26,'pan':-.2,'mix_gain_db':0,'dialogue_duck_class':'foley','enabled':True,'note':'Soft cloth motion from 20.5 to 22.3 s; no impact.'})
plan['revision']='v2: synchronized to supervised 18-shot visual edit'
plan['previous_version']=str(SRC/'timeplan.json')
mix=np.zeros((N,2),np.float32)
for e in plan['events']:
    if not e['enabled']:continue
    with wave.open(str(DST/e['file']),'rb') as w:x=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,2).astype('float32')/32768
    i=round(e['start_seconds']*SR);n=min(len(x),N-i)
    mix[i:i+n]+=x[:n]*10**(e.get('mix_gain_db',0)/20)
def save(path,x):
    assert np.abs(x).max()<1
    with wave.open(str(path),'wb') as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes(np.rint(x*32767).astype('<i2').tobytes())
save(DST/'SFX.wav',mix)
for n in range(18):save(DST/'scene_stems'/f'S{n+1:02d}_SFX.wav',mix[n*5*SR:(n+1)*5*SR])
(DST/'timeplan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2))
report={'duration_seconds':90,'sample_rate':SR,'channels':2,'pcm_bits':16,'sample_peak_dbfs':20*math.log10(float(np.abs(mix).max())),'active_events':sum(e['enabled'] for e in plan['events']),'retained_disabled_events':sum(not e['enabled'] for e in plan['events']),'original_version_unchanged':True,'output':str(DST)}
(DST/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False))
