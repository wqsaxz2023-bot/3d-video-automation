#!/bin/bash
# 渲染任务执行器2（Claude 写入）。双击启动后常驻：依次执行 run/jobs2/*.sh，日志在 logs/。
# 停止：关闭此终端窗口，或在 run/ 下建一个名为 STOP 的文件。
cd "$(dirname "$0")/.."
export PATH="$HOME/Documents/Codex/抖音工作流/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
echo "执行器2启动 $(date)" | tee -a logs/runner2.log
caffeinate -dimsu -w $$ &
while [ ! -f run/STOP ]; do
  j=$(ls run/jobs2/*.sh 2>/dev/null | sort | head -1)
  if [ -n "$j" ]; then
    n=$(basename "$j" .sh); mv "$j" "run/done/$n.sh"
    echo "[$(date '+%m-%d %H:%M:%S')] 开始 $n" | tee -a logs/runner2.log
    bash "run/done/$n.sh" > "logs/$n.log" 2>&1; rc=$?
    echo "$rc" > "logs/$n.exit"
    echo "[$(date '+%m-%d %H:%M:%S')] 结束 $n 退出码 $rc" | tee -a logs/runner2.log
  else sleep 5; fi
done
echo "执行器2停止 $(date)" | tee -a logs/runner2.log
