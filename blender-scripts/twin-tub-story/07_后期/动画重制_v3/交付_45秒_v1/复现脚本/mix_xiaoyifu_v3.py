#!$HOME/Desktop/川科特视频剪辑/runtime/tts-mac/bin/python
"""Offline, non-destructive v3 dialogue/music/SFX mixer. Never runs at import.

Run with the installed runtime:
  $HOME/Desktop/川科特视频剪辑/runtime/tts-mac/bin/python -B \
    /private/tmp/mix_xiaoyifu_v3.py --plan /private/tmp/xiaoyifu_v3_edit.json --out DIR

Plan: {duration, lines:[{id,start,source,text,voice,tempo?:1,gain_db?:0,
        caption_group?:id,caption_y?:number}], sfx:[{source,start,gain_db?:0}],
        music_source:path}

No automatic timeline shifts, tempo changes, speech trimming, source changes,
model loading, dependency installation, or network access. The output directory
must be new/empty. --validate-only reads metadata and writes no audio/files.
Normalization/ducking/mastering follows the proven supervised mix script, without
its fixed five-second scene allocator or its SFX/master truncation shortcuts.
"""
import sys
sys.dont_write_bytecode=True
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

SR=48000
FF=Path('$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg')
REFERENCE_MIXER='/private/tmp/xiaoyifu-supervised-mix/scripts/mix_supervised_dialogue.py'
TARGET_I=-16.0
TARGET_TP=-1.6

def finite_number(value,label):
    if isinstance(value,bool):raise ValueError(f'{label}: boolean is not a time/gain')
    try:value=float(value)
    except (TypeError,ValueError):raise ValueError(f'{label}: expected a number')
    if not math.isfinite(value):raise ValueError(f'{label}: non-finite value')
    return value

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def amplitude(db):return 10.0**(db/20.0)

def fit_frames(start,frames,total,label):
    offset=round(start*SR)
    if offset<0 or offset+frames>total:
        raise ValueError(f'{label}: actual interval {offset/SR:.6f}–{(offset+frames)/SR:.6f}s '
                         f'exceeds 0–{total/SR:.6f}s. Extend/revise the plan; no words or tails were cut.')
    return offset

def source_path(value,label):
    if not isinstance(value,str) or not value:raise ValueError(f'{label}: missing source path')
    p=Path(value).expanduser().resolve()
    if not p.is_file():raise FileNotFoundError(f'{label}: {p}')
    return p

def validate_structure(plan):
    if not isinstance(plan,dict):raise ValueError('plan must be a JSON object')
    duration=finite_number(plan.get('duration'),'duration')
    if not 0<duration<=600:raise ValueError('duration must be >0 and <=600 seconds')
    lines=plan.get('lines');events=plan.get('sfx',[])
    if not isinstance(lines,list) or not lines:raise ValueError('lines must be a nonempty list')
    if not isinstance(events,list):raise ValueError('sfx must be a list')
    normalized=[];seen=set()
    for line in lines:
        if not isinstance(line,dict):raise ValueError('each dialogue line must be an object')
        ident=line.get('id')
        if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',ident) or ident in seen:
            raise ValueError(f'invalid/duplicate line id: {ident!r}')
        seen.add(ident)
        for field in ['text','voice']:
            if not isinstance(line.get(field),str) or not line[field]:raise ValueError(f'{ident}: missing {field}')
        start=finite_number(line.get('start'),f'{ident}.start')
        tempo=finite_number(line.get('tempo',1),f'{ident}.tempo')
        gain=finite_number(line.get('gain_db',0),f'{ident}.gain_db')
        if start<0 or start>=duration:raise ValueError(f'{ident}: start outside the timeline')
        if not .5<=tempo<=2:raise ValueError(f'{ident}: supported explicit atempo range is 0.5–2.0')
        if not -120<=gain<=60:raise ValueError(f'{ident}: gain_db outside supported range')
        group=line.get('caption_group', 'CG_FINAL' if ident in ['D24','D25','D26','D27'] else ident)
        if not isinstance(group,str) or not group:raise ValueError(f'{ident}: caption_group must be a nonempty string')
        if 'caption_y' in line and line['caption_y'] is not None:finite_number(line['caption_y'],f'{ident}.caption_y')
        normalized.append({**line,'start':start,'tempo':tempo,'gain_db':gain,
                           'caption_group':group,'source':str(source_path(line.get('source'),ident))})
    fx=[]
    for n,event in enumerate(events):
        if not isinstance(event,dict):raise ValueError(f'SFX {n}: expected object')
        start=finite_number(event.get('start'),f'SFX {n}.start')
        gain=finite_number(event.get('gain_db',0),f'SFX {n}.gain_db')
        if start<0 or start>=duration:raise ValueError(f'SFX {n}: start outside timeline')
        if not -120<=gain<=60:raise ValueError(f'SFX {n}: invalid gain_db')
        fx.append({**event,'source':str(source_path(event.get('source'),f'SFX {n}')),'start':start,'gain_db':gain})
    return {'duration':duration,'frames':round(duration*SR),'lines':normalized,'sfx':fx,
            'music_source':str(source_path(plan.get('music_source'),'music_source'))}

def wav_seconds(path):
    with wave.open(str(path),'rb') as w:return w.getnframes()/w.getframerate()

def metadata_preflight(spec):
    """Read-only prediction; actual atempo sample count is checked again in mix()."""
    total=spec['frames'];rows=[]
    for line in spec['lines']:
        seconds=wav_seconds(line['source'])
        predicted=round(seconds/line['tempo']*SR)
        fit_frames(line['start'],predicted,total,line['id'])
        rows.append({'id':line['id'],'source_seconds':seconds,'predicted_start':round(line['start']*SR)/SR,
                     'predicted_end':(round(line['start']*SR)+predicted)/SR,'caption_group':line['caption_group'],
                     **({'caption_y':line['caption_y']} if 'caption_y' in line else {})})
    for i,event in enumerate(spec['sfx']):
        fit_frames(event['start'],round(wav_seconds(event['source'])*SR),total,f'SFX {i}')
    music_seconds=wav_seconds(spec['music_source'])
    if round(music_seconds*SR)<total:raise ValueError('Music is shorter than the plan. Supply an edited full-length music bed; no automatic loop.')
    return {'duration_seconds':total/SR,'lines':rows,'music_source_seconds':music_seconds,
            'prediction_only':True,'audio_written':False}

def run(command):
    p=subprocess.run(command,capture_output=True)
    if p.returncode:
        raise RuntimeError('ffmpeg failed: '+p.stderr.decode('utf8','replace')[-3000:])
    return p

def decode(path,channels,filters=None):
    command=[str(FF),'-hide_banner','-loglevel','error','-nostdin','-i',str(path),'-vn']
    if filters:command+=['-af',filters]
    command+=['-ar',str(SR),'-ac',str(channels),'-c:a','pcm_f32le','-f','f32le','pipe:1']
    p=run(command)
    x=np.frombuffer(p.stdout,dtype='<f4').reshape(-1,channels).copy()
    if not len(x) or not np.isfinite(x).all():raise ValueError(f'Invalid/empty decoded audio: {path}')
    return x

def writewav(path,audio):
    audio=np.asarray(audio,dtype=np.float32)
    if audio.ndim!=2 or audio.shape[1]!=2:raise ValueError('Output must be stereo')
    if not np.isfinite(audio).all() or float(np.max(np.abs(audio)))>1.000001:raise ValueError(f'Clipping output: {path}')
    with wave.open(str(path),'wb') as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR)
        w.writeframes(np.rint(audio*32767).astype('<i2').tobytes())

def quiet_edge_fade(mono):
    # Never attenuate an active consonant/word edge merely to suppress a click.
    f=min(round(.002*SR),len(mono)//4)
    if f and np.max(np.abs(mono[:f]))<.01:mono[:f]*=np.linspace(0,1,f)
    if f and np.max(np.abs(mono[-f:]))<.01:mono[-f:]*=np.linspace(1,0,f)

def activity_bounds(mono):
    w=round(.005*SR);usable=len(mono)//w*w
    if not usable:return 0,len(mono)
    rms=np.sqrt(np.mean(mono[:usable].reshape(-1,w)**2,axis=1))
    active=np.flatnonzero(rms>amplitude(-45))
    if not len(active):return 0,len(mono)
    return int(active[0])*w,int(active[-1]+1)*w

def duck_envelope(total,intervals,depth,attack=.12,release=.32):
    envelope=np.ones(total,np.float32);floor=amplitude(-depth)
    for start,end in intervals:
        a=max(0,round((start-attack)*SR));b=max(a,round(start*SR))
        c=min(total,round((end+.04)*SR));d=min(total,round((end+.04+release)*SR))
        if b>a:envelope[a:b]=np.minimum(envelope[a:b],1-(1-floor)*(.5-.5*np.cos(np.linspace(0,np.pi,b-a))))
        envelope[b:c]=np.minimum(envelope[b:c],floor)
        if d>c:envelope[c:d]=np.minimum(envelope[c:d],floor+(1-floor)*(.5-.5*np.cos(np.linspace(0,np.pi,d-c))))
    return envelope

def loudness(path):
    p=run([str(FF),'-hide_banner','-nostdin','-i',str(path),'-af',
           f'loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA=11:print_format=json','-f','null','-'])
    chunks=re.findall(r'\{[^{}]*"input_i"[^{}]*\}',p.stderr.decode('utf8','replace'),re.S)
    if not chunks:raise ValueError('Missing loudnorm measurement')
    result=json.loads(chunks[-1])
    for key in ['input_i','input_tp','input_lra','input_thresh','target_offset']:
        if not math.isfinite(float(result[key])):raise ValueError(f'Non-finite loudness measurement {key}; check silent/invalid audio')
    return result

def caption_groups(lines):
    groups={}
    for line in lines:
        key=line['caption_group'];group=groups.setdefault(key,{
            'caption_group':key,'text':line['text'],'line_ids':[],
            'actual_start':line['actual_start'],'actual_end':line['actual_end']})
        if group['text']!=line['text']:raise ValueError(f'Caption group {key} contains different texts')
        if 'caption_y' in line and line['caption_y'] is not None:
            if 'caption_y' in group and group['caption_y']!=line['caption_y']:raise ValueError(f'Caption group {key} has conflicting caption_y')
            group['caption_y']=line['caption_y']
        group['line_ids'].append(line['id'])
        group['actual_start']=min(group['actual_start'],line['actual_start'])
        group['actual_end']=max(group['actual_end'],line['actual_end'])
    return sorted(groups.values(),key=lambda x:x['actual_start'])

def mix(spec,original_plan,plan_path,out):
    if not FF.is_file():raise FileNotFoundError(f'Installed ffmpeg missing: {FF}')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):raise ValueError('Use a new or empty output directory; existing files are never overwritten')
    metadata_preflight(spec)
    total=spec['frames'];sources={r['source'] for r in spec['lines']+spec['sfx']}|{spec['music_source']}
    hashes={p:sha(p) for p in sources};plan_hash=sha(plan_path)
    rendered=[];intervals=[];warnings=[]
    # Process every line completely and validate actual sample endpoints BEFORE
    # creating outputs. Neither a shorter target nor atempo rounding cuts words.
    for line in spec['lines']:
        companion=Path(line['source']).with_suffix('.json')
        if companion.is_file():
            source_meta=json.loads(companion.read_text())
            if all(k in source_meta for k in ['id','text','sha256']):
                if source_meta['sha256']!=hashes[line['source']]:raise ValueError(f"{line['id']}: source metadata hash does not match audio")
                if source_meta['text']!=line['text']:raise ValueError(f"{line['id']}: plan text differs from the source's canonical dialogue; no audio was changed")
        filters=[]
        if abs(line['tempo']-1)>1e-9:filters.append(f"atempo={line['tempo']:.9f}")
        filters+=['highpass=f=70','lowpass=f=11500','aformat=channel_layouts=mono','loudnorm=I=-18:TP=-5:LRA=7']
        mono=decode(line['source'],1,','.join(filters))[:,0]
        if float(np.max(np.abs(mono)))<1e-6:raise ValueError(f"{line['id']}: silent dialogue")
        quiet_edge_fade(mono)
        offset=fit_frames(line['start'],len(mono),total,line['id'])
        first,last=activity_bounds(mono)
        row={**line,'source_sha256':hashes[line['source']],'source_seconds':wav_seconds(line['source']),
             'requested_start':line['start'],'actual_start':offset/SR,'actual_end':(offset+len(mono))/SR,
             'actual_seconds':len(mono)/SR,'audible_start_estimate':(offset+first)/SR,
             'audible_end_estimate':(offset+last)/SR,'audible_estimate_threshold_dbfs':-45,
             'truncated':False,'voice_acceptance':'not_auditioned_pending_human_listening'}
        if not .85<=line['tempo']<=1.2:warnings.append(f"{line['id']}: explicit tempo {line['tempo']} may alter acting rhythm; not automatically corrected")
        rendered.append((row,mono));intervals.append((row['actual_start'],row['actual_end']))
    captions=caption_groups([r for r,_ in rendered])
    music=decode(spec['music_source'],2,'aformat=channel_layouts=stereo,loudnorm=I=-25:TP=-5:LRA=11')
    if len(music)<total:raise ValueError('Decoded music is shorter than timeline; no automatic loop/padding')
    music_source_frames=len(music);music=music[:total].copy()
    effects=[]
    for n,event in enumerate(spec['sfx']):
        audio=decode(event['source'],2)
        offset=fit_frames(event['start'],len(audio),total,f'SFX {n}')
        effects.append(({**event,'source_sha256':hashes[event['source']],
                         'actual_start':offset/SR,'actual_end':(offset+len(audio))/SR,'truncated':False},audio))
    dialogue=np.zeros((total,2),np.float32);sfx=np.zeros_like(dialogue)
    for row,mono in rendered:
        offset=round(row['actual_start']*SR)
        stereo=np.column_stack([mono,mono])*(amplitude(row['gain_db'])/math.sqrt(2))
        dialogue[offset:offset+len(stereo)]+=stereo
    for row,audio in effects:
        offset=round(row['actual_start']*SR)
        sfx[offset:offset+len(audio)]+=audio*amplitude(row['gain_db'])
    music*=duck_envelope(total,intervals,6)[:,None]
    sfx*=duck_envelope(total,intervals,3,.035,.16)[:,None]
    fade_in=min(round(.15*SR),total);fade_out=min(round(1.2*SR),total//2)
    if fade_in:music[:fade_in]*=np.linspace(0,1,fade_in)[:,None]
    if fade_out:music[-fade_out:]*=np.linspace(1,0,fade_out)[:,None]
    premaster=dialogue+music+sfx
    peak=max(float(np.max(np.abs(x))) for x in [dialogue,music,sfx,premaster])
    pregain=min(1.,.89/(peak+1e-12))
    for x in [dialogue,music,sfx,premaster]:x*=pregain
    out.mkdir(parents=True,exist_ok=True);work=out/'_work';work.mkdir()
    (out/'plan_used.json').write_text(json.dumps(original_plan,ensure_ascii=False,indent=2))
    writewav(out/'DIALOGUE.wav',dialogue);writewav(out/'BGM.wav',music);writewav(out/'SFX.wav',sfx)
    prefile=work/'MIX_premaster.wav';writewav(prefile,premaster)
    del dialogue,music,sfx,premaster
    measurement=loudness(prefile)
    filter_text=(f'loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA=11:linear=true:'
                 f'measured_I={measurement["input_i"]}:measured_TP={measurement["input_tp"]}:'
                 f'measured_LRA={measurement["input_lra"]}:measured_thresh={measurement["input_thresh"]}:'
                 f'offset={measurement["target_offset"]}')
    candidate=work/'MIX_loudnorm.wav'
    run([str(FF),'-hide_banner','-loglevel','error','-nostdin','-n','-i',str(prefile),'-af',filter_text,
         '-ar',str(SR),'-ac','2','-c:a','pcm_s16le',str(candidate)])
    final_measure=loudness(candidate);peak_correction=0.
    if float(final_measure['input_tp'])>TARGET_TP+.01:
        peak_correction=TARGET_TP-float(final_measure['input_tp'])-.02
        corrected=work/'MIX_peak_corrected.wav'
        run([str(FF),'-hide_banner','-loglevel','error','-nostdin','-n','-i',str(candidate),'-af',
             f'volume={peak_correction:.6f}dB','-ar',str(SR),'-ac','2','-c:a','pcm_s16le',str(corrected)])
        candidate=corrected;final_measure=loudness(candidate)
    with wave.open(str(candidate),'rb') as w:
        if (w.getframerate(),w.getnchannels(),w.getnframes())!=(SR,2,total):
            raise ValueError('Master sample duration changed during normalization; output not truncated to force a match')
    if abs(float(final_measure['input_i'])-TARGET_I)>.7:raise ValueError('Master loudness is outside -16 ±0.7 LUFS; review source dynamics')
    if float(final_measure['input_tp'])>TARGET_TP+.01:raise ValueError('Master exceeds -1.6 dBTP target')
    if any(sha(p)!=digest for p,digest in hashes.items()):raise ValueError('A source changed during the mix; not publishing MIX.wav')
    if sha(plan_path)!=plan_hash:raise ValueError('Plan changed during mix; not publishing MIX.wav')
    final_lines=[r for r,_ in rendered]
    overlaps=[]
    for i,a in enumerate(final_lines):
        for b in final_lines[i+1:]:
            overlap=min(a['actual_end'],b['actual_end'])-max(a['actual_start'],b['actual_start'])
            if overlap>1/SR:overlaps.append({'ids':[a['id'],b['id']],'seconds':overlap,'same_caption_group':a['caption_group']==b['caption_group']})
    report={'status':'mixed_technical_checks_passed_not_auditioned','plan':str(plan_path),'plan_sha256':plan_hash,
            'duration_seconds':total/SR,'sample_rate':SR,'channels':2,'pcm_bits':16,
            'integrated_lufs':float(final_measure['input_i']),'true_peak_dbtp':float(final_measure['input_tp']),
            'targets':{'integrated_lufs':TARGET_I,'true_peak_dbtp':TARGET_TP},
            'all_dialogue_untruncated':True,'all_sfx_untruncated':True,'all_source_files_unchanged':True,
            'no_automatic_tempo_or_start_changes':True,'dialogue_normalization':'70Hz highpass, 11.5kHz lowpass, -18 LUFS/-5 dBTP before explicit gain_db',
            'music_duck_db':6,'sfx_duck_db':3,'music_source_seconds':music_source_frames/SR,
            'music_fade_out_seconds':fade_out/SR,'premaster_common_gain_db':20*math.log10(pregain),
            'final_peak_correction_db':peak_correction,'lines':final_lines,'caption_groups':captions,
            'sfx':[r for r,_ in effects],'dialogue_overlaps':overlaps,'warnings':warnings,
            'stems_note':'DIALOGUE/BGM/SFX are aligned pre-master stems with a shared headroom gain; final MIX.wav additionally receives loudness mastering.',
            'timing_note':'actual_start/actual_end use processed complete audio at sample precision. Audible estimates are RMS-based, not word alignment. Caption group bounds cover every group member.',
            'limits':['No listening/audition performed by this script.','ASR and voice identity acceptance are inherited from source assets, not established by mixing.','Visible body performance and subtitle screen placement require actual video review.'],
            'reference_mixer':REFERENCE_MIXER}
    shutil.copy2(candidate,out/'MIX.wav')
    report['outputs']={name:str(out/name) for name in ['MIX.wav','DIALOGUE.wav','BGM.wav','SFX.wav']}
    report['output_sha256']={name:sha(path) for name,path in report['outputs'].items()}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:report[k] for k in ['status','duration_seconds','integrated_lufs','true_peak_dbtp','all_dialogue_untruncated','outputs']},ensure_ascii=False))

def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--validate-only',action='store_true',help='Read source WAV metadata, check predicted fit, and write nothing')
    args=parser.parse_args();plan_path=args.plan.expanduser().resolve()
    original=json.loads(plan_path.read_text());spec=validate_structure(original)
    if args.validate_only:
        print(json.dumps(metadata_preflight(spec),ensure_ascii=False,indent=2));return
    mix(spec,original,plan_path,args.out.expanduser().resolve())

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(f'ERROR: {exc}',file=sys.stderr)
        raise SystemExit(2)
