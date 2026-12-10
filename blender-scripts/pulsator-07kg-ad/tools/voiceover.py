#!/usr/bin/env python3
"""口播混音 + 字幕：读 config/voiceover.json 与 C 女声分句 WAV（tools: c-voice --groups-json），
去首尾静音后按 t0 摆放 → 代码合成的柔和铺底（人声处自动压低）与面板触控/落台音效 → 48kHz 立体声 WAV；
同时生成 ASS 字幕（兰亭黑 Demibold，按画幅自动设字号与位置）。不使用生成式音乐模型。
用法: clip-python tools/voiceover.py --voice build/voice_v2 --aspect 16x9 --out build/audio_v2
"""
import argparse, json, math, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SR = 48000


def load(p):
    w = wave.open(str(p)); sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    if w.getnchannels() > 1: a = a.reshape(-1, w.getnchannels()).mean(1)
    if sr != SR: a = np.interp(np.arange(0, len(a), sr / SR), np.arange(len(a)), a).astype(np.float32)
    env = np.convolve(np.abs(a), np.ones(480) / 480, "same"); on = np.nonzero(env > 0.01)[0]
    s, e = max(0, on[0] - 960), min(len(a), on[-1] + 1440)   # 留 20ms 前 / 30ms 后
    seg = a[s:e].copy(); f = int(0.01 * SR)
    seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
    return seg


def lowpass(x, fc):
    a = math.exp(-2 * math.pi * fc / SR); y = np.empty_like(x); acc = 0.0
    for i in range(len(x)): acc = (1 - a) * x[i] + a * acc; y[i] = acc
    return y


def pad(dur):
    """柔和铺底：四个和弦（Am9 → Fmaj7 → Cadd9 → G6），正弦+三角泛音，慢起慢收，13 秒处轻微上扬。"""
    t = np.arange(int(dur * SR)) / SR
    chords = [[220.0, 261.63, 329.63, 493.88], [174.61, 220.0, 261.63, 329.63], [130.81, 196.0, 293.66, 329.63], [196.0, 246.94, 293.66, 329.63]]
    out = np.zeros_like(t); seg = dur / len(chords)
    for k, ch in enumerate(chords):
        t0 = k * seg; w = np.clip((t - t0 + 0.6) / 1.2, 0, 1) * np.clip((t0 + seg + 0.6 - t) / 1.2, 0, 1)
        for j, f in enumerate(ch):
            ph = 2 * np.pi * f * t + j
            out += w * (np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.06 * np.sin(3 * ph)) * (0.9 - 0.12 * j)
    out *= 0.6 + 0.4 * np.clip((t - 12.8) / 1.5, 0, 1) * (1 - np.clip((t - dur + 0.8) / 0.8, 0, 1))
    out *= np.clip(t / 1.5, 0, 1) * np.clip((dur - t) / 0.6, 0, 1)
    out = lowpass(out, 2400)
    return out / (np.abs(out).max() + 1e-9)


def tap(dur=0.35):
    t = np.arange(int(dur * SR)) / SR
    return (np.sin(2 * np.pi * 1568 * t) * 0.7 + np.sin(2 * np.pi * 2349 * t) * 0.35) * np.exp(-t / 0.07)


def land(dur=0.6):
    t = np.arange(int(dur * SR)) / SR; rs = np.random.default_rng(3)
    thump = np.sin(2 * np.pi * (70 - 25 * t) * t) * np.exp(-t / 0.12)
    air = lowpass(rs.standard_normal(len(t)).astype(np.float32), 900) * np.exp(-t / 0.08) * 0.6
    return thump + air


def ass_time(s):
    h = int(s // 3600); m = int(s % 3600 // 60); sec = s % 60
    return f"{h}:{m:02d}:{sec:05.2f}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--voice", required=True); ap.add_argument("--aspect", default="16x9"); ap.add_argument("--out", required=True)
    ap.add_argument("--no-voice", action="store_true", help="不要解说：只保留铺底音乐与音效")
    ap.add_argument("--no-subs", action="store_true", help="不要字幕（片尾文字仍保留，除非 --no-text）")
    ap.add_argument("--no-text", action="store_true", help="纯净版：字幕与片尾文字都不要")
    ap.add_argument("--with-voice", action="store_true", help="要解说与字幕（默认按 voiceover.json → narration）")
    a = ap.parse_args()
    cfg = json.load(open(ROOT / "config/ad_15s.json")); vo = json.load(open(ROOT / "config/voiceover.json"))
    if not vo.get("narration", True) and not a.with_voice:   # 默认只带背景音乐（用户 2026-10-16）
        a.no_voice = True; a.no_subs = True
    dur = cfg["duration"]; n = int(dur * SR); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    voice = np.zeros(n, np.float32); spans = []
    for i, l in enumerate(vo["lines"], 1):
        seg = load(Path(a.voice) / f"{i:02d}.wav"); s = int(l["t0"] * SR)
        if spans and s < spans[-1][1] + int(0.06 * SR): raise SystemExit(f"第 {i} 句与上一句重叠：{l['speak']}")
        if s + len(seg) > n: raise SystemExit(f"第 {i} 句超出片长 {(s + len(seg)) / SR:.2f}s：{l['speak']}")
        voice[s:s + len(seg)] += seg; spans.append((s, s + len(seg)))
        print(f"  {i} {l['t0']:5.2f}–{(s + len(seg)) / SR:5.2f}s  {l['speak']}")
    voice *= 0.89 / (np.abs(voice).max() + 1e-9)
    if a.no_voice: voice[:] = 0
    mix = voice.copy()
    if vo["music"]["enabled"]:
        bed = pad(dur) * 10 ** ((vo["music"]["gain_db"] + (12 if a.no_voice else 0)) / 20)   # 无解说时铺底抬高（最终统一做响度标准化）
        act = np.convolve((np.abs(voice) > 0.02).astype(np.float32), np.ones(int(0.25 * SR)) / int(0.25 * SR), "same")
        duck = 1 - 0.55 * np.clip(act * 4, 0, 1)                 # 人声处铺底压低约 7dB
        mix += (bed * duck).astype(np.float32)
    if vo["sfx"]["enabled"]:
        for tt in vo["sfx"]["taps"]:
            s = tap() * 0.16; i0 = int(tt * SR); mix[i0:i0 + len(s)] += s[:n - i0]
        s = land() * 0.3; i0 = int(vo["sfx"]["land"] * SR); mix[i0:i0 + len(s)] += s[:n - i0]
    mix *= 0.95 / max(1.0, np.abs(mix).max() / 0.95)
    st = np.stack([mix, mix], 1)
    with wave.open(str(out / "mix.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes())
    # ASS 字幕
    W, H = cfg["aspects"][a.aspect]["size"]
    fs = round(H * 0.048) if W >= H else round(W * 0.056); mv = round(H * (0.075 if W >= H else 0.13))
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
             f"Style: Sub,Lantinghei SC,{fs},&H00FFFFFF,&H00FFFFFF,&H64000000,&H8C000000,0,0,0,0,100,100,1,0,1,{max(2, fs // 18)},{max(1, fs // 28)},2,60,60,{mv},1",
             f"Style: Title,Lantinghei SC,{round(min(W, H) * 0.085)},&H00FFFFFF,&H00FFFFFF,&H80000000,&H00000000,1,0,0,0,100,100,2,0,1,0,{max(1, round(min(W, H) * 0.004))},5,40,40,0,1",
             f"Style: TSub,Lantinghei SC,{round(min(W, H) * 0.034)},&H00E6E6E6,&H00FFFFFF,&H80000000,&H00000000,0,0,0,0,100,100,1,0,1,0,1,5,40,40,0,1",
             "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    ET = cfg["end_text"]; AS = cfg["aspects"][a.aspect]
    if ET.get("enabled") and AS.get("text") == "post" and not a.no_text:   # 片尾文字（无品牌）：竖屏放在产品上方，方屏放在顶部
        ty = H * (0.2 if H > W else 0.085); sy = ty + min(W, H) * (0.085 * 0.5 + 0.034 * 1.3)
        e0, e1 = ass_time(ET["t0"]), ass_time(dur)
        lines.append(f"Dialogue: 1,{e0},{e1},Title,,0,0,0,,{{\\an5\\pos({W // 2},{round(ty)})\\fad(500,0)}}{ET['title']}")
        lines.append(f"Dialogue: 1,{e0},{e1},TSub,,0,0,0,,{{\\an5\\pos({W // 2},{round(sy)})\\fad(600,0)}}{ET['sub']}")
    for k, (l, (s, e)) in enumerate(zip(vo["lines"], spans)):
        if a.no_subs or a.no_text: break
        end = min(e / SR + 0.25, (spans[k + 1][0] / SR - 0.02) if k + 1 < len(spans) else dur)
        lines.append(f"Dialogue: 0,{ass_time(s / SR)},{ass_time(end)},Sub,,0,0,0,,{{\\fad(120,120)}}{l['sub']}")
    (out / f"subs_{a.aspect}.ass").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "layout.json").write_text(json.dumps([{"line": l["speak"], "start": s / SR, "end": e / SR} for l, (s, e) in zip(vo["lines"], spans)], ensure_ascii=False, indent=1))
    print("写入", out / "mix.wav", out / f"subs_{a.aspect}.ass")


if __name__ == "__main__":
    main()
