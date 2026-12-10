#!/usr/bin/env python3
"""60 秒母版的声音：代码合成的背景音乐 + 按画面动作的音效（不配解说，用户 2026-10-16；不使用生成式音乐/音效模型）。
音乐：96 BPM，Am9 → Fmaj7 → Cadd9 → G6 循环；铺底 + 拨弦琶音 + 轻鼓，按段落起伏；开盖即停处短暂收住。
音效：布料落下、量杯、倒液、合盖、面板按键、进水、正反转水声、加热、细菌消散、排水、电机升速、风机、开盖、电机停转、落台。
音效出现时音乐自动压低。由 tools/master_assemble.py 调用 build(timeline, cfg, out_wav)。
"""
import math, wave
import numpy as np
SR = 48000
rng = np.random.default_rng(7)


def T(d): return np.arange(int(d * SR)) / SR
def noise(d): return rng.standard_normal(int(d * SR)).astype(np.float64)
def env_ad(n, a, d):   # 起音 a 秒、按 d 秒指数衰减
    t = np.arange(n) / SR; return np.clip(t / max(a, 1e-4), 0, 1) * np.exp(-np.maximum(t - a, 0) / d)
def fade(x, a=0.01, b=0.05):
    n = len(x); ia, ib = int(a * SR), int(b * SR)
    if ia: x[:ia] *= np.linspace(0, 1, ia)
    if ib: x[-ib:] *= np.linspace(1, 0, ib)
    return x
def band(x, lo, hi):
    """FFT 带通（边缘平滑），lo/hi 单位 Hz。"""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.clip((f - lo * 0.8) / (lo * 0.4 + 1e-9), 0, 1) if lo > 0 else np.ones_like(f)
    m = m * np.clip((hi * 1.2 - f) / (hi * 0.4), 0, 1)
    return np.fft.irfft(X * m, len(x))
def sweep_band(x, lo0, hi0, lo1, hi1, frame=4096):
    """分帧带通，频带随时间从 (lo0, hi0) 移到 (lo1, hi1)，重叠相加。"""
    out = np.zeros(len(x) + frame); win = np.hanning(frame); hop = frame // 2; n = len(x)
    for s in range(0, n, hop):
        seg = np.zeros(frame); e = min(n, s + frame); seg[:e - s] = x[s:e]
        k = s / max(1, n - 1); lo = lo0 + (lo1 - lo0) * k; hi = hi0 + (hi1 - hi0) * k
        out[s:s + frame] += band(seg * win, lo, hi)
    return out[:n]
def norm(x, peak=1.0): return x / (np.abs(x).max() + 1e-9) * peak


# ---------------- 音效 ----------------
def sfx_whoosh(d=1.2, up=True):
    x = noise(d); x = sweep_band(x, 200, 900, 1200, 5000) if up else sweep_band(x, 1500, 6000, 200, 800)
    t = T(d); e = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
    return norm(x * e, 0.6)
def sfx_riser(d=2.5):
    t = T(d); x = sweep_band(noise(d), 300, 1200, 2000, 9000) * (t / d) ** 2
    tone = np.sin(2 * np.pi * (220 + 220 * (t / d) ** 2) * t) * (t / d) ** 2 * 0.25
    return norm(x + tone, 0.5)
def sfx_click(f=2200, d=0.08):
    t = T(d); return norm(band(noise(d), 1500, 8000) * np.exp(-t / 0.006) * 0.5 + np.sin(2 * np.pi * f * t) * np.exp(-t / 0.015), 0.7)
def sfx_beep(f=1568, d=0.32, f2=None):
    t = T(d); x = np.sin(2 * np.pi * f * t) * 0.7 + np.sin(2 * np.pi * (f2 or f * 1.5) * t) * 0.3
    return norm(x * np.exp(-t / 0.07) * np.clip(t / 0.004, 0, 1), 0.55)
def sfx_cloth(d=0.35):
    t = T(d); x = band(noise(d), 120, 1400) * env_ad(len(t), 0.015, 0.08)
    return norm(x + np.sin(2 * np.pi * 85 * t) * env_ad(len(t), 0.005, 0.06) * 0.5, 0.45)
def sfx_thud(d=0.6):
    t = T(d); return norm(np.sin(2 * np.pi * (70 - 25 * t) * t) * np.exp(-t / 0.12) + band(noise(d), 40, 900) * np.exp(-t / 0.08) * 0.6, 0.9)
def sfx_lid_close(d=0.5):
    t = T(d); x = band(noise(d), 80, 2500) * np.exp(-t / 0.03) + np.sin(2 * np.pi * 120 * t) * np.exp(-t / 0.05) * 0.8
    return norm(x, 0.7)
def sfx_pour(d=0.8):
    t = T(d); am = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * (9 + 3 * np.sin(2 * np.pi * 1.3 * t)) * t))
    x = band(noise(d), 700, 3500) * am * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 0.6
    return norm(x, 0.5)
def sfx_fill(d=2.4):
    t = T(d); x = sweep_band(noise(d), 300, 2600, 200, 1800) * np.clip(t / 0.4, 0, 1) * np.clip((d - t) / 0.4, 0, 1)
    rumble = band(noise(d), 40, 220) * 0.5 * np.clip(t / d, 0, 1)
    return norm(x + rumble, 0.55)
def sfx_wash(d, rpm_keys, peak=0.6):
    """正反转水声：|转速| 决定水声强弱和电机嗡声，晃荡 LFO 让水声有起伏；换向停顿处安静。"""
    t = T(d); r = np.abs(np.interp(t, [k[0] for k in rpm_keys], [k[1] for k in rpm_keys])) / 250.0
    slosh = 0.6 + 0.4 * np.sin(2 * np.pi * 2.3 * t + 0.6 * np.sin(2 * np.pi * 0.7 * t))
    water = band(noise(d), 180, 1800) * r * slosh
    hum = sum(np.sin(2 * np.pi * h * 98 * t) / h for h in (1, 2, 3)) * r * 0.12
    return norm(fade(water + hum, 0.05, 0.1), peak)
def sfx_hum(d, f=100, level=0.35):
    t = T(d); x = (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2 * f * t)) * 0.4 + band(noise(d), 60, 400) * 0.6
    return norm(fade(x, 0.4, 0.5), level)
def sfx_sparkle(f=2637, d=0.7):
    t = T(d); x = (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.5 * t)) * np.exp(-t / 0.18) * np.clip(t / 0.01, 0, 1)
    return norm(x, 0.25)
def sfx_drain(d=1.4):
    t = T(d); am = np.clip(np.sin(2 * np.pi * (5 + 4 * rng.random()) * t + rng.random() * 6) * 1.6, 0, 1) * 0.6 + 0.4
    x = band(noise(d), 120, 700) * am * np.clip((d - t) / 0.5, 0, 1) * np.clip(t / 0.1, 0, 1)
    return norm(x, 0.55)
def sfx_spin(d, t_up0, t_up1, f0=70, f1=380, level=0.6):
    """电机：t_up0→t_up1 升速，之后保持高速；音高 f0→f1，带风噪。"""
    t = T(d); k = np.clip((t - t_up0) / (t_up1 - t_up0), 0, 1); k = k * k * (3 - 2 * k)
    f = f0 + (f1 - f0) * k; ph = 2 * np.pi * np.cumsum(f) / SR
    tone = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * (0.15 + 0.85 * k) * (t > t_up0 - 0.05)
    air = band(noise(d), 500, 6000) * k * 0.7
    return norm(fade(tone * 0.5 + air, 0.05, 0.15), level)
def sfx_fan(d, level=0.45):
    t = T(d); x = band(noise(d), 350, 3200) * np.clip(t / 0.6, 0, 1) * np.clip((d - t) / 0.4, 0, 1)
    tone = np.sin(2 * np.pi * 186 * t) * 0.15 * np.clip(t / 0.6, 0, 1)
    return norm(x + tone, level)
def sfx_stop(d=0.9, f0=160):
    """开盖：电机转速声在 0.4 秒内降下并停住。"""
    t = T(d); k = np.clip(1 - t / 0.45, 0, 1); f = 40 + f0 * k; ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.4 * np.sin(2 * ph)) * k ** 1.5 + band(noise(d), 200, 1500) * k ** 2 * 0.5
    return norm(x, 0.5)
def sfx_ui(d=0.12): return sfx_beep(2093, d, 3136) * 0.5

SFX = {"whoosh": sfx_whoosh, "riser": sfx_riser, "click": sfx_click, "beep": sfx_beep, "cloth": sfx_cloth, "thud": sfx_thud, "lid_close": sfx_lid_close,
       "pour": sfx_pour, "fill": sfx_fill, "wash": sfx_wash, "hum": sfx_hum, "sparkle": sfx_sparkle, "drain": sfx_drain, "spin": sfx_spin, "fan": sfx_fan,
       "stop": sfx_stop, "ui": sfx_ui}


# ---------------- 背景音乐 ----------------
BPM = 96; BEAT = 60 / BPM; BAR = 4 * BEAT
CHORDS = [[220.0, 261.63, 329.63, 392.0, 493.88], [174.61, 220.0, 261.63, 329.63, 392.0], [130.81, 196.0, 261.63, 293.66, 329.63], [196.0, 246.94, 293.66, 329.63, 392.0]]
def music(dur, sections):
    """sections: [(t0, t1, {"pad":g, "pluck":g, "kick":g, "hat":g})]，各层增益随段落平滑变化。"""
    t = T(dur); n = len(t)
    def layer_gain(name):
        g = np.zeros(n)
        for t0, t1, L in sections:
            g[(t >= t0) & (t < t1)] = L.get(name, 0.0)
        k = int(0.6 * SR); return np.convolve(np.r_[np.full(k, g[0]), g, np.full(k, g[-1])], np.ones(k) / k, "same")[k:-k]
    out = np.zeros(n)
    # 铺底：每小节一个和弦，交叉淡化
    pad = np.zeros(n)
    for bi in range(int(dur / BAR) + 2):
        t0 = bi * BAR; ch = CHORDS[bi % 4]; s0, s1 = max(0, int((t0 - 0.4) * SR)), min(n, int((t0 + BAR + 0.4) * SR))
        if s0 >= n: break
        tt = t[s0:s1]; w = np.clip((tt - t0 + 0.4) / 0.8, 0, 1) * np.clip((t0 + BAR + 0.4 - tt) / 0.8, 0, 1)
        for j, f in enumerate(ch[:4]):
            ph = 2 * np.pi * f * tt + j
            pad[s0:s1] += w * (np.sin(ph) + 0.2 * np.sin(2 * ph) + 0.07 * np.sin(3 * ph)) * (0.9 - 0.12 * j)
    pad = band(pad, 60, 2600); out += norm(pad, 0.5) * layer_gain("pad")
    # 拨弦琶音：八分音符，和弦音上行一个八度
    pl = np.zeros(n); step = BEAT / 2
    for k in range(int(dur / step)):
        t0 = k * step; ch = CHORDS[int(t0 / BAR) % 4]; f = ch[[0, 2, 4, 3, 1, 3, 2, 4][k % 8] % len(ch)] * 2
        s0 = int(t0 * SR); m = min(n - s0, int(0.5 * SR))
        if m <= 0: break
        tt = np.arange(m) / SR; pl[s0:s0 + m] += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt / 0.16) * np.clip(tt / 0.003, 0, 1) * (1.0 if k % 2 == 0 else 0.7)
    out += norm(pl, 0.32) * layer_gain("pluck")
    # 轻鼓：一、三拍软底鼓；反拍沙锤
    kk = np.zeros(n); hh = np.zeros(n)
    for k in range(int(dur / BEAT)):
        t0 = k * BEAT; s0 = int(t0 * SR)
        if k % 2 == 0:
            m = min(n - s0, int(0.35 * SR)); tt = np.arange(m) / SR
            kk[s0:s0 + m] += np.sin(2 * np.pi * (52 + 60 * np.exp(-tt / 0.03)) * tt) * np.exp(-tt / 0.13)
        s1 = int((t0 + BEAT / 2) * SR); m = min(n - s1, int(0.09 * SR))
        if m > 0: hh[s1:s1 + m] += rng.standard_normal(m) * np.exp(-np.arange(m) / SR / 0.025)
    out += norm(kk, 0.45) * layer_gain("kick") + norm(band(hh, 5000, 14000), 0.12) * layer_gain("hat")
    return out


def build(timeline, cfg, out_wav, dur):
    """timeline: {seg_id: 段起点秒}；cfg["sfx"]: [{seg, t, type, gain?, args?}]；cfg["music"]: 段落表（按 seg 相对时间）。"""
    n = int(dur * SR); fx = np.zeros(n)
    for c in cfg.get("sfx", []):
        t0 = timeline[c["seg"]] + c.get("t", 0.0); s = int(t0 * SR)
        if s >= n: continue
        x = SFX[c["type"]](*c.get("args", [])) * c.get("gain", 1.0)
        e = min(n, s + len(x)); fx[max(0, s):e] += x[max(0, -s):e - s]
    secs = [(timeline[a["seg0"]] + a.get("t0", 0), timeline[a["seg1"]] + a.get("t1", 0) if "seg1" in a else dur, a["layers"]) for a in cfg["music"]]
    mu = music(dur, secs)
    # 收尾：最后一个和弦延长并淡出；开盖即停处音乐短暂收住
    tt = np.arange(n) / SR
    for d in cfg.get("music_dips", []):
        t0 = timeline[d["seg"]] + d["t"]; mu *= 1 - d.get("depth", 0.7) * np.clip(1 - np.abs(tt - t0 - d.get("len", 0.6) / 2) / (d.get("len", 0.6) / 2 + 0.3), 0, 1)
    mu *= np.clip((dur - tt) / 1.8, 0, 1) ** 1.2 * np.clip(tt / 0.8, 0, 1)
    # 音效出现时压低音乐（最多 -6dB）
    envf = np.convolve(np.abs(fx), np.ones(int(0.05 * SR)) / int(0.05 * SR), "same")
    envf = np.convolve(envf, np.ones(int(0.3 * SR)) / int(0.3 * SR), "same")
    duck = 1 - 0.5 * np.clip(envf / (envf.max() * 0.35 + 1e-9), 0, 1)
    mix = mu * 0.55 * duck + fx * 0.9
    mix = mix / (np.abs(mix).max() + 1e-9) * 0.89
    st = np.stack([mix * (1 + 0.03 * np.sin(2 * np.pi * 0.1 * tt)), mix * (1 - 0.03 * np.sin(2 * np.pi * 0.1 * tt))], 1)
    w = wave.open(str(out_wav), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    return out_wav
