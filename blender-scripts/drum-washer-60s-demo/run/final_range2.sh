# 用法: bash run/final_range2.sh <kind> <起始秒> <结束秒> —— 只渲指定时间范围（5 秒一段），全部 3600 帧齐了就合成
K=$1; A=$2; Z=$3
B="$HOME/Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an/work/电商图片/Blender.app/Contents/MacOS/Blender"
PY=$HOME/Documents/Codex/抖音工作流/bin/clip-python
D=build/frames/${K}_final
for try in 1 2; do
  for t0 in $(seq $A 5 $((Z - 5))); do
    echo "[$(date '+%H:%M:%S')] $K 段 ${t0}-$((t0 + 5))s 第 $try 轮"
    "$B" -b --factory-startup --python blender/master2.py -- --kind $K --quality final --size 1440x2560 --samples 16 --t0 $t0 --t1 $((t0 + 5)) 2>&1 | grep -E "完成|Error|Traceback"
  done
done
n=$(ls $D/f_*.png 2>/dev/null | wc -l | tr -d ' '); echo "已有 $n / 3600 帧"
if [ "$n" -ge 3600 ] && [ ! -f build/assembling_$K ]; then touch build/assembling_$K; "$PY" tools/assemble.py $K final 2>&1 | tail -4; mv build/assembling_$K build/_old/ 2>/dev/null; fi
