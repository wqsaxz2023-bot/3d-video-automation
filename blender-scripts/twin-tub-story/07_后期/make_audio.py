#!/usr/bin/env python3
# 合成主题旋律(八音盒)和音效。用法: python3 make_audio.py audio_plan.json
# audio_plan.json: {"total":秒, "dawn":秒, "drum":秒, "dry":秒, "duck":[[起,止],...], "sfx":[{"t":秒,"type":"pop"},...]}
import numpy as np, wave, json, sys, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
P = json.load(open(sys.argv[1], encoding="utf-8"))
SR = 48000; T = P["total"]; N = int(SR*(T+1.0))
rng = np.random.default_rng(7)
def hz(m): return 440.0*2**((m-69)/12)
def tone(m, dur, amp, kind="box"):
    f = hz(m); t = np.arange(int(SR*dur))/SR
    if kind == "box":
        parts = [(1,1.0,3.2),(2,0.32,4.5),(3,0.10,6.0),(4.1,0.05,9.0)]
    elif kind == "soft":
        parts = [(1,1.0,2.2),(2,0.12,3.5)]
    else:  # bass
        parts = [(1,1.0,4.0),(2,0.25,6.0),(4,0.08,10.0)]
    y = sum(a*np.sin(2*np.pi*f*h*t)*np.exp(-t*d) for h,a,d in parts)
    atk = min(len(t), int(SR*0.004)); y[:atk] *= np.linspace(0,1,atk)
    rel = min(len(t), int(SR*0.03)); y[-rel:] *= np.linspace(1,0,rel)
    return amp*y
def add(buf, y, t0, pan=0.0):
    i = int(t0*SR)
    if i >= N: return
    y = y[:N-i]; l = np.sqrt((1-pan)/2); r = np.sqrt((1+pan)/2)
    buf[i:i+len(y),0] += y*l; buf[i:i+len(y),1] += y*r
mus = np.zeros((N,2)); sfx = np.zeros((N,2))
BEAT = 0.6; BAR = 4*BEAT
MEL = [[(76,1),(79,1),(84,1),(79,1)],[(81,1),(79,1),(76,2)],[(77,1),(81,1),(86,1),(81,1)],[(79,3),(None,1)],
       [(76,1),(79,1),(84,1),(88,1)],[(86,1),(84,1),(81,2)],[(79,1),(81,1),(79,1),(76,1)],[(74,1),(71,1),(72,2)]]
CH = [(48,[60,64,67]),(45,[57,60,64]),(41,[53,57,60]),(43,[55,59,62]),(48,[60,64,67]),(41,[53,57,60]),(43,[55,59,62]),(48,[60,64,67])]
end_start = T - 4.6
b = 0
while b*BAR < end_start - 0.01:
    t0 = b*BAR; k = b % 8
    night = t0 < P["dawn"] - 0.3
    inside = P["drum"] - 0.3 <= t0 < P["dry"] - 0.3
    # 旋律
    tt = t0
    for m, n in MEL[k]:
        if m is not None and tt < end_start:
            if night: add(mus, tone(m-12, n*BEAT*1.6, 0.20, "soft"), tt, -0.1)
            else:     add(mus, tone(m, n*BEAT*1.8, 0.22, "box"), tt, -0.15)
        tt += n*BEAT
    root, tri = CH[k]
    if night:
        add(mus, tone(root+12, BAR, 0.10, "soft"), t0, 0.1)
    else:
        add(mus, tone(root, BEAT*2, 0.20, "bass"), t0, 0.0)
        add(mus, tone(root+7, BEAT*1.5, 0.12, "bass"), t0+2*BEAT, 0.0)
        pat = [tri[0],tri[2],tri[1]+12,tri[2],tri[0]+12,tri[2],tri[1]+12,tri[2]]
        for j, m in enumerate(pat):
            if t0+j*BEAT/2 < end_start: add(mus, tone(m, BEAT*0.9, 0.065, "box"), t0+j*BEAT/2, 0.35)
        if inside:  # 轻打击: 反拍的沙沙声
            for j in (1,3,5,7):
                n = int(SR*0.05); y = rng.standard_normal(n)*np.exp(-np.arange(n)/SR*70)*0.035
                add(mus, np.diff(y, prepend=0), t0+j*BEAT/2, -0.3)
    b += 1
# 结尾: 琶音收束
for j, m in enumerate([48,60,64,67,72,76,79,84]):
    add(mus, tone(m, 4.2, 0.20 if j else 0.24, "box" if j else "bass"), end_start + 0.25 + j*0.13, (j-4)/10)
# 简单延时混响
d = int(SR*0.29); wet = np.zeros_like(mus); wet[d:] = mus[:-d]*0.28; wet[2*d:] += mus[:-2*d]*0.10
mus += wet[:, ::-1]
# 旁白时压低音乐
g = np.ones(N)
for a, e in P.get("duck", []):
    g[int(max(0,a-0.15)*SR):int(min(T,e+0.15)*SR)] = 0.45
k = int(SR*0.25); g = np.convolve(g, np.ones(k)/k, mode="same")
mus *= g[:,None]
fo = int(SR*1.2); mus[int(T*SR)-fo:int(T*SR)] *= np.linspace(1,0,fo)[:,None]; mus[int(T*SR):] = 0
# 音效
def lp(x, k): return np.convolve(x, np.ones(k)/k, mode="same")
def sfx_make(kind):
    if kind == "pop":
        n = int(SR*0.09); t = np.arange(n)/SR
        return 0.5*np.sin(2*np.pi*(420*t+2800*t*t))*np.exp(-t*38)
    if kind == "boing":
        n = int(SR*0.28); t = np.arange(n)/SR
        return 0.30*np.sin(2*np.pi*(280*t+520*t*t)+1.5*np.sin(2*np.pi*22*t))*np.exp(-t*9)
    if kind == "whoosh":
        n = int(SR*0.55); x = lp(rng.standard_normal(n), 40)*6
        return 0.30*x*np.hanning(n)
    if kind == "thunk":
        n = int(SR*0.22); t = np.arange(n)/SR
        return 0.55*np.sin(2*np.pi*95*t)*np.exp(-t*22) + 0.10*lp(rng.standard_normal(n),12)*np.exp(-t*60)
    if kind == "ding":
        return tone(91, 1.8, 0.30, "box") + tone(96, 1.8, 0.18, "box")
    if kind == "beep":
        n = int(SR*0.12); t = np.arange(n)/SR
        return 0.22*np.sin(2*np.pi*1760*t)*np.hanning(n)
    if kind == "shimmer":
        y = np.zeros(int(SR*1.8))
        for j in range(14):
            s = tone(int(rng.choice([84,88,91,96,100])), 0.9, 0.07, "box"); i = int(rng.uniform(0,0.9)*SR)
            y[i:i+len(s)] += s[:len(y)-i]
        return y
    if kind == "hiss":
        n = int(SR*2.0); x = rng.standard_normal(n); x = x - lp(x, 30)
        return 0.05*x*np.hanning(n)
    return np.zeros(1)
for e in P.get("sfx", []):
    add(sfx, sfx_make(e["type"])*e.get("gain",1.0), e["t"], e.get("pan",0.0))
def save(name, buf):
    buf = buf[:int(T*SR)]; pk = np.abs(buf).max()
    if pk > 0.98: buf = buf/pk*0.98
    w = wave.open(name, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((buf*32767).astype("<i2").tobytes()); w.close(); print(name, round(len(buf)/SR,2), "s peak", round(float(pk),3))
save("bgm.wav", mus); save("sfx.wav", sfx)
