#!/bin/bash
# 渲染任务执行器 v2-1（Claude 写入）：依次执行 run/jobs/*.sh；建 run/KILL1 文件可中止当前任务；建 run/STOP1 文件则在当前任务后退出。
cd "$(dirname "$0")/.."
export PATH="$HOME/Documents/Codex/抖音工作流/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
set -m
echo "执行器v2-1 启动 $(date)" | tee -a logs/runner1.log
caffeinate -dimsu -w $$ &
while [ ! -f run/STOP1 ]; do
  j=$(ls run/jobs/*.sh 2>/dev/null | sort | head -1)
  if [ -z "$j" ]; then sleep 5; continue; fi
  nm=$(basename "$j" .sh); mv "$j" "run/done/$nm.sh"
  echo "[$(date '+%m-%d %H:%M:%S')] 开始 $nm" | tee -a logs/runner1.log
  bash "run/done/$nm.sh" > "logs/$nm.log" 2>&1 &
  pid=$!
  while kill -0 $pid 2>/dev/null; do
    if [ -f run/KILL1 ]; then rm -f run/KILL1; kill -TERM -- -$pid 2>/dev/null; sleep 2; kill -KILL -- -$pid 2>/dev/null; echo "[$(date '+%m-%d %H:%M:%S')] 中止 $nm" | tee -a logs/runner1.log; fi
    sleep 3
  done
  wait $pid; rc=$?
  echo "$rc" > "logs/$nm.exit"; echo "[$(date '+%m-%d %H:%M:%S')] 结束 $nm 退出码 $rc" | tee -a logs/runner1.log
done
rm -f run/STOP1; echo "执行器v2-1 退出 $(date)" | tee -a logs/runner1.log
