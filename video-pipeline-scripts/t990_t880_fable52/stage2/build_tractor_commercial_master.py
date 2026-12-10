#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_tractor_commercial_master.py
==================================
封装 900 帧 PNG + 原创 WAV + ASS 字幕为：
1) tractor_t990_t880_1080x1920.mp4 (H.264 High@4.2 CRF 16, -14 LUFS)
2) tractor_t990_t880_prores422hq.mov (ProRes 422 HQ 母版)
并执行脱敏违禁词扫描与 ffprobe 核验。
"""

import argparse
import json
import os
import re
import subprocess
import sys

FORBIDDEN = [
    "hello baby", "hellobaby", "xlbb", "川科特", "天籁", "江苏", "浙江", "广东",
    "义乌", "宁波", "厂", "示意", "预览", "生成", "修改", "审核", "demo", "test", "wip",
]


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, capture_output=True)


def check_sanitized(ass_path):
    txt = open(ass_path, encoding="utf-8").read().lower()
    for w in FORBIDDEN:
        if w in txt:
            raise RuntimeError(f"Forbidden word '{w}' found in {ass_path}")
    print("[Sanitize] ASS captions passed clean check.", flush=True)


def measure_loudness(wav_path):
    p = subprocess.run(
        [
            "ffmpeg", "-y", "-i", wav_path,
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json",
            "-f", "null", "-",
        ],
        text=True, capture_output=True, check=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
    if not m:
        raise RuntimeError("loudnorm measure failed")
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--audio-wav", required=True)
    ap.add_argument("--ass", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--skip-prores", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    check_sanitized(args.ass)

    pngs = sorted(f for f in os.listdir(args.frames_dir) if re.match(r"frame_\d{4}\.png$", f))
    if len(pngs) < 900:
        raise RuntimeError(f"Expected 900 frames, found {len(pngs)} in {args.frames_dir}")

    ln = measure_loudness(args.audio_wav)
    norm_wav = os.path.join(args.outdir, "tractor_audio_norm_14lufs.wav")
    af = (
        f"loudnorm=I=-14:TP=-1.5:LRA=7:measured_I={ln['input_i']}:measured_TP={ln['input_tp']}:"
        f"measured_LRA={ln['input_lra']}:measured_thresh={ln['input_thresh']}:offset={ln['target_offset']}:linear=true"
    )
    run(["ffmpeg", "-y", "-i", args.audio_wav, "-af", af, "-ar", "48000", "-c:a", "pcm_s24le", norm_wav])

    mp4_out = os.path.join(args.outdir, "tractor_t990_t880_1080x1920.mp4")
    ass_escaped = args.ass.replace("\\", "/").replace(":", "\\:")
    vf = f"scale=1080:1920:flags=lanczos,ass='{ass_escaped}',format=yuv420p"
    run([
        "ffmpeg", "-y",
        "-framerate", "30", "-i", os.path.join(args.frames_dir, "frame_%04d.png"),
        "-i", norm_wav,
        "-vf", vf,
        "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.2", "-crf", "16", "-preset", "slow",
        "-c:a", "aac", "-b:a", "256k",
        "-movflags", "+faststart", "-shortest",
        mp4_out,
    ])

    if not args.skip_prores:
        mov_out = os.path.join(args.outdir, "tractor_t990_t880_prores422hq.mov")
        run([
            "ffmpeg", "-y",
            "-framerate", "30", "-i", os.path.join(args.frames_dir, "frame_%04d.png"),
            "-i", norm_wav,
            "-vf", f"scale=1080:1920:flags=lanczos,ass='{ass_escaped}',format=yuv422p10le",
            "-c:v", "prores_ks", "-profile:v", "3",
            "-c:a", "pcm_s24le", "-shortest",
            mov_out,
        ])

    probe = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", mp4_out])
    info = json.loads(probe.stdout)
    print(f"[Master] MP4 verified: duration={info['format'].get('duration')}s streams={len(info['streams'])}", flush=True)


if __name__ == "__main__":
    main()
