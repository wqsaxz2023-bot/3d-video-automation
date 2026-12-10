#!/bin/bash
# 帧序列 → H.264 MP4（BT.709，yuv420p，faststart）。用法: tools/encode.sh <帧目录> <输出.mp4> [crf=16]
set -euo pipefail
FF=$HOME/Documents/Codex/抖音工作流/bin/ffmpeg
"$FF" -y -loglevel error -framerate 30 -i "$1/f_%04d.png" -c:v libx264 -preset slow -crf "${3:-16}" -pix_fmt yuv420p \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 -x264-params "colorprim=bt709:transfer=bt709:colormatrix=bt709" -movflags +faststart "$2"
$HOME/Documents/Codex/抖音工作流/bin/ffprobe -v error -show_entries stream=width,height,nb_frames,codec_name:format=duration,size -of compact "$2"
