"""30 秒家居洗护短片 v9 的音乐、音效与音乐闪避包络（audio_v3.py 改时间轴：时间流逝镜头 17.0–19.5 s、烘干键 19.9 s、片尾字卡 25.8 s）（由 build/ad35/ad35_audio.py 复制改时间轴）：纯本地振荡器、包络与固定种子噪声合成（不用外部素材或生成模型）。
用法：<Blender 自带 python3.11> -I ad35_audio.py <输出目录>   → music_35s.wav、sfx_35s.wav、duck_35s.wav
- 音乐：与 35 秒版同一段代码（112 BPM、同一和弦进行与固定种子），时长 30 秒
- 音效：同一套合成原语，时间按 adweb/src/timeline.ts（开合盖、面板 taps、运行与烘干底噪、片尾）排布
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


# —— 音乐（ar183_tone.tone + ar187_score.score，时长 35 秒）——
def mtone(freq, dur, sr=SR, kind="pluck"):
    n = int(round(dur * sr)); t = np.arange(n) / sr
    if kind == "bass":
        x = np.sin(2 * np.pi * freq * t) + 0.12 * np.sin(2 * np.pi * 2 * freq * t); d = 1.0 / dur
    else:
        x = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * 2 * freq * t) + 0.10 * np.sin(2 * np.pi * 3 * freq * t); d = 2.5 / dur
    x = x * np.exp(-d * t) * np.minimum(1.0, t / 0.005)
    r = min(int(round(0.01 * sr)), n)
    if r > 0:
        x[n - r:] *= np.linspace(1.0, 0.0, r)
    p = float(np.max(np.abs(x))) if n else 0.0
    return (x / p if p > 1.0 else x).astype(np.float32)


def score(sr=SR):
    B = 60 / 112
    rng = np.random.default_rng(11); mo = np.zeros((N, 2), np.float32)
    roots = [38, 34, 41, 36]; ivs = [[0, 3, 7], [0, 4, 7], [0, 4, 7], [0, 4, 7]]

    def env(x, a=.003, r=.04):
        x = np.asarray(x, np.float32); n = len(x); e = np.ones(n, np.float32)
        na, nr = min(n, max(1, int(a * sr))), min(n, max(1, int(r * sr)))
        e[:na] = np.linspace(0, 1, na); e[n - nr:] *= np.linspace(1, 0, nr)
        return (x * e).astype(np.float32)

    def place(m, t, g, p):
        m = np.asarray(m, np.float32); i = int(round(t * sr))
        if i >= N or i + len(m) <= 0:
            return
        j = min(N, i + len(m)); s = m[max(0, -i):j - i]; i = max(i, 0)
        mo[i:j, 0] += s * g * np.sqrt((1 - p) / 2); mo[i:j, 1] += s * g * np.sqrt((1 + p) / 2)

    tk = np.arange(int(.16 * sr)) / sr
    kick = env(np.sin(2 * np.pi * np.cumsum(150 * np.exp(np.log(.3) * tk / .16)) / sr) * np.exp(-tk * 11), .001, .02)
    nh = int(.035 * sr)
    snare = env(np.diff(rng.standard_normal(int(.09 * sr) + 1)), .001, .03)
    hat = env(np.diff(rng.standard_normal(nh + 1)) * np.exp(-np.arange(nh) / nh * 5), .001, .008)
    for e in range(int(DUR / (B * .5)) + 1):
        t, bar = e * B * .5, (e // 8) % 4; r, iv = roots[bar], ivs[bar]
        place(hat, t, .012, .30 if e % 2 else -.30)
        place(env(mtone(440 * 2 ** (((r + 24 + iv[e % 3]) - 69) / 12), B * .5)), t, .12, .20 if e % 2 else -.20)
        if e % 8 == 0:
            for k, x in enumerate(iv):
                place(env(mtone(440 * 2 ** (((r + 24 + x) - 69) / 12), B * 1.6)), t + k * .02, .10, -.15 + .15 * k)
    for b in range(int(DUR / B) + 1):
        t, bar = b * B, (b // 4) % 4; r = roots[bar]
        place(env(mtone(440 * 2 ** ((r - 69) / 12), .42 * B, kind="bass"), .004, .03), t, .18, 0.)
        place(kick, t, .10, 0.)
        if b % 4 in (1, 3):
            place(snare, t, .035, -.05)
    mo *= .48 / np.max(np.abs(mo))
    fi, fo = int(.03 * sr), int(.8 * sr)
    mo[:fi] *= np.linspace(0, 1, fi)[:, None]; mo[-fo:] *= np.linspace(1, 0, fo)[:, None]
    assert np.all(np.isfinite(mo))
    return mo


write("music_30s.wav", score())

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
# S1→S2 叠化：极轻的空气声
put(swell(0.9, 500, 4000, 1.0), 3.25, 0.012, -0.2)
# S3a 开盖（7.2–8.4 s）
put(click(0.04, 800, 5000, 0.008), 7.22, 0.10, 0.1)
put(swell(1.2, 300, 2500, 1.0), 7.25, 0.035, 0.15)
# S4a 合盖（11.3–12.2 s）
put(swell(0.8, 250, 2000, 1.0), 11.35, 0.025)
put(add(tone(110, 0.18, a=0.001, d=0.045), click(0.04, 200, 1800, 0.012) * 0.6), 12.2, 0.14)
put(click(0.03, 1500, 6000, 0.006), 12.26, 0.08)
# S4b 面板亮起 + 启动（taps 14.2）
put(tone(2000, 0.14, a=0.002, d=0.06, partials=beep), 12.28, 0.08)
put(add(tone(2000, 0.12, a=0.002, d=0.05, partials=beep), tone(2667, 0.12, a=0.002, d=0.05, partials=beep) * 0.6), 14.3, 0.08)
# S5 运行：轻微进水声 + 低频运转底噪（不做沸腾、不做高速甩干声）
put(fade(bandnoise(1.8, 400, 3000), 0.4, 0.8), 14.6, 0.020, -0.1)
put(fade(bandnoise(5.0, 70, 500) * 0.8 + tone(90, 5.0, a=0.3, d=99) * 0.2, 0.6, 1.2), 14.7, 0.028)
# S5t 时间流逝：一声柔和的空气声（不用钟表滴答，避免暗示倒计时）
put(swell(2.4, 300, 3000, 1.0), 17.0, 0.016, -0.2)
# S6a 烘干键（taps 19.4）+ 确认
put(tone(2400, 0.10, a=0.002, d=0.04, partials=beep), 19.9, 0.07)
put(add(tone(2000, 0.12, a=0.002, d=0.05, partials=beep), tone(2667, 0.12, a=0.002, d=0.05, partials=beep) * 0.6), 20.05, 0.07)
# S6 送风底噪，随转场渐弱
put(fade(bandnoise(3.8, 120, 900) * 0.8 + tone(118, 3.8, a=0.3, d=99) * 0.2, 0.6, 1.6), 20.2, 0.028)
# S7 叠化与片尾
put(swell(1.0, 500, 4000, 1.0), 23.0, 0.012, 0.2)
put(add(tone(523.25, 2.0, a=0.02, d=0.8, partials=bell), tone(783.99, 2.0, a=0.03, d=0.7, partials=bell) * 0.6), 25.8, 0.09)
put(add(tone(659.25, 2.6, a=0.02, d=1.1, partials=bell), tone(1046.5, 2.6, a=0.03, d=0.9, partials=bell) * 0.5), 27.4, 0.07)
amb = bandnoise(DUR, 80, 1200) * 0.004
L += amb; R += amb
st = np.stack([L, R], 1); peak = np.abs(st).max()
assert peak < 0.5, peak
write("sfx_30s.wav", st)

# 音乐闪避：音效时间窗统一 -6 dB，起 40 ms、回 300 ms
DUCK_DB = -6.0
DUCK_WIN = [(7.20, 8.45), (11.35, 12.50), (12.25, 12.50), (14.28, 19.70), (19.88, 23.40), (25.78, 27.70), (27.38, 29.90)]
t = np.arange(N) / SR; g = np.ones(N); low = 10 ** (DUCK_DB / 20)
for a, b in DUCK_WIN:
    w_ = np.clip(np.minimum((t - (a - 0.04)) / 0.04, ((b + 0.30) - t) / 0.30), 0, 1)
    g = np.minimum(g, 1 - (1 - low) * w_)
write("duck_30s.wav", np.stack([g, g], 1))
print("ADWEB_AUDIO_V4 OK", round(float(peak), 3))
