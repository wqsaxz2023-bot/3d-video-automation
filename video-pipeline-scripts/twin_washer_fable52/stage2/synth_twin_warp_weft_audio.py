#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
synth_twin_warp_weft_audio.py
=============================
《经纬 · WARP & WEFT》45.0s 原创配乐 + 帧级拟音合成脚本（48 kHz / 24-bit）
- 90 BPM（1 拍 = 20 帧 @ 30 fps，共 1350 帧 = 45.000 s）
- 竖版 I–II (0–639 帧)：D 多利亚（D Dorian），窄声场 35% M/S + 上下桶频谱区分
- 转换 III (640–779 帧)：7/8 拍（2+2+3），声场 35% → 100% 线性展开 + 旋转呼啸 + 精密云台咔哒
- 横版 IV (780–1179 帧)：F 利底亚（F Lydian，同七音不同主音），100% 宽声场 + 左右桶声像分离
- 尾声 V (1180–1349 帧)：3/4 呼吸小节 → D 大三和弦（首次出现 F#）+ 不锈钢钟音 D5
"""

import math
import os
import wave
import numpy as np

SR = 48000
FPS = 30.0
FRAMES = 1350
DUR = FRAMES / FPS  # 45.0s
N = int(SR * DUR)

# 音名转频率 (A4 = 440 Hz)
NOTE_MAP = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5,
            "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


def mtof(note):
    name = note[:-1]
    octv = int(note[-1])
    midi = 12 * (octv + 1) + NOTE_MAP[name]
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def f2s(frame):
    return int(round((frame / FPS) * SR))


def pan_gains(pan):
    """Equal-power pan: -1.0 (L) .. +1.0 (R)."""
    theta = (pan + 1.0) * 0.25 * math.pi
    return math.cos(theta), math.sin(theta)


def add_stereo(buf, start_s, mono, pan=0.0, gain=1.0):
    if start_s >= N or len(mono) == 0:
        return
    if start_s < 0:
        mono = mono[-start_s:]
        start_s = 0
    end_s = min(N, start_s + len(mono))
    seg = mono[: end_s - start_s] * gain
    gl, gr = pan_gains(pan)
    buf[start_s:end_s, 0] += seg * gl
    buf[start_s:end_s, 1] += seg * gr


def env_ad(n, attack_s=0.01, decay_curve=4.0):
    t = np.linspace(0.0, 1.0, n, endpoint=False)
    a_n = max(1, int(attack_s * SR))
    env = np.exp(-decay_curve * t)
    if a_n < n:
        env[:a_n] *= np.linspace(0.0, 1.0, a_n)
    return env


def synth_sub_pad(freq, dur_s, amp=0.18, warm=True):
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    sig = np.sin(2 * math.pi * freq * t)
    if warm:
        sig += 0.35 * np.sin(2 * math.pi * freq * 2.0 * t)
        sig += 0.12 * np.sin(2 * math.pi * freq * 3.0 * t)
    a = min(n // 4, int(0.35 * SR))
    r = min(n // 4, int(0.45 * SR))
    if a > 0:
        sig[:a] *= np.linspace(0.0, 1.0, a)
    if r > 0:
        sig[-r:] *= np.linspace(1.0, 0.0, r)
    return sig * amp


def synth_col_legno(freq, dur_s=0.22):
    """大提琴弓杆击弦：短促木质敲击 + 基频共鸣"""
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(int(freq * 10))
    body = (np.sin(2 * math.pi * freq * t) * 0.65 +
            np.sin(2 * math.pi * freq * 2.01 * t) * 0.25 +
            np.sin(2 * math.pi * freq * 3.02 * t) * 0.10)
    click = rng.normal(0, 1, n) * np.exp(-80.0 * t) * 0.35
    return (body * np.exp(-14.0 * t) + click) * 0.22


def synth_spiccato(freq, dur_s=0.16):
    """小/中提琴跳弓：明亮弹性弦乐短音"""
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    sig = (np.sin(2 * math.pi * freq * t) * 0.55 +
           np.sin(2 * math.pi * freq * 2.0 * t) * 0.30 +
           np.sin(2 * math.pi * freq * 3.0 * t) * 0.15)
    return sig * env_ad(n, 0.008, 7.5) * 0.17


def synth_bell(freq, dur_s=2.8):
    """不锈钢钟音 / 玻璃琴泛音"""
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    partials = [(1.0, 1.0, 2.2), (2.0, 0.45, 3.0), (2.756, 0.25, 4.2), (4.07, 0.12, 6.0)]
    sig = np.zeros(n)
    for ratio, amp, dec in partials:
        sig += amp * np.sin(2 * math.pi * freq * ratio * t) * np.exp(-dec * t)
    a = int(0.004 * SR)
    sig[:a] *= np.linspace(0.0, 1.0, a)
    return sig * 0.26


def synth_click(freq=2400.0, dur_s=0.045, amp=0.25):
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(int(freq))
    sig = np.sin(2 * math.pi * freq * t) * np.exp(-95.0 * t) + rng.normal(0, 0.4, n) * np.exp(-130.0 * t)
    return sig * amp


def synth_whoosh(dur_s, f_start=120.0, f_end=900.0, amp=0.20, seed=42):
    n = int(dur_s * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 1, n)
    # 简单一阶低通滑频
    out = np.zeros(n)
    y = 0.0
    for i in range(n):
        fc = f_start + (f_end - f_start) * (i / max(1, n - 1))
        alpha = min(0.95, 2 * math.pi * fc / SR)
        y = y + alpha * (noise[i] - y)
        out[i] = y
    win = np.sin(math.pi * np.linspace(0.0, 1.0, n)) ** 1.4
    return out * win * amp


def synth_water(dur_s, amp=0.16, seed=99):
    n = int(dur_s * SR)
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    base = synth_whoosh(dur_s, 350.0, 1400.0, amp=0.5, seed=seed)
    # 叠加随机水滴气泡共鸣
    drops = np.zeros(n)
    for _ in range(int(dur_s * 28)):
        pos = int(rng.integers(0, max(1, n - 2000)))
        f0 = rng.uniform(500.0, 1800.0)
        dn = min(1800, n - pos)
        dt = np.arange(dn) / SR
        f_inst = f0 * (1.0 + 1.8 * dt)
        drops[pos:pos + dn] += np.sin(2 * math.pi * f_inst * dt) * np.exp(-28.0 * dt) * 0.25
    env = np.sin(math.pi * np.linspace(0.0, 1.0, n)) ** 0.6
    return (base + drops) * env * amp


def simple_reverb(stereo, rt60=1.4, wet=0.22):
    """轻量化 Schroeder 多延迟混响，保证空间感且不浑浊"""
    out = stereo.copy()
    delays = [int(0.029 * SR), int(0.043 * SR), int(0.061 * SR), int(0.089 * SR)]
    for idx, d in enumerate(delays):
        g = 0.38 * (0.78 ** idx) * (rt60 / 1.5)
        g = min(0.55, g)
        if d < len(stereo):
            out[d:, 0] += stereo[:-d, 1 if idx % 2 else 0] * g * wet
            out[d:, 1] += stereo[:-d, 0 if idx % 2 else 1] * g * wet
    return out


def build_audio(out_wav):
    buf = np.zeros((N, 2), dtype=np.float64)

    # 1) L1 低音提琴泛音 + 次低频持续音 (D1 = 36.7 Hz)
    add_stereo(buf, f2s(0), synth_sub_pad(mtof("D1"), 10.67, amp=0.20, warm=True), pan=0.0)
    add_stereo(buf, f2s(320), synth_sub_pad(mtof("D2"), 10.67, amp=0.16, warm=True), pan=0.0)
    add_stereo(buf, f2s(640), synth_sub_pad(mtof("B1"), 4.67, amp=0.18, warm=True), pan=0.0)
    add_stereo(buf, f2s(780), synth_sub_pad(mtof("F1"), 13.33, amp=0.20, warm=True), pan=0.0)
    add_stereo(buf, f2s(1180), synth_sub_pad(mtof("C2"), 2.00, amp=0.18, warm=True), pan=0.0)
    add_stereo(buf, f2s(1240), synth_sub_pad(mtof("D2"), 3.67, amp=0.24, warm=True), pan=0.0)

    # 2) 和声垫 (Bars 2–17)
    chords = [
        (80, 80, ["D3", "F3", "A3", "E4"], 0.06, 0.0),
        (160, 80, ["F3", "A3", "C4", "E4"], 0.07, 0.0),
        (240, 80, ["G3", "B3", "D4", "E4"], 0.07, 0.0),
        (320, 80, ["D3", "F3", "A3", "E4"], 0.08, 0.0),
        (400, 80, ["E3", "C4", "E4", "G4"], 0.08, 0.0),
        (480, 80, ["F3", "A3", "C4", "B4"], 0.09, 0.0),
        (560, 80, ["G3", "C4", "D4", "G4"], 0.10, 0.0),
        (640, 70, ["E3", "B3", "D4", "G4"], 0.10, 0.0),
        (710, 70, ["G3", "B3", "D4", "A4"], 0.11, 0.0),
        (780, 80, ["F3", "A3", "C4", "E4", "B4"], 0.09, 0.0),
        (860, 80, ["F3", "G3", "B3", "D4"], 0.09, 0.0),
        (940, 80, ["F3", "A3", "C4", "E4", "G4"], 0.10, 0.0),
        (1020, 80, ["F3", "E4", "G4", "B4"], 0.10, 0.0),
        (1100, 80, ["F3", "A3", "C4", "E4"], 0.11, 0.0),
        (1180, 60, ["C3", "G3", "A3", "D4"], 0.09, 0.0),
        (1240, 110, ["D3", "A3", "D4", "F#4", "A4"], 0.15, 0.0),  # 尾声 D 大三（F# 首次出现）
    ]
    for sf, df, notes, amp, pan in chords:
        for idx, nt in enumerate(notes):
            p = pan + ((idx % 2) * 2 - 1) * (0.15 if sf < 640 else 0.40)
            add_stereo(buf, f2s(sf), synth_sub_pad(mtof(nt), df / FPS, amp=amp / len(notes) * 2.2), pan=p)

    # 3) 经动机 (竖版 Bars 2–10): D3 A3 D4 E4 | F4 E4 D4 A3 (col legno, 窄声场 ±0.25)
    warp_motif = ["D3", "A3", "D4", "E4", "F4", "E4", "D4", "A3"]
    for bar_start in range(80, 640, 80):
        for i, nt in enumerate(warp_motif):
            fr = bar_start + i * 10
            add_stereo(buf, f2s(fr), synth_col_legno(mtof(nt)), pan=-0.18 if i % 2 == 0 else 0.18, gain=0.85)

    # 4) 纬动机 (横版 Bars 11–15): F4 G4 A4 B4 | C5 B4 A4 G4 (spiccato, 宽声场 ±0.65)
    weft_motif = ["F4", "G4", "A4", "B4", "C5", "B4", "A4", "G4"]
    for bar_start in range(780, 1180, 80):
        for i in range(16):
            nt = weft_motif[i % 8]
            fr = bar_start + i * 5
            pan = -0.65 if (i % 2 == 0) else 0.65
            add_stereo(buf, f2s(fr), synth_spiccato(mtof(nt)), pan=pan, gain=0.75)

    # 5) 帧级拟音 F02–F24
    # F02: S01 经线光丝扫过
    add_stereo(buf, f2s(8), synth_whoosh(2.0, 1800.0, 240.0, amp=0.18, seed=2), pan=0.15)
    # F04–F06: S04 上屏四段弧点亮 + 数码滚动 + 下屏待机
    for k, nt in enumerate(["A5", "E5", "D5", "A4"]):
        add_stereo(buf, f2s(246 + k * 3), synth_bell(mtof(nt), dur_s=0.8), pan=0.0, gain=0.7)
    for k in range(8):
        add_stereo(buf, f2s(258 + k * 1.5), synth_click(2600.0, 0.025, 0.12), pan=0.0)
    add_stereo(buf, f2s(272), synth_bell(mtof("D5"), dur_s=0.9), pan=0.0, gain=0.55)

    # F07–F09: S05 上下门锁舌与开启
    add_stereo(buf, f2s(324), synth_click(1400.0, 0.06, 0.35), pan=0.10)
    add_stereo(buf, f2s(326), synth_whoosh(1.0, 260.0, 140.0, amp=0.14, seed=8), pan=-0.10)
    add_stereo(buf, f2s(336), synth_click(1150.0, 0.06, 0.30), pan=0.10)
    add_stereo(buf, f2s(338), synth_whoosh(1.0, 220.0, 120.0, amp=0.12, seed=9), pan=-0.10)

    # F10: S06 内桶旋转 + 提升筋经过 6 点位置笃音
    for fr in (415, 435, 455, 472):
        add_stereo(buf, f2s(fr), synth_click(420.0, 0.08, 0.18), pan=0.0)

    # F11–F13: S07 进水与翻滚 + S08 推入圆屏水声升腾
    add_stereo(buf, f2s(482), synth_click(1800.0, 0.04, 0.25), pan=0.0)
    add_stereo(buf, f2s(484), synth_water(2.5, amp=0.22, seed=12), pan=0.0)
    add_stereo(buf, f2s(560), synth_whoosh(2.6, 500.0, 3200.0, amp=0.16, seed=13), pan=0.0)

    # F14: S09 90° 世界旋转呼啸 + 7/8 云台咔哒
    add_stereo(buf, f2s(640), synth_whoosh(4.6, 180.0, 760.0, amp=0.22, seed=14), pan=0.0)
    for fr in (640, 660, 680, 710, 730, 750):
        add_stereo(buf, f2s(fr), synth_click(1900.0, 0.04, 0.22), pan=0.0)

    # F15: S10 横版落定
    add_stereo(buf, f2s(780), synth_sub_pad(58.0, 0.45, amp=0.32, warm=False), pan=0.0)

    # F16–F17: S11 左桶单脱 (pan -0.35)
    add_stereo(buf, f2s(866), synth_bell(mtof("A5"), dur_s=0.7), pan=-0.35, gain=0.65)
    add_stereo(buf, f2s(870), synth_whoosh(2.2, 220.0, 1250.0, amp=0.20, seed=17), pan=-0.35)

    # F18: S12 右桶 PTC 加热 (pan +0.35)
    add_stereo(buf, f2s(946), synth_water(2.3, amp=0.14, seed=18), pan=0.35)
    for fr in (960, 985, 1005):
        add_stereo(buf, f2s(fr), synth_click(3100.0, 0.03, 0.14), pan=0.35)

    # F19–F20: S13 PTC 热风烘干气流
    add_stereo(buf, f2s(1022), synth_whoosh(2.4, 340.0, 1400.0, amp=0.19, seed=19), pan=0.25)
    add_stereo(buf, f2s(1090), synth_whoosh(0.35, 900.0, 280.0, amp=0.22, seed=20), pan=0.0)

    # F21: S14 蓝光玻璃琴 A5
    add_stereo(buf, f2s(1102), synth_bell(mtof("A5"), dur_s=2.4), pan=0.30, gain=0.75)

    # F22: S15 横版双门依次开启
    add_stereo(buf, f2s(1184), synth_click(1350.0, 0.06, 0.32), pan=-0.35)
    add_stereo(buf, f2s(1196), synth_click(1350.0, 0.06, 0.32), pan=0.35)

    # F23–F24: S16 尾声 D5 不锈钢钟音 + 最后 6 帧淡出
    add_stereo(buf, f2s(1250), synth_bell(mtof("D5"), dur_s=3.2), pan=0.0, gain=1.0)
    add_stereo(buf, f2s(1250), synth_bell(mtof("A4"), dur_s=3.2), pan=-0.35, gain=0.6)
    add_stereo(buf, f2s(1250), synth_bell(mtof("F#4"), dur_s=3.2), pan=0.35, gain=0.55)

    # 空间混响 + 柔和防削波 + 尾端 6 帧淡出
    buf = simple_reverb(buf, rt60=1.6, wet=0.24)
    fade_n = f2s(6)
    buf[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]
    peak = np.max(np.abs(buf))
    if peak > 0.85:
        buf *= 0.85 / peak

    # 写入 24-bit PCM WAV
    pcm = np.clip(buf * (2 ** 23 - 1), -(2 ** 23), 2 ** 23 - 1).astype(np.int32)
    b = pcm.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(3)
        wf.setframerate(SR)
        wf.writeframes(b)
    print(f"已合成母带分轨前音频: {out_wav} ({os.path.getsize(out_wav)/1024/1024:.2f} MB, {DUR:.2f}s)")


if __name__ == "__main__":
    out_dir = "$HOME/Desktop/川科特视频剪辑/twin_washer_fable52/stage2"
    os.makedirs(out_dir, exist_ok=True)
    build_audio(os.path.join(out_dir, "twin_mix_master.wav"))
