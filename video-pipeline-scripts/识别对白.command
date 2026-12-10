#!/bin/bash
# 双击运行：本地离线识别正片对白（faster-whisper），结果写到项目 analysis/asr/
ROOT="$(cd "$(dirname "$0")" && pwd)"
export PATH="$ROOT/runtime/mac/bin:$PATH"
PY="$ROOT/OpenMontage/.venv-mac/bin/python"
"$PY" "$ROOT/OpenMontage/projects/tute-twin-cartoon-30s-20261108/tools/asr_check.py" "$@"
echo
read -r -p "按回车键关闭..." _
