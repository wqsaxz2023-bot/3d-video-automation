#!/bin/bash
# 正式 4K 竖屏成片：Playwright 无头 Chromium 逐帧渲染（1080×1920 布局 × 设备像素比 2 = 2160×3840，9:16，无损 PNG 帧序列，可断点续渲）
#            → FFmpeg H.264 High@5.2，yuv420p，BT.709，30fps 整数帧
# 用法: tools/render_4k.sh [t0 t1]      （单筒无横竖版本）
set -euo pipefail
cd "$(dirname "$0")/.."
T0=${1:-0}; T1=${2:-50}
PY=$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python
FF=$HOME/Documents/Codex/抖音工作流/bin/ffmpeg
FP=$HOME/Documents/Codex/抖音工作流/bin/ffprobe
OUT=build/frames/final4k_portrait
NAME="单筒洗衣机_功能演示_竖屏4K"
mkdir -p "$OUT" renders
echo "[$(date +%T)] 逐帧渲染 $T0–$T1 s → $OUT"
$PY tools/capture.py frames --t0 "$T0" --t1 "$T1" --fps 30 --size 1080x1920 --scale 2 --outdir "$OUT"
N=$(ls "$OUT" | grep -c '^f_.*\.png$')
SZ=$($PY -c "from PIL import Image; import glob; f=sorted(glob.glob('$OUT/f_*.png'))[0]; print('%dx%d'%Image.open(f).size)")
echo "[$(date +%T)] 帧数 $N，尺寸 $SZ，开始编码"
[ "$SZ" = "2160x3840" ] || { echo "帧尺寸不是 2160x3840，停止"; exit 1; }
$FF -v error -y -framerate 30 -start_number "$(( T0 * 30 ))" -i "$OUT/f_%05d.png" \
  -vf "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p" \
  -c:v libx264 -preset slow -crf 16 -profile:v high -level 5.2 -x264-params "colorprim=bt709:transfer=bt709:colormatrix=bt709" \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv -movflags +faststart -r 30 "renders/$NAME.mp4"
$FP -v error -select_streams v:0 -count_frames -show_entries stream=codec_name,profile,level,width,height,r_frame_rate,nb_read_frames,pix_fmt,color_space,color_transfer,color_primaries:format=duration,size,bit_rate -of json "renders/$NAME.mp4" > "renders/$NAME.probe.json"
$FF -v error -i "renders/$NAME.mp4" -f null - && echo "完整解码 OK"
cat "renders/$NAME.probe.json"
echo "[$(date +%T)] 完成 renders/$NAME.mp4"
