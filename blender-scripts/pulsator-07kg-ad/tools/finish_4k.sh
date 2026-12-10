#!/bin/bash
# 4K 60 帧成片：9:16 帧序列（2160×3840）→ 9:16 成片；居中裁 2160×2160 → 1:1 成片。均叠加 C 女声配音、字幕与片尾文字（无品牌）。
# 默认只带背景音乐（用户 2026-10-16：以后不做解说版）。用法: tools/finish_4k.sh [帧目录] [audio目录] [文件名后缀]   例：tools/finish_4k.sh "" build/audio_final_novo _无解说无字幕
set -euo pipefail
cd "$(dirname "$0")/.."
FR="${1:-build/frames/07kg_graphite_9x16_final_60fps}"; AU="${2:-build/audio_final_novo}"; SUF="${3:-}"
FF=$HOME/Documents/Codex/抖音工作流/bin/ffmpeg; FP=$HOME/Documents/Codex/抖音工作流/bin/ffprobe
OUT=renders/final; mkdir -p "$OUT"
N=$(ls "$FR"/f_*.png | wc -l | tr -d ' '); [ "$N" -eq 900 ] || { echo "帧数 $N ≠ 900"; exit 1; }
enc() {  # $1 视频滤镜  $2 输出
  "$FF" -y -loglevel error -framerate 60 -i "$FR/f_%04d.png" -i "$AU/mix.wav" -vf "$1" \
    -af "loudnorm=I=-16:TP=-1.5:LRA=9" -ar 48000 \
    -c:v libx264 -preset medium -crf 16 -profile:v high -level:v 5.2 -pix_fmt yuv420p \
    -color_primaries bt709 -color_trc bt709 -colorspace bt709 -x264-params "colorprim=bt709:transfer=bt709:colormatrix=bt709" \
    -c:a aac -b:a 256k -shortest -movflags +faststart "$2"
  "$FP" -v error -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames:format=duration,size,bit_rate -of compact "$2"
}
enc "ass=$AU/subs_9x16.ass:fontsdir=assets/fonts" "$OUT/0.7kg波轮洗衣机_15秒广告_9x16_4K60${SUF}.mp4"
enc "crop=2160:2160:0:840,ass=$AU/subs_1x1.ass:fontsdir=assets/fonts" "$OUT/0.7kg波轮洗衣机_15秒广告_1x1_4K60${SUF}.mp4"
echo "完成 $(date)"
