#!/bin/bash
# 双击运行：F1–F4 首帧生视频 480p 样片（约 ¥11.9）
ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
export PATH="$ROOT/runtime/mac/bin:$REPO/.venv-mac/bin:$PATH"
PY="$REPO/.venv-mac/bin/python"
cd "$REPO"
SEEDANCE_RES=480p SEEDANCE_TAG=i2v_v1 SEG_ONLY=F1,F2,F3,F4 "$PY" "$REPO/projects/tute-twin-cartoon-30s-20261108/tools/submit_i2v.py"
echo
read -r -p "按回车键关闭..." _
