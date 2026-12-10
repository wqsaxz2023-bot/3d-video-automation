#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
synth_tractor_audio.py
======================
T-990 & T-880 12V 儿童电动拖拉机 30 秒宣传片原创配乐与帧级拟音合成脚本
规格：104 BPM，G 大调，阳光原声吉他拨弦 + 马林巴律动 + 温暖铜管垫底 + 轻快鼓组 + 帧级电机/轮胎/气缸翻斗拟音
输出：48000 Hz 立体声 24-bit WAV
"""

import argparse
import math
import os
import wave
import numpy as np

SR = 48000
DUR = 30.0
N_SAMPLES = int(SR * DUR)
BPM = 104.0
BEAT_SEC = 60.0 / BPM

# G major chord progression (bars of 4 beats): G -> D -> Em -> C
CHORDS = [
    (196.00, 246.94, 293.66, 392.00),  # G
    (146.83, 220.00, 293.66, 369.99),  # D
    (164.81, 246.94, 329.63, 392.00),  # Em
    (130.81, 196.00, 261.63, 329.63),  # C
]


def env_perc(length, attack=0.004, decay=0.25):
    t = np.arange(length, dtype=np.float64) / SR
    a = np.minimum(1.0, t / max(1e-4, attack))
    d = np.exp(-t / max(1e-3, decay))
    return a * d


def synth_guitar_pluck(freq, dur=0.85, amp=0.14):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        1.0 * np.sin(2 * np.pi * freq * t)
        + 0.48 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * 4.5)
        + 0.22 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-t * 7.0)
        + 0.10 * np.sin(2 * np.pi * 4 * freq * t) * np.exp(-t * 10.0)
    )
    return sig * env_perc(n, 0.005, 0.36) * amp


def synth_marimba(freq, dur=0.42, amp=0.11):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        np.sin(2 * np.pi * freq * 2.0 * t)
        + 0.25 * np.sin(2 * np.pi * freq * 4.0 * t) * np.exp(-t * 18.0)
    )
    return sig * env_perc(n, 0.003, 0.14) * amp


def synth_warm_pad(freqs, dur, amp=0.055):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.zeros(n, dtype=np.float64)
    for f in freqs:
        sig += np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * (f * 2.0) * t)
    sig /= max(1, len(freqs))
    fade = np.minimum(1.0, t / 0.12) * np.minimum(1.0, (dur - t) / 0.18)
    return sig * np.maximum(0.0, fade) * amp


def add_stereo(buf, start_sec, mono, pan=0.0):
    i0 = int(round(start_sec * SR))
    if i0 >= N_SAMPLES:
        return
    i1 = min(N_SAMPLES, i0 + len(mono))
    chunk = mono[: i1 - i0]
    g_l = math.cos((pan + 1.0) * math.pi / 4.0)
    g_r = math.sin((pan + 1.0) * math.pi / 4.0)
    buf[i0:i1, 0] += chunk * g_l
    buf[i0:i1, 1] += chunk * g_r


def synth_kick(amp=0.28):
    n = int(SR * 0.22)
    t = np.arange(n, dtype=np.float64) / SR
    freq = 125.0 * np.exp(-t * 24.0) + 48.0
    phase = 2 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase) * env_perc(n, 0.002, 0.09) * amp


def synth_hihat(rng, amp=0.05):
    n = int(SR * 0.07)
    noise = rng.standard_normal(n)
    # simple high-pass via first difference
    hp = np.diff(noise, prepend=0.0)
    return hp * env_perc(n, 0.001, 0.025) * amp


def synth_motor_hum(dur, f_start=95.0, f_end=138.0, amp=0.055):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f = np.linspace(f_start, f_end, n)
    phase = 2 * np.pi * np.cumsum(f) / SR
    sig = 0.7 * np.sin(phase) + 0.3 * np.sin(2.0 * phase)
    fade = np.minimum(1.0, t / 0.25) * np.minimum(1.0, (dur - t) / 0.25)
    return sig * np.maximum(0.0, fade) * amp


def synth_dump_hydraulic(dur=2.6, amp=0.07):
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f = 180.0 + 55.0 * np.sin(np.pi * t / dur)
    phase = 2 * np.pi * np.cumsum(f) / SR
    sig = np.sin(phase) * 0.6 + np.sin(2.0 * phase) * 0.25
    fade = np.minimum(1.0, t / 0.15) * np.minimum(1.0, (dur - t) / 0.20)
    return sig * np.maximum(0.0, fade) * amp


def synth_chime(freq=1174.66, amp=0.10):
    n = int(SR * 0.32)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 1.5 * t)
    return sig * env_perc(n, 0.003, 0.11) * amp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    rng = np.random.default_rng(104)
    buf = np.zeros((N_SAMPLES, 2), dtype=np.float64)

    total_beats = int(DUR / BEAT_SEC)
    for b in range(total_beats):
        t0 = b * BEAT_SEC
        bar = (b // 4) % len(CHORDS)
        chord = CHORDS[bar]
        beat_in_bar = b % 4

        # Warm pad on bar start
        if beat_in_bar == 0:
            add_stereo(buf, t0, synth_warm_pad(chord, min(4 * BEAT_SEC, DUR - t0), amp=0.06), pan=0.0)

        # Acoustic guitar arpeggio (8th notes)
        n1 = chord[beat_in_bar % len(chord)]
        n2 = chord[(beat_in_bar + 1) % len(chord)]
        add_stereo(buf, t0, synth_guitar_pluck(n1, amp=0.13), pan=-0.22)
        if t0 + 0.5 * BEAT_SEC < DUR - 0.1:
            add_stereo(buf, t0 + 0.5 * BEAT_SEC, synth_guitar_pluck(n2, amp=0.10), pan=0.22)

        # Marimba melody accent
        if beat_in_bar in (0, 2):
            add_stereo(buf, t0, synth_marimba(chord[(beat_in_bar + 2) % len(chord)], amp=0.10), pan=0.30)
        if t0 + 0.75 * BEAT_SEC < DUR - 0.1:
            add_stereo(buf, t0 + 0.75 * BEAT_SEC, synth_marimba(chord[3], amp=0.075), pan=-0.28)

        # Light groove drums
        if beat_in_bar in (0, 2):
            add_stereo(buf, t0, synth_kick(amp=0.24), pan=0.0)
        add_stereo(buf, t0 + 0.5 * BEAT_SEC, synth_hihat(rng, amp=0.045), pan=0.15)

    # Frame-accurate Foley cues matching S01–S07
    add_stereo(buf, 0.8, synth_chime(880.0, amp=0.08), pan=0.0)              # S01 车灯点亮提示
    add_stereo(buf, 4.5, synth_motor_hum(4.2, 92.0, 145.0, amp=0.05), -0.1)  # S02 T-990 双540启动
    add_stereo(buf, 9.0, synth_motor_hum(4.2, 88.0, 128.0, amp=0.045), 0.1)  # S03 T-880 双390巡航
    add_stereo(buf, 14.2, synth_chime(1046.5, amp=0.08), pan=0.15)           # S04 中控按键提示音
    add_stereo(buf, 19.0, synth_dump_hydraulic(2.6, amp=0.065), pan=0.0)     # S05 气缸翻斗动作
    add_stereo(buf, 23.5, synth_chime(1318.5, amp=0.075), pan=-0.15)         # S06 2.4G遥控切换
    add_stereo(buf, 23.6, synth_motor_hum(2.8, 100.0, 140.0, amp=0.045), 0.0)

    # Global fade in/out & soft limiter
    fade_in = min(N_SAMPLES, int(0.08 * SR))
    fade_out = min(N_SAMPLES, int(0.45 * SR))
    buf[:fade_in] *= np.linspace(0.0, 1.0, fade_in)[:, None]
    buf[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)[:, None]
    peak = np.max(np.abs(buf))
    if peak > 0.85:
        buf *= 0.85 / peak

    # Write 24-bit PCM WAV
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    pcm = np.clip(buf * (2**23 - 1), -(2**23), 2**23 - 1).astype(np.int32)
    raw = pcm.view(np.uint8).reshape(-1, 2, 4)[:, :, :3].tobytes()
    with wave.open(args.out, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(3)
        wf.setframerate(SR)
        wf.writeframes(raw)
    print(f"[Audio] Wrote {args.out} ({DUR:.1f}s @ {SR}Hz 24-bit)", flush=True)


if __name__ == "__main__":
    main()
