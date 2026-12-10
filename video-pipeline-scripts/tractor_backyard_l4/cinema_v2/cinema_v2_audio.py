#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cinema_v2_audio.py
==================
「秋日黄金时刻 · 小小农场主的收获接力」v2 声音与封装（纯 Python 3 + numpy，不依赖 Blender）

  score   96 BPM / 4/4 / D 大调原创配乐的乐谱数据 → MIDI 小样 + 速度图 tempo_map.json + 帧级 hit 点表 hit_points.csv
  stems   程序化合成三条分轨（48 kHz / 24-bit WAV）
            music     暖调指弹吉他（Karplus–Strong + 箱体共鸣）+ 轻管弦（弦乐 / 拨弦 / 原声贝斯）+ 钟琴 / 钢片琴 + 轻打击
            foley     按 sfx_cues.json 的帧级数据逐帧合成：车灯咔哒 / 叮、12V 电机（音高 ∝ 转速，起步继电器）、
                      碾叶碎裂、压草、翻斗齿轮、28° 限位“咚”、卸叶哗啦、叶堆软沙、扬尘、风声、水滴“啵”、涟漪；
                      声像 = 声源屏幕 x 坐标，距离 → 衰减 + 混响比例；S05 慢动作段拉长 2.5×、降 4 个半音、加长混响
            ambience  秋风底噪（粉红噪声 + 阵风包络驱动的时变低通）+ 远处树叶沙沙
  master  闪避（关键 hit 点音乐 −4 dB / 300 ms）→ 混音 → ITU-R BS.1770-4 响度归一到 −14 LUFS → 4× 过采样真峰值
          限幅 −1 dBTP → 单声道兼容检查 → 母版 WAV + loudness_report.json
  mux     690 帧 PNG + 母版音频 → H.264 High 4:2:0 CRF 14 + AAC 320 kbps + faststart（交付版，含胶片颗粒）
          + ProRes 422 HQ 10-bit / PCM 24-bit 母版；写盘前清空元数据（-map_metadata -1，bitexact）
  qa      闪烁门禁：逐帧平均亮度差 + 时序 SSIM（体积镜头单独阈值）→ qa_flicker.json
  audit   脱敏扫描：输出文件名、PNG 文本块、容器 / 音频 / JSON 头部；敏感词仅以加盐哈希比对（本文件不含明文），
          另检查文件名中的非商业字样
  all     score → stems → master → mux（帧齐全时）→ audit

用法
  python3 cinema_v2_audio.py all --render-dir /content/drive/MyDrive/tractor_scene/cinema_v2
  python3 cinema_v2_audio.py stems --cues <render-dir>/sfx_cues.json --outdir <render-dir>/audio
  （缺 sfx_cues.json 时按时间线常量生成临时提示表，只用于先审节奏）

说明（如实）：合成音色的成品可作 M1 / M2 审片的临时配乐与基础拟音层；正式交付建议按 MIDI 小样委托作曲人真乐器录制
并取得原创买断授权，拟音可叠加 CC0 / 实录素材（stems 目录下替换同名分轨后重跑 master + mux 即可）。
"""

import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave

import numpy as np

SR = 48000
FPS = 24
BPM = 96
BEAT = 60.0 / BPM                      # 0.625 s = 15 frames
BAR = 4 * BEAT                         # 2.5 s = 60 frames
N_FRAMES = 690
DUR = N_FRAMES / float(FPS)            # 28.75 s
N = int(round(DUR * SR))
TARGET_LUFS, CEILING_DBTP = -14.0, -1.0
SHOT_IDS = ["S01_macro_awaken", "S02_backyard_journey", "S03_meet_rackfocus", "S04_dump_pour_close",
            "S05_golden_rain_slowmo", "S06_craft_macro_slider", "S07_sunset_crane_finale"]
SHOT_FRAMES = [120, 120, 90, 60, 90, 90, 120]
FILM_NAME = "autumn_backyard_cinema_v2"
DUCK_TYPES = ("headlight_click", "headlight_ding", "motor_relay", "leaf_crush", "dump_limit_thunk", "water_drop")


def log(msg):
    print(msg, flush=True)


def tb(beat):
    return beat * BEAT


def mtof(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


# ================================================================================================
# DSP 基础
# ================================================================================================
def next_pow2(n):
    return 1 << int(math.ceil(math.log2(max(2, n))))


def fft_filter(x, mag_fn, pad=SR):
    """Zero-phase magnitude filtering of a 1-D or (n, ch) signal; mag_fn(freqs) -> gain."""
    x = np.asarray(x, dtype=np.float64)
    n = x.shape[0]
    L = next_pow2(n + pad)
    X = np.fft.rfft(x, L, axis=0)
    f = np.fft.rfftfreq(L, 1.0 / SR)
    g = mag_fn(f)
    X *= g[:, None] if x.ndim == 2 else g
    return np.fft.irfft(X, L, axis=0)[:n]


def lp(fc, order=2):
    return lambda f: 1.0 / np.sqrt(1.0 + (f / fc) ** (2 * order))


def hp(fc, order=2):
    return lambda f: 1.0 / np.sqrt(1.0 + (fc / np.maximum(f, 1e-3)) ** (2 * order))


def bp(f1, f2, order=2):
    a, b = hp(f1, order), lp(f2, order)
    return lambda f: a(f) * b(f)


def peak_eq(fc, gain_db, q):
    g = 10 ** (gain_db / 20.0)
    return lambda f: 1.0 + (g - 1.0) / (1.0 + ((f - fc) / (fc / q)) ** 2)


def fft_conv(x, ir):
    """x (n, 2) or (n,), ir (m, 2): stereo convolution, output length n."""
    n = x.shape[0]
    L = next_pow2(n + ir.shape[0])
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    X = np.fft.rfft(x, L, axis=0)
    H = np.fft.rfft(ir, L, axis=0)
    return np.fft.irfft(X * H, L, axis=0)[:n]


def stft(x, n_fft=2048, hop=512):
    w = np.hanning(n_fft)
    pad = np.concatenate([np.zeros(n_fft // 2), x, np.zeros(n_fft)])
    n_fr = 1 + (len(pad) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n_fr)[:, None]
    return np.fft.rfft(pad[idx] * w, axis=1), w, hop, n_fft


def istft(S, w, hop, n_fft, n):
    fr = np.fft.irfft(S, n_fft, axis=1) * w
    out = np.zeros(hop * (S.shape[0] - 1) + n_fft)
    norm = np.zeros_like(out)
    for i in range(S.shape[0]):
        out[i * hop:i * hop + n_fft] += fr[i]
        norm[i * hop:i * hop + n_fft] += w * w
    out /= np.maximum(norm, 1e-8)
    return out[n_fft // 2:n_fft // 2 + n]


def shaped_noise(n, rng, mask_fn, n_fft=2048, hop=512):
    """White noise shaped by a time-varying spectral mask mask_fn(times[s], freqs[Hz]) -> (frames, bins)."""
    S, w, hop, n_fft = stft(rng.standard_normal(n), n_fft, hop)
    t = (np.arange(S.shape[0]) * hop) / float(SR)
    f = np.fft.rfftfreq(n_fft, 1.0 / SR)
    S *= mask_fn(t[:, None], f[None, :])
    return istft(S, w, hop, n_fft, n)


def pink(n, rng):
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1.0 / SR)
    X /= np.sqrt(np.maximum(f, 20.0))
    y = np.fft.irfft(X, n)
    return y / (np.std(y) + 1e-12)


def env_adsr(n, a, d, s, r, sustain_len):
    """Sample-domain ADSR (seconds) with a release after sustain_len seconds."""
    t = np.arange(n) / float(SR)
    e = np.where(t < a, t / max(a, 1e-4), np.where(t < a + d, 1.0 - (1.0 - s) * (t - a) / max(d, 1e-4), s))
    rel = np.clip((t - sustain_len) / max(r, 1e-4), 0.0, 1.0)
    return e * (1.0 - rel) ** 2


def pan_gains(pan):
    th = (np.clip(pan, -1.0, 1.0) + 1.0) * math.pi / 4.0
    return np.cos(th), np.sin(th)


def place(bus, sig, start_s, pan=0.0, gain=1.0):
    i0 = int(round(start_s * SR))
    if i0 >= bus.shape[0] or sig.size == 0:
        return
    if i0 < 0:
        sig = sig[-i0:]
        i0 = 0
    m = min(len(sig), bus.shape[0] - i0)
    gl, gr = pan_gains(pan)
    if sig.ndim == 2:
        bus[i0:i0 + m] += sig[:m] * gain
    else:
        bus[i0:i0 + m, 0] += sig[:m] * gain * gl
        bus[i0:i0 + m, 1] += sig[:m] * gain * gr


def reverb_ir(rt60, seed, length=None, predelay=0.015, damp=7000.0, early=True):
    rng = np.random.default_rng(seed)
    length = length or rt60 * 1.3
    m = int(length * SR)
    t = np.arange(m) / float(SR)
    ir = rng.standard_normal((m, 2)) * np.exp(-6.9 * t / rt60)[:, None]
    ir = fft_filter(ir, lp(damp, 1), pad=4096)
    pd = int(predelay * SR)
    ir = np.concatenate([np.zeros((pd, 2)), ir])[:m]
    if early:
        for k, (dl, g) in enumerate(((0.011, 0.5), (0.019, 0.35), (0.027, 0.3), (0.041, 0.22))):
            i = int(dl * SR)
            ir[i, k % 2] += g * 40
    ir /= np.sqrt(np.sum(ir ** 2) / 2.0) + 1e-12
    return ir


def polyblep_saw(freq_t):
    """Band-limited saw for a per-sample frequency array."""
    dt = freq_t / SR
    ph = np.cumsum(dt) % 1.0
    y = 2.0 * ph - 1.0
    a = ph < dt
    t = ph[a] / dt[a]
    y[a] -= t + t - t * t - 1.0
    b = ph > 1.0 - dt
    t = (ph[b] - 1.0) / dt[b]
    y[b] -= t * t + t + t + 1.0
    return y


# ================================================================================================
# 乐器
# ================================================================================================
def pluck(freq, dur, vel=0.8, bright=0.55, decay=0.996, pick=0.18, seed=0):
    """Karplus–Strong string, vectorised one period per step; pick-position comb + brightness filter."""
    rng = np.random.default_rng(seed)
    P = max(2, int(round(SR / freq)))
    n = int(dur * SR) + P + 2
    exc = rng.uniform(-1, 1, P)
    exc = fft_filter(exc, lp(600 + 9000 * bright, 1), pad=64)
    k = max(1, int(pick * P))
    exc = exc - np.roll(exc, k) * 0.9
    y = np.zeros(n)
    y[:P] = exc
    # loss tuned so the T60 roughly follows real nylon / steel strings (longer in the bass)
    g = decay ** (440.0 / max(freq, 40.0)) ** 0.35
    for s in range(P, n, P):
        e = min(s + P, n)
        cur = y[s - P:e - P]
        prev = y[s - P - 1:e - P - 1] if s - P - 1 >= 0 else np.concatenate([[0.0], y[s - P:e - P - 1]])
        y[s:e] = g * 0.5 * (cur + prev[:e - s])
    y = y[:int(dur * SR)]
    fade = np.ones_like(y)
    fr = min(len(y), int(0.03 * SR))
    fade[-fr:] = np.linspace(1.0, 0.0, fr)
    return y * fade * vel / (np.max(np.abs(y[:P * 4])) + 1e-9)


def bell(freq, dur, vel, partials=((1.0, 1.0, 2.4), (2.76, 0.45, 1.1), (5.40, 0.22, 0.55), (8.93, 0.10, 0.3))):
    t = np.arange(int(dur * SR)) / float(SR)
    y = np.zeros_like(t)
    for ratio, amp, tau in partials:
        f = freq * ratio
        if f < SR / 2.2:
            y += amp * np.sin(2 * math.pi * f * t) * np.exp(-t / tau)
    y *= np.minimum(1.0, t / 0.002)
    return y * vel * 0.5


def celesta(freq, dur, vel):
    return bell(freq, dur, vel, partials=((1.0, 1.0, 1.4), (2.0, 0.35, 0.6), (3.0, 0.12, 0.35), (4.1, 0.05, 0.2)))


def string_note(freq, dur, vel, attack=0.35, release=0.6, seed=0, voices=5, vib=True):
    rng = np.random.default_rng(seed)
    n = int((dur + release) * SR)
    t = np.arange(n) / float(SR)
    y = np.zeros(n)
    for v in range(voices):
        det = 2 ** (rng.uniform(-9, 9) / 1200.0)
        vb = (1.0 + 0.0035 * np.sin(2 * math.pi * rng.uniform(4.8, 5.8) * t + rng.uniform(0, 6))
              * np.clip((t - 0.25) / 0.4, 0, 1)) if vib else 1.0
        y += polyblep_saw(np.full(n, freq * det) * vb)
    y /= voices
    return y * env_adsr(n, attack, 0.3, 0.85, release, dur) * vel


def pizz(freq, dur, vel, seed=0):
    return pluck(freq, min(dur, 0.9), vel, bright=0.35, decay=0.985, pick=0.3, seed=seed)


def shaker_hit(vel, rng, length=0.045):
    n = int(length * SR)
    e = np.exp(-np.arange(n) / (0.012 * SR)) * np.minimum(1, np.arange(n) / (0.004 * SR))
    return rng.standard_normal(n) * e * vel


def tick(vel, rng):
    n = int(0.05 * SR)
    t = np.arange(n) / float(SR)
    return (0.6 * np.sin(2 * math.pi * 1900 * t) * np.exp(-t / 0.012) +
            0.5 * rng.standard_normal(n) * np.exp(-t / 0.004)) * vel


# ================================================================================================
# 乐谱：和声与动机（同一份数据驱动合成与 MIDI）
# ================================================================================================
V = {  # guitar voicings, low -> high (MIDI)
    "D": [50, 57, 62, 66, 69], "A/C#": [49, 52, 57, 64, 69], "Bm": [47, 54, 59, 62, 66],
    "G": [43, 50, 55, 59, 62], "Asus4": [45, 52, 57, 62, 64], "Em7": [40, 47, 50, 55, 59],
    "A": [45, 52, 57, 61, 64], "Dsus4": [50, 57, 62, 67, 69], "Dadd9": [50, 57, 64, 66, 69],
}
ROOT = {"D": 38, "A/C#": 37, "Bm": 35, "G": 31, "Asus4": 33, "Em7": 28, "A": 33, "Dsus4": 38, "Dadd9": 38}
CHORDS = [  # (start beat, end beat, chord)  — 46 beats = 28.75 s
    (0, 4, "D"), (4, 8, "A/C#"), (8, 12, "Bm"), (12, 16, "G"), (16, 20, "D"), (20, 22, "Asus4"),
    (24.5, 26, "G"), (26, 28, "Em7"), (28, 30, "G"), (30, 32, "A"), (32, 34, "D"), (34, 36, "A/C#"),
    (36, 38, "Bm"), (38, 40, "G"), (40, 42, "A"), (42, 44, "D"), (44, 44.75, "Dsus4"), (44.75, 46, "Dadd9"),
]
PATTERN = [0, 2, 1, 3, 2, 4, 3, 2]


def build_score(cuts_beats):
    ev = []  # (inst, start_s, dur_s, midi, vel)

    def add(inst, b0, db, m, v):
        ev.append((inst, tb(b0), tb(db), int(m), float(v)))
    # ---- guitar fingerpicking (S01-S03, S05-S07; S04 opens with a breath) ---------------------
    for b0, b1, ch in CHORDS:
        if b0 >= 22 and b0 < 24.5:
            continue
        vo = V[ch]
        if ch in ("Asus4", "Dadd9", "Dsus4") or b0 == 24.5:
            # held / strummed chords
            for k, m in enumerate(vo):
                add("guitar", b0 + 0.03 * k, b1 - b0 + 1.2, m, 0.62 if ch != "Asus4" else 0.5)
            continue
        soft = 0.42 if b0 < 4 else (0.36 if 26 <= b0 < 32 else 0.5)
        k8 = 0
        b = b0
        while b < b1 - 1e-6:
            m = vo[PATTERN[k8 % 8]]
            v = soft * (1.15 if k8 % 4 == 0 else 1.0)
            add("guitar", b, 1.6, m, v)
            b += 0.5
            k8 += 1
    # S01 natural harmonics (bar 1)
    for b, m in ((0.0, 74), (2.0, 81), (3.5, 78)):
        add("harmonic", b, 3.0, m, 0.30)
    # lead melody (guitar, from the motor start at beat 6 / 3.75 s)
    mel = [(6, .5, 66), (6.5, .5, 69), (7, 1, 71), (8, .5, 69), (8.5, .5, 66), (9, 1, 64), (10, 1, 62), (11, 1, 66),
           (12, .5, 67), (12.5, .5, 69), (13, 1, 71), (14, 1, 74), (15, 1, 73), (16, 2, 74)]
    for b, d, m in mel:
        add("lead", b, d + 0.6, m + 12, 0.48)
    # ---- bells: headlight motif A4–D5–F#5 on beats 2 / 3 / 4 (frames 31 / 46 / 61) -------------
    for b, m in ((2, 69), (3, 74), (4, 78)):
        add("glock", b, 3.0, m + 12, 0.55)
    add("glock", 42, 3.0, 78 + 12, 0.4)
    # ---- celesta: S03 motif + two "dings" on the headlight blinks (beats 19, 19.5) --------------
    for b, m in ((16, 78), (16.5, 81), (17, 83), (18, 81), (18.5, 78), (20, 76), (21, 74)):
        add("celesta", b, 2.0, m + 12, 0.32)
    for b, m in ((19, 81), (19.5, 86)):
        add("celesta", b, 1.5, m + 12, 0.42)
    # ---- strings ------------------------------------------------------------------------------
    for b0, b1, ch in CHORDS:
        vo = V[ch]
        if 8 <= b0 < 16:            # S02 pizzicato pulses
            b = b0
            while b < b1 - 1e-6:
                for m in (vo[1], vo[3]):
                    add("pizz", b, 0.4, m + 12, 0.45)
                b += 1.0
        if b0 >= 24.5:              # S04 hit -> S05 full strings -> S06 soft -> S07 tutti
            lvl = 0.55 if b0 < 32 else (0.28 if b0 < 38 else 0.6)
            for m in (ROOT[ch] + 12, vo[1] + 12, vo[2] + 12, vo[3] + 12):
                add("strings", b0, b1 - b0 + (1.6 if b1 >= 46 else 0.05), m, lvl)
    vio = [(26, 2, 71), (28, 1, 74), (29, 1, 76), (30, 2, 78), (38, 2, 74), (40, 2, 76), (42, 2, 78),
           (44, 2, 76)]
    for b, d, m in vio:
        add("violin", b, d, m + 12, 0.42)
    # ---- acoustic bass --------------------------------------------------------------------------
    for b0, b1, ch in CHORDS:
        if b0 < 8 or 16 <= b0 < 22:
            continue
        b = b0
        while b < b1 - 1e-6:
            add("bass", b, 1.6, ROOT[ch], 0.7)
            b += 2.0
    # ---- light percussion ------------------------------------------------------------------------
    for k in range(int((16 - 8) * 4)):
        add("shaker", 8 + k * 0.25, 0.05, 70, 0.22 if k % 2 else 0.32)
    for b in cuts_beats:
        add("tick", b, 0.1, 76, 0.5)
        for k, m in enumerate(V[next(c for s, e, c in CHORDS if s <= b + 1e-6 < e)]):
            add("strum", b + 0.012 * k, 1.4, m, 0.55)
    return ev


INSTR_PROGRAM = {"guitar": 25, "lead": 25, "harmonic": 25, "strum": 25, "glock": 9, "celesta": 8,
                 "pizz": 45, "strings": 48, "violin": 40, "bass": 32, "shaker": None, "tick": None}


def write_midi(events, path):
    ppq = 480

    def vlq(v):
        out = [v & 0x7F]
        v >>= 7
        while v:
            out.insert(0, (v & 0x7F) | 0x80)
            v >>= 7
        return bytes(out)

    def track(evs):
        evs = sorted(evs, key=lambda e: (e[0], e[1]))
        data, last = b"", 0
        for tick_, _, msg in evs:
            data += vlq(tick_ - last) + msg
            last = tick_
        data += b"\x00\xff\x2f\x00"
        return b"MTrk" + struct.pack(">I", len(data)) + data
    meta = [(0, 0, b"\xff\x51\x03" + (625000).to_bytes(3, "big")), (0, 0, b"\xff\x58\x04\x04\x02\x18\x08"),
            (0, 0, b"\xff\x59\x02\x02\x00")]
    tracks = [track(meta)]
    groups = {}
    for inst, s, d, m, v in events:
        if v <= 0:
            continue
        groups.setdefault(inst, []).append((s, d, m, v))
    for ch, (inst, notes) in enumerate(sorted(groups.items())):
        chan = 9 if INSTR_PROGRAM.get(inst) is None else ch % 9
        evs = [(0, 0, b"\xff\x03" + bytes([len(inst)]) + inst.encode())]
        if INSTR_PROGRAM.get(inst) is not None:
            evs.append((0, 0, bytes([0xC0 | chan, INSTR_PROGRAM[inst]])))
        for s, d, m, v in notes:
            t0 = int(round(s / BEAT * ppq))
            t1 = int(round((s + d) / BEAT * ppq))
            vel = max(1, min(127, int(v * 127)))
            evs.append((t0, 1, bytes([0x90 | chan, m, vel])))
            evs.append((max(t1, t0 + 1), 0, bytes([0x80 | chan, m, 0])))
        tracks.append(track(evs))
    with open(path, "wb") as fh:
        fh.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), ppq) + b"".join(tracks))


def render_music(events, cues):
    rng = np.random.default_rng(96)
    buses = {k: np.zeros((N + SR * 4, 2)) for k in ("guitar", "strings", "keys", "bass", "perc")}
    pans = {"guitar": -0.12, "lead": 0.10, "harmonic": 0.15, "strum": -0.05, "glock": 0.30, "celesta": 0.25,
            "pizz": -0.35, "strings": 0.0, "violin": 0.28, "bass": 0.0, "shaker": 0.45, "tick": -0.2}
    for i, (inst, s, d, m, v) in enumerate(events):
        if v <= 0:
            continue
        f = mtof(m)
        if inst in ("guitar", "lead", "strum"):
            sig = pluck(f, d, v, bright=0.62 if inst == "lead" else 0.5, seed=i)
            place(buses["guitar"], sig, s, pans[inst] + (m - 60) / 90.0)
        elif inst == "harmonic":
            place(buses["guitar"], bell(f, d, v, partials=((1.0, 1.0, 1.6), (2.0, 0.08, 0.5))), s, pans[inst])
        elif inst == "glock":
            place(buses["keys"], bell(f, d, v), s, pans[inst])
        elif inst == "celesta":
            place(buses["keys"], celesta(f, d, v), s, pans[inst])
        elif inst == "pizz":
            place(buses["strings"], pizz(f, d, v, seed=i), s, pans[inst] + (m - 72) / 60.0)
        elif inst == "strings":
            place(buses["strings"], string_note(f, d, v * 0.22, seed=i), s, (m - 62) / 40.0)
        elif inst == "violin":
            place(buses["strings"], string_note(f, d, v * 0.25, attack=0.18, release=0.5, seed=i, voices=3), s, 0.28)
        elif inst == "bass":
            place(buses["bass"], pluck(f, d, v, bright=0.25, decay=0.993, pick=0.35, seed=i), s, 0.0)
        elif inst == "shaker":
            place(buses["perc"], shaker_hit(v, rng), s, pans[inst])
        elif inst == "tick":
            place(buses["perc"], tick(v, rng), s, pans[inst])
    # S04: riser into the 28° hit (beat 24.5 = 15.3125 s) + low boom
    t_r0, t_hit = tb(22) + 0.40, tb(24.5)
    nr = int((t_hit - t_r0) * SR)
    rz = shaped_noise(nr, rng, lambda t, f: np.exp(-((np.log2(np.maximum(f, 20)) -
                                                       np.log2(300 + 7000 * (t / (t_hit - t_r0)) ** 2)) / 0.9) ** 2))
    rz *= np.linspace(0, 1, nr) ** 2 * 0.35
    tt = np.arange(nr) / SR
    rz += 0.08 * np.sin(2 * math.pi * np.cumsum(200 + 500 * (tt / tt[-1]) ** 2) / SR) * (tt / tt[-1]) ** 2
    place(buses["perc"], np.stack([rz, rz[::-1] * 0 + rz], axis=1), t_r0)
    tb_ = np.arange(int(1.2 * SR)) / SR
    boom = np.sin(2 * math.pi * (55 + 30 * np.exp(-tb_ / 0.05)) * tb_) * np.exp(-tb_ / 0.35) * 0.8
    place(buses["bass"], boom, t_hit)
    # bus processing: guitar body resonance, string air, bass warmth
    g = buses["guitar"]
    buses["guitar"] = fft_filter(g, lambda f: hp(70)(f) * peak_eq(110, 5, 2)(f) * peak_eq(220, 3, 2)(f) *
                                 peak_eq(3200, 2, 1.5)(f) * lp(11000, 1)(f))
    buses["strings"] = fft_filter(buses["strings"], lambda f: hp(90)(f) * lp(5200, 2)(f) * peak_eq(2600, 2, 1)(f))
    buses["bass"] = fft_filter(buses["bass"], lambda f: lp(1800, 2)(f) * hp(35)(f))
    buses["perc"] = fft_filter(buses["perc"], hp(150))
    dry = (buses["guitar"] * 1.0 + buses["strings"] * 0.9 + buses["keys"] * 0.55 + buses["bass"] * 0.8 +
           buses["perc"] * 0.4)
    wet = fft_conv(buses["guitar"] * 0.25 + buses["strings"] * 0.45 + buses["keys"] * 0.5 + buses["perc"] * 0.15,
                   reverb_ir(2.2, 11))
    mix = (dry + 0.28 * wet)[:N]
    # S04 breath: music stops for 0.4 s at the cut (13.75 s), riser enters after it
    t = np.arange(N) / SR
    gate = np.ones(N)
    c0 = tb(22)
    gate *= 1.0 - np.clip((t - c0 + 0.05) / 0.05, 0, 1) * (1.0 - np.clip((t - c0 - 0.38) / 0.03, 0, 1))
    mix *= gate[:, None]
    # natural Dadd9 decay to the end
    fade = np.clip((DUR - t) / 1.2, 0.0, 1.0) ** 1.5
    return mix * fade[:, None]


# ================================================================================================
# 拟音（按 sfx_cues.json 逐帧合成）
# ================================================================================================
def fallback_cues():
    """Timing-only cue table from the timeline constants (used only when sfx_cues.json is missing)."""
    log("[Cues] sfx_cues.json not found -> timing-only fallback (no pan / distance data)")
    film0 = np.cumsum([0] + SHOT_FRAMES[:-1]) + 1
    shot_of = sum([[s] * n for s, n in zip(SHOT_IDS, SHOT_FRAMES)], [])
    t = np.arange(N_FRAMES) / FPS
    cont = {k: [0.0] * N_FRAMES for k in ("rustle", "landings", "motor_dist", "pile_hits", "dump_flow_rate",
                                           "pour_pan", "motor_pan", "grass_press", "dump_speed", "motor_load")}
    cont["wind"] = list(0.25 + 0.1 * np.sin(0.9 * t))
    cont["slowmo"] = [0.4 if s.startswith("S05") else 1.0 for s in shot_of]
    cont["motor_rpm"] = [40.0 if 3.75 <= x < 13.4 else 0.0 for x in t]
    cont["motor_dist"] = [1.0] * N_FRAMES
    cont["pour_dist"] = [1.5] * N_FRAMES
    ev = []
    for f, ty in ((31, "headlight_click"), (46, "headlight_click"), (61, "headlight_click"), (91, "motor_relay"),
                  (286, "headlight_ding"), (293.5, "headlight_ding"), (368.5, "dump_limit_thunk"),
                  (631, "water_drop"), (632, "ripple")):
        ev.append(dict(type=ty, film_frame=f, t=(f - 1) / FPS, intensity=0.8, pan=0.0, dist=1.0, slowmo=1.0))
    cuts = [dict(film_frame=int(f), shot=s) for f, s in zip(film0, SHOT_IDS)]
    cuts += [dict(film_frame=511, shot="S06_b"), dict(film_frame=526, shot="S06_c"), dict(film_frame=541, shot="S06_d")]
    return dict(fps=FPS, frames=N_FRAMES, continuous=cont, events=ev, cuts=sorted(cuts, key=lambda c: c["film_frame"]),
                shot_of_frame=shot_of, fallback=True)


def frame_curve(vals):
    v = np.asarray(vals, dtype=np.float64)
    ft = np.arange(len(v)) / float(FPS)
    return np.interp(np.arange(N) / float(SR), ft, v)


def dist_gain(d):
    return float(np.clip(1.1 / (0.35 + d), 0.12, 2.2))


class Foley:
    def __init__(self, cues, seed=24):
        self.c = cues
        self.rng = np.random.default_rng(seed)
        self.bus = np.zeros((N + SR * 3, 2))
        self.send = np.zeros_like(self.bus)
        self.slow_send = np.zeros_like(self.bus)
        r = self.rng
        n_src = SR * 6
        self.src_hi = fft_filter(r.standard_normal(n_src), bp(2200, 7500, 2))
        self.src_lo = fft_filter(r.standard_normal(n_src), bp(2200 * 0.794, 7500 * 0.794, 2))
        self.src_crunch = fft_filter(r.standard_normal(n_src), bp(900, 6000, 1))
        for s in ("src_hi", "src_lo", "src_crunch"):
            a = getattr(self, s)
            setattr(self, s, a / (np.std(a) + 1e-12))

    def _put(self, sig, t, pan, gain, dist, slow=1.0):
        place(self.bus, sig, t, pan, gain)
        send = min(0.6, 0.08 + dist / 8.0)
        if slow < 0.99:
            place(self.slow_send, sig, t, pan, gain * 0.9)
        else:
            place(self.send, sig, t, pan, gain * send)

    def grain(self, length, slow=1.0, src=None):
        src = src if src is not None else (self.src_lo if slow < 0.99 else self.src_hi)
        n = int(length * SR * (2.5 if slow < 0.99 else 1.0))
        i = self.rng.integers(0, len(src) - n - 1)
        return src[i:i + n] * np.hanning(n)

    # ---- discrete events -----------------------------------------------------------------------
    def ev_signal(self, e):
        ty, it, slow = e["type"], e.get("intensity", 1.0), e.get("slowmo", 1.0)
        pf = 0.794 if slow < 0.99 else 1.0
        st = 2.5 if slow < 0.99 else 1.0
        r = self.rng
        tt = lambda s: np.arange(int(s * st * SR)) / SR  # noqa: E731
        if ty == "headlight_click":
            t = tt(0.06)
            return (np.sin(2 * math.pi * 3200 * pf * t) * np.exp(-t / 0.006) * 0.5 +
                    r.standard_normal(len(t)) * np.exp(-t / 0.0015) * 0.6) * it
        if ty == "headlight_ding":
            return bell(1568 * pf, 0.9 * st, 0.45 * it, partials=((1.0, 1.0, 0.5), (2.0, 0.3, 0.2), (3.01, 0.1, 0.1)))
        if ty in ("motor_relay", "dump_start", "bed_lower_start", "bed_lower_end", "motor_stop"):
            t = tt(0.12)
            thump = np.sin(2 * math.pi * 140 * pf * t) * np.exp(-t / 0.03)
            clk = r.standard_normal(len(t)) * np.exp(-t / 0.002)
            clk = fft_filter(clk, bp(800, 5000), pad=1024)
            return (0.7 * thump + 0.9 * clk) * it * (0.6 if ty == "motor_stop" else 1.0)
        if ty == "leaf_crush":
            n = int(0.16 * st * SR)
            y = np.zeros(n)
            for k in range(int(28 + 20 * it)):
                i0 = int(abs(r.normal(0.035, 0.03)) * st * SR)
                L = int(r.uniform(0.0008, 0.004) * SR * st)
                if i0 + L < n:
                    j = r.integers(0, len(self.src_crunch) - L - 1)
                    y[i0:i0 + L] += self.src_crunch[j:j + L] * np.hanning(L) * r.uniform(0.3, 1.0)
            return y * 0.6 * it
        if ty == "dump_limit_thunk":
            t = tt(0.6)
            return (np.sin(2 * math.pi * (68 * pf + 40 * np.exp(-t / 0.02)) * t) * np.exp(-t / 0.18) +
                    0.4 * fft_filter(r.standard_normal(len(t)), lp(900), pad=2048) * np.exp(-t / 0.05)) * it
        if ty == "dust_puff":
            t = tt(0.8)
            return fft_filter(r.standard_normal(len(t)), bp(200 * pf, 2000 * pf), pad=4096) * \
                np.sin(math.pi * np.clip(t / t[-1], 0, 1)) ** 2 * 0.35 * it
        if ty == "wind_gust":
            t = tt(0.9)
            S = shaped_noise(len(t), r, lambda tm, f: np.exp(-((np.log2(np.maximum(f, 20)) -
                             np.log2((400 + 1800 * np.sin(math.pi * np.clip(tm / t[-1], 0, 1))) * pf)) / 0.8) ** 2))
            return S * np.sin(math.pi * np.clip(t / t[-1], 0, 1)) * 0.6 * it
        if ty == "hero_land":
            return self.grain(0.03, slow) * 0.35 * it
        if ty == "water_drop":
            t = tt(0.12)
            f = (700 + 1500 * np.clip(t / 0.025, 0, 1)) * pf
            return (np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t / 0.035) +
                    0.15 * r.standard_normal(len(t)) * np.exp(-t / 0.004)) * 0.7 * it
        if ty == "ripple":
            t = tt(0.35)
            return np.sin(2 * math.pi * 310 * pf * t) * np.exp(-t / 0.09) * 0.25 * it
        return np.zeros(1)

    def render(self):
        c = self.c
        cont = c["continuous"]
        r = self.rng
        slow = np.asarray(cont.get("slowmo", [1.0] * N_FRAMES), dtype=np.float64)
        # ---- grains: rustle (sliding / flying leaves), landings, pile hits --------------------------
        rust = np.asarray(cont.get("rustle", [0] * N_FRAMES), dtype=np.float64)
        land = np.asarray(cont.get("landings", [0] * N_FRAMES), dtype=np.float64)
        ppan = np.asarray(cont.get("pour_pan", [0] * N_FRAMES), dtype=np.float64)
        pdist = np.asarray(cont.get("pour_dist", [1.5] * N_FRAMES), dtype=np.float64)
        for i in range(N_FRAMES):
            t0 = i / float(FPS)
            sl = slow[i]
            g = dist_gain(pdist[i])
            ng = int(min(140, rust[i] * 0.08 * sl + (r.random() < (rust[i] * 0.08 * sl) % 1)))
            for _ in range(ng):
                self._put(self.grain(r.uniform(0.004, 0.015), sl) * r.uniform(0.05, 0.16),
                          t0 + r.uniform(0, 1.0 / FPS), ppan[i] + r.normal(0, 0.25), g, pdist[i], sl)
            for _ in range(int(min(60, land[i]))):
                self._put(self.grain(r.uniform(0.02, 0.05), sl) * r.uniform(0.08, 0.2),
                          t0 + r.uniform(0, 1.0 / FPS), ppan[i] + r.normal(0, 0.15), g * 0.8, pdist[i], sl)
        # ---- continuous: pour whoosh, grass press, motor, dump gear --------------------------------
        t = np.arange(N) / float(SR)
        sl_s = frame_curve(slow)
        flow = frame_curve(cont.get("dump_flow_rate", [0] * N_FRAMES))
        if flow.max() > 0:
            hi = fft_filter(r.standard_normal(N), bp(1500, 8000))
            lo = fft_filter(r.standard_normal(N), bp(1500 * 0.794, 8000 * 0.794))
            sig = np.where(sl_s < 0.99, lo, hi) * np.clip(flow / max(flow.max(), 1e-6), 0, 1) ** 0.7 * 0.18
            gl, gr = pan_gains(frame_curve(ppan))
            gd = np.clip(1.1 / (0.35 + frame_curve(pdist)), 0.12, 2.2)
            self.bus[:N, 0] += sig * gl * gd
            self.bus[:N, 1] += sig * gr * gd
            self.send[:N, 0] += sig * gl * gd * 0.2
            self.send[:N, 1] += sig * gr * gd * 0.2
        mpan = frame_curve(cont.get("motor_pan", [0] * N_FRAMES))
        mdist = frame_curve(cont.get("motor_dist", [1] * N_FRAMES))
        mg = np.clip(1.1 / (0.35 + mdist), 0.12, 2.2)
        gl, gr = pan_gains(mpan)
        press = frame_curve(cont.get("grass_press", [0] * N_FRAMES))
        if press.max() > 0:
            am = 0.6 + 0.4 * np.abs(fft_filter(r.standard_normal(N), lp(18, 1)))
            sig = fft_filter(r.standard_normal(N), bp(800, 3500)) * am * np.clip(press / 0.6, 0, 1.2) * 0.10
            self.bus[:N, 0] += sig * gl * mg
            self.bus[:N, 1] += sig * gr * mg
        rpm = frame_curve(cont.get("motor_rpm", [0] * N_FRAMES))
        if rpm.max() > 0:
            omega = rpm * 2 * math.pi / 60.0
            f0 = 70.0 + 28.0 * omega
            on = np.clip(rpm / 6.0, 0, 1)
            on = fft_filter(on, lp(6, 1))
            saw = polyblep_saw(f0)
            whine = np.sin(2 * math.pi * np.cumsum(f0 * 7.3) / SR)
            hum = fft_filter(saw, lambda f: lp(2400, 2)(f) * peak_eq(900, 4, 2)(f))
            sig = (0.10 * hum + 0.035 * whine + 0.02 * fft_filter(r.standard_normal(N), bp(2000, 6000))) * on
            self.bus[:N, 0] += sig * gl * mg
            self.bus[:N, 1] += sig * gr * mg
        dsp = frame_curve(cont.get("dump_speed", [0] * N_FRAMES))
        if dsp.max() > 0:
            f0 = 220.0 + 9.0 * dsp
            on = np.clip(dsp / 25.0, 0, 1)
            sig = (0.05 * fft_filter(polyblep_saw(f0), lp(3000)) + 0.03 * np.sin(2 * math.pi * np.cumsum(f0 * 3.0) /
                   SR)) * on
            self.bus[:N] += sig[:, None] * 0.8
        # ---- events ----------------------------------------------------------------------------------
        for e in c["events"]:
            sig = self.ev_signal(e)
            self._put(sig, e["t"], e.get("pan", 0.0), dist_gain(e.get("dist", 1.0)), e.get("dist", 1.0),
                      e.get("slowmo", 1.0))
        out = self.bus[:N] + 0.35 * fft_conv(self.send[:N], reverb_ir(0.9, 21, predelay=0.008, damp=6000)) + \
            0.55 * fft_conv(self.slow_send[:N], reverb_ir(2.8, 22, predelay=0.03, damp=4500))
        return fft_filter(out, hp(40))


def render_ambience(cues, seed=33):
    rng = np.random.default_rng(seed)
    gust = frame_curve(cues["continuous"].get("wind", [0.25] * N_FRAMES))
    gust_s = fft_filter(gust, lp(3, 1))
    gf = np.interp(np.arange(0, N, 512) / SR, np.arange(N) / SR, gust_s)
    out = np.zeros((N, 2))
    common = pink(N, np.random.default_rng(seed + 7))
    for ch in range(2):
        base = 0.8 * common + 0.6 * pink(N, np.random.default_rng(seed + ch))      # wide but mono-safe
        S, w, hop, n_fft = stft(base)
        f = np.fft.rfftfreq(n_fft, 1.0 / SR)[None, :]
        gg = np.interp(np.arange(S.shape[0]), np.arange(len(gf)), gf)[:, None]
        fc = 250 + 1600 * gg
        S *= 1.0 / np.sqrt(1.0 + (f / fc) ** 4) * (0.35 + 0.9 * gg)
        out[:, ch] = istft(S, w, hop, n_fft, N) * 0.05
        leaves = fft_filter(rng.standard_normal(N), bp(3000, 9000)) * \
            np.abs(fft_filter(rng.standard_normal(N), lp(6, 1))) * 6
        out[:, ch] += leaves * 0.006 * (0.3 + gust_s ** 2 * 2)
    return fft_filter(out, hp(30))


# ================================================================================================
# 闪避 / 响度 / 真峰值 / 限幅
# ================================================================================================
def duck_curve(events, depth_db=-4.0, hold=0.30, att=0.02, rel=0.15):
    g = np.ones(N)
    t = np.arange(N) / float(SR)
    for e in events:
        if e["type"] not in DUCK_TYPES:
            continue
        t0 = e["t"]
        x = np.clip((t - (t0 - att)) / att, 0, 1) * (1 - np.clip((t - (t0 + hold)) / rel, 0, 1))
        g = np.minimum(g, 1.0 - (1.0 - 10 ** (depth_db / 20.0)) * x)
    return g


def k_weight(x):
    def biquad(b, a):
        def H(f):
            z = np.exp(-1j * 2 * np.pi * f / SR)
            return np.abs((b[0] + b[1] * z + b[2] * z * z) / (1 + a[1] * z + a[2] * z * z))
        return H
    h1 = biquad([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
    h2 = biquad([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])
    return fft_filter(x, lambda f: h1(f) * h2(f), pad=SR // 2)


def integrated_lufs(x):
    y = k_weight(x)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    if len(y) < blk:
        return -70.0
    ms = []
    for s in range(0, len(y) - blk + 1, hop):
        ms.append(np.sum(np.mean(y[s:s + blk] ** 2, axis=0)))
    ms = np.array(ms)
    L = -0.691 + 10 * np.log10(np.maximum(ms, 1e-12))
    keep = ms[L > -70.0]
    if keep.size == 0:
        return -70.0
    rel = -0.691 + 10 * np.log10(np.mean(keep)) - 10.0
    keep = ms[(L > -70.0) & (L > rel)]
    return float(-0.691 + 10 * np.log10(np.mean(keep)))


def oversample(x, k=4):
    n = x.shape[0]
    X = np.fft.rfft(x, axis=0)
    Y = np.zeros(((n * k) // 2 + 1, x.shape[1]), dtype=complex)
    Y[:X.shape[0]] = X
    return np.fft.irfft(Y, n * k, axis=0) * k


def true_peak_db(x):
    return float(20 * np.log10(np.max(np.abs(oversample(x))) + 1e-12))


def sliding_min(a, w):
    """Centered running minimum (van Herk / Gil–Werman), window 2w+1."""
    if w <= 0:
        return a.copy()
    k = 2 * w + 1
    n = len(a)
    pad = np.concatenate([np.full(w, a[0]), a, np.full(w + k, a[-1])])
    m = int(math.ceil(len(pad) / k)) * k
    pad = np.concatenate([pad, np.full(m - len(pad), a[-1])]).reshape(-1, k)
    pre = np.minimum.accumulate(pad, axis=1).ravel()
    suf = np.minimum.accumulate(pad[:, ::-1], axis=1)[:, ::-1].ravel()
    return np.minimum(suf[0:n], pre[k - 1:k - 1 + n])


def box(a, w):
    if w <= 0:
        return a
    c = np.cumsum(np.concatenate([np.full(w + 1, a[0]), a, np.full(w, a[-1])]))
    return (c[2 * w + 1:] - c[:-2 * w - 1]) / (2 * w + 1)


def limiter(x, ceiling_db):
    ceil = 10 ** (ceiling_db / 20.0)
    os_ = np.abs(oversample(x)).max(axis=1)
    det = os_.reshape(-1, 4).max(axis=1)[:x.shape[0]]
    g = np.minimum(1.0, ceil / np.maximum(det, 1e-12))
    w = int(0.0015 * SR)
    g = box(sliding_min(g, 2 * w), 2 * w)
    w2 = int(0.04 * SR)
    g = np.minimum(g, box(sliding_min(g, w2), w2))
    return x * g[:, None]


def master_chain(stems):
    music, foley, amb = stems["music"], stems["foley"], stems["ambience"]
    mix = music * 0.55 + foley * 1.0 + amb * 0.8
    gain_db = 0.0
    for _ in range(5):
        L = integrated_lufs(mix * 10 ** (gain_db / 20.0))
        gain_db += TARGET_LUFS - L
        y = limiter(mix * 10 ** (gain_db / 20.0), CEILING_DBTP - 0.3)
        Ly = integrated_lufs(y)
        if abs(Ly - TARGET_LUFS) < 0.1:
            break
        gain_db += TARGET_LUFS - Ly
    y = limiter(mix * 10 ** (gain_db / 20.0), CEILING_DBTP - 0.3)
    mono = (y[:, 0] + y[:, 1]) * 0.5
    corr = float(np.corrcoef(y[:, 0], y[:, 1])[0, 1])
    rep = dict(integrated_lufs=round(integrated_lufs(y), 2), true_peak_dbtp=round(true_peak_db(y), 2),
               target_lufs=TARGET_LUFS, ceiling_dbtp=CEILING_DBTP, gain_db=round(gain_db, 2),
               lr_correlation=round(corr, 3),
               mono_lufs=round(integrated_lufs(np.stack([mono, mono], axis=1)), 2),   # dual-mono downmix
               sample_rate=SR, bit_depth=24, duration_s=DUR, samples=N)
    rep["mono_drop_lu"] = round(rep["integrated_lufs"] - rep["mono_lufs"], 2)
    rep["mono_ok"] = rep["mono_drop_lu"] < 3.0 and corr > 0.2
    return y, rep


def write_wav24(path, x):
    x = np.clip(np.asarray(x, dtype=np.float64), -1.0, 1.0 - 1e-7)
    if x.ndim == 1:
        x = x[:, None]
    i = np.ascontiguousarray(np.round(x * 8388607.0).astype("<i4"))
    b = i.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    tmp = path + ".partial"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(3)
        w.setframerate(SR)
        w.writeframes(b)
    os.replace(tmp, path)


def read_wav(path):
    with wave.open(path, "rb") as w:
        ch, sw, n = w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
        if w.getframerate() != SR:
            raise SystemExit(f"{path}: sample rate must be {SR}")
    if sw == 3:
        a = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        i = (a[:, 0].astype(np.int32) | (a[:, 1].astype(np.int32) << 8) | (a[:, 2].astype(np.int32) << 16))
        i = np.where(i >= 1 << 23, i - (1 << 24), i)
        x = i / 8388608.0
    elif sw == 2:
        x = np.frombuffer(raw, "<i2") / 32768.0
    else:
        x = np.frombuffer(raw, "<i4") / 2147483648.0
    x = x.reshape(-1, ch)
    if ch == 1:
        x = np.repeat(x, 2, axis=1)
    out = np.zeros((N, 2))
    out[:min(N, len(x))] = x[:N]
    return out


# ================================================================================================
# 封装
# ================================================================================================
def find_ffmpeg(name="ffmpeg"):
    p = os.environ.get("FFMPEG") if name == "ffmpeg" else None
    if p and os.path.exists(p):
        return p
    p = shutil.which(name)
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe() if name == "ffmpeg" else None
    except Exception:
        return None


def png_ok(path):
    try:
        if os.path.getsize(path) < 1024:
            return False
        with open(path, "rb") as fh:
            h = fh.read(16)
            fh.seek(-12, os.SEEK_END)
            t = fh.read(12)
        return h[:8] == b"\x89PNG\r\n\x1a\n" and t[4:8] == b"IEND"
    except OSError:
        return False


def film_frames(render_dir):
    out, missing = [], []
    for sid, n in zip(SHOT_IDS, SHOT_FRAMES):
        for f in range(1, n + 1):
            p = os.path.join(render_dir, "shots", sid, f"{sid}_{f:04d}.png")
            if png_ok(p):
                out.append(p)
            else:
                out.append(None)
                missing.append((sid, f))
    return out, missing


def link_sequence(paths, work):
    os.makedirs(work, exist_ok=True)
    last = next((p for p in paths if p), None)
    for i, p in enumerate(paths, 1):
        p = p or last
        last = p
        dst = os.path.join(work, f"film_{i:04d}.png")
        try:
            os.symlink(os.path.abspath(p), dst)
        except OSError:
            shutil.copyfile(p, dst)
    return os.path.join(work, "film_%04d.png")


def mux(render_dir, audio_path, outdir, allow_partial=False, grain=True, crf=14):
    ff = find_ffmpeg()
    if not ff:
        log("[Mux] ffmpeg not found (PATH / $FFMPEG / imageio-ffmpeg) -> skipped")
        return []
    paths, missing = film_frames(render_dir)
    if missing and not allow_partial:
        log(f"[Mux] {len(missing)}/{N_FRAMES} frames missing (first {missing[:3]}) -> skipped "
            f"(use --allow-partial to hold the previous frame)")
        return []
    if all(p is None for p in paths):
        log("[Mux] no frames rendered yet -> skipped")
        return []
    vdir = os.path.join(outdir, "video")
    os.makedirs(vdir, exist_ok=True)
    outs = []
    with tempfile.TemporaryDirectory(prefix="cv2_seq_") as work:
        pattern = link_sequence(paths, work)
        clean = ["-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
                 "-flags:a", "+bitexact", "-metadata:s:v:0", "handler_name=Video", "-metadata:s:a:0",
                 "handler_name=Audio"]
        colr = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
        gr = ",noise=alls=4:allf=t" if grain else ""
        deliver = os.path.join(vdir, f"{FILM_NAME}_1080x1920_24p.mp4")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS), "-i", pattern, "-i", audio_path,
               "-map", "0:v:0", "-map", "1:a:0", "-t", f"{DUR:.4f}",
               "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p{gr}",
               "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
               "-r", str(FPS), *colr, "-c:a", "aac", "-b:a", "320k", "-ar", str(SR), "-movflags", "+faststart",
               *clean, deliver + ".partial.mp4"]
        if subprocess.run(cmd).returncode == 0:
            os.replace(deliver + ".partial.mp4", deliver)
            outs.append(deliver)
            log(f"[Mux] {deliver}")
        else:
            log("[Mux] H.264 delivery encode failed")
        master = os.path.join(vdir, f"{FILM_NAME}_1080x1920_24p_prores422hq.mov")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS), "-i", pattern, "-i", audio_path,
               "-map", "0:v:0", "-map", "1:a:0", "-t", f"{DUR:.4f}",
               "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le{gr}",
               "-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0", "-pix_fmt", "yuv422p10le", "-r", str(FPS),
               *colr, "-c:a", "pcm_s24le", "-ar", str(SR), *clean, master + ".partial.mov"]
        if subprocess.run(cmd).returncode == 0:
            os.replace(master + ".partial.mov", master)
            outs.append(master)
            log(f"[Mux] {master}")
        else:
            log("[Mux] ProRes master encode failed (ffmpeg without prores_ks?)")
    return outs


# ================================================================================================
# QA：闪烁门禁
# ================================================================================================
def qa_flicker(render_dir, outdir):
    ff = find_ffmpeg()
    if not ff:
        log("[QA] ffmpeg not found -> skipped")
        return None
    w, h = 135, 240
    report = {}
    for sid, n in zip(SHOT_IDS, SHOT_FRAMES):
        d = os.path.join(render_dir, "shots", sid)
        frames = [os.path.join(d, f"{sid}_{f:04d}.png") for f in range(1, n + 1)]
        have = [p for p in frames if png_ok(p)]
        if len(have) < 3:
            continue
        imgs = []
        for p in have:
            raw = subprocess.run([ff, "-v", "error", "-i", p, "-vf", f"scale={w}:{h}:flags=area,format=gray",
                                  "-f", "rawvideo", "-"], capture_output=True).stdout
            if len(raw) == w * h:
                imgs.append(np.frombuffer(raw, np.uint8).reshape(h, w) / 255.0)
        if len(imgs) < 3:
            continue
        lum = np.array([im.mean() for im in imgs])
        dl = np.abs(np.diff(lum)) / np.maximum(lum[:-1], 1e-3)

        def ssim(a, b):
            c1, c2 = 0.01 ** 2, 0.03 ** 2
            k = 7
            ker = np.ones(k) / k

            def blur(x):
                x = np.apply_along_axis(lambda r: np.convolve(r, ker, "same"), 1, x)
                return np.apply_along_axis(lambda c: np.convolve(c, ker, "same"), 0, x)
            ma, mb = blur(a), blur(b)
            va, vb, cv = blur(a * a) - ma * ma, blur(b * b) - mb * mb, blur(a * b) - ma * mb
            return float(np.mean(((2 * ma * mb + c1) * (2 * cv + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))))
        ss = np.array([ssim(imgs[i], imgs[i + 1]) for i in range(len(imgs) - 1)])
        vol = sid[:3] in ("S01", "S05", "S07")
        thr_l, thr_s = (0.03, 0.80) if vol else (0.02, 0.85)
        report[sid] = dict(frames_checked=len(imgs), max_luma_step=round(float(dl.max()), 4),
                           mean_luma_step=round(float(dl.mean()), 4), min_tssim=round(float(ss.min()), 4),
                           threshold_luma=thr_l, threshold_tssim=thr_s,
                           pass_=bool(dl.max() <= thr_l and ss.min() >= thr_s))
        log(f"[QA] {sid:<26} luma step max {dl.max():.4f} (≤{thr_l})  tSSIM min {ss.min():.3f} (≥{thr_s})  "
            f"{'PASS' if report[sid]['pass_'] else 'CHECK'}")
    path = os.path.join(outdir, "qa_flicker.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    return report


# ================================================================================================
# 脱敏审计（敏感词只以加盐 SHA-256 摘要保存）
# ================================================================================================
SALT = "cinema-v2:"
SENSITIVE_DIGESTS = {"1622837c33c2206c2158", "39496bcc78f1a54d7a21", "07f0820768390bd0975d", "928dd4391408952d354c"}
SENSITIVE_LENGTHS = {4, 9}
NONCOMMERCIAL = re.compile(r"(preview|demo|test|wip|draft|示意|预览|生成|修改|审核)", re.I)


def _digest(tok):
    return hashlib.sha256((SALT + tok).encode()).hexdigest()[:20]


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_sensitive(text, digests, lengths):
    s = _norm(text)
    hits = set()
    for L in lengths:
        for i in range(0, max(0, len(s) - L + 1)):
            if _digest(s[i:i + L]) in digests:
                hits.add(s[i:i + L][:2] + "*" * (L - 2))
    return hits


def _png_text(path):
    out = []
    try:
        with open(path, "rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                return ""
            while True:
                hd = fh.read(8)
                if len(hd) < 8:
                    break
                ln, typ = struct.unpack(">I4s", hd)
                if typ in (b"tEXt", b"iTXt", b"zTXt", b"eXIf"):
                    out.append(fh.read(ln).decode("latin-1", "ignore"))
                    fh.seek(4, 1)
                elif typ == b"IEND":
                    break
                else:
                    fh.seek(ln + 4, 1)
    except OSError:
        pass
    return " ".join(out)


def _strings(blob, minlen=4):
    return " ".join(m.decode("latin-1") for m in re.findall(rb"[\x20-\x7e]{%d,}" % minlen, blob))


def audit_tree(root, extra_codes=(), deep=False):
    digests = set(SENSITIVE_DIGESTS)
    lengths = set(SENSITIVE_LENGTHS)
    for c in extra_codes:
        t = _norm(c)
        if t:
            digests.add(_digest(t))
            lengths.add(len(t))
    bad, warn, n_files = [], [], 0
    t0 = time.time()
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if not d.startswith("_") and d != "__pycache__"]
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root)
            n_files += 1
            hits = find_sensitive(rel, digests, lengths)
            if NONCOMMERCIAL.search(rel):
                warn.append(f"non-commercial word in file name: {rel}")
            ext = fn.lower().rsplit(".", 1)[-1]
            text = ""
            try:
                if ext == "png":
                    text = _png_text(p)
                elif ext in ("json", "jsonl", "csv", "txt", "md"):
                    with open(p, "rb") as fh:
                        text = fh.read(4 << 20).decode("utf-8", "ignore")
                elif ext == "blend" and not deep:
                    text = ""
                else:
                    size = os.path.getsize(p)
                    with open(p, "rb") as fh:
                        head = fh.read(256 << 10)
                        fh.seek(max(0, size - (256 << 10)))
                        tail = fh.read()
                    text = _strings(head + tail)
            except OSError:
                pass
            if text:
                hits |= find_sensitive(text, digests, lengths)
            if hits:
                bad.append(f"{rel}: {sorted(hits)}")
    for b in bad:
        log(f"[Audit] SENSITIVE {b}")
    for w in warn:
        log(f"[Audit] WARN {w}")
    log(f"[Audit] {n_files} files scanned in {time.time() - t0:.0f}s -> "
        f"{'CLEAN' if not bad else f'{len(bad)} files need attention'}"
        + (f", {len(warn)} naming warnings" if warn else ""))
    return not bad


def manifest_codes(assets_dir):
    if not assets_dir:
        return []
    p = os.path.join(assets_dir, "parts_color_manifest.json")
    try:
        with open(p, "r", encoding="utf-8") as fh:
            m = json.load(fh)
        return [k for k in m.get("models", {}) if k != "trailer"]
    except (OSError, ValueError):
        return []


# ================================================================================================
# 命令
# ================================================================================================
def load_cues(path):
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            c = json.load(fh)
        if c.get("frames") != N_FRAMES or c.get("fps") != FPS:
            raise SystemExit(f"{path}: expected {N_FRAMES} frames @ {FPS} fps")
        log(f"[Cues] {path}: {len(c['events'])} events")
        return c
    return fallback_cues()


def cmd_score(args, cues):
    sdir = os.path.join(args.outdir, "score")
    os.makedirs(sdir, exist_ok=True)
    cut_beats = [(c["film_frame"] - 1) / FRAMES_PER_BEAT_F for c in cues["cuts"] if "S06" in c["shot"]]
    cut_beats = [b for b in cut_beats if abs(b - round(b)) < 1e-6]
    events = build_score(cut_beats)
    write_midi(events, os.path.join(sdir, f"{FILM_NAME}_score.mid"))
    beats = [dict(beat=i + 1, bar=i // 4 + 1, beat_in_bar=i % 4 + 1, film_frame=1 + i * FRAMES_PER_BEAT_I,
                  t=round(i * BEAT, 4)) for i in range(int(DUR / BEAT) + 1)]
    with open(os.path.join(sdir, "tempo_map.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(bpm=BPM, meter="4/4", key="D major", fps=FPS, frames_per_beat=FRAMES_PER_BEAT_I,
                       frames_per_bar=4 * FRAMES_PER_BEAT_I, bars=DUR / BAR, chords=[dict(beat=b0 + 1, until=b1 + 1,
                       chord=ch, t=round(tb(b0), 4)) for b0, b1, ch in CHORDS], beats=beats), fh, indent=1)
    rows = []
    for c in cues["cuts"]:
        rows.append(("cut", c["film_frame"], c["shot"], ""))
    for e in cues["events"]:
        rows.append((e["type"], e["film_frame"], e.get("shot", ""), e.get("intensity", "")))
    for b in (2, 3, 4, 19, 19.5, 24.5, 42):
        rows.append(("music_hit", 1 + b * FRAMES_PER_BEAT_I, "", ""))
    rows.sort(key=lambda r: float(r[1]))
    with open(os.path.join(sdir, "hit_points.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["type", "film_frame", "time_s", "bar", "beat_in_bar", "off_grid_frames", "shot", "intensity"])
        for ty, f, shot, it in rows:
            f = float(f)
            beat = (f - 1) / FRAMES_PER_BEAT_I
            off = (beat - round(beat * 2) / 2) * FRAMES_PER_BEAT_I
            w.writerow([ty, round(f, 2), round((f - 1) / FPS, 4), int(beat // 4) + 1, round(beat % 4 + 1, 3),
                        round(off, 2), shot, it])
    log(f"[Score] {len(events)} notes -> {sdir} (MIDI + tempo_map.json + hit_points.csv)")
    return events


def cmd_stems(args, cues, events):
    sdir = os.path.join(args.outdir, "stems")
    os.makedirs(sdir, exist_ok=True)
    t0 = time.time()
    music = render_music(events, cues)
    log(f"[Stems] music {time.time() - t0:.0f}s")
    t1 = time.time()
    foley = Foley(cues).render()
    log(f"[Stems] foley {time.time() - t1:.0f}s")
    amb = render_ambience(cues)
    out = {}
    for name, x in (("music", music), ("foley", foley), ("ambience", amb)):
        pk = np.max(np.abs(x)) + 1e-12
        x = x * (0.5 / pk)                         # stems at −6 dBFS peak; the master re-balances
        p = os.path.join(sdir, f"{name}_48k24.wav")
        write_wav24(p, x)
        out[name] = x
        log(f"[Stems] {p}")
    return out


def cmd_master(args, cues, stems=None):
    sdir = os.path.join(args.outdir, "stems")
    if stems is None:
        stems = {k: read_wav(os.path.join(sdir, f"{k}_48k24.wav")) for k in ("music", "foley", "ambience")}
    stems = dict(stems)
    stems["music"] = stems["music"] * duck_curve(cues["events"])[:, None]
    y, rep = master_chain(stems)
    path = os.path.join(args.outdir, f"{FILM_NAME}_master_48k24.wav")
    write_wav24(path, y)
    rep["file"] = os.path.basename(path)
    with open(os.path.join(args.outdir, "loudness_report.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    log(f"[Master] {path}: {rep['integrated_lufs']} LUFS, {rep['true_peak_dbtp']} dBTP, L/R corr "
        f"{rep['lr_correlation']}, mono drop {rep['mono_drop_lu']} LU ({'ok' if rep['mono_ok'] else 'check'})")
    return path


FRAMES_PER_BEAT_I = FPS * 60 // BPM
FRAMES_PER_BEAT_F = float(FRAMES_PER_BEAT_I)


def main():
    ap = argparse.ArgumentParser(description="cinema v2 score / foley / master / mux / qa / audit")
    ap.add_argument("command", choices=("score", "stems", "master", "mux", "qa", "audit", "all"))
    ap.add_argument("--render-dir", default=None, help="render outdir (shots/, sfx_cues.json)")
    ap.add_argument("--outdir", default=None, help="default <render-dir>/audio")
    ap.add_argument("--cues", default=None, help="default <render-dir>/sfx_cues.json")
    ap.add_argument("--assets-dir", default=None, help="for deriving model codes for the audit")
    ap.add_argument("--allow-partial", action="store_true", help="mux even if frames are missing (holds previous)")
    ap.add_argument("--no-grain", action="store_true")
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--deep-audit", action="store_true", help="also scan .blend files")
    args = ap.parse_args()
    if not args.render_dir and not args.outdir:
        raise SystemExit("give --render-dir and/or --outdir")
    args.outdir = args.outdir or os.path.join(args.render_dir, "audio")
    os.makedirs(args.outdir, exist_ok=True)
    cues_path = args.cues or (os.path.join(args.render_dir, "sfx_cues.json") if args.render_dir else None)
    t0 = time.time()
    if args.command == "audit":
        ok = audit_tree(args.render_dir or args.outdir, manifest_codes(args.assets_dir), deep=args.deep_audit)
        sys.exit(0 if ok else 2)
    if args.command == "qa":
        qa_flicker(args.render_dir, args.outdir)
        return
    cues = load_cues(cues_path)
    if args.command == "score":
        cmd_score(args, cues)
    elif args.command == "stems":
        cmd_stems(args, cues, cmd_score(args, cues))
    elif args.command == "master":
        cmd_master(args, cues)
    elif args.command == "mux":
        mux(args.render_dir, os.path.join(args.outdir, f"{FILM_NAME}_master_48k24.wav"), args.outdir,
            args.allow_partial, not args.no_grain, args.crf)
    else:
        ev = cmd_score(args, cues)
        stems = cmd_stems(args, cues, ev)
        master = cmd_master(args, cues, stems)
        if args.render_dir:
            mux(args.render_dir, master, args.outdir, args.allow_partial, not args.no_grain, args.crf)
            audit_tree(args.render_dir, manifest_codes(args.assets_dir), deep=args.deep_audit)
        else:
            audit_tree(args.outdir, manifest_codes(args.assets_dir))
    log(f"AUDIO_DONE ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
