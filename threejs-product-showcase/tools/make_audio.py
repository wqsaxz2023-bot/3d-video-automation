#!/usr/bin/env python3
"""45 秒配乐 + 后期设计音效：全部由本脚本用 numpy 合成（无外部素材、无采样、无旁白），所以不存在第三方版权素材。
时间唯一来源是 web/config/timeline_*.json：音效起止 = 镜头 start + cue 帧号，换算 采样 = 帧 × 1600（48kHz / 30fps）。

  make_audio.py A            → audio/A_master_45s.wav（48kHz / 立体声 / 24bit / 恰好 2,160,000 采样）+ audio/A_audio_report.json

重要：这些声音是后期设计声，不是产品工作噪声的实录，也不构成任何静音/分贝证据。
混音目标（交付响度，不是产品声学参数）：整片约 −16 LUFS，真峰值 ≤ −1 dBTP（用 FFmpeg loudnorm 实测后定增益）。
"""
import json, struct, subprocess, sys, wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FF = "$HOME/Documents/Codex/抖音工作流/bin/ffmpeg"
SR, FPS, NF = 48000, 30, 1350
N = NF * SR // FPS            # 2,160,000
SPF = SR // FPS               # 1600
BPM = 80
BEAT = int(SR * 60 / BPM)     # 36000 采样 = 0.75s；一小节 4 拍 = 3s，全片 15 小节

MIDI = lambda m: 440.0 * 2 ** ((m - 69) / 12)


def env_ar(n, a, r, curve=2.0):
    """起音 a 秒、释音 r 秒的平滑包络（长度 n 采样）。"""
    e = np.ones(n); na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na > 0: e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** curve
    if nr > 0: e[-nr:] *= np.cos(np.linspace(0, np.pi / 2, nr)) ** curve
    return e


def shaped_noise(n, lo, hi, rs, slope=1.0):
    """带限噪声：频域整形（lo–hi Hz 余弦窗边缘），固定种子。"""
    x = rs.standard_normal(n); X = np.fft.rfft(x); f = np.fft.rfftfreq(n, 1 / SR)
    w = np.zeros_like(f); band = (f > lo) & (f < hi)
    c = np.sqrt(lo * hi); w[band] = np.exp(-0.5 * (np.log(f[band] / c) / (np.log(hi / lo) / 2.6)) ** 2)
    w *= 1.0 / np.maximum(f, 20) ** (0.5 * slope)
    y = np.fft.irfft(X * w, n); return y / (np.max(np.abs(y)) + 1e-12)


def pan(mono, p):
    """p ∈ [-1,1]，等功率声像。"""
    a = (p + 1) * np.pi / 4; return np.stack([mono * np.cos(a), mono * np.sin(a)], axis=1)


def place(mix, sig, start, gain_db=0.0):
    g = 10 ** (gain_db / 20); s = max(0, int(start)); e = min(N, s + len(sig))
    if e > s: mix[s:e] += sig[: e - s] * g


def bell(freq, dur, rs, bright=1.0, ratios=(1, 2.756, 5.404, 8.933), amps=(1, 0.45, 0.22, 0.1)):
    n = int(dur * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for r, a in zip(ratios, amps):
        y += a * bright ** (r > 1) * np.sin(2 * np.pi * freq * r * t + rs.uniform(0, 6.28)) * np.exp(-t * (2.2 + 1.3 * r))
    y *= env_ar(n, 0.004, 0.05); return y / (np.max(np.abs(y)) + 1e-12)


def pluck(freq, dur=0.5):
    n = int(dur * SR); t = np.arange(n) / SR
    y = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * 9) + 0.12 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-t * 14)) * np.exp(-t * 6.5)
    return y * env_ar(n, 0.006, 0.08)


def pad_note(freq, n, rs, bright=0.5):
    """延音：几条微失谐的正弦 + 少量泛音，慢颤动；左右声道略不同。"""
    t = np.arange(n) / SR; L = np.zeros(n); R = np.zeros(n)
    for det, pn in [(-0.0035, -0.6), (0.0, 0.0), (0.0041, 0.6)]:
        f = freq * (1 + det); ph = rs.uniform(0, 6.28)
        vib = 1 + 0.0016 * np.sin(2 * np.pi * (0.13 + 0.05 * rs.random()) * t + ph)
        y = np.sin(2 * np.pi * f * vib * t + ph) + bright * 0.32 * np.sin(2 * np.pi * 2 * f * t + ph * 1.7) + bright * 0.12 * np.sin(2 * np.pi * 3 * f * t + ph * 0.6)
        a = (pn + 1) * np.pi / 4; L += y * np.cos(a); R += y * np.sin(a)
    return np.stack([L, R], axis=1) / 3


# —— 三款的调性与和声（每小节一个和弦，15 小节）。A 偏冷 / B 偏暖 / C 中性 ——
CH = {
    "Dm9": [38, 53, 57, 60, 64], "Bbmaj7": [34, 53, 57, 58, 62], "Fmaj7": [41, 53, 57, 60, 64], "Gm9": [43, 55, 58, 62, 65], "C6": [36, 55, 57, 60, 64], "Am7": [45, 55, 57, 60, 64],
    "Fmaj9": [41, 55, 57, 60, 64], "Dm7": [38, 53, 57, 60, 65], "Bbmaj9": [34, 53, 58, 60, 62], "C69": [36, 52, 55, 57, 62], "Gm7": [43, 53, 58, 62, 65], "Am9": [45, 55, 59, 60, 64],
    "D6/A": [45, 57, 59, 62, 66], "Fmaj7#11": [41, 55, 57, 59, 64], "Em7": [40, 55, 59, 62, 64], "Dsus2": [38, 52, 57, 62, 64], "Cmaj7": [36, 52, 55, 59, 64],
}
PLAN = {
    "A": {"bars": ["Dm9", "Dm9", "Bbmaj7", "Bbmaj7", "Dm9", "Gm9", "Fmaj7", "Fmaj7", "Bbmaj7", "C6", "Dm9", "Bbmaj7", "Fmaj7", "C6", "Dm9"], "bright": 0.38, "pulse_oct": 12,
          "pulse": {"A1": 0.0, "A2": 0.6, "A3": 0.75, "A4": 1.0, "A5": 0.85, "A6": 0.5, "A7": 0.45, "A8": 0.3, "A9": 0.45}, "seed": 701},
    "B": {"bars": ["Fmaj9", "Fmaj9", "Dm7", "Bbmaj9", "Fmaj9", "C69", "Dm7", "Bbmaj9", "Gm7", "C69", "Fmaj9", "Dm7", "Bbmaj9", "C69", "Fmaj9"], "bright": 0.5, "pulse_oct": 12,
          "pulse": {"B1": 0.0, "B2": 0.55, "B3": 0.7, "B4": 0.95, "B5": 0.9, "B6": 0.9, "B7": 0.5, "B8": 0.35, "B9": 0.45}, "seed": 902},
    "C": {"bars": ["Am9", "Am9", "D6/A", "Fmaj7#11", "Am9", "Em7", "Fmaj7#11", "Dsus2", "Am9", "Cmaj7", "D6/A", "Fmaj7#11", "Em7", "Dsus2", "Am9"], "bright": 0.44, "pulse_oct": 12,
          "pulse": {"C1": 0.3, "C2": 0.6, "C3": 0.6, "C4": 0.9, "C5": 0.7, "C6": 0.9, "C7": 0.45, "C8": 0.4, "C9": 0.45}, "seed": 1203},
}
# 稀疏脉冲：一小节 8 个八分音位里只在这些位置发声（和弦音序号）
PATTERN = [(0, 1), (3, 3), (6, 2)]
PATTERN_ALT = [(0, 2), (2, 4), (5, 1), (7, 3)]


def build_bgm(k, T, rs):
    P = PLAN[k]; mix = np.zeros((N, 2)); bar = BEAT * 4; xf = int(0.9 * SR)
    for b, name in enumerate(P["bars"]):
        notes = CH[name]; s = b * bar - xf // 2; n = bar + xf
        seg = np.zeros((n, 2))
        seg += 0.9 * pad_note(MIDI(notes[0]), n, rs, 0.15) * 0.75                    # 低音根音
        for m in notes[1:]: seg += pad_note(MIDI(m), n, rs, P["bright"]) * 0.36
        seg *= env_ar(n, xf / SR, xf / SR, 1.0)[:, None]
        s0 = max(0, s); e0 = min(N, s + n); mix[s0:e0] += seg[s0 - s: e0 - s]
    # 极慢的整体呼吸
    t = np.arange(N) / SR; mix *= (0.92 + 0.08 * np.sin(2 * np.pi * t / 12.0 - 1.2))[:, None]
    pad = mix * 0.5
    pulse = np.zeros((N, 2)); eighth = BEAT // 2
    for s in T["shots"]:
        g = P["pulse"][s["id"]]
        if g <= 0: continue
        b0, b1 = s["start"] * SPF // bar, (s["end"] * SPF - 1) // bar
        for b in range(b0, b1 + 1):
            notes = CH[P["bars"][min(b, 14)]]
            for pos, idx in (PATTERN_ALT if g > 0.8 and b % 2 == 1 else PATTERN):
                at = b * bar + pos * eighth
                if not (s["start"] * SPF <= at < s["end"] * SPF): continue
                if at > N - int(1.6 * SR): continue                                    # 片尾不再起新音
                y = pluck(MIDI(notes[idx] + P["pulse_oct"]), 0.55)
                place(pulse, pan(y, [-0.35, 0.3, -0.1, 0.4][(b + pos) % 4]), at, -17 + 20 * np.log10(g))
    return pad, pulse


# —— 后期设计音效（非写实；不模拟产品提示音/工作噪声）——
def sfx(name, n, rs):
    t = np.arange(n) / SR; d = n / SR
    if name == "riser":
        y = shaped_noise(n, 180, 2400, rs) * (t / d) ** 2 * 0.6 + 0.35 * np.sin(2 * np.pi * np.cumsum(55 + 50 * (t / d) ** 2) / SR) * (t / d)
        return pan(y * env_ar(n, 0.3, 0.5), 0.0)
    if name in ("glassPing", "glassPing2", "motif"):
        if name == "motif":
            y = np.zeros(n)
            for i, m in enumerate([76, 81, 84]):
                b = bell(MIDI(m), min(1.6, d - i * 0.28), rs, 0.8); s0 = int(i * 0.28 * SR); y[s0:s0 + len(b)] += b[: n - s0] * (0.9 - 0.15 * i)
            return pan(y, 0.15)
        return pan(bell(MIDI(88 if name == "glassPing" else 91), min(1.3, d), rs, 1.0)[:n], 0.25 if name == "glassPing" else -0.25)
    if name in ("lidOpen", "doorOpen", "doorOpen2"):
        base = {"lidOpen": 700, "doorOpen": 560, "doorOpen2": 500}[name]
        y = shaped_noise(n, base * 0.6, base * 2.2, rs) * (0.5 + 0.5 * np.sin(np.pi * t / d)) * 0.7
        y += 0.12 * np.sin(2 * np.pi * np.cumsum(base * 0.25 * (1 + 0.25 * t / d)) / SR)
        return pan(y * env_ar(n, 0.25, 0.4), -0.2)
    if name in ("lidClose", "doorClose"):
        y = np.sin(2 * np.pi * np.cumsum(120 * np.exp(-t * 14) + 62) / SR) * np.exp(-t * 26)
        c = shaped_noise(n, 900, 4200, rs) * np.exp(-t * 160) * 0.35
        return pan((y + c) * env_ar(n, 0.002, 0.03), -0.15)
    if name in ("water", "waterOut", "clothWater"):
        y = shaped_noise(n, 240, 1500, rs) * (0.55 + 0.45 * np.sin(2 * np.pi * 0.7 * t + 1.0)) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.23 * t))
        if name == "clothWater":
            for i in range(int(d / 0.62)):
                at = int((0.3 + i * 0.62 + rs.uniform(-0.05, 0.05)) * SR); m = min(n - at, int(0.25 * SR))
                if m > 0: tt = np.arange(m) / SR; y[at:at + m] += 0.5 * np.sin(2 * np.pi * (68 + 10 * rs.random()) * tt) * np.exp(-tt * 22)
        e = env_ar(n, 0.5, 0.6)
        if name == "waterOut": e *= np.linspace(1, 0, n) ** 1.5
        L = y * e; R = np.roll(y, 311) * e
        return np.stack([L, R], axis=1)
    if name == "tick":
        return pan(np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 90) * env_ar(n, 0.001, 0.02), 0.1)
    if name in ("chime", "chime2"):
        y = np.zeros(n)
        for i, m in enumerate([81, 86] if name == "chime" else [83, 88]):
            b = bell(MIDI(m), min(0.9, d - i * 0.12), rs, 0.45, ratios=(1, 2, 3.01), amps=(1, 0.3, 0.1)); s0 = int(i * 0.12 * SR); y[s0:s0 + len(b)] += b[: n - s0] * 0.8
        return pan(y, -0.3 if name == "chime" else 0.3)
    if name in ("uiTone", "uiTone2"):
        f = MIDI(84 if name == "uiTone" else 79); m = min(n, int(0.5 * SR)); tt = np.arange(m) / SR
        y = np.zeros(n); y[:m] = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 1.5 * tt)) * np.exp(-tt * 9) * env_ar(m, 0.008, 0.1)
        return pan(y, 0.0)
    if name in ("air", "airTex"):
        y = shaped_noise(n, 500, 5200, rs, 1.4) * (0.75 + 0.25 * np.sin(2 * np.pi * 0.31 * t + 0.4))
        e = env_ar(n, min(1.2, d * 0.3), min(1.0, d * 0.3))
        return np.stack([y * e, np.roll(y, 523) * e], axis=1) * 0.45   # 气流只作很轻的空气质感
    if name == "sweep":
        a = shaped_noise(n, 1500, 7000, rs) * (1 - t / d) ** 1.5; b = shaped_noise(n, 300, 1600, rs) * np.sin(np.pi * t / d) ** 2
        return pan((a * 0.6 + b * 0.5) * env_ar(n, 0.05, 0.5), 0.0) * 0.7
    if name == "softHit":
        y = np.sin(2 * np.pi * np.cumsum(58 + 40 * np.exp(-t * 9)) / SR) * np.exp(-t * 4.5) + 0.2 * shaped_noise(n, 200, 1200, rs) * np.exp(-t * 12)
        return pan(y * env_ar(n, 0.004, 0.3), 0.0)
    if name == "drain":
        y = shaped_noise(n, 160, 900, rs) * (0.6 + 0.4 * np.sin(2 * np.pi * (3.2 - 1.6 * t / d) * t)) * (1 - 0.55 * t / d)
        y += 0.2 * np.sin(2 * np.pi * np.cumsum(190 - 80 * t / d) / SR) * (0.5 + 0.5 * np.sin(2 * np.pi * 5 * t))
        return pan(y * env_ar(n, 0.25, 0.5), 0.1)
    if name == "spin":
        up = np.clip(t / (d * 0.45), 0, 1); dn = np.clip((d - t) / (d * 0.18), 0, 1); lv = np.minimum(up, dn) ** 1.2
        y = shaped_noise(n, 300, 2600, rs, 1.2) * (0.35 + 0.65 * lv) * 0.8 + 0.22 * np.sin(2 * np.pi * np.cumsum(70 + 60 * lv) / SR) * lv
        e = env_ar(n, 0.4, 0.35)
        return np.stack([y * e, np.roll(y, 419) * e], axis=1)
    raise KeyError("未定义的音效 " + name)


def loudness(path):
    r = subprocess.run([FF, "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=I=-16:TP=-1:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    j = r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1]; d = json.loads(j)
    return float(d["input_i"]), float(d["input_tp"]), float(d["input_lra"])


def write_wav(path, x):
    y = np.clip(x, -1.0, 1.0); i = np.round(y * (2 ** 23 - 1)).astype("<i4")
    b = i.astype("<i4").tobytes(); raw = np.frombuffer(b, dtype=np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(raw)


def main(k):
    T = json.loads((ROOT / f"web/config/timeline_{k}.json").read_text())
    assert T["fps"] == FPS and T["timelineDurationFrames"] == NF
    rs = np.random.RandomState(PLAN[k]["seed"])
    pad, pulse = build_bgm(k, T, rs)
    fxbus = np.zeros((N, 2)); cues = []
    for s in T["shots"]:
        for c in s["audio"]["cues"]:
            a, b = (s["start"] + c["startFrame"]) * SPF, (s["start"] + c["endFrame"]) * SPF
            if b > N: raise SystemExit(f"音效 {c['id']} 越出 45 秒")
            y = sfx(c["sfx"], b - a, np.random.RandomState(PLAN[k]["seed"] + len(cues) * 13 + 1))
            place(fxbus, y, a, c["gainDb"] + 6)
            cues.append({"id": c["id"], "shot": s["id"], "sfx": c["sfx"], "startSample": a, "endSample": b, "startSec": round(a / SR, 4), "endSec": round(b / SR, 4), "gainDb": c["gainDb"]})
    mix = pad * 0.9 + pulse * 1.0 + fxbus * 1.0
    # 片头渐入、末 30 帧音乐渐出；所有尾音在 1350 帧内收束（最后 60ms 强制归零）
    fi, fo = int(1.0 * SR), 30 * SPF
    mix[:fi] *= (np.sin(np.linspace(0, np.pi / 2, fi)) ** 2)[:, None]
    mix[-fo:] *= (np.cos(np.linspace(0, np.pi / 2, fo)) ** 2)[:, None]
    mix[-int(0.06 * SR):] *= np.linspace(1, 0, int(0.06 * SR))[:, None]
    mix -= mix.mean(axis=0)
    mix *= 0.25 / (np.sqrt(np.mean(mix ** 2)) + 1e-12)        # 先给一个粗略电平再实测
    # 柔性限幅（只压偶发峰值，避免削波）
    thr = 0.7; mix = np.where(np.abs(mix) > thr, np.sign(mix) * (thr + (1 - thr) * np.tanh((np.abs(mix) - thr) / (1 - thr))), mix)
    out = ROOT / "audio" / f"{k}_master_45s.wav"; out.parent.mkdir(exist_ok=True)
    write_wav(out, mix); I, TP, LRA = loudness(out)
    gain = min(-16.0 - I, -1.2 - TP)                            # 响度优先，但真峰值不得超过 −1 dBTP
    mix *= 10 ** (gain / 20); write_wav(out, mix); I2, TP2, LRA2 = loudness(out)
    assert mix.shape == (N, 2)
    with wave.open(str(out)) as w: assert w.getnframes() == N and w.getframerate() == SR and w.getnchannels() == 2
    rep = {"product": k, "file": str(out), "sampleRate": SR, "channels": 2, "bitDepth": 24, "samples": N, "durationSec": N / SR, "bpm": BPM, "bars": PLAN[k]["bars"],
           "source": "全部由 tools/make_audio.py 代码合成（numpy 加法/噪声整形合成），无外部采样、无旁白、无第三方版权素材",
           "isProductNoiseEvidence": False, "note": "后期设计声，不是产品工作噪声或提示音实录",
           "loudness": {"integrated_LUFS": I2, "truePeak_dBTP": TP2, "LRA": LRA2, "target": "≈ −16 LUFS, ≤ −1 dBTP", "appliedGainDb": round(gain, 2)},
           "clippedSamples": int(np.sum(np.abs(mix) >= 0.999)), "tailRmsLast50ms": float(np.sqrt(np.mean(mix[-2400:] ** 2))), "cues": cues,
           "listening": "未经人耳审听（本机自动化流程无法替代听感）；留待导演/用户听检"}
    (ROOT / "audio" / f"{k}_audio_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps({"file": str(out), "LUFS": I2, "TP": TP2, "LRA": LRA2, "cues": len(cues), "clipped": rep["clippedSamples"]}, ensure_ascii=False))


if __name__ == "__main__":
    for k in sys.argv[1:] or ["A", "B", "C"]: main(k)
