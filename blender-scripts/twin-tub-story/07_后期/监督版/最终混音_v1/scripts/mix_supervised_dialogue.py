#!/usr/bin/env python3
"""Mix completed 27-line supervision dialogue without modifying original WAVs.
Run only after TTS audit releases the selected takes for a clearly labelled
preview. Any remaining ASR/human-listening issues are retained in the report.
"""
from pathlib import Path
import argparse, collections, hashlib, json, math, re, subprocess, wave
import numpy as np

SR=48000
FF='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
DEFAULT_VOICES='$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记/07_后期/监督版/角色对白/VoxCPM2_六角色_20261111_试看版/dialogue'
DEFAULT_MUSIC='/private/tmp/xiaoyifu-supervised-audio-v2'
DEFAULT_OUTPUT='/private/tmp/xiaoyifu-supervised-mix'
ap=argparse.ArgumentParser()
ap.add_argument('--dialogue',default='/private/tmp/xiaoyifu_supervised_dialogue.json')
ap.add_argument('--voices',default=DEFAULT_VOICES)
ap.add_argument('--music',default=DEFAULT_MUSIC)
ap.add_argument('--out',default=DEFAULT_OUTPUT)
ap.add_argument('--plan-only',action='store_true')
args=ap.parse_args()
spec=json.loads(Path(args.dialogue).read_text(encoding='utf8'))
total=float(spec['duration']); N=round(total*SR)
lines=spec['lines']; voices=Path(args.voices); musicdir=Path(args.music); out=Path(args.out)
missing=[str(voices/(l['id']+'.wav')) for l in lines if not (voices/(l['id']+'.wav')).is_file()]
if missing: raise SystemExit('WAITING FOR ALL APPROVED VOICES: '+', '.join(missing))
if len(lines)!=27 or len(set(x['id'] for x in lines))!=27: raise ValueError('expected exactly 27 unique lines')
voicemanifestfile=voices.parent/'dialogue_manifest.json'
voicemanifest=json.loads(voicemanifestfile.read_text(encoding='utf8')) if voicemanifestfile.exists() else {}
approvedclips={c['id']:c for c in voicemanifest.get('clips',[])}

def readwav(path):
    with wave.open(str(path),'rb') as w:
        rate=w.getframerate();channels=w.getnchannels();bits=w.getsampwidth();n=w.getnframes()
        if bits!=2: raise ValueError(f'{path}: expected PCM16, got {bits*8} bit')
        x=np.frombuffer(w.readframes(n),'<i2').reshape(-1,channels).astype(np.float32)/32768
    return x,rate
def writewav(path,x):
    x=np.asarray(x,np.float32)
    if x.ndim==1:x=x[:,None]
    pk=float(np.max(np.abs(x))) if len(x) else 0
    if pk>1.00001 or not np.isfinite(x).all():raise ValueError(f'invalid/clipping {path}: {pk}')
    with wave.open(str(path),'wb') as w:
        w.setnchannels(x.shape[1]);w.setsampwidth(2);w.setframerate(SR)
        w.writeframes(np.rint(np.clip(x,-1,1)*32767).astype('<i2').tobytes())
def run(cmd):return subprocess.run(cmd,capture_output=True,text=True,check=True)
def loudness(path,target=-16):
    p=run([FF,'-hide_banner','-nostdin','-i',str(path),'-af',f'loudnorm=I={target}:TP=-1.6:LRA=11:print_format=json','-f','null','-'])
    return json.loads(re.findall(r'\{[^{}]*"input_i"[^{}]*\}',p.stderr,re.S)[-1])

# Allocate whole, untrimmed lines inside their own fixed five-second scenes.
# Only short leading/trailing generated silence remains. Never hard-cut a line.
for l in lines:
    p=voices/(l['id']+'.wav'); x,rate=readwav(p)
    l['_source']=str(p);l['_duration']=len(x)/rate
    l['_source_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    if approvedclips:
        approved=approvedclips[l['id']]
        if approved['text']!=l['text'] or approved['sha256']!=l['_source_sha256']:
            raise ValueError(f'{l["id"]} differs from the released preview source manifest')
    del x
groups=[]
for shot in sorted(set(l['shot'] for l in lines)):
    selected=[l for l in lines if l['shot']==shot]
    grouped=collections.OrderedDict()
    for l in sorted(selected,key=lambda x:(x['start'],x['id'])):grouped.setdefault(float(l['start']),[]).append(l)
    shotnum=int(shot[1:]); scene_start=(shotnum-1)*5; scene_end=shotnum*5
    previous_end=scene_start+.08
    starts=list(grouped)
    # Look ahead at all speech in a shot so the first phrase can share a small
    # tempo adjustment with a longer second phrase, rather than forcing only
    # the final phrase to rush or cross a scene boundary.
    earliest=max(scene_start+.10,starts[0]-.55)
    shot_raw=sum(max(m['_duration'] for m in members)+.03*(len(members)-1) for members in grouped.values())
    shot_available=scene_end-.10-earliest-.08*(len(grouped)-1)
    base_tempo=max(1.0,shot_raw/shot_available)
    if base_tempo>1.20:raise ValueError(f'{shot} total dialogue cannot fit below 1.20x; review needed')
    for gidx,(nominal,members) in enumerate(grouped.items()):
        chorus=len(members)>1
        offsets=[.03*k if chorus else 0 for k in range(len(members))]
        next_nominal=starts[gidx+1] if gidx+1<len(starts) else scene_end
        hard_end=next_nominal-(.12 if gidx+1<len(starts) else .10)
        raw_duration=max(m['_duration']/base_tempo+off for m,off in zip(members,offsets))
        start=nominal
        if raw_duration>hard_end-start:
            start=max(previous_end+.08,scene_start+.10,nominal-.55,hard_end-raw_duration)
        available=hard_end-start
        if available<=.3:raise ValueError(f'{shot} impossible speech allocation')
        required=max(base_tempo,base_tempo*raw_duration/available)
        if required>1.20:
            raise ValueError(f'{shot} {members[0]["id"]} needs tempo {required:.3f}>1.20; requires timing review, no truncation applied')
        # A common nominal duration makes the four-character replies cohesive.
        # Keep individual tempo within 0.85..1.20, with 30 ms onset staggering.
        target_dur=min(max(m['_duration'] for m in members)/base_tempo,available-max(offsets)) if chorus else None
        members_plan=[]
        for k,l in enumerate(members):
            tempo=l['_duration']/target_dur if chorus else required
            tempo=max(.85,min(1.20,tempo))
            if not chorus:tempo=max(1,tempo)
            predicted=l['_duration']/tempo
            if start+offsets[k]+predicted>hard_end+.002:
                raise ValueError(f'{l["id"]} exceeds scene slot without clipping; timing review required')
            entry={**{k:v for k,v in l.items() if not k.startswith('_')},'source_file':l['_source'],
                   'source_sha256':l['_source_sha256'],'source_seconds':l['_duration'],
                   'planned_start':start+offsets[k],'planned_end':start+offsets[k]+predicted,
                   'tempo':tempo,'chorus':chorus,'chorus_gain_db':-6.0 if chorus else 0,
                   'hard_end':hard_end,'text_sha256':hashlib.sha256(l['text'].encode()).hexdigest()}
            members_plan.append(entry)
        end=max(e['planned_end'] for e in members_plan)
        previous_end=end
        groups.append({'shot':shot,'nominal_start':nominal,'start':start,'end':end,'lines':members_plan})
plan=[e for g in groups for e in g['lines']]
out.mkdir(parents=True,exist_ok=True)
(out/'timing_plan.json').write_text(json.dumps({'duration':total,'dialogue_source':str(Path(args.dialogue).resolve()),'lines':plan},ensure_ascii=False,indent=2),encoding='utf8')
if args.plan_only:
    print(json.dumps({'status':'plan_ready','lines':len(plan),'output':str(out/'timing_plan.json'),'max_tempo':max(e['tempo'] for e in plan)},ensure_ascii=False));raise SystemExit(0)

(out/'processed_lines').mkdir(exist_ok=True)
pan={'xinxin':-.10,'jinjin':.10,'zuozuo':-.22,'youyou':.22,'foreman':0,'shoe':-.08}
character_tracks={v:np.zeros((N,2),np.float32) for v in sorted(set(l['voice'] for l in lines))}
dialogue=np.zeros((N,2),np.float32)
intervals=[]
for e in plan:
    dst=out/'processed_lines'/(e['id']+'.wav')
    tempo_filter=f'atempo={e["tempo"]:.9f},' if abs(e['tempo']-1)>.000001 else ''
    filters=tempo_filter+'highpass=f=70,lowpass=f=11500,loudnorm=I=-18:TP=-5:LRA=7'
    run([FF,'-hide_banner','-loglevel','error','-nostdin','-y','-i',e['source_file'],'-af',filters,'-ar',str(SR),'-ac','1','-c:a','pcm_s16le',str(dst)])
    mono,rate=readwav(dst);mono=mono[:,0]
    start=e['planned_start'];duration=len(mono)/SR;end=start+duration
    if end>e['hard_end']+.025:raise ValueError(f'{e["id"]} actual atempo duration {end:.3f} overruns {e["hard_end"]:.3f}; no truncation')
    # Very short fades suppress endpoint clicks without editing words or silence.
    f=min(round(.004*SR),len(mono)//4)
    mono[:f]*=np.linspace(0,1,f);mono[-f:]*=np.linspace(1,0,f)
    p=pan.get(e['voice'],0);gain=10**(e['chorus_gain_db']/20)
    audio=np.column_stack([mono*np.sqrt((1-p)/2),mono*np.sqrt((1+p)/2)])*gain
    i=round(start*SR)
    if i+len(audio)>N:raise ValueError('voice would cross final 90 s boundary')
    character_tracks[e['voice']][i:i+len(audio)]+=audio
    dialogue[i:i+len(audio)]+=audio
    intervals.append((start,end))
    e.update({'processed_file':str(dst),'actual_start':start,'actual_end':end,'actual_seconds':duration,'truncated':False})
    e['source_unchanged']=hashlib.sha256(Path(e['source_file']).read_bytes()).hexdigest()==e['source_sha256']
    if not e['source_unchanged']:raise ValueError('original source changed during mixing')

def duck_envelope(intervals,depth_db,attack=.12,release=.32):
    g=np.ones(N,np.float32);floor=10**(-depth_db/20)
    for start,end in intervals:
        a=max(0,round((start-attack)*SR));b=max(a,round(start*SR));c=min(N,round((end+.04)*SR));d=min(N,round((end+.04+release)*SR))
        if b>a:g[a:b]=np.minimum(g[a:b],1-(1-floor)*(.5-.5*np.cos(np.linspace(0,np.pi,b-a))))
        g[b:c]=np.minimum(g[b:c],floor)
        if d>c:g[c:d]=np.minimum(g[c:d],floor+(1-floor)*(.5-.5*np.cos(np.linspace(0,np.pi,d-c))))
    return g
bgm,rate=readwav(musicdir/'BGM.wav')
if rate!=SR or len(bgm)!=N:raise ValueError('BGM duration/sample-rate mismatch')
bgm*=duck_envelope(intervals,6.0)[:,None]
fxplanfile=musicdir/'timeplan_v2r1.json'
if not fxplanfile.exists():fxplanfile=musicdir/'timeplan.json'
fxplan=json.loads(fxplanfile.read_text(encoding='utf8'))
sfx=np.zeros((N,2),np.float32)
foleyduck=duck_envelope(intervals,8,.045,.16)
ambienceduck=duck_envelope(intervals,7,.12,.25)
for event in fxplan['events']:
    if not event.get('enabled',True):continue
    audio,rate=readwav(musicdir/event['file'])
    if rate!=SR:raise ValueError('SFX sample rate mismatch')
    i=round(event['start_seconds']*SR);n=min(len(audio),N-i)
    ducker=ambienceduck if event['dialogue_duck_class']=='ambience' else foleyduck
    if 'dialogue_duck_db' in event:
        ducker=duck_envelope(intervals,event['dialogue_duck_db'],.045,.16)
    gain=10**(event.get('mix_gain_db',0)/20)
    sfx[i:i+n]+=audio[:n]*ducker[i:i+n,None]*gain

# Keep adjustment stems intact; the final master alone receives loudness mastering.
writewav(out/'DIALOGUE.wav',dialogue)
writewav(out/'BGM_ducked.wav',bgm)
writewav(out/'SFX_ducked.wav',sfx)
for voice,track in character_tracks.items():writewav(out/f'VOICE_{voice}.wav',track)
premaster=dialogue+bgm+sfx
pk=float(np.abs(premaster).max());pre_gain=min(1, .89/(pk+1e-12));premaster*=pre_gain
writewav(out/'MIX_premaster.wav',premaster)
del premaster,dialogue,bgm,sfx,character_tracks
first=loudness(out/'MIX_premaster.wav')
filt=('loudnorm=I=-16:TP=-1.6:LRA=11:linear=true:'
      f'measured_I={first["input_i"]}:measured_TP={first["input_tp"]}:'
      f'measured_LRA={first["input_lra"]}:measured_thresh={first["input_thresh"]}:offset={first["target_offset"]}')
run([FF,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(out/'MIX_premaster.wav'),'-af',filt,'-ar',str(SR),'-ac','2','-t',str(total),'-c:a','pcm_s16le',str(out/'MIX.wav')])
measure=loudness(out/'MIX.wav');x,rate=readwav(out/'MIX.wav')
if len(x)!=N:raise ValueError('final duration is not exactly 90 seconds')
if float(measure['input_tp'])>-1.5:raise ValueError('master true-peak exceeds -1.5 dBTP AAC headroom')
if abs(float(measure['input_i'])+16)>.7:raise ValueError('master loudness differs from -16 LUFS by >0.7 LU')
report={'duration_seconds':len(x)/SR,'sample_rate':SR,'channels':2,'pcm_bits':16,
        'integrated_lufs':float(measure['input_i']),'true_peak_dbtp':float(measure['input_tp']),
        'sample_peak_dbfs':20*math.log10(float(np.abs(x).max())+1e-12),
        'clipped_samples':int(np.sum(np.abs(x)>=32767/32768)),
        'voice_manifest':str(voicemanifestfile),'intended_use':'preview_pending_human_listening',
        'voice_acceptance':voicemanifest.get('voice_acceptance','unknown'),
        'unresolved_asr_items':voicemanifest.get('unresolved_text_checks',[]),
        'all_voice_text_checks_pass':voicemanifest.get('all_text_checks_pass',False),
        'dialogue_lines':len(plan),'all_source_files_unchanged':all(e['source_unchanged'] for e in plan),
        'all_lines_untruncated':all(not e['truncated'] for e in plan),'premaster_gain_db':20*math.log10(pre_gain),
        'music_duck_db':6,'foley_duck_db':8,'ambience_duck_db':7,
        'stems_note':'Adjustment stems are pre-master, final MIX.wav has separate loudness mastering.',
        'lines':plan}
(out/'mix_verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in report.items() if k!='lines'},ensure_ascii=False,indent=2))
