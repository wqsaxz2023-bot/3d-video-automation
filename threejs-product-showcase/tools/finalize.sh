#!/bin/sh
# 三款 v3 全部通过后执行：清理本工程自己被取代的缓存/旧版 MP4（逐条记日志）、从成片帧重出无声动作样片、刷新资产清单。
# 只动本工程 cache/ 与 output/ 里由本工程生成、已被新版本取代的文件；不碰任何旧工程或用户素材。
set -eu
cd "$(dirname "$0")/.."
PY="$HOME/Documents/Codex/抖音工作流/bin/python"; V=v3; LOG=logs/cache_cleanup.log
for K in A B C; do
  case "$K" in A) N=A_07kg;; B) N=B_09kg;; C) N=C_twin;; esac
  test -f "output/preview/$N/${N}_preview_1080x1920_30fps_45s_${V}.mp4" || { echo "缺 $N $V 成片，停止清理"; exit 1; }
  "$PY" -c "import json,sys; d=json.load(open('output/preview/$N/${N}_preview_1080x1920_30fps_45s_${V}.mp4.probe.json')); sys.exit(0 if d['ok'] else 1)" || { echo "$N $V 回读未通过，停止清理"; exit 1; }
done
for d in cache/frames/*_1080_v1 cache/frames/*_1080_v2 cache/frames/*_540_sample; do
  [ -d "$d" ] && { n=$(ls "$d" | wc -l | tr -d ' '); rm -rf "$d"; echo "$(date '+%F %T') 删除被取代的帧缓存 $d（$n 个文件；对应版本已由 $V 取代）" >> "$LOG"; }
done
for f in output/preview/*/*_v1.mp4 output/preview/*/*_v1.mp4.probe.json output/preview/*/*_v2.mp4 output/preview/*/*_v2.mp4.probe.json output/preview/*/samples/*_540p_silent.mp4; do
  [ -f "$f" ] && { rm -f "$f"; echo "$(date '+%F %T') 删除被取代的输出 $f" >> "$LOG"; }
done
s() { "$PY" tools/encode.py sample --frames "cache/frames/$1_1080_${V}" --start "$2" --count "$3" --out "$4" | tail -1; }
s A 210 150 output/preview/A_07kg/samples/A_A3_lid_open_close_1080p_silent.mp4
s A 360 180 output/preview/A_07kg/samples/A_A4_basket_rotation_1080p_silent.mp4
s A 690 150 output/preview/A_07kg/samples/A_A6_lid_dryer_1080p_silent.mp4
s B 90 150 output/preview/B_09kg/samples/B_B2_panel_DS05_1080p_silent.mp4
s B 240 150 output/preview/B_09kg/samples/B_B3_door_open_close_1080p_silent.mp4
s B 540 300 output/preview/B_09kg/samples/B_B5B6_garments_wash_drain_spin_1080p_silent.mp4
s C 90 150 output/preview/C_twin/samples/C_C2_upper_door_1080p_silent.mp4
s C 390 450 output/preview/C_twin/samples/C_C4C5C6_upper_wash_stop_lower_spin_1080p_silent.mp4
s C 1020 330 output/preview/C_twin/samples/C_C9_colors_vertical_horizontal_1080p_silent.mp4
"$PY" tools/asset_manifest.py
du -sh cache/frames/* output/preview/*
echo FINALIZED
