#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_twin_commercial_master.py
===============================
《经纬 · WARP & WEFT》后期封装脚本：
1. 合成 45.0s 原创配乐与帧级拟音 (synth_twin_warp_weft_audio.py)
2. 两遍法 FFmpeg loudnorm 响度归一至 -14.0 LUFS / <= -1.0 dBTP
3. 将 PNG 序列封装为 ProRes 422 HQ 中间母版 + H.264 High@4.2 CRF 16 交付成片（烧录 Noto Sans CJK ASS 字幕）
4. ffprobe 核验视频/音频流时长、分辨率、编码与可播放性
"""

import argparse
import json
import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--captions", default=os.path.join(SCRIPT_DIR, "twin_captions.ass"))
    ap.add_argument("--fonts-dir", default="/usr/share/fonts/opentype/noto")
    ap.add_argument("--fps", type=int, default=30)
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    raw_wav = os.path.join(args.outdir, "twin_mix_master.wav")
    norm_wav = os.path.join(args.outdir, "twin_mix_-14LUFS.wav")
    prores_mov = os.path.join(args.outdir, "twin_warp_weft_prores.mov")
    final_mp4 = os.path.join(args.outdir, "twin_warp_weft_1080x1920.mp4")

    # 1) 合成原创配乐与拟音
    sys.path.insert(0, SCRIPT_DIR)
    import synth_twin_warp_weft_audio as audio
    audio.build_audio(raw_wav)

    # 2) 两遍法 loudnorm 至 -14 LUFS
    p1 = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-i", raw_wav,
         "-af", "loudnorm=I=-14:TP=-1.0:LRA=8:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    m = re.search(r'\{\s*"input_i"[\s\S]*?\}', p1.stderr + "\n" + p1.stdout)
    if m:
        d = json.loads(m.group(0))
        print(f"Loudness measured: {d['input_i']} LUFS, TP: {d['input_tp']} dBTP", flush=True)
        af_norm = (
            f"loudnorm=I=-14:TP=-1.0:LRA=8:"
            f"measured_I={d['input_i']}:measured_TP={d['input_tp']}:"
            f"measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:"
            f"offset={d['target_offset']}:linear=true"
        )
    else:
        print("loudnorm JSON 未匹配，回退单遍 loudnorm=I=-14:TP=-1.0:LRA=8", flush=True)
        af_norm = "loudnorm=I=-14:TP=-1.0:LRA=8"
    run(["ffmpeg", "-y", "-hide_banner", "-i", raw_wav, "-af", af_norm,
         "-ar", "48000", "-c:a", "pcm_s24le", norm_wav])

    # 3) PNG 序列 -> ProRes 422 HQ 中间片
    pattern = os.path.join(args.frames_dir, "twin_%04d.png")
    run(["ffmpeg", "-y", "-hide_banner", "-framerate", str(args.fps), "-i", pattern,
         "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", prores_mov])

    # 4) 混流 + ASS 字幕烧录 -> H.264 1080x1920 交付 MP4
    vf = f"subtitles={args.captions}:fontsdir={args.fonts_dir},format=yuv420p"
    run(["ffmpeg", "-y", "-hide_banner", "-i", prores_mov, "-i", norm_wav,
         "-vf", vf,
         "-c:v", "libx264", "-profile:v", "high", "-level", "4.2", "-preset", "slow", "-crf", "16",
         "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
         "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
         "-movflags", "+faststart", "-shortest", final_mp4])

    # 5) ffprobe 核验
    run(["ffprobe", "-v", "error", "-show_entries",
         "format=filename,duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
         "-of", "json", final_mp4])
    print("封装完成:", final_mp4, flush=True)


if __name__ == "__main__":
    main()
