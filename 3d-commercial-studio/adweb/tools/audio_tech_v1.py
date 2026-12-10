"""0.7kg 科技感短片（分镜 v6）的音乐、音效与闪避包络：纯本地振荡器、包络与固定种子噪声合成（不用外部素材或生成模型）。
用法：<Blender 自带 python3.11> -I adweb/tools/audio_tech_v1.py <输出目录>  → music_30s.wav、sfx_30s.wav、duck_30s.wav
- 音乐：冷色电子氛围（96 BPM，低音脉冲 + 柔和铺底 + 稀疏高音），代码合成
- 音效时间点按 adweb/src/tech_timeline.ts：扫光、面板、透视、洗涤/脱水电机、三级分离与落位、标注提示、片尾
声音为示意，不代表实机录音。
"""
import sys, wave
from pathlib import Path
import numpy as np

SR = 48000
DUR = 30.0
N = int(SR * DUR)
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)


def write(name, st):
    with wave.open(str(out / name), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(st, -1, 1) * 32767).astype("<i2").tobytes())



# —— 音乐 ——
def music():
    t = np.arange(N) / SR; B = 60 / 96
    mo = np.zeros((N, 2))
    roots = [45, 41, 43, 40]                      # A2 F2 G2 E2（每 2 小节换和声）
    def hz(m): return 440 * 2 ** ((m - 69) / 12)
    # 铺底：三个失谐正弦的柔和长音，随和声缓慢交替
    for bar in range(int(DUR / (4 * B)) + 1):
        r = roots[(bar // 2) % 4]; t0 = bar * 4 * B; n = int(4 * B * SR) + int(0.6 * SR)
        tt = np.arange(n) / SR; e = np.minimum(1, tt / 0.8) * np.minimum(1, np.maximum(0, (n / SR - tt)) / 0.8)
        pad = sum(np.sin(2 * np.pi * hz(r + 12 + iv) * (1 + d) * tt) for iv in (0, 7, 12) for d in (-0.002, 0.002)) / 6
        i0 = int(t0 * SR); j0 = min(N, i0 + n)
        if i0 < N: mo[i0:j0, 0] += pad[: j0 - i0] * e[: j0 - i0] * 0.10; mo[i0:j0, 1] += pad[: j0 - i0] * e[: j0 - i0] * 0.10
    # 低音脉冲：八分音符，短包络
    for k in range(int(DUR / (B / 2)) + 1):
        t0 = k * B / 2; r = roots[(int(t0 / (8 * B))) % 4]; n = int(0.22 * SR); tt = np.arange(n) / SR
        x = np.sin(2 * np.pi * hz(r - 12) * tt) * np.exp(-tt * 14) * (1.0 if k % 2 == 0 else 0.6)
        i0 = int(t0 * SR); j0 = min(N, i0 + n)
        if i0 < N: mo[i0:j0] += (x[: j0 - i0] * 0.16)[:, None]
    # 稀疏高音：每小节两下，左右交替
    rng2 = np.random.default_rng(7)
    for k in range(int(DUR / (2 * B)) + 1):
        t0 = k * 2 * B + B; r = roots[(int(t0 / (8 * B))) % 4]; n = int(0.9 * SR); tt = np.arange(n) / SR
        m = r + 24 + [0, 7, 12, 15][rng2.integers(0, 4)]
        x = (np.sin(2 * np.pi * hz(m) * tt) + 0.2 * np.sin(4 * np.pi * hz(m) * tt)) * np.exp(-tt * 4.5) * np.minimum(1, tt / 0.004)
        i0 = int(t0 * SR); j0 = min(N, i0 + n); p = 0.35 if k % 2 else -0.35
        if i0 < N: mo[i0:j0, 0] += x[: j0 - i0] * 0.05 * np.sqrt((1 - p) / 2); mo[i0:j0, 1] += x[: j0 - i0] * 0.05 * np.sqrt((1 + p) / 2)
    mo *= 0.45 / np.abs(mo).max()
    fi, fo = int(1.2 * SR), int(1.0 * SR)
    mo[:fi] *= np.linspace(0, 1, fi)[:, None]; mo[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return mo


write("music_30s.wav", music())

# —— 音效（kf_full_sfx.py 的合成原语）——
rng = np.random.default_rng(20261031)
L = np.zeros(N); R = np.zeros(N)


def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / d)


def put(sig, t0, gain=1.0, pan=0.0):
    i = int(t0 * SR); j = min(N, i + len(sig)); s = sig[: j - i] * gain
    L[i:j] += s * np.sqrt((1 - pan) / 2); R[i:j] += s * np.sqrt((1 + pan) / 2)


def add(*sigs):
    o = np.zeros(max(len(x) for x in sigs))
    for x in sigs:
        o[: len(x)] += x
    return o


def tone(f, dur, a=0.004, d=0.4, partials=((1, 1.0),)):
    n = int(dur * SR); t = np.arange(n) / SR
    return sum(g * np.sin(2 * np.pi * f * k * t) for k, g in partials) * env(n, a, d)


def bandnoise(dur, lo, hi):
    n = int(dur * SR); x = rng.standard_normal(n)
    X = np.fft.rfft(x); fr = np.fft.rfftfreq(n, 1 / SR)
    X[(fr < lo) | (fr > hi)] = 0
    y = np.fft.irfft(X, n); return y / (np.abs(y).max() + 1e-9)


def click(dur=0.03, lo=1500, hi=7000, d=0.006):
    return bandnoise(dur, lo, hi) * env(int(dur * SR), 0.0005, d)


def swell(dur, lo, hi, gain):
    n = int(dur * SR); return bandnoise(dur, lo, hi) * np.sin(np.linspace(0, np.pi, n)) ** 2 * gain


def fade(sig, a, b):
    n = len(sig); i = np.arange(n)
    return sig * np.minimum(1, np.minimum(i / (a * SR), (n - i) / (b * SR)))



bell = ((1, 1.0), (2.0, 0.25), (3.01, 0.08))
beep = ((1, 1.0), (3, 0.12))
# S1 扫光：一道柔和的气流扫音（左→右）
for k_, p_ in enumerate(np.linspace(-0.8, 0.8, 6)):
    put(swell(0.5, 600, 5000, 1.0), 0.15 + k_ * 0.28, 0.010, float(p_))
# S2 面板亮起与两次按键
put(tone(2000, 0.14, a=0.002, d=0.06, partials=beep), 2.08, 0.07)
put(tone(2400, 0.10, a=0.002, d=0.04, partials=beep), 3.45, 0.06)
put(tone(2400, 0.10, a=0.002, d=0.04, partials=beep), 4.15, 0.06)
# S3 落点
put(add(tone(196, 0.9, a=0.005, d=0.35, partials=bell) * 0.6, swell(0.5, 300, 2000, 1.0) * 0.3), 5.0, 0.06)
# S4 透视
put(swell(1.3, 800, 7000, 1.0), 7.55, 0.016, 0.1)
# S5 洗涤电机：正转、停顿、反转
for a_, b_ in ((9.1, 10.0), (10.3, 11.2)):
    put(fade(bandnoise(b_ - a_, 70, 600) * 0.7 + tone(95, b_ - a_, a=0.1, d=99) * 0.3, 0.15, 0.25), a_, 0.035)
# S6 脱水：电机声先升后降
n_ = int(1.4 * SR); tt = np.arange(n_) / SR; prof = np.sin(np.pi * tt / 1.4)
f_ = 80 + 260 * prof; ph = 2 * np.pi * np.cumsum(f_) / SR
put((np.sin(ph) * 0.5 + bandnoise(1.4, 150, 2500) * 0.5) * prof, 11.5, 0.05)
put(click(0.03, 300, 2500, 0.01), 12.9, 0.06)
# S7 三级分离：上升滑轨声（依次错开）
for t_, g_, p_ in ((13.0, 0.05, 0.0), (14.0, 0.04, -0.15), (14.6, 0.035, 0.15)):
    n_ = int(1.6 * SR); tt = np.arange(n_) / SR; e_ = np.sin(np.pi * tt / 1.6) ** 2
    put(bandnoise(1.6, 500, 3500) * e_ * 0.8 + np.sin(2 * np.pi * np.cumsum(220 + 180 * tt / 1.6) / SR) * e_ * 0.2, t_, g_, p_)
# S8 标注提示音（四个标签）
for t_, f0 in ((16.7, 1568), (17.05, 1760), (17.4, 1976), (17.75, 2093)):
    put(tone(f0, 0.35, a=0.003, d=0.12, partials=beep), t_, 0.035)
# 烘干风机轻声（停留期间）
put(fade(bandnoise(2.6, 150, 1200), 0.6, 0.8), 16.8, 0.012)
# S9 逆序归位：下落滑轨 + 三声落位（最后一声稍重）
for t_, g_ in ((19.5, 0.03), (20.0, 0.03), (20.5, 0.04)):
    n_ = int(1.5 * SR); tt = np.arange(n_) / SR; e_ = np.sin(np.pi * tt / 1.5) ** 2
    put(bandnoise(1.5, 400, 3000) * e_, t_, g_)
for t_, g_ in ((21.1, 0.09), (21.6, 0.09), (22.5, 0.14)):
    put(add(tone(130, 0.2, a=0.001, d=0.05), click(0.04, 300, 3000, 0.01) * 0.7), t_, g_)
# S10 外壳复原
put(swell(1.1, 400, 5000, 1.0), 23.1, 0.014)
# S11 片尾铃音
put(add(tone(587.33, 2.2, a=0.02, d=0.9, partials=bell), tone(880.0, 2.2, a=0.03, d=0.8, partials=bell) * 0.6), 25.3, 0.08)
put(add(tone(659.25, 2.6, a=0.02, d=1.1, partials=bell), tone(987.77, 2.6, a=0.03, d=0.9, partials=bell) * 0.5), 26.9, 0.065)
amb = bandnoise(DUR, 60, 900) * 0.003
L += amb; R += amb
st = np.stack([L, R], 1); peak = np.abs(st).max()
assert peak < 0.5, peak
write("sfx_30s.wav", st)

DUCK_DB = -6.0
DUCK_WIN = [(9.05, 13.0), (13.0, 16.4), (16.65, 18.2), (19.45, 22.8), (25.25, 28.5)]
t = np.arange(N) / SR; g = np.ones(N); low = 10 ** (DUCK_DB / 20)
for a, b in DUCK_WIN:
    w_ = np.clip(np.minimum((t - (a - 0.04)) / 0.04, ((b + 0.30) - t) / 0.30), 0, 1)
    g = np.minimum(g, 1 - (1 - low) * w_)
write("duck_30s.wav", np.stack([g, g], 1))
print("ADWEB_AUDIO_TECH_V1 OK", round(float(peak), 3))
