#!/bin/bash
# 浏览器逐帧无损 PNG → FFmpeg H.264 MP4（BT.709，yuv420p，30fps 整数帧）
# 用法: tools/export_mp4.sh <名称> <宽x高> [起始秒] [结束秒] [crf]
#   轻量测试: tools/export_mp4.sh light_540p 960x540
#   1080p 测试: tools/export_mp4.sh test_1080p 1920x1080
# 4K 需用户审核预览后再执行（--scale 2 渲染 3840x2160），本脚本默认不做。
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=$1; SIZE=$2; T0=${3:-0}; T1=${4:-50}; CRF=${5:-18}; EXTRA=${6:-}   # EXTRA 例："&variant=horizontal"
PY=$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python
FF=$HOME/Documents/Codex/抖音工作流/bin/ffmpeg
FP=$HOME/Documents/Codex/抖音工作流/bin/ffprobe
OUT=build/frames/$NAME
mkdir -p "$OUT" renders
$PY tools/capture.py frames --t0 "$T0" --t1 "$T1" --fps 30 --size "$SIZE" --outdir "$OUT" --extra "$EXTRA"
START=$(ls "$OUT" | head -1 | sed -E 's/f_0*([0-9]+)\.png/\1/'); START=${START:-0}
$FF -v error -y -framerate 30 -start_number "$START" -i "$OUT/f_%05d.png" \
  -vf "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p" \
  -c:v libx264 -preset slow -crf "$CRF" -profile:v high -x264-params "colorprim=bt709:transfer=bt709:colormatrix=bt709" \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -movflags +faststart -r 30 "renders/$NAME.mp4"
$FP -v error -select_streams v:0 -count_frames -show_entries stream=width,height,r_frame_rate,nb_read_frames,pix_fmt,color_space,color_transfer,color_primaries:format=duration,size -of json "renders/$NAME.mp4" > "renders/$NAME.probe.json"
cat "renders/$NAME.probe.json"
