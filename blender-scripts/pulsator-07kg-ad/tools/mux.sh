#!/bin/bash
# 画面 + 配音混音 + 字幕 → 成片。用法: tools/mux.sh <视频.mp4> <audio目录> <画幅 16x9|1x1|9x16> <输出.mp4> [crf]
set -euo pipefail
cd "$(dirname "$0")/.."
FF=$HOME/Documents/Codex/抖音工作流/bin/ffmpeg
"$FF" -y -loglevel error -i "$1" -i "$2/mix.wav" \
  -vf "ass=$2/subs_$3.ass:fontsdir=assets/fonts" \
  -af "loudnorm=I=-16:TP=-1.5:LRA=9" -ar 48000 \
  -c:v libx264 -preset slow -crf "${5:-18}" -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -c:a aac -b:a 192k -shortest -movflags +faststart "$4"
$HOME/Documents/Codex/抖音工作流/bin/ffprobe -v error -show_entries stream=codec_type,width,height,sample_rate:format=duration -of compact "$4"
