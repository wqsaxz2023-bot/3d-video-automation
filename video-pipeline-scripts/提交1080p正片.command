#!/bin/bash
# 双击运行：Seedance 2.5 生成 AI-A（8 秒）和 AI-B（6 秒）1080p 正片，预估约 ¥52.4，预算上限 ¥120
ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
export PATH="$ROOT/runtime/mac/bin:$REPO/.venv-mac/bin:$PATH"
PY="$REPO/.venv-mac/bin/python"
[ -x "$PY" ] || PY="$ROOT/runtime/mac/bin/python3"
cd "$REPO"
SEEDANCE_RES=1080p SEEDANCE_TAG=final1 "$PY" "$REPO/projects/tute-twin-cartoon-30s-20261108/tools/submit_samples_480p.py"
echo
read -r -p "按回车键关闭..." _
