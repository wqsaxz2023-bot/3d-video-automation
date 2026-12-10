#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
upscale_twin_4k60.py
====================
基于无字幕 ProRes 422 HQ 母版与 -14 LUFS 音轨，输出 4K 60fps (2160x3840 @ 60fps) 交付成片：
1. Lanczos 2160x3840 升采样 + 轻度锐化
2. 60fps 帧率插值（scene=8.2 切镜保护，避免字幕与圆形UI重影）
3. 4K 原生精度 ASS 字幕烧录（Noto Sans CJK）
4. H.264 High@5.1 CRF 16 bt709 + AAC 320k 封装与 ffprobe 核验
"""

import argparse
import os
import subprocess


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prores", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--captions", required=True)
    ap.add_argument("--fonts-dir", default="/usr/share/fonts/opentype/noto")
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)

    # 先拷贝到 /tmp 本地 SSD 加速读取与编码，完成后再写回 Drive
    local_out = "/tmp/twin_warp_weft_2160x3840_60fps.mp4"
    vf = (
        "scale=2160:3840:flags=lanczos+accurate_rnd+full_chroma_inp,"
        "unsharp=5:5:0.30:5:5:0.0,"
        "framerate=fps=60:interp_start=0:interp_end=255:scene=8.2,"
        f"subtitles={args.captions}:fontsdir={args.fonts_dir},"
        "format=yuv420p"
    )
    run([
        "ffmpeg", "-y", "-hide_banner",
        "-i", args.prores,
        "-i", args.audio,
        "-vf", vf,
        "-c:v", "libx264", "-profile:v", "high", "-level", "5.1",
        "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
        "-movflags", "+faststart", "-shortest", local_out,
    ])

    run(["cp", "-f", local_out, args.output])
    run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=filename,duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
        "-of", "json", args.output,
    ])
    print("4K60 封装完成:", args.output, flush=True)


if __name__ == "__main__":
    main()
