#!/bin/sh
# 一款的完整流程（串行，一次只开一个浏览器）：produce.sh <A|B|C> [render|finish|all]
#   render : 1350 帧 1080×1920 PNG（断点可续；源码/时间轴/资产变了会拒绝复用旧帧目录）
#   finish : 封装带声 MP4 → 回读/完整解码 → 字幕矩形 → 任意帧确定性（1080）→ QA 报告/接触表/关键帧
set -eu
cd "$(dirname "$0")/.."
K="$1"; STEP="${2:-all}"; VER="${VER:-v1}"
PY="$HOME/Documents/Codex/抖音工作流/bin/python"
case "$K" in A) NAME=A_07kg; VF="0,89,90,209,210,264,359,360,458,600,765,1244,1245,1349";;
             B) NAME=B_09kg; VF="0,89,90,165,209,210,298,359,360,414,600,718,758,915,1244,1245,1349";;
             C) NAME=C_twin; VF="0,89,90,148,209,210,298,359,360,408,520,640,700,899,900,1019,1020,1079,1080,1139,1140,1244,1245,1349";;
             *) echo "未知产品 $K"; exit 1;; esac
FR="cache/frames/${K}_1080_${VER}"
OUT="output/preview/${NAME}/${NAME}_preview_1080x1920_30fps_45s_${VER}.mp4"
if [ "$STEP" = render ] || [ "$STEP" = all ]; then
  "$PY" tools/capture.py frames --product "$K" --size 1080x1920 --ss 2 --range 0:1350 --outdir "$FR"
fi
if [ "$STEP" = finish ] || [ "$STEP" = all ]; then
  "$PY" tools/make_audio.py "$K"
  "$PY" tools/encode.py final --frames "$FR" --audio "audio/${K}_master_45s.wav" --out "$OUT" --force
  "$PY" tools/capture.py textinfo --product "$K" --size 1080x1920 --out "logs/textinfo_${K}.json"
  "$PY" tools/capture.py verify --product "$K" --size 1080x1920 --ss 2 --frames "$VF" --out "logs/verify_${K}_1080.json" || echo "VERIFY_NOT_PASSED $K（结果已写入 logs/verify_${K}_1080.json，QA 会如实记录）"
  "$PY" tools/qa.py "$K" --frames "$FR" --mp4 "$OUT" --textinfo "logs/textinfo_${K}.json" --verify "logs/verify_${K}_1080.json"
fi
echo "DONE $K $STEP"
