# 用法: bash run/final.sh <kind>   —— 1440×2560 60fps 分段渲染（每段一个 Blender 进程，崩溃可续），再放大合成 2160×3840 4K60
K=$1
B="$HOME/Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an/work/电商图片/Blender.app/Contents/MacOS/Blender"
PY=$HOME/Documents/Codex/抖音工作流/bin/clip-python
D=build/frames/${K}_final
for try in 1 2 3; do
  for t0 in 0 5 10 15 20 25 30 35 40 45 50 55; do
    t1=$((t0 + 5))
    echo "[$(date '+%H:%M:%S')] $K 段 ${t0}-${t1}s 第 $try 轮"
    "$B" -b --factory-startup --python blender/master.py -- --kind $K --quality final --size 1440x2560 --samples 16 --t0 $t0 --t1 $t1 2>&1 | grep -E "完成|Error|Traceback"
  done
  n=$(ls $D/f_*.png 2>/dev/null | wc -l | tr -d ' ')
  echo "已有 $n / 3600 帧"
  [ "$n" -ge 3600 ] && break
done
"$PY" tools/assemble.py $K final 2>&1 | tail -4
