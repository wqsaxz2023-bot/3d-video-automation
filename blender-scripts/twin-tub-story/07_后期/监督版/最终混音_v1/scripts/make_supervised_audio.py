#!/usr/bin/env python3
"""Original 90 s score and isolated synthetic foley. No models or source-project writes."""
from pathlib import Path
import json, math, wave, subprocess, re
import numpy as np
from scipy.signal import lfilter, butter, sosfilt

OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
(OUT / 'events').mkdir(exist_ok=True)
(OUT / 'scene_stems').mkdir(exist_ok=True)
SR, T = 48000, 90.0
N = int(SR*T)
RNG = np.random.default_rng(20261111)
FFMPEG = '$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'

def hz(m): return 440.0*2.0**((m-69)/12.0)
def env(n, attack=.01, release=.08):
    e = np.ones(n, dtype=np.float32)
    a, r = min(int(attack*SR), n//2), min(int(release*SR), n//2)
    if a: e[:a] = np.sin(np.linspace(0, np.pi/2, a))**2
    if r: e[-r:] = np.cos(np.linspace(0, np.pi/2, r))**2
    return e
def low(x, cutoff=1800):
    return sosfilt(butter(2, cutoff, fs=SR, output='sos'), x).astype(np.float32)
def tone(m, dur, amp=1.0, kind='pluck'):
    t = np.arange(max(1,int(SR*dur)),dtype=np.float32)/SR
    f = hz(m)
    y = np.zeros_like(t)
    if kind == 'pluck':
        for h,a,d in [(1,1,1.6),(2,.34,2.7),(3,.16,4),(4,.06,6),(5,.035,8)]:
            y += a*np.sin(2*np.pi*f*h*t + .02*h)*np.exp(-t*d)
        y += low(RNG.standard_normal(len(t)),2000)*.018*np.exp(-45*t)
        y *= env(len(t), .009, .12)
    elif kind == 'box':
        for h,a,d in [(1,1,1.9),(2,.22,3.2),(3,.055,4.7),(4.03,.025,7)]:
            y += a*np.sin(2*np.pi*f*h*t)*np.exp(-t*d)
        y *= env(len(t),.007,.16)
    elif kind == 'wood':
        for h,a,d in [(1,1,5),(2.76,.17,12),(5.4,.035,22)]:
            y += a*np.sin(2*np.pi*f*h*t)*np.exp(-t*d)
        y *= env(len(t),.003,.06)
    elif kind == 'pad':
        for ratio,a in [(1,.72),(1.0018,.16),(2,.10),(3,.025)]:
            y += a*np.sin(2*np.pi*f*ratio*t)
        y *= env(len(t),.32,.55)
    elif kind == 'bass':
        y = (np.sin(2*np.pi*f*t)+.20*np.sin(4*np.pi*f*t))*np.exp(-t*1.1)
        y *= env(len(t),.025,.16)
    return (amp*y).astype(np.float32)
def stereo(y,pan=0):
    if y.ndim==2: return y
    return np.column_stack((y*np.sqrt((1-pan)/2), y*np.sqrt((1+pan)/2))).astype(np.float32)
def add(buf,y,start,pan=0):
    i=int(round(start*SR)); y=stereo(y,pan)
    if i<0: y=y[-i:];i=0
    n=min(len(y),len(buf)-i)
    if n>0: buf[i:i+n]+=y[:n]
def room(buf, wet=.10):
    dry=buf.copy()
    for seconds,g in [(.073,wet),(.113,wet*.7),(.191,wet*.42),(.307,wet*.22)]:
        k=int(seconds*SR); buf[k:] += dry[:-k,::-1]*g
    return buf
def save(path,x):
    x=np.asarray(x,dtype=np.float32)
    if x.ndim==1: x=stereo(x)
    if not np.isfinite(x).all(): raise ValueError('non-finite audio')
    if np.max(np.abs(x))>1: raise ValueError('clipping before PCM output')
    with wave.open(str(path),'wb') as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR)
        w.writeframes(np.rint(np.clip(x,-1,1)*32767).astype('<i2').tobytes())

# 96 BPM, 36 bars, 90 seconds. Each line is a separately composed melodic bar.
# (MIDI note or None, duration in quarter-note beats). Form: introduction,
# discovery, comic detour, developed theme, bubble dream, thematic return/coda.
BEAT=.625; BAR=2.5
MELODY=[
 [(64,1),(None,1),(67,.5),(64,.5),(60,1)],
 [(62,1.5),(59,.5),(None,1),(64,1)],
 [(60,1),(64,1),(65,.5),(64,.5),(62,1)],
 [(59,1),(62,1),(67,1.5),(None,.5)],
 [(67,.5),(72,1),(76,.5),(74,1),(72,1)],
 [(69,1),(72,.5),(76,.5),(79,1),(76,1)],
 [(77,.75),(76,.25),(74,1),(72,1),(69,1)],
 [(67,1),(71,.5),(74,.5),(76,1),(74,1)],
 [(72,.5),(76,.5),(79,1),(81,.5),(79,.5),(76,1)],
 [(74,1),(71,.5),(67,.5),(72,1.5),(None,.5)],
 [(64,.5),(None,.5),(67,.5),(None,.5),(65,.5),(64,.5),(60,1)],
 [(62,.5),(65,.5),(None,.5),(69,.5),(67,1),(None,1)],
 [(60,.5),(64,.5),(67,.5),(None,.5),(72,.5),(67,.5),(64,1)],
 [(62,.5),(59,.5),(62,1),(67,1),(71,.5),(None,.5)],
 [(72,1),(76,.5),(79,.5),(76,1),(74,1)],
 [(72,.5),(69,.5),(72,1),(76,1.5),(None,.5)],
 [(74,1),(77,.5),(81,.5),(79,1),(77,1)],
 [(76,.5),(74,.5),(71,1),(67,1),(74,1)],
 [(76,.5),(79,.5),(84,1),(83,.5),(81,.5),(79,1)],
 [(77,1),(76,.5),(74,.5),(72,1),(69,1)],
 [(67,.5),(72,.5),(76,1),(74,.5),(72,.5),(71,1)],
 [(69,.5),(72,.5),(77,1),(76,1),(74,1)],
 [(71,1),(74,.5),(79,.5),(77,1),(74,1)],
 [(72,2),(67,1),(None,1)],
 [(76,1.5),(79,.5),(81,1),(79,1)],
 [(77,1),(81,1),(84,1.5),(None,.5)],
 [(79,1),(76,.5),(74,.5),(72,1),(76,1)],
 [(74,1.5),(71,.5),(67,1),(None,1)],
 [(72,1),(76,.5),(79,.5),(76,1),(74,1)],
 [(72,.5),(69,.5),(72,1),(76,1),(79,1)],
 [(77,1),(76,.5),(74,.5),(72,1),(69,1)],
 [(67,1),(71,.5),(74,.5),(76,1),(74,1)],
 [(76,.5),(79,.5),(81,1),(79,.5),(76,.5),(72,1)],
 [(77,1),(76,1),(74,1),(71,1)],
 [(72,1),(67,1),(64,1),(67,1)],
 [(72,3),(None,1)],
]
CHORDS={
 'C':(48,[60,64,67,71]), 'Am':(45,[57,60,64,67]),
 'F':(41,[57,60,65,67]), 'G':(43,[55,59,62,67]),
 'Em':(40,[55,59,64,67]), 'Dm':(38,[57,60,62,65]),
}
HARM=['Am','Em','F','G','C','Am','F','G','C','G','Am','Dm','C','G',
      'C','Am','Dm','G','C','F','Em','F','G','C','Am','F','C','G',
      'C','Am','F','G','Am','G','C','C']
music=np.zeros((N,2),np.float32)
score=[]
for b,(notes,ch) in enumerate(zip(MELODY,HARM)):
    assert abs(sum(d for _,d in notes)-4)<1e-6
    t0=b*BAR; root,tri=CHORDS[ch]
    section='night' if b<4 else 'discovery' if b<10 else 'humour' if b<14 else 'theme' if b<24 else 'bubble' if b<28 else 'return'
    level={'night':.48,'discovery':.72,'humour':.64,'theme':.80,'bubble':.65,'return':.72}[section]
    elapsed=0
    for j,(m,d) in enumerate(notes):
        if m is not None:
            kind='pluck' if section=='night' else 'wood' if section=='humour' else 'box'
            start=t0+elapsed*BEAT+(0 if j==0 else float(RNG.uniform(-.008,.008)))
            dur=max(.22,d*BEAT*1.35)
            add(music,tone(m,dur,.135*level,kind),start,-.12)
            if section in ['theme','return'] and b%2==0:
                add(music,tone(m-12,dur,.020*level,'pluck'),start,.20)
        elapsed+=d
    # Smooth chord bed prevents gaps while keeping speech room in the center.
    for q,m in enumerate(tri[:3]):
        add(music,tone(m,2.95,.018*level,'pad'),t0-.03,(q-1)*.42)
    add(music,tone(root,1.65,.072*level,'bass'),t0,0)
    if b>=4 and b<34:
        add(music,tone(root+7,1.15,.040*level,'bass'),t0+2*BEAT,0)
    # Accompaniment changes in each scene rather than repeating one short ostinato.
    pattern=([0,2,1,3] if b%3==0 else [0,1,2,1] if b%3==1 else [0,2,3,2])
    steps=4 if section in ['night','bubble'] else 8
    for j in range(steps):
        idx=pattern[j%4]; note=tri[idx]+(12 if j%5==4 else 0)
        pos=t0+j*BAR/steps
        if pos<87.5:
            add(music,tone(note,.95,.027*level,'pluck'),pos,.38 if j%2 else -.34)
    if section in ['discovery','theme','return'] and b<34:
        for beat in [1,3]:
            tt=np.arange(int(.12*SR))/SR
            brush=low(RNG.standard_normal(len(tt)),2100)*np.exp(-tt*35)*.018*level
            add(music,brush*env(len(tt),.005,.03),t0+beat*BEAT,.28)
    if section=='humour':
        add(music,tone(55+b%3,.35,.025,'wood'),t0+1.5*BEAT,-.4)
    score.append({'bar':b+1,'start':t0,'chord':ch,'section':section,'melody':notes})

# Brief original coda: warm rolled C chord and a final softly sustained upper note.
for j,m in enumerate([48,60,64,67,72,76]):
    add(music,tone(m,3.5,.035 if j else .050,'pluck'),86.6+j*.11,(j-2.5)*.10)
room(music,.11)
music[:int(.6*SR)]*=np.linspace(0,1,int(.6*SR),dtype=np.float32)[:,None]
music[-int(2.2*SR):]*=np.linspace(1,0,int(2.2*SR),dtype=np.float32)[:,None]**1.4
music=np.tanh(music*.9).astype(np.float32)
save(OUT/'BGM_prelevel.wav',music)
del music

def noise(dur,cutoff=1200):
    n=int(dur*SR); x=low(RNG.standard_normal(n),cutoff)
    return x/(np.std(x)+1e-9)
def foley(kind,dur):
    n=int(dur*SR);t=np.arange(n,dtype=np.float32)/SR
    if kind=='machine_water':
        x=noise(dur,550)*(.42+.18*np.sin(2*np.pi*.73*t))
        x+=.24*np.sin(2*np.pi*72*t)*(1+.16*np.sin(2*np.pi*3.5*t))
        x+=.22*noise(dur,2200)*(np.sin(2*np.pi*.31*t)**2)
        return x*env(n,.45,.8)
    if kind=='cloth':
        return noise(dur,1050)*np.sin(np.pi*np.minimum(1,t/dur))**1.8*env(n,.025,.12)
    if kind=='paper':
        x=noise(dur,3900)-.65*noise(dur,600)
        pulse=.12+np.sin(2*np.pi*5.4*t)**8+.5*np.sin(2*np.pi*9.7*t+.4)**12
        return x*pulse*env(n,.04,.12)
    if kind=='basket_tap':
        return (.8*np.sin(2*np.pi*145*t)*np.exp(-18*t)+.3*np.sin(2*np.pi*307*t)*np.exp(-31*t)+noise(dur,1600)*.18*np.exp(-24*t))*env(n,.003,.06)
    if kind=='purr':
        carrier=noise(dur,250)*.55+.45*np.sin(2*np.pi*92*t)
        pulse=(.55+.45*np.sin(2*np.pi*24*t))*(.7+.3*np.sin(2*np.pi*.62*t))
        return carrier*pulse*env(n,.5,.6)
    if kind in ['cloth_step','cloth_jump','cloth_seat']:
        freq={'cloth_step':160,'cloth_jump':205,'cloth_seat':125}[kind]
        return (noise(dur,1400)*.45*np.exp(-9*t)+np.sin(2*np.pi*(freq*t-20*t*t))*.55*np.exp(-12*t))*env(n,.01,.08)
    if kind=='door_click':
        return (noise(dur,2600)*.2*np.exp(-44*t)+np.sin(2*np.pi*240*t)*.65*np.exp(-30*t)+np.sin(2*np.pi*122*t)*.30*np.exp(-19*t))*env(n,.002,.05)
    if kind=='air':
        return noise(dur,800)*(.6+.15*np.sin(2*np.pi*.31*t))*env(n,.7,.9)
    if kind=='steam':
        x=noise(dur,3900)-.4*noise(dur,650)
        return x*(.7+.2*np.sin(2*np.pi*.45*t))*env(n,.4,.8)
    if kind=='bubble':
        f=300+650*np.exp(-16*t)
        phase=2*np.pi*np.cumsum(f)/SR
        return np.sin(phase)*np.exp(-17*t)*env(n,.004,.08)
    if kind=='chime':
        return tone(84,dur,.6,'box')+tone(88,dur,.24,'box')+tone(91,dur,.13,'box')
    if kind=='resolve':
        return tone(72,dur,.55,'box')+tone(76,dur,.27,'pluck')+tone(79,dur,.18,'box')
    raise ValueError(kind)

events=[]
mix=np.zeros((N,2),np.float32)
def event(scene,name,kind,start,dur,peak_db,pan=0,priority='foley'):
    x=foley(kind,dur)
    x=stereo(x,pan)
    pk=float(np.abs(x).max())
    if pk: x*=10**(peak_db/20)/pk
    file=f'{len(events)+1:02d}_S{scene:02d}_{name}.wav'
    save(OUT/'events'/file,x)
    add(mix,x,start)
    events.append({'id':len(events)+1,'scene':f'S{scene:02d}','name':name,'type':kind,'start_seconds':start,'duration_seconds':len(x)/SR,'end_seconds':start+len(x)/SR,'file':'events/'+file,'peak_dbfs':peak_db,'pan':pan,'mix_gain_db':0,'dialogue_duck_class':priority})

event(1,'large_washer_water','machine_water',.0,4.9,-24, -.25,'ambience')
event(2,'basket_cloth_rustle','cloth',5.5,2.7,-23,-.2)
event(2,'small_cloth_settle','cloth',8.7,.8,-28,.15)
event(3,'unfold_paper','paper',12.0,.9,-22,-.12)
event(4,'small_paper_roll','paper',18.0,.65,-24,.22)
event(5,'basket_rim_tap','basket_tap',23.0,.5,-20,-.25)
event(6,'sleeping_cat_purr','purr',25.1,3.9,-27,-.35,'ambience')
event(6,'soft_cloth_sneak','cloth',27.6,.75,-26,.15)
for k,s in enumerate([30.35,31.3,32.25,33.2,34.1]):
    event(7,f'slipper_detour_step_{k+1}','cloth_step',s,.26,-27+.8*(k%2),-.5+k*.20)
event(8,'quiet_doorway_air','air',35.0,4.8,-39,.1,'ambience')
for k in range(4):
    event(9,f'happy_cloth_jump_{k+1}','cloth_jump',43.0+k*.055,.31,-27,-.45+k*.3)
event(10,'vest_settle','cloth_seat',48.0,.45,-24,-.2)
event(10,'bib_settle','cloth_seat',48.23,.40,-26,.20)
event(11,'upper_door_latch','door_click',53.0,.28,-20,-.1)
event(12,'sock_jump_left','cloth_jump',58.0,.3,-24,-.20)
event(12,'sock_jump_right','cloth_jump',58.25,.3,-24,.20)
event(13,'gentle_steam','steam',60.0,4.7,-28,0,'ambience')
for k,s in enumerate([61.25,62.1,63.2,64.05]):
    event(13,f'warm_bubble_{k+1}','bubble',s,.35,-28,-.35+k*.23)
for k in range(5):
    event(14,f'bubble_vanish_{k+1}','bubble',68.0+k*.14,.35,-25-k*.7,-.4+k*.2)
event(15,'balcony_breeze','air',70.0,4.8,-34,.2,'ambience')
event(15,'distant_windchime','chime',71.2,2.4,-29,.38)
event(16,'washer_faraway','machine_water',75.0,4.0,-34,-.45,'ambience')
event(17,'quiet_room_tone','air',80.0,4.9,-43,.0,'ambience')
event(17,'cloth_answer','cloth',82.5,.65,-30,.1)
event(18,'soft_final_tone','resolve',88.5,1.5,-24,.05)

# Reserve headroom; individual files retain their independently adjustable gain.
peak=float(np.abs(mix).max())
global_gain=min(1.0,10**(-12/20)/(peak+1e-12))
mix*=global_gain
save(OUT/'SFX.wav',mix)
for s in range(18):
    save(OUT/'scene_stems'/f'S{s+1:02d}_SFX.wav',mix[int(s*5*SR):int((s+1)*5*SR)])
del mix

plan={'total_seconds':T,'sample_rate':SR,'channels':2,'pcm_bits':16,'tempo_bpm':96,'music_target_lufs':-25,
      'copyright':'Original procedural composition and original synthetic foley; no samples, lyrics or external audio.',
      'source_script':str(Path(__file__).resolve()),'music_file':'BGM.wav','sfx_file':'SFX.wav',
      'sfx_mix_gain_db':20*math.log10(global_gain),'dialogue_ducking_applied':False,
      'recommended_dialogue_duck_db':{'music':-4,'ambience':-6,'foley':-2},
      'sections':[{'start':0,'end':10,'mood':'soft plucked suspense'},{'start':10,'end':25,'mood':'bright discovery'},
                  {'start':25,'end':35,'mood':'gentle cat and slipper humour'},{'start':35,'end':60,'mood':'theme development'},
                  {'start':60,'end':70,'mood':'warm bubble fantasy'},{'start':70,'end':90,'mood':'theme return and cadence'}],
      'score':score,'events':events}
(OUT/'timeplan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf8')

# Two-pass integrated-loudness normalization avoids abrupt limiting and keeps
# dynamics; FFmpeg is the existing local executable, no install or network.
def loudness(path):
    p=subprocess.run([FFMPEG,'-hide_banner','-nostdin','-i',str(path),'-af','loudnorm=I=-25:TP=-7:LRA=12:print_format=json','-f','null','-'],capture_output=True,text=True,check=True)
    obj=re.findall(r'\{[^{}]*"input_i"[^{}]*\}',p.stderr,re.S)[-1]
    return json.loads(obj)
first=loudness(OUT/'BGM_prelevel.wav')
filt=('loudnorm=I=-25:TP=-7:LRA=12:linear=true:'
      f'measured_I={first["input_i"]}:measured_TP={first["input_tp"]}:'
      f'measured_LRA={first["input_lra"]}:measured_thresh={first["input_thresh"]}:'
      f'offset={first["target_offset"]}')
subprocess.run([FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(OUT/'BGM_prelevel.wav'),'-af',filt,'-ar',str(SR),'-ac','2','-t',str(T),'-c:a','pcm_s16le',str(OUT/'BGM.wav')],check=True)
stats={}
for name in ['BGM.wav','SFX.wav']:
    path=OUT/name
    with wave.open(str(path),'rb') as w:
        n=w.getnframes(); data=np.frombuffer(w.readframes(n),dtype='<i2').astype(np.float32)/32768
        pk=float(np.abs(data).max())
        stats[name]={'duration_seconds':n/SR,'sample_rate':SR,'channels':2,'pcm_bits':16,'sample_peak_dbfs':round(20*math.log10(pk+1e-12),3),'sample_peak_linear':pk,'clipped_samples':int(np.sum(np.abs(data)>=32767/32768))}
    measured=loudness(path)
    stats[name].update({'integrated_lufs':float(measured['input_i']),'true_peak_dbtp':float(measured['input_tp']),'loudness_range_lu':float(measured['input_lra'])})
stats['event_count']=len(events)
stats['scene_stem_count']=18
(OUT/'verification.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(stats,ensure_ascii=False,indent=2))
