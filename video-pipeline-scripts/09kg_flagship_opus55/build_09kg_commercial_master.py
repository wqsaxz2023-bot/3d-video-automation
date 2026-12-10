#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_09kg_commercial_master.py
===============================
0.9kg 紧凑型全自动滚筒洗衣机 · 40 秒 9:16 旗舰广告片《光的刻度》· 成片封装（Google Colab / Linux）

流程
----
1. 读取 render_09kg_full_video_t4.py 输出的 <shots-dir>/manifest.json 与 S01–S10 逐帧 PNG
   （隔帧预览 / 定格帧自动按“最近已渲染帧”展开，严格对齐 30 fps 全片时间轴）；
2. 纯 Python（numpy / scipy / wave）合成 120 BPM 动感电子商业配乐（Kick / Clap / Hi-Hat / Sub-Bass /
   Reese / Pluck / Supersaw / Pad / Riser）+ 与画面逐帧同步的拟音 SFX（磁吸门锁、触控滴声、进水、
   200 rpm 柔洗律动、单脱离心升频、高温热浪、热风呼啸、UV-C 科技脉冲、完成三连蜂鸣），
   混音后按 ITU-R BS.1770-4 测量并标准化到 -14 LUFS，真峰值限制 -1.0 dBTP；
3. 逐帧调色（分镜色调 / 高光柔肩 / 暗角 / 辉光）+ PIL 抗锯齿中文商业文案与极简参数 HUD 叠加
   （NotoSansCJK / WenQuanYi 等字体自动探测 + 字形覆盖校验，绝不出现豆腐块）；
4. 原始 RGB 帧经管道送入 FFmpeg：细腻胶片颗粒 + BT.709 → H.264 High（1080×1920，30 fps）+ AAC 192 kbps
   → 09kg_commercial_master.mp4（+faststart，可直接发布）。

用法（Colab）
-------------
  !apt-get -qq install -y fonts-noto-cjk        # Colab 默认无中文字体；脚本在 Colab 内也会自动尝试
  !python3 build_09kg_commercial_master.py --shots-dir /content/drive/MyDrive/flagship_09kg_render/shots \\
          --output /content/drive/MyDrive/09kg_commercial_master.mp4 --fps 30 --bgm-bpm 120

  只生成音频：--audio-only --wav-out mix.wav        指定字体：--font /path/NotoSansCJK-Regular.ttc
"""

import os
import sys
import re
import json
import glob
import math
import time
import wave
import shutil
import argparse
import subprocess

import numpy as np

try:
    from scipy import signal as sps
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
except ImportError:  # pragma: no cover
    sps = None

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except ImportError:  # pragma: no cover
    Image = None

SR = 48000
W, H = 1080, 1920

# =============================================================================
# 1. 全片时间轴（与 render_09kg_full_video_t4.py 完全一致；剪辑点全部落在 120 BPM 节拍网格上）
# =============================================================================
SHOTS = [
    dict(id="S01", start=0.0, dur=4.0, variant="grey", hold=None),
    dict(id="S02", start=4.0, dur=4.0, variant="grey", hold=None),
    dict(id="S03", start=8.0, dur=3.0, variant="white", hold=None),
    dict(id="S04", start=11.0, dur=3.0, variant="white", hold=None),
    dict(id="S05", start=14.0, dur=4.0, variant="grey", hold=None),
    dict(id="S06", start=18.0, dur=4.0, variant="white", hold=None),
    dict(id="S07", start=22.0, dur=4.0, variant="grey", hold=None),
    dict(id="S08", start=26.0, dur=4.0, variant="white", hold=None),
    dict(id="S09", start=30.0, dur=4.0, variant="grey", hold=None),
    dict(id="S10", start=34.0, dur=6.0, variant="duo", hold=3.0),
]
TOTAL = 40.0
OMEGA_WASH, OMEGA_SPIN = 1200.0, 3600.0

# 画面禁用字样（任何屏幕文字出现即中止封装）
BANNED = ["示意", "预览", "生成", "修改", "审核", "草稿", "demo", "test", "wip", "preview", "draft", "sample"]


def clamp01(x):
    return max(0.0, min(1.0, x))


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def seg(t, t0, t1):
    return clamp01((t - t0) / (t1 - t0)) if t1 > t0 else (1.0 if t >= t1 else 0.0)


def ease_out(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def _ramp(t, t0, t1, v0, v1):
    if t <= t0:
        return v0
    if t >= t1:
        return v1
    return v0 + (v1 - v0) * smoothstep(t0, t1, t)


def omega_profile(sid, t):
    """内桶角速度（°/s）——与渲染脚本完全一致，拟音的 200 rpm 律动 / 单脱升频直接由它驱动。"""
    Wm = OMEGA_WASH
    if sid == "S04":
        return 36.0
    if sid == "S05":
        if t < 2.6:
            return _ramp(t, 0.45, 1.5, 0.0, Wm)
        if t < 3.15:
            return _ramp(t, 2.6, 3.0, Wm, 0.0)
        return _ramp(t, 3.15, 3.8, 0.0, -Wm)
    if sid == "S06":
        if t < 1.2:
            return 0.0
        if t < 1.6:
            return 300.0
        if t < 1.8:
            return 0.0
        if t < 2.2:
            return -300.0
        return _ramp(t, 2.2, 3.7, 0.0, OMEGA_SPIN)
    if sid == "S07":
        if t < 2.6:
            return _ramp(t, 0.3, 0.9, 0.0, Wm)
        return _ramp(t, 2.6, 3.0, Wm, 0.0)
    if sid == "S08":
        if t < 3.3:
            return _ramp(t, 0.6, 1.0, 0.0, Wm)
        return _ramp(t, 3.3, 3.7, Wm, 0.0)
    if sid == "S09":
        return 120.0
    return 0.0


def shot_start(sid):
    return next(s["start"] for s in SHOTS if s["id"] == sid)


def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)

# =============================================================================
# 2. 音频合成：乐器
# =============================================================================
def need_scipy():
    if sps is None:
        raise SystemExit("需要 scipy（Colab 已预装；本地请 pip install scipy）")


def tt(dur):
    return np.arange(int(round(dur * SR)), dtype=np.float64) / SR


def mtof(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def sos_filter(x, kind, f, order=2):
    nyq = SR * 0.5
    if kind == "band":
        wn = [max(10.0, f[0]) / nyq, min(f[1], nyq * 0.98) / nyq]
    else:
        wn = min(max(10.0, f), nyq * 0.98) / nyq
    sos = sps.butter(order, wn, btype={"low": "lowpass", "high": "highpass", "band": "bandpass"}[kind], output="sos")
    return sps.sosfilt(sos, x, axis=0)


def sweep_filter(x, kind, f0, f1, order=2, block=0.02):
    """分块时变滤波（截止频率指数扫频），用于 Riser / 呼啸 / 滤波推进。"""
    n = len(x)
    out = np.zeros_like(x)
    blk = int(block * SR)
    nyq = SR * 0.5
    zi = None
    for i in range(0, n, blk):
        k = i / max(1, n - 1)
        fc = f0 * (f1 / f0) ** k if f0 > 0 and f1 > 0 else lerp(f0, f1, k)
        wn = min(max(20.0, fc), nyq * 0.95) / nyq
        sos = sps.butter(order, wn, btype="lowpass" if kind == "low" else "highpass", output="sos")
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        out[i:i + blk], zi = sps.sosfilt(sos, x[i:i + blk], zi=zi)
    return out


def saw(phase):
    return 2.0 * (phase - np.floor(phase + 0.5))


def env_ad(n, a, d, curve=1.0):
    t = np.arange(n) / SR
    e = np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-np.maximum(0.0, t - a) / max(d, 1e-4) * curve)
    return e


def env_adsr(n, a, d, s, r):
    t = np.arange(n) / SR
    dur = n / SR
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rel = np.clip((dur - t) / max(r, 1e-4), 0.0, 1.0)
    return e * rel


RNG = np.random.default_rng(20261126)


def noise(n):
    return RNG.standard_normal(n)


def kick(level=1.0):
    t = tt(0.48)
    f = 46.0 + 120.0 * np.exp(-t * 32.0)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 6.5)
    click = sos_filter(noise(len(t)), "high", 2500.0) * np.exp(-t * 400.0) * 0.35
    return np.tanh(1.6 * (body + click)) * level


def clap(level=1.0):
    t = tt(0.35)
    n = noise(len(t))
    env = np.zeros(len(t))
    for d in (0.0, 0.011, 0.022):
        env += (t >= d) * np.exp(-np.maximum(0, t - d) * 140.0)
    env += (t >= 0.03) * np.exp(-np.maximum(0, t - 0.03) * 16.0) * 0.6
    body = sos_filter(n, "band", (900.0, 5200.0)) * env
    tone = np.sin(2 * np.pi * 190.0 * t) * np.exp(-t * 30.0) * 0.25
    return (body * 1.6 + tone) * level


def hat(open_=False, level=1.0):
    t = tt(0.32 if open_ else 0.07)
    return sos_filter(noise(len(t)), "high", 7200.0, 4) * np.exp(-t * (11.0 if open_ else 70.0)) * level


def sub_note(f, dur, level=1.0):
    t = tt(dur)
    x = np.sin(2 * np.pi * f * t) + 0.22 * np.sin(4 * np.pi * f * t)
    return np.tanh(1.3 * x) * env_adsr(len(t), 0.004, 0.18, 0.75, 0.03) * level


def reese(f, dur, level=1.0):
    t = tt(dur)
    x = saw(f * 0.996 * t) + saw(f * 1.004 * t) + 0.5 * np.sin(2 * np.pi * f * 0.5 * t)
    x = sos_filter(x, "low", 520.0, 4)
    return np.tanh(1.4 * x) * env_adsr(len(t), 0.005, 0.2, 0.85, 0.03) * level * 0.6


def pluck(f, dur=0.6, level=1.0, bright=1.0):
    """加性弹拨：谐波 k 以更快速率衰减 → 明亮起音、柔和余韵（无需滤波器）。"""
    t = tt(dur)
    x = np.zeros(len(t))
    for k in range(1, 18):
        if f * k > 15000:
            break
        x += (1.0 / k ** 1.15) * np.sin(2 * np.pi * f * k * t + 0.3 * k) * np.exp(-t * (3.2 + 1.1 * k / bright))
    x *= np.minimum(1.0, t / 0.002)
    return x * level * 0.5


def supersaw(freqs, dur, level=1.0, cutoff=5200.0):
    t = tt(dur)
    L = np.zeros(len(t))
    R = np.zeros(len(t))
    for f in freqs:
        for i, det in enumerate((-0.018, -0.009, 0.0, 0.009, 0.018)):
            ph0 = RNG.random()
            v = saw(f * (1.0 + det * 0.35) * t + ph0)
            pan = (i - 2) / 2.0
            L += v * (1.0 - 0.45 * pan)
            R += v * (1.0 + 0.45 * pan)
    st = np.stack([L, R], 1) / (5.0 * len(freqs))
    st = sos_filter(st, "low", cutoff, 2)
    return st * env_adsr(len(t), 0.006, 0.25, 0.55, 0.12)[:, None] * level


def pad(freqs, dur, level=1.0, cutoff=1600.0):
    t = tt(dur)
    L = np.zeros(len(t))
    R = np.zeros(len(t))
    for f in freqs:
        for det, side in ((-0.006, 0), (0.0, 1), (0.006, 2)):
            v = saw(f * (1.0 + det) * t + RNG.random())
            L += v * (1.2 if side == 0 else 0.8 if side == 2 else 1.0)
            R += v * (1.2 if side == 2 else 0.8 if side == 0 else 1.0)
    st = sos_filter(np.stack([L, R], 1) / (3.0 * len(freqs)), "low", cutoff, 2)
    lfo = 1.0 + 0.08 * np.sin(2 * np.pi * 0.25 * t)
    return st * (env_adsr(len(t), 0.6, 1.0, 0.85, 0.9) * lfo)[:, None] * level


def riser(dur, level=1.0, f0=300.0, f1=9000.0):
    t = tt(dur)
    n = sweep_filter(noise(len(t)), "low", f0, f1)
    tone = saw(np.cumsum(np.geomspace(110.0, 880.0, len(t))) / SR)
    tone = sweep_filter(tone, "low", 400.0, 6000.0) * 0.25
    e = (t / dur) ** 2.2
    return (n * 0.6 + tone) * e * level


def reverse_swell(dur, level=1.0):
    t = tt(dur)
    x = sos_filter(noise(len(t)), "band", (1500.0, 9000.0))
    return x * np.exp((t - dur) / (dur * 0.35)) * level


def impact(level=1.0):
    t = tt(2.2)
    boom = np.sin(2 * np.pi * np.cumsum(38.0 + 60.0 * np.exp(-t * 9.0)) / SR) * np.exp(-t * 2.2)
    crash = sos_filter(noise(len(t)), "high", 3000.0) * np.exp(-t * 3.0) * 0.25
    body = sos_filter(noise(len(t)), "low", 260.0) * np.exp(-t * 6.0) * 0.6
    return np.tanh(1.2 * (boom + crash + body)) * level

# =============================================================================
# 3. 拟音 SFX（与画面同步）
# =============================================================================
def sfx_touch(freq=2350.0, level=1.0):
    """电容触控“嘀”：正弦 + 2 倍泛音 + 轻 FM 玻璃感，90 ms 衰减。"""
    t = tt(0.16)
    fm = np.sin(2 * np.pi * freq * 1.5 * t) * 0.6 * np.exp(-t * 60.0)
    x = np.sin(2 * np.pi * freq * t + fm) + 0.25 * np.sin(4 * np.pi * freq * t)
    return x * env_ad(len(t), 0.002, 0.05) * level * 0.5


def sfx_boot(level=1.0):
    out = np.zeros(int(0.9 * SR))
    for i, m in enumerate((88, 95, 100)):
        s = sfx_touch(mtof(m), 0.8)
        o = int(i * 0.09 * SR)
        out[o:o + len(s)] += s
    tail = tt(0.9)
    out += np.sin(2 * np.pi * mtof(76) * tail) * np.exp(-tail * 4.0) * 0.12
    return out * level


def sfx_latch(level=1.0):
    """24V 电磁门锁释放：低频“咚”+ 金属卡扣“咔”+ 40 ms 后回弹轻响。"""
    t = tt(0.4)
    thump = np.sin(2 * np.pi * 92.0 * t) * np.exp(-t * 32.0)
    click = sos_filter(noise(len(t)), "band", (2800.0, 7000.0)) * np.exp(-t * 900.0) * 1.3
    tick = np.roll(sos_filter(noise(len(t)), "band", (3500.0, 8000.0)) * np.exp(-t * 1400.0), int(0.042 * SR)) * 0.5
    return (thump * 0.9 + click + tick) * level


def sfx_hinge(dur=1.45, level=1.0):
    t = tt(dur)
    x = sos_filter(noise(len(t)), "band", (300.0, 1400.0))
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.5
    damp = np.zeros(len(t))
    k = int((dur - 0.08) * SR)
    tail = tt(0.12)
    d = np.sin(2 * np.pi * 140.0 * tail) * np.exp(-tail * 40.0) * 0.5
    damp[k:k + len(d)] = d[:max(0, len(t) - k)]
    return (x * e * 0.35 + damp) * level


def sfx_whoosh(dur=0.6, level=1.0, up=True):
    t = tt(dur)
    x = sweep_filter(noise(len(t)), "low", 400.0 if up else 6000.0, 6000.0 if up else 400.0)
    e = np.sin(np.pi * t / dur) ** 2
    L = x * e * (0.5 + 0.5 * t / dur)
    R = x * e * (1.0 - 0.5 * t / dur)
    return np.stack([L, R], 1) * level


def sfx_water_in(dur=1.3, level=1.0):
    t = tt(dur)
    am = 0.6 + 0.4 * sos_filter(noise(len(t)), "low", 7.0) * 18.0
    x = sos_filter(noise(len(t)), "band", (420.0, 2600.0)) * np.clip(am, 0.1, 1.6)
    out = x * env_adsr(len(t), 0.12, 0.5, 0.8, 0.35) * 0.5
    for _ in range(int(dur * 22)):          # 气泡：快速上滑的短正弦
        o = int(RNG.random() * (len(t) - 0.05 * SR))
        bt = tt(0.04)
        f = (300 + RNG.random() * 600) * (1 + bt * 18)
        b = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-bt * 70) * 0.25
        out[o:o + len(b)] += b
    return out * level


def sfx_drain(dur=1.0, level=1.0):
    t = tt(dur)
    x = sos_filter(noise(len(t)), "band", (150.0, 900.0)) * (0.5 + 0.5 * np.sin(2 * np.pi * 5.5 * t) ** 2)
    out = x * env_adsr(len(t), 0.05, 0.4, 0.7, 0.3) * 0.6
    for _ in range(int(dur * 14)):
        o = int(RNG.random() * (len(t) - 0.06 * SR))
        bt = tt(0.06)
        f = (520 + RNG.random() * 300) * (1 - bt * 6)
        b = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-bt * 50) * 0.22
        out[o:o + len(b)] += b
    return out * level


def sfx_drum_motion(sid, level=1.0):
    """直驱内桶律动：ω(t) → 转频 AM 的低鸣 + 电机细微啸叫 + 水体搅动噪声；正反转停顿天然出现“呼吸感”。"""
    dur = next(s["dur"] for s in SHOTS if s["id"] == sid)
    t = tt(dur)
    om = np.array([omega_profile(sid, x) for x in t[::48]])
    om = np.interp(t, t[::48], om)
    spd = np.abs(om) / OMEGA_WASH
    rot = np.cumsum(np.abs(om) / 360.0) / SR
    am = 0.75 + 0.25 * np.sin(2 * np.pi * rot * 3.0)          # 三提升筋 → 每转 3 次翻拍
    hum = (np.sin(2 * np.pi * np.cumsum(70.0 + 40.0 * np.minimum(spd, 3.0)) / SR) +
           0.35 * np.sin(2 * np.pi * np.cumsum(140.0 + 80.0 * np.minimum(spd, 3.0)) / SR))
    whine_f = 420.0 + 380.0 * np.minimum(spd, 3.0)
    whine = np.sin(2 * np.pi * np.cumsum(whine_f) / SR) * 0.08
    slosh = sos_filter(noise(len(t)), "band", (180.0, 1100.0)) * am * 0.9
    gate = np.clip(spd, 0, 1.5) / 1.5
    return (hum * 0.5 * am + whine + slosh) * gate * level


def sfx_spin_up(t0, t1, level=1.0):
    """单脱离心升频：音高随 ω 指数上扬 + 风噪逐步打开 + 转频脉动。"""
    dur = t1 - t0
    t = tt(dur)
    k = smooth_arr(t / dur)
    f = 160.0 * (7.0 ** k)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.3 * np.sin(2 * np.pi * np.cumsum(f * 2.01) / SR)
    air = sweep_filter(noise(len(t)), "low", 500.0, 9000.0) * (0.25 + 0.75 * k)
    puls = 0.7 + 0.3 * np.sin(2 * np.pi * np.cumsum(2.0 + 9.0 * k) / SR)
    return (tone * 0.25 * puls + air * 0.45) * (0.2 + 0.8 * k) * level


def smooth_arr(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def sfx_heat(dur, level=1.0):
    t = tt(dur)
    roar = sos_filter(np.cumsum(noise(len(t))) * 0.02, "low", 380.0)
    roar = roar / (np.max(np.abs(roar)) + 1e-9)
    out = roar * env_adsr(len(t), 0.9, 1.0, 0.9, 0.6) * 0.55
    for _ in range(int(dur * 35)):           # 细碎“噼啪”与沸腾微泡
        o = int(RNG.random() * (len(t) - 0.02 * SR))
        ct = tt(0.012)
        c = sos_filter(noise(len(ct)), "high", 2000.0) * np.exp(-ct * 600.0) * (0.15 + 0.25 * RNG.random())
        out[o:o + len(c)] += c * min(1.0, o / SR / 1.2)
    shimmer = sweep_filter(noise(len(t)), "high", 3000.0, 6000.0) * 0.05 * smooth_arr(t / dur)
    return (out + shimmer) * level


def sfx_hot_air(dur, level=1.0):
    t = tt(dur)
    spool = smooth_arr(t / 0.8)
    fan = (np.sin(2 * np.pi * np.cumsum(60.0 + 120.0 * spool) / SR) * 0.3 +
           np.sin(2 * np.pi * np.cumsum(180.0 + 360.0 * spool) / SR) * 0.08)
    air = sos_filter(noise(len(t)), "band", (500.0, 4200.0)) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.5 * t) ** 2)
    x = (fan + air * 0.6) * spool * env_adsr(len(t), 0.05, 1.0, 1.0, 0.5)
    pan = 0.5 + 0.4 * np.sin(2 * np.pi * 0.25 * t)
    return np.stack([x * (1 - pan) * 1.4, x * pan * 1.4], 1) * level


def sfx_uv_pulse(level=1.0):
    t = tt(0.35)
    f = 1250.0 * (1 - 0.25 * np.minimum(1.0, t / 0.08))
    ping = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 18.0)
    ring = ping * np.sin(2 * np.pi * 3100.0 * t) * 0.35
    zap = np.sin(2 * np.pi * 62.0 * t) * np.exp(-t * 25.0) * 0.6
    return (ping * 0.5 + ring + zap) * level


def sfx_uv_strike(level=1.0):
    out = np.zeros(int(0.35 * SR))
    for o in (0.0, 0.08, 0.15):
        t = tt(0.05)
        z = sos_filter(noise(len(t)), "band", (1500.0, 9000.0)) * np.exp(-t * 90) + np.sin(2 * np.pi * 100 * t) * 0.4
        i = int(o * SR)
        out[i:i + len(z)] += z
    return out * level


def sfx_beep3(level=1.0):
    """程序完成：3 声蜂鸣（2.7 kHz，八分音符间隔）。"""
    out = np.zeros(int(0.95 * SR))
    for i in range(3):
        t = tt(0.17)
        b = (np.sin(2 * np.pi * 2700.0 * t) + 0.18 * np.sin(2 * np.pi * 8100.0 * t)) * env_adsr(len(t), 0.004, 0.2, 0.9, 0.03)
        o = int(i * 0.25 * SR)
        out[o:o + len(b)] += b
    return out * 0.45 * level


def sfx_shimmer(level=1.0):
    t = tt(2.5)
    x = np.zeros(len(t))
    for m, a in ((88, 1.0), (95, 0.7), (100, 0.5), (107, 0.3)):
        f = mtof(m)
        x += a * np.sin(2 * np.pi * f * t + 1.2 * np.sin(2 * np.pi * f * 3.5 * t) * np.exp(-t * 3)) * np.exp(-t * 1.6)
    return x * 0.18 * level


def sfx_sweep_light(dur=1.7, level=1.0):
    t = tt(dur)
    x = sos_filter(noise(len(t)), "band", (2500.0, 11000.0)) * np.sin(np.pi * t / dur) ** 3
    pan = t / dur
    return np.stack([x * (1 - pan), x * pan], 1) * 0.6 * level

# =============================================================================
# 4. 编曲（120 BPM，20 小节 × 2 s）+ SFX 时间轴 + 混音 / 母带
# =============================================================================
class Bus:
    def __init__(self, dur):
        self.x = np.zeros((int(round(dur * SR)), 2))

    def add(self, t0, sig, gain=1.0, pan=0.0):
        if t0 < 0:
            cut = int(-t0 * SR)
            sig = sig[cut:]
            t0 = 0.0
        i = int(round(t0 * SR))
        if i >= len(self.x) or len(sig) == 0:
            return
        if sig.ndim == 1:
            a = (pan + 1.0) * math.pi / 4.0
            sig = np.stack([sig * math.cos(a), sig * math.sin(a)], 1) * math.sqrt(2.0)
        n = min(len(sig), len(self.x) - i)
        self.x[i:i + n] += sig[:n] * gain


def convolve_reverb(x, rt60=2.4, pre=0.02, mix=1.0, lp=6500.0):
    n = int(rt60 * SR)
    t = np.arange(n) / SR
    ir = RNG.standard_normal((n, 2)) * np.exp(-6.9 * t / rt60)[:, None]
    ir = sos_filter(ir, "low", lp)
    ir = np.concatenate([np.zeros((int(pre * SR), 2)), ir])
    ir /= np.sqrt((ir ** 2).sum(0, keepdims=True)) + 1e-9
    y = np.stack([sps.fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in range(2)], 1)
    return y * mix


def pingpong(x, delay, fb=0.38, taps=5):
    d = int(delay * SR)
    y = np.zeros_like(x)
    for k in range(1, taps + 1):
        g = fb ** k
        src = x[:-d * k] if d * k < len(x) else None
        if src is None:
            break
        ch = (k % 2)
        y[d * k:, ch] += src[:, ch] * g + src[:, 1 - ch] * g * 0.3
    return y


def compose(bpm, dur):
    """返回 (music_stereo, kick_times)。和声：Am – F – C – G（i–VI–III–VII），每小节一和弦。"""
    need_scipy()
    beat = 60.0 / bpm
    bar = 4 * beat
    nb = int(math.ceil(dur / bar))
    chords = [(57, 60, 64), (53, 57, 60), (55, 60, 64), (55, 59, 62)]
    roots = [33, 29, 36, 31]
    drums, bass, synth, padb, fx = Bus(dur), Bus(dur), Bus(dur), Bus(dur), Bus(dur)
    send = Bus(dur)
    kicks = []
    K, CL, HC, HO = kick(), clap(), hat(False), hat(True)

    def sec_of(b):           # 按秒定义段落（与画面对齐；bpm=120 时 1 小节 = 2 s）
        t = b * bar
        if t < 2.0:
            return "intro"
        if t < 4.0:
            return "ignite"
        if t < 8.0:
            return "groove"
        if t < 14.0:
            return "build1"
        if t < 16.0:
            return "full"
        if t < 18.0:
            return "build2"
        if t < 26.0:
            return "drop"
        if t < 30.0:
            return "half"
        if t < 34.0:
            return "tension"
        return "finale"

    lead = [76, 74, 72, 74, 76, 79, 76, 72, 74, 72, 69, 72, 74, 76, 74, 71]
    for b in range(nb):
        t0 = b * bar
        sec = sec_of(b)
        ch, rt = chords[b % 4], roots[b % 4]
        # —— Pad ——
        if sec in ("intro", "ignite", "half", "tension", "finale"):
            cut = {"intro": 700.0, "ignite": 1100.0, "half": 2200.0, "tension": 900.0, "finale": 2600.0}[sec]
            padb.add(t0, pad([mtof(m) for m in ch], bar + 0.6, 0.55, cut))
            send.add(t0, pad([mtof(m + 12) for m in ch], bar + 0.6, 0.15, cut))
        elif sec in ("groove", "build1", "full", "build2"):
            padb.add(t0, pad([mtof(m) for m in ch], bar + 0.4, 0.32, 1500.0))
        # —— Drums ——
        for k in range(4):
            tb = t0 + k * beat
            if tb >= dur:
                break
            if sec == "ignite" or sec in ("groove", "build1", "full", "build2", "drop", "tension") or \
                    (sec == "half" and k in (0, 2)) or (sec == "finale" and tb < 36.0):
                if not (sec == "build2" and tb >= 17.5):
                    g = 0.55 if sec == "ignite" else 0.95
                    drums.add(tb, K, g)
                    kicks.append(tb)
            if sec in ("build1", "full", "drop") and k in (1, 3):
                drums.add(tb, CL, 0.42)
                send.add(tb, CL, 0.12)
            if sec == "half" and k == 2:
                drums.add(tb, CL, 0.5)
                send.add(tb, CL, 0.2)
            if sec in ("groove", "build1", "full", "build2", "drop", "tension"):
                drums.add(tb + beat * 0.5, HO if (sec == "drop" and k == 3) else HC, 0.20, 0.25)
            if sec in ("full", "drop", "tension"):
                for s16 in (0.25, 0.75):
                    drums.add(tb + beat * s16, HC, 0.10, -0.25)
        # —— Bass ——
        if sec in ("groove", "build1", "full", "build2", "tension"):
            for k in range(8):
                tb = t0 + k * beat * 0.5
                if k % 2 == 1 and tb < dur:
                    bass.add(tb, sub_note(mtof(rt + 12), beat * 0.45, 0.55))
        if sec in ("drop", "finale"):
            if sec == "finale" and t0 >= 36.0:
                pass
            else:
                bass.add(t0, reese(mtof(rt + 12), bar, 0.85))
                bass.add(t0, sub_note(mtof(rt), bar, 0.6))
        # —— Pluck 琶音 ——
        if sec in ("build1", "full", "build2", "half", "finale"):
            arp = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 24]
            for k in range(8):
                tb = t0 + k * beat * 0.5
                lv = 0.35 if sec != "half" else 0.25
                if sec == "finale" and t0 >= 36.0:
                    lv *= 0.6
                synth.add(tb, pluck(mtof(arp[k % 4]), 0.5, lv), pan=(-0.35 if k % 2 else 0.35))
        if sec == "tension":
            for k in range(16):
                synth.add(t0 + k * beat * 0.25, pluck(mtof(ch[k % 3] + 24), 0.18, 0.16, bright=2.0),
                          pan=0.5 * math.sin(k))
        # —— Drop：Supersaw 切分和弦 + 主旋律 Pluck ——
        if sec == "drop":
            for pos in (0.0, 0.75, 1.5, 2.5, 3.0):
                synth.add(t0 + pos * beat, supersaw([mtof(m + 12) for m in ch], beat * 0.55, 0.55))
            for k in range(4):
                m = lead[(b * 4 + k) % len(lead)]
                synth.add(t0 + k * beat, pluck(mtof(m), 0.45, 0.42, bright=1.6), pan=0.1)
                send.add(t0 + k * beat, pluck(mtof(m), 0.45, 0.2, bright=1.6))
        if sec == "finale" and t0 < 36.5:
            synth.add(t0, supersaw([mtof(m + 12) for m in ch], bar * 0.9, 0.42, cutoff=4200.0))
    # —— 段落转场 FX ——
    fx.add(0.0, impact(0.9))
    fx.add(0.0, reverse_swell(2.0, 0.35))
    fx.add(16.0, riser(2.0, 0.55))
    roll = [16.0 + k * beat * 0.5 for k in range(4)] + [17.0 + k * beat * 0.25 for k in range(6)]
    for k, tb in enumerate(roll):                                # 军鼓滚奏：8 分 → 16 分渐强，17.75s 起留白迎 Drop
        fx.add(tb, clap(0.16 + 0.045 * k))
    fx.add(18.0, impact(1.0))
    fx.add(32.0, riser(2.0, 0.45, 200.0, 7000.0))
    fx.add(34.0, impact(1.0))
    fx.add(36.0, reverse_swell(1.0, 0.35))
    fx.add(37.0, impact(0.55))
    # —— 侧链：kick 包络压低 Bass / Pad ——
    n = len(drums.x)
    duck = np.ones(n)
    tvec = np.arange(n) / SR
    for kt in kicks:
        i = int(kt * SR)
        seg_n = min(int(0.3 * SR), n - i)
        if seg_n > 0:
            duck[i:i + seg_n] = np.minimum(duck[i:i + seg_n], 1.0 - 0.62 * np.exp(-tvec[:seg_n] / 0.09))
    bass.x *= duck[:, None]
    padb.x *= (0.35 + 0.65 * duck)[:, None]
    dly = pingpong(synth.x * 0.5, beat * 0.75)
    rev = convolve_reverb(send.x + synth.x * 0.25 + padb.x * 0.15, 2.6)
    music = drums.x * 1.0 + bass.x * 0.95 + synth.x * 0.75 + padb.x * 0.6 + fx.x * 0.8 + dly * 0.35 + rev * 0.45
    music = sos_filter(music, "high", 28.0, 2)
    return music, kicks


def build_sfx(dur):
    need_scipy()
    s = Bus(dur)
    send = Bus(dur)
    S = shot_start
    # S01 暗场点火
    s.add(S("S01") + 0.2, sfx_sweep_light(1.7, 0.45))
    s.add(S("S01") + 2.0, sfx_boot(0.8))
    send.add(S("S01") + 2.0, sfx_boot(0.4))
    s.add(S("S01") + 2.95, sfx_touch(2350.0, 0.85))
    # S02 360° 旋身
    s.add(S("S02") + 0.6, sfx_whoosh(2.6, 0.55))
    s.add(S("S02") + 3.5, sfx_whoosh(0.5, 0.3, up=False))
    # S03 磁吸门锁 + 铰链开合
    s.add(S("S03") + 0.5, sfx_latch(1.0))
    send.add(S("S03") + 0.5, sfx_latch(0.25))
    s.add(S("S03") + 0.55, sfx_hinge(1.45, 0.8))
    s.add(S("S03") + 2.5, sfx_whoosh(0.5, 0.4))
    # S04 内桶微距：慢转金属低鸣
    s.add(S("S04"), sfx_drum_motion("S04", 0.25))
    s.add(S("S04") + 0.1, sfx_shimmer(0.4))
    # S05 启动 / 门锁 / 进水 / 200 rpm 柔洗
    s.add(S("S05") + 0.2, sfx_touch(2350.0, 0.9))
    s.add(S("S05") + 0.27, sfx_latch(0.55))
    s.add(S("S05") + 0.3, sfx_water_in(1.3, 0.75))
    s.add(S("S05"), sfx_drum_motion("S05", 0.65))
    # S06 单脱：点选 / 启动 / 甩镜 / 排水 / 离心升频 / 鼓风同步
    s.add(S("S06") + 0.0, sfx_touch(2350.0, 0.9))
    s.add(S("S06") + 0.5, sfx_touch(2600.0, 0.9))
    s.add(S("S06") + 0.55, sfx_whoosh(0.7, 0.7))
    s.add(S("S06") + 1.2, sfx_drain(1.0, 0.7))
    s.add(S("S06"), sfx_drum_motion("S06", 0.35))
    s.add(S("S06") + 2.2, sfx_spin_up(2.2, 4.0, 0.75))
    s.add(S("S06") + 1.2, sfx_hot_air(2.8, 0.25))
    # S07 加热 → 顽渍
    s.add(S("S07") + 0.0, sfx_touch(2350.0, 0.85))
    s.add(S("S07") + 1.0, sfx_touch(2350.0, 0.85))
    s.add(S("S07") + 0.2, sfx_heat(3.8, 0.7))
    s.add(S("S07"), sfx_drum_motion("S07", 0.45))
    # S08 单烘 2H→4H→6H→2H + 热风
    for t in (0.2, 0.9, 1.6, 2.3):
        s.add(S("S08") + t, sfx_touch(2200.0 + 150.0 * (t > 0.5), 0.8))
    s.add(S("S08") + 0.4, sfx_hot_air(3.6, 0.75))
    s.add(S("S08"), sfx_drum_motion("S08", 0.3))
    # S09 UV-C：启辉三闪 + 节拍脉冲
    s.add(S("S09") + 0.3, sfx_uv_strike(0.6))
    for k in range(7):
        tb = S("S09") + 0.5 + 0.5 * k
        s.add(tb, sfx_uv_pulse(0.45), pan=0.3 * math.sin(k * 1.7))
        send.add(tb, sfx_uv_pulse(0.2))
    # S10 完成：三连蜂鸣 + 落版闪光
    s.add(S("S10") + 0.5, sfx_beep3(0.95))
    send.add(S("S10") + 0.5, sfx_beep3(0.25))
    s.add(S("S10") + 3.0, sfx_shimmer(0.9))
    send.add(S("S10") + 3.0, sfx_shimmer(0.5))
    rev = convolve_reverb(send.x, 1.4, mix=1.0, lp=8000.0)
    return s.x + rev * 0.5

# —— 响度（ITU-R BS.1770-4）/ 真峰值 / 限制器 ——
def k_weight(x):
    b1, a1 = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]
    return sps.lfilter(b2, a2, sps.lfilter(b1, a1, x, axis=0), axis=0)


def integrated_lufs(x):
    y = k_weight(x)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    if len(y) < blk:
        return -70.0
    idx = np.arange(0, len(y) - blk + 1, hop)
    cs = np.concatenate([np.zeros((1, y.shape[1])), np.cumsum(y ** 2, axis=0)])
    z = (cs[idx + blk] - cs[idx]) / blk
    zs = z.sum(1)
    lk = -0.691 + 10 * np.log10(np.maximum(zs, 1e-12))
    g1 = lk > -70.0
    if not g1.any():
        return -70.0
    rel = -0.691 + 10 * np.log10(zs[g1].mean()) - 10.0
    g2 = g1 & (lk > rel)
    return float(-0.691 + 10 * np.log10(zs[g2].mean()))


def true_peak_db(x):
    up = sps.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.max(np.abs(up)) + 1e-12)


def limiter(x, ceiling_db=-1.0, look=0.005):
    c = 10 ** (ceiling_db / 20.0)
    up = np.abs(sps.resample_poly(x, 4, 1, axis=0)).max(1)
    pk = up[: (len(up) // 4) * 4].reshape(-1, 4).max(1)
    pk = np.pad(pk, (0, len(x) - len(pk)), mode="edge")
    g = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    L = max(1, int(look * SR))
    g = minimum_filter1d(g, 2 * L + 1)        # 前瞻最小值：增益在峰值到来前已降到位
    g = uniform_filter1d(g, L)                # 平滑（窗口内每点均 ≤ 峰值处所需增益，不会过冲）
    return x * g[:, None]


def glue_comp(x, thr_db=-14.0, ratio=2.0, tau=0.03):
    lvl = sps.lfilter([1 - math.exp(-1 / (tau * SR))], [1, -math.exp(-1 / (tau * SR))], (x ** 2).mean(1))
    db = 10 * np.log10(np.maximum(lvl, 1e-12))
    over = np.maximum(0.0, db - thr_db)
    gr = -over * (1 - 1 / ratio)
    return x * (10 ** (gr / 20.0))[:, None]


def master(mix, target=-14.0, tp=-1.6):
    """-14 LUFS 积分响度；PCM 真峰值 ≤ -1.6 dBTP（为 AAC 编码过冲预留余量，成片 ≤ -1 dBTP）。"""
    x = mix - mix.mean(0, keepdims=True)
    x = glue_comp(x)
    for _ in range(6):
        cur = integrated_lufs(x)
        x = x * 10 ** ((target - cur) / 20.0)
        if true_peak_db(x) > tp:
            x = limiter(x, tp - 0.15)
    x = limiter(x, tp - 0.1)
    fin = integrated_lufs(x)
    x = x * 10 ** ((target - fin) / 20.0)
    if true_peak_db(x) > tp:
        x = limiter(x, tp - 0.1)
    return x, integrated_lufs(x), true_peak_db(x)


def write_wav(path, x):
    tpdf = (RNG.random(x.shape) - RNG.random(x.shape)) / 32768.0
    pcm = np.clip(x + tpdf, -1.0, 32767 / 32768.0)
    data = (pcm * 32768.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def build_audio(bpm, dur, target_lufs, path):
    t0 = time.time()
    music, kicks = compose(bpm, dur)
    sfx = build_sfx(dur)
    n = int(round(dur * SR))
    mix = music[:n] * 0.78 + sfx[:n] * 0.9
    fade = np.ones(n)
    k = int(0.6 * SR)
    fade[-k:] = np.linspace(1.0, 0.0, k) ** 1.5
    mix *= fade[:, None]
    out, lufs, tpk = master(mix, target_lufs)
    write_wav(path, out)
    log("音频：%.1fs 立体声 48kHz｜积分响度 %.2f LUFS（目标 %.1f）｜真峰值 %.2f dBTP｜kick %d 个｜用时 %.1fs"
        % (dur, lufs, target_lufs, tpk, len(kicks), time.time() - t0))
    return lufs, tpk

# =============================================================================
# 5. 字体探测（中文绝不乱码）
# =============================================================================
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-{w}.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-{w}.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-{w}.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-{w}.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJKsc-{w}.otf",
    "/usr/share/fonts/OTF/NotoSansCJKsc-{w}.otf",
    "/usr/local/share/fonts/NotoSansCJKsc-{w}.otf",
    "~/.fonts/NotoSansCJKsc-{w}.otf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msyh.ttc",
]


def _glyph(f, ch):
    im = Image.new("L", (80, 80), 0)
    ImageDraw.Draw(im).text((8, 4), ch, font=f, fill=255)
    return im.tobytes()


def font_has_glyphs(path, index, text):
    """逐字校验：每个字符都必须有真实字形（非空，且不同于 .notdef 豆腐块位图）。"""
    try:
        f = ImageFont.truetype(path, 48, index=index)
    except OSError:
        return False
    notdef = {_glyph(f, "\uE000"), _glyph(f, "\U0010FFFD")}
    for ch in sorted(set(text)):
        if ch.isspace():
            continue
        g = _glyph(f, ch)
        if not any(g) or g in notdef:
            return False
    return True


def ttc_index_for_sc(path):
    """NotoSansCJK.ttc 内含 JP/KR/SC/TC/HK：优先选择 'SC' 族。"""
    if not path.lower().endswith(".ttc"):
        return 0
    for i in range(10):
        try:
            fam = ImageFont.truetype(path, 20, index=i).getname()[0]
        except OSError:
            break
        if " SC" in fam or fam.endswith("SC"):
            return i
    return 0


def fc_match(family):
    fc = shutil.which("fc-match")
    if not fc:
        return None
    try:
        out = subprocess.run([fc, "-f", "%{file}", family + ":lang=zh-cn"], capture_output=True, text=True, timeout=10).stdout
        return out.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def in_colab():
    return os.path.isdir("/content") and ("COLAB_GPU" in os.environ or "COLAB_RELEASE_TAG" in os.environ
                                          or os.path.isdir("/usr/local/lib/python3.10/dist-packages/google/colab")
                                          or any("google/colab" in p for p in sys.path))


def resolve_fonts(args, text):
    """返回 {weight: (path, index)}；weight ∈ light/regular/medium/bold。全部经字形覆盖校验。"""
    weights = {"light": ["Light", "DemiLight", "Regular"], "regular": ["Regular"],
               "medium": ["Medium", "Regular"], "bold": ["Bold", "Black", "Medium", "Regular"]}
    found = {}

    def ok(path):
        if not path or not os.path.isfile(path):
            return None
        idx = ttc_index_for_sc(path)
        return (path, idx) if font_has_glyphs(path, idx, text) else None

    def search():
        for key, wl in weights.items():
            if key in found:
                continue
            for wname in wl:
                for pat in FONT_CANDIDATES:
                    p = os.path.expanduser(pat.format(w=wname))
                    r = ok(p)
                    if r:
                        found[key] = r
                        break
                if key in found:
                    break
        if "regular" not in found:
            for fam in ("Noto Sans CJK SC", "WenQuanYi Micro Hei", "Source Han Sans SC", "Droid Sans Fallback"):
                r = ok(fc_match(fam))
                if r:
                    found["regular"] = r
                    break

    if args.font:
        r = ok(args.font)
        if not r:
            raise SystemExit("--font %s 无法覆盖全部中文字形" % args.font)
        found["regular"] = r
    if args.font_bold:
        r = ok(args.font_bold)
        if r:
            found["bold"] = found["medium"] = r
    search()
    if "regular" not in found and in_colab() and shutil.which("apt-get") and not args.no_auto_font:
        log("未检测到中文字体：Colab 环境自动安装 fonts-noto-cjk ...")
        subprocess.run(["apt-get", "-qq", "install", "-y", "fonts-noto-cjk"], check=False)
        search()
    if "regular" not in found:
        raise SystemExit("未找到可完整显示中文的字体。请安装：apt-get install -y fonts-noto-cjk（或 fonts-wqy-microhei），"
                         "或用 --font 指定 .ttc/.otf 路径。为保证画面绝不出现豆腐块，已中止。")
    for key in ("light", "medium", "bold"):
        found.setdefault(key, found["regular"])
    for k, (p, i) in found.items():
        log("字体[%s]：%s（index %d）" % (k, p, i))
    return found

# =============================================================================
# 6. 文案 / HUD 设计系统
# =============================================================================
ACCENT = {"S01": (205, 216, 228), "S02": (210, 220, 232), "S03": (236, 240, 246), "S04": (190, 214, 230),
          "S05": (95, 224, 255), "S06": (170, 236, 255), "S07": (255, 168, 80), "S08": (255, 206, 120),
          "S09": (160, 140, 255), "S10": (236, 238, 242)}

# 每镜头文案（t0/t1 为镜头内本地秒；全部为商业文案或真实参数）
COPY = {
    "S01": [dict(kind="hero", text="0.9 kg", t0=0.55, t1=1.95, y=0.20),
            dict(kind="head", text="紧凑型全自动滚筒洗衣机", t0=2.25, t1=3.9, y=0.17),
            dict(kind="sub", text="15 cm 圆形彩屏  ·  轻触即醒", t0=2.55, t1=3.9, y=0.215)],
    "S02": [dict(kind="head", text="一方桌面  自在安放", t0=0.35, t1=3.7, y=0.15),
            dict(kind="dims", text="36 × 36 × 37 cm", t0=0.7, t1=3.7, y=0.84)],
    "S03": [dict(kind="head", text="0° – 105° 宽幅开合", t0=0.6, t1=2.9, y=0.15),
            dict(kind="sub", text="电磁门锁  ·  钢琴黑高光圆玻门", t0=0.9, t1=2.9, y=0.197)],
    "S04": [dict(kind="head", text="不锈钢内桶", t0=0.3, t1=2.9, y=0.15),
            dict(kind="sub", text="三条 120° 均布提升筋  ·  机身同色", t0=0.6, t1=2.9, y=0.197)],
    "S05": [dict(kind="hero", text="200 rpm", t0=1.4, t1=3.9, y=0.13),
            dict(kind="sub", text="DD 直驱变频  ·  正反交替柔洗", t0=1.7, t1=3.9, y=0.205),
            dict(kind="hud", text="标准洗  0:32  ·  自动进水", t0=0.4, t1=3.9, y=0.86)],
    "S06": [dict(kind="hero", text="6 分钟单脱", t0=1.25, t1=3.95, y=0.13),
            dict(kind="sub", text="鼓风机同步排湿  ·  干爽利落", t0=1.55, t1=3.95, y=0.205),
            dict(kind="bar", text="", t0=1.15, t1=3.95, y=0.86)],
    "S07": [dict(kind="hero", text="95℃", t0=0.5, t1=3.9, y=0.13),
            dict(kind="head", text="高温煮洗  ·  巴氏除菌", t0=0.8, t1=3.9, y=0.215),
            dict(kind="hud", text="加热洗 0:38   |   高温顽渍 0:53", t0=1.1, t1=3.9, y=0.86)],
    "S08": [dict(kind="head", text="PTC 恒温热风烘干", t0=0.4, t1=3.9, y=0.15),
            dict(kind="sub", text="24V 10W 鼓风循环  ·  洗完即可穿", t0=0.7, t1=3.9, y=0.197),
            dict(kind="chips", text="2H|4H|6H", t0=0.2, t1=3.9, y=0.86)],
    "S09": [dict(kind="hero", text="UV-C", t0=0.6, t1=3.9, y=0.13),
            dict(kind="head", text="270–280 nm 深紫外抑菌", t0=0.85, t1=3.9, y=0.215),
            dict(kind="hud", text="程序启动即亮  ·  结束自动熄灭", t0=1.2, t1=3.9, y=0.86)],
    "S10": [dict(kind="head", text="0.9kg 紧凑型全自动滚筒洗衣机", t0=3.0, t1=5.9, y=0.12),
            dict(kind="sub", text="贴身衣物  ·  单独洗护", t0=3.35, t1=5.9, y=0.165),
            dict(kind="swatch", text="金属银灰|珠光极简白", t0=3.7, t1=5.9, y=0.80),
            dict(kind="params", text="DC 24V 低压安全  ·  单次约 5L 水  ·  15cm 圆形彩屏", t0=4.0, t1=5.9, y=0.875)],
}

SAFE_X = 64          # 左右安全边距（px）

SHOT_GRADE = {   # lift(rgb), gain(rgb), sat, contrast, bloom
    "S01": dict(lift=(0.000, 0.002, 0.006), gain=(0.99, 1.00, 1.02), sat=0.95, con=1.08, bloom=0.30),
    "S02": dict(lift=(0.000, 0.002, 0.005), gain=(1.00, 1.00, 1.01), sat=0.95, con=1.06, bloom=0.25),
    "S03": dict(lift=(0.002, 0.002, 0.004), gain=(1.00, 1.00, 1.01), sat=0.97, con=1.05, bloom=0.22),
    "S04": dict(lift=(0.000, 0.003, 0.007), gain=(0.98, 1.00, 1.03), sat=0.92, con=1.10, bloom=0.30),
    "S05": dict(lift=(0.000, 0.004, 0.008), gain=(0.96, 1.00, 1.04), sat=1.05, con=1.07, bloom=0.35),
    "S06": dict(lift=(0.000, 0.004, 0.009), gain=(0.96, 1.00, 1.05), sat=1.04, con=1.10, bloom=0.45),
    "S07": dict(lift=(0.006, 0.002, 0.000), gain=(1.05, 1.00, 0.93), sat=1.06, con=1.08, bloom=0.42),
    "S08": dict(lift=(0.005, 0.003, 0.000), gain=(1.04, 1.00, 0.95), sat=1.03, con=1.06, bloom=0.38),
    "S09": dict(lift=(0.003, 0.000, 0.009), gain=(0.98, 0.97, 1.05), sat=1.05, con=1.10, bloom=0.50),
    "S10": dict(lift=(0.002, 0.002, 0.004), gain=(1.01, 1.00, 1.00), sat=0.98, con=1.06, bloom=0.25),
}


class Typo:
    def __init__(self, fonts):
        self.fonts = fonts
        self.cache = {}

    def font(self, weight, size):
        k = (weight, size)
        if k not in self.cache:
            p, i = self.fonts[weight]
            self.cache[k] = ImageFont.truetype(p, size, index=i)
        return self.cache[k]

    def fit_text(self, text, weight, size, color, tracking, max_w):
        """自动缩字号，保证文字始终位于 9:16 安全区内。"""
        img = self.text_img(text, weight, size, color, tracking)
        while img.size[0] - int(size * 0.7) > max_w and size > 16:
            size -= 2
            img = self.text_img(text, weight, size, color, tracking)
        return img

    def text_img(self, text, weight, size, color, tracking=0.0, shadow=True):
        """带字距的抗锯齿文字 RGBA 图层（含柔和投影，保证亮底可读）。"""
        key = (text, weight, size, color, tracking, shadow)
        if key in self.cache:
            return self.cache[key]
        f = self.font(weight, size)
        widths = [f.getlength(ch) for ch in text]
        tw = int(math.ceil(sum(widths) + tracking * size * max(0, len(text) - 1))) + 8
        asc, desc = f.getmetrics()
        th = asc + desc + 8
        pad = int(size * 0.35)
        img = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x = pad + 4
        for ch, w in zip(text, widths):
            d.text((x, pad + 4), ch, font=f, fill=color + (255,))
            x += w + tracking * size
        if shadow:
            a = img.split()[3].filter(ImageFilter.GaussianBlur(max(2, size // 9)))
            sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
            sh.putalpha(a.point(lambda v: int(v * 0.55)))
            img = Image.alpha_composite(sh, img)
        self.cache[key] = img
        return img


def anim_in_out(t, t0, t1, tin=0.38, tout=0.28):
    if t < t0 or t > t1:
        return 0.0, 0.0
    a = ease_out(seg(t, t0, t0 + tin))
    b = 1.0 - smoothstep(t1 - tout, t1, t)
    return a * b, 1.0 - a


def paste_center(canvas, img, cx, cy, alpha, wipe=1.0):
    if alpha <= 0.003:
        return
    im = img
    if wipe < 0.999:      # 自左向右柔边擦除揭示
        w = im.size[0]
        ramp = np.clip((np.arange(w) / max(1, w - 1) - (wipe * 1.25 - 0.25)) / 0.25, 0.0, 1.0)
        m = (1.0 - ramp)[None, :] * np.ones((im.size[1], 1))
        a = np.asarray(im.split()[3], np.float32) * m
        im = im.copy()
        im.putalpha(Image.fromarray(a.astype(np.uint8)))
    if alpha < 0.999:
        im = im.copy()
        im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    x = int(round(cx - im.size[0] / 2))
    y = int(round(cy - im.size[1] / 2))
    canvas.alpha_composite(im, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))


def draw_overlay(typo, sid, t, base):
    """所有文案 / HUD 先画到透明图层，再整体 alpha 合成到画面（线条与文字的淡入淡出都是真实半透明）。"""
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    acc = ACCENT[sid]
    d = ImageDraw.Draw(canvas)
    for el in COPY.get(sid, []):
        a, rest = anim_in_out(t, el["t0"], el["t1"])
        if a <= 0:
            continue
        cy = el["y"] * H + 26 * rest
        k = el["kind"]
        if k == "hero":
            img = typo.fit_text(el["text"], "light", 150, (248, 249, 252), 0.02, W - 2 * SAFE_X)
            paste_center(canvas, img, W / 2, cy, a, wipe=ease_out(seg(t, el["t0"], el["t0"] + 0.55)))
            ly = int(cy + 92)
            ln = int(180 * ease_out(seg(t, el["t0"] + 0.15, el["t0"] + 0.7)))
            if ln > 2:
                d.line([(W / 2 - ln / 2, ly), (W / 2 + ln / 2, ly)], fill=acc + (int(220 * a),), width=3)
        elif k == "head":
            img = typo.fit_text(el["text"], "medium", 62, (246, 247, 250), 0.06, W - 2 * SAFE_X)
            paste_center(canvas, img, W / 2, cy, a, wipe=ease_out(seg(t, el["t0"], el["t0"] + 0.5)))
        elif k == "sub":
            img = typo.fit_text(el["text"], "regular", 34, (214, 220, 228), 0.12, W - 2 * SAFE_X)
            paste_center(canvas, img, W / 2, cy, a * 0.95)
        elif k in ("hud", "params"):
            img = typo.fit_text(el["text"], "regular", 30 if k == "hud" else 28, acc, 0.10, W - 2 * SAFE_X)
            w2 = img.size[0] / 2 + 20
            ext = ease_out(seg(t, el["t0"], el["t0"] + 0.5))
            room = W / 2 - SAFE_X / 2 - w2          # 两侧极细刻度线（HUD 质感），仅在安全区内有空间时绘制
            if room > 24:
                yy = int(cy)
                for sgn in (-1, 1):
                    x0 = W / 2 + sgn * w2
                    x1 = W / 2 + sgn * (w2 + min(70.0, room) * ext)
                    d.line([(x0, yy), (x1, yy)], fill=acc + (int(170 * a),), width=2)
                    d.line([(x1, yy - 7), (x1, yy + 7)], fill=acc + (int(170 * a),), width=2)
            paste_center(canvas, img, W / 2, cy, a)
        elif k == "dims":
            draw_dims(typo, d, canvas, t, el, a, acc)
        elif k == "bar":
            draw_spin_bar(typo, d, canvas, t, el, a, acc)
        elif k == "chips":
            draw_chips(typo, d, canvas, t, el, a, acc)
        elif k == "swatch":
            draw_swatch(typo, d, canvas, t, el, a)
    base.alpha_composite(canvas)


def draw_dims(typo, d, canvas, t, el, a, acc):
    """36 × 36 × 37 cm：底部尺寸标注线（两端箭头刻度 + 中央数值），线条自中心向两端展开。"""
    cy = el["y"] * H
    ext = ease_out(seg(t, el["t0"], el["t0"] + 0.7))
    half = 330 * ext
    col = acc + (int(200 * a),)
    d.line([(W / 2 - half, cy), (W / 2 + half, cy)], fill=col, width=2)
    for sgn in (-1, 1):
        x = W / 2 + sgn * half
        d.line([(x, cy - 14), (x, cy + 14)], fill=col, width=2)
    img = typo.text_img(el["text"], "light", 46, (240, 243, 247), tracking=0.08)
    paste_center(canvas, img, W / 2, cy - 46, a)
    lab = typo.text_img("宽  ×  深  ×  高", "regular", 24, acc, tracking=0.2)
    paste_center(canvas, lab, W / 2, cy + 40, a * 0.85)


def draw_spin_bar(typo, d, canvas, t, el, a, acc):
    """单脱 6 分钟进度条：前 2 分钟排水 | 后 4 分钟脱水，与画面水位 / 离心升速严格同步（1.2–2.2s / 2.2–4.0s）。"""
    cy = el["y"] * H
    x0, x1 = 170, W - 170
    xs = x0 + (x1 - x0) * 2.0 / 6.0
    col_bg = (255, 255, 255, int(55 * a))
    d.rounded_rectangle([x0, cy - 5, x1, cy + 5], radius=5, fill=col_bg)
    p1 = seg(t, 1.2, 2.2)
    p2 = seg(t, 2.2, 4.0)
    if p1 > 0:
        d.rounded_rectangle([x0, cy - 5, x0 + (xs - x0) * p1, cy + 5], radius=5, fill=acc + (int(235 * a),))
    if p2 > 0:
        d.rounded_rectangle([xs + 4, cy - 5, xs + 4 + (x1 - xs - 4) * p2, cy + 5], radius=5,
                            fill=(255, 255, 255, int(235 * a)))
    d.line([(xs, cy - 16), (xs, cy + 16)], fill=(255, 255, 255, int(160 * a)), width=2)
    l1 = typo.text_img("排水 2′", "regular", 28, acc, tracking=0.1)
    l2 = typo.text_img("脱水 4′", "regular", 28, (240, 244, 248), tracking=0.1)
    paste_center(canvas, l1, (x0 + xs) / 2, cy - 40, a)
    paste_center(canvas, l2, (xs + x1) / 2, cy - 40, a)
    tm = typo.text_img("0:06", "light", 40, (246, 248, 250), tracking=0.08)
    paste_center(canvas, tm, W / 2, cy + 46, a * 0.9)


def draw_chips(typo, d, canvas, t, el, a, acc):
    """单烘 2H / 4H / 6H 档位胶囊，高亮与彩屏按键节拍同步（0.2 / 0.9 / 1.6 / 2.3s）。"""
    cy = el["y"] * H
    labels = el["text"].split("|")
    sel = 0
    for tb, k in ((0.2, 0), (0.9, 1), (1.6, 2), (2.3, 0)):
        if t >= tb:
            sel = k
    cw, gap = 170, 36
    total = len(labels) * cw + (len(labels) - 1) * gap
    x = W / 2 - total / 2
    for i, lb in enumerate(labels):
        on = i == sel
        box = [x, cy - 34, x + cw, cy + 34]
        if on:
            d.rounded_rectangle(box, radius=34, fill=acc + (int(220 * a),))
            img = typo.text_img(lb, "medium", 36, (30, 22, 10), tracking=0.05, shadow=False)
        else:
            d.rounded_rectangle(box, radius=34, outline=(255, 255, 255, int(150 * a)), width=2)
            img = typo.text_img(lb, "regular", 34, (232, 236, 240), tracking=0.05)
        paste_center(canvas, img, x + cw / 2, cy, a)
        x += cw + gap


def draw_swatch(typo, d, canvas, t, el, a):
    cy = el["y"] * H
    names = el["text"].split("|")
    cols = [(150, 154, 160), (236, 234, 228)]
    for i, (nm, c) in enumerate(zip(names, cols)):
        cx = W / 2 + (-1 if i == 0 else 1) * 190
        r = 22
        d.ellipse([cx - 150, cy - r, cx - 150 + 2 * r, cy + r], fill=c + (int(255 * a),),
                  outline=(255, 255, 255, int(200 * a)), width=2)
        img = typo.text_img(nm, "regular", 34, (240, 242, 246), tracking=0.1)
        paste_center(canvas, img, cx + 20, cy, a)
    d.line([(W / 2, cy - 22), (W / 2, cy + 22)], fill=(255, 255, 255, int(120 * a)), width=2)


def all_screen_text():
    s = []
    for els in COPY.values():
        for el in els:
            s.append(el["text"].replace("|", " "))
    s += ["宽  ×  深  ×  高", "排水 2′", "脱水 4′", "0:06"]
    return "".join(s)


def check_banned():
    txt = all_screen_text().lower()
    hit = [b for b in BANNED if b in txt]
    if hit:
        raise SystemExit("画面文字包含禁用字样：%s" % hit)

# =============================================================================
# 7. 画面：帧映射 / 调色 / 合成 / 编码
# =============================================================================
def load_manifest(shots_dir, fps):
    p = os.path.join(shots_dir, "manifest.json")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as fh:
            man = json.load(fh)
        if int(man.get("fps", fps)) != fps:
            raise SystemExit("manifest fps=%s 与 --fps %d 不一致（请用相同 fps 重新渲染）" % (man.get("fps"), fps))
        ids = [s["id"] for s in man["shots"]]
        if ids != [s["id"] for s in SHOTS]:
            raise SystemExit("manifest 镜头表与本脚本时间轴不一致：%s" % ids)
        log("manifest：%s（quality=%s）" % (man.get("title", ""), man.get("quality", "?")))
    return [dict(s, frames=int(round(s["dur"] * fps))) for s in SHOTS]


FRAME_RE = re.compile(r"^(S\d\d)_(\d{4})\.png$")


def scan_frames(shots_dir, sid):
    d = os.path.join(shots_dir, sid)
    have = {}
    for p in glob.glob(os.path.join(d, "%s_*.png" % sid)):
        m = FRAME_RE.match(os.path.basename(p))
        if m and os.path.getsize(p) > 1024:
            have[int(m.group(2))] = p
    return have


def build_frame_map(shots_dir, shots, allow_missing):
    """全片帧 → PNG 路径（定格 / 隔帧：取不晚于该帧的最近已渲染帧）。"""
    fmap = []
    for s in shots:
        have = scan_frames(shots_dir, s["id"])
        if not have:
            if not allow_missing:
                raise SystemExit("缺少镜头 %s 的渲染帧（%s）。可加 --allow-missing 以黑场占位。"
                                 % (s["id"], os.path.join(shots_dir, s["id"])))
            log("[warn] %s 无渲染帧 → 黑场占位" % s["id"])
        keys = sorted(have)
        for f in range(1, s["frames"] + 1):
            if keys:
                cand = [k for k in keys if k <= f]
                src = have[cand[-1] if cand else keys[0]]
            else:
                src = None
            fmap.append((s["id"], (f - 1) / float(s["fps"]), src))
        log("  %s：%d 帧时间轴，已渲染 %d 帧%s" % (s["id"], s["frames"], len(keys),
                                          "（含定格 / 隔帧展开）" if len(keys) < s["frames"] else ""))
    return fmap


VIGNETTE = None


def vignette_mask():
    global VIGNETTE
    if VIGNETTE is None:
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.hypot((x - W / 2) / (W * 0.62), (y - H * 0.48) / (H * 0.60))
        VIGNETTE = (1.0 - 0.20 * np.clip(r - 0.35, 0, 1) ** 1.6)[..., None]
    return VIGNETTE


def grade(img_rgb, sid, gl_t):
    """电影级调色：分镜 lift/gain → 对比 S 曲线（中灰枢轴）→ 高光柔肩 → 饱和度 → 暗角 → 高光辉光。"""
    g = SHOT_GRADE[sid]
    x = np.asarray(img_rgb, np.float32) / 255.0
    x = np.clip(x * np.asarray(g["gain"], np.float32) + np.asarray(g["lift"], np.float32) * (1.0 - x), 0.0, 1.0)
    p = 0.42                                  # S 曲线：中灰以下压暗、以上提亮（高光端更温和）
    x = np.where(x < p, p * (x / p) ** g["con"], 1.0 - (1.0 - p) * ((1.0 - x) / (1.0 - p)) ** (g["con"] ** 0.6))
    sh = 0.86
    x = np.where(x > sh, sh + (1 - sh) * np.tanh((x - sh) / (1 - sh)), x)
    lum = (x @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    x = lum + (x - lum) * g["sat"]
    x = x * vignette_mask()
    if g["bloom"] > 0:
        hl = np.clip(lum - 0.62, 0, None) * x / np.maximum(lum, 1e-3)
        small = Image.fromarray((np.clip(hl, 0, 1) * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
        blur = small.filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR)
        x = x + np.asarray(blur, np.float32) / 255.0 * g["bloom"]
    fl = flash_amount(gl_t)
    if fl > 0:
        x = x + fl * (1.0 - x) * 0.9
    fade = 1.0 - smoothstep(0.0, 0.25, 0.25 - gl_t) if gl_t < 0.25 else 1.0
    fade *= 1.0 - smoothstep(TOTAL - 0.55, TOTAL, gl_t)
    x = x * fade
    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def flash_amount(t):
    """节拍白闪：Drop（18.0s）与落版（34.0s）两处 2–3 帧曝光冲击。"""
    v = 0.0
    for tf, amp in ((18.0, 0.55), (34.0, 0.40)):
        if tf <= t < tf + 0.12:
            v = max(v, amp * (1.0 - (t - tf) / 0.12))
    return v


def open_frame(src):
    if src is None:
        return Image.new("RGB", (W, H), (0, 0, 0))
    im = Image.open(src).convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    return im


def find_ffmpeg(arg):
    ff = arg or shutil.which("ffmpeg")
    if not ff:
        try:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            ff = None
    if not ff:
        raise SystemExit("未找到 ffmpeg（Colab：apt-get install -y ffmpeg）")
    return ff


def encode(args, fmap, wav, typo):
    ff = find_ffmpeg(args.ffmpeg)
    out = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    tmp = out + ".partial.mp4"
    vf = "noise=alls=%d:allf=t+u,format=yuv420p" % args.grain if args.grain > 0 else "format=yuv420p"
    cmd = [ff, "-y", "-loglevel", "error", "-stats",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(args.fps), "-i", "-",
           "-i", wav, "-map", "0:v:0", "-map", "1:a:0",
           "-vf", vf, "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
           "-profile:v", "high", "-level:v", "4.2", "-pix_fmt", "yuv420p", "-r", str(args.fps),
           "-x264-params", "keyint=%d:min-keyint=%d" % (args.fps * 2, args.fps),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-movflags", "+faststart", "-shortest", "-metadata", "title=0.9kg 紧凑型全自动滚筒洗衣机", "-f", "mp4", tmp]
    log("FFmpeg 编码：H.264 High@4.2 CRF %d / %s · AAC 192k · %d fps" % (args.crf, args.preset, args.fps))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    cache_src, cache_img, gkey, graded = None, None, None, None
    try:
        for i, (sid, t, src) in enumerate(fmap):
            gl_t = next(s["start"] for s in SHOTS if s["id"] == sid) + t
            if src != cache_src:
                cache_src, cache_img = src, open_frame(src)
            k = (src, sid, round(flash_amount(gl_t), 4), gl_t < 0.25 or gl_t > TOTAL - 0.55)
            if k != gkey or k[2] > 0 or k[3]:      # 定格段调色结果复用
                gkey, graded = k, grade(cache_img, sid, gl_t)
            base = Image.fromarray(graded).convert("RGBA")
            draw_overlay(typo, sid, t, base)
            proc.stdin.write(base.convert("RGB").tobytes())
            if i % 60 == 0:
                log("  合成 %4d/%d 帧（%s t=%.2fs）%.1f fps" % (i, len(fmap), sid, t, (i + 1) / max(1e-3, time.time() - t0)))
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise SystemExit("FFmpeg 编码失败（返回码 %d）" % rc)
    os.replace(tmp, out)
    return out


def probe(path, ff):
    fp = shutil.which("ffprobe") or os.path.join(os.path.dirname(ff), "ffprobe")
    if not os.path.isfile(fp) and not shutil.which(fp):
        return
    r = subprocess.run([fp, "-v", "error", "-show_entries",
                        "stream=codec_name,width,height,r_frame_rate,bit_rate,sample_rate,channels:format=duration",
                        "-of", "json", path], capture_output=True, text=True)
    try:
        info = json.loads(r.stdout)
    except ValueError:
        return
    for st in info.get("streams", []):
        log("  流：%s" % ", ".join("%s=%s" % (k, v) for k, v in st.items()))
    log("  时长：%s s" % info.get("format", {}).get("duration"))


def measure_with_ffmpeg(path, ff):
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    if m:
        log("  FFmpeg EBU R128 复核：积分响度 %s LUFS%s" % (m[-1], "，真峰值 %s dBTP" % p[-1] if p else ""))


def parse_args():
    p = argparse.ArgumentParser(description="0.9kg compact washer · 9:16 commercial master builder")
    p.add_argument("--shots-dir", default="", help="渲染输出的 shots 目录（含 S01..S10 与 manifest.json）")
    p.add_argument("--output", default="09kg_commercial_master.mp4")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--bgm-bpm", type=float, default=120.0, help="配乐 BPM（剪辑点锁定 120 BPM 网格，建议保持 120）")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--font", default="", help="中文字体路径（.ttc/.otf/.ttf）")
    p.add_argument("--font-bold", default="")
    p.add_argument("--no-auto-font", action="store_true", help="Colab 中缺字体时不自动 apt 安装")
    p.add_argument("--crf", type=int, default=16)
    p.add_argument("--preset", default="slow")
    p.add_argument("--grain", type=int, default=3, help="FFmpeg 胶片颗粒强度（0 关闭）")
    p.add_argument("--ffmpeg", default="")
    p.add_argument("--wav-out", default="", help="另存最终混音 WAV")
    p.add_argument("--audio-only", action="store_true")
    p.add_argument("--allow-missing", action="store_true")
    a = p.parse_args()
    if not a.audio_only and not a.shots_dir:
        p.error("需要 --shots-dir（或使用 --audio-only）")
    if abs(a.bgm_bpm - 120.0) > 1e-6:
        log("[note] --bgm-bpm=%.1f：剪辑点按 120 BPM 设计，拟音仍与画面同步，但音乐小节线将不再与剪辑点重合" % a.bgm_bpm)
    return a


def main():
    a = parse_args()
    if Image is None:
        raise SystemExit("需要 Pillow（Colab 已预装；本地 pip install pillow）")
    need_scipy()
    check_banned()
    T0 = time.time()
    out_dir = os.path.dirname(os.path.abspath(a.output)) or "."
    os.makedirs(out_dir, exist_ok=True)
    wav = a.wav_out or os.path.join(out_dir, "_09kg_master_mix.wav")
    build_audio(a.bgm_bpm, TOTAL, a.lufs, wav)
    if a.audio_only:
        log("仅音频完成 → %s" % wav)
        return
    fonts = resolve_fonts(a, all_screen_text())
    typo = Typo(fonts)
    shots = load_manifest(a.shots_dir, a.fps)
    for s in shots:
        s["fps"] = a.fps
    fmap = build_frame_map(a.shots_dir, shots, a.allow_missing)
    if len(fmap) != int(round(TOTAL * a.fps)):
        raise SystemExit("时间轴帧数 %d ≠ %d" % (len(fmap), int(round(TOTAL * a.fps))))
    out = encode(a, fmap, wav, typo)
    ff = find_ffmpeg(a.ffmpeg)
    log("成片 → %s（%.1f MB，用时 %.1f 分钟）" % (out, os.path.getsize(out) / 1e6, (time.time() - T0) / 60.0))
    probe(out, ff)
    measure_with_ffmpeg(out, ff)
    if not a.wav_out and os.path.isfile(wav):
        os.remove(wav)


if __name__ == "__main__":
    main()
