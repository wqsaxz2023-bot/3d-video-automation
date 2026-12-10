#!/bin/bash
# 双击运行：产品段 F1–F4 首帧生视频 1080p 正片，预估约 ¥63.6，预算上限 ¥180
ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
export PATH="$ROOT/runtime/mac/bin:$REPO/.venv-mac/bin:$PATH"
PY="$REPO/.venv-mac/bin/python"
cd "$REPO"
SEEDANCE_RES=1080p SEEDANCE_TAG=i2v_final1 SEG_ONLY=F1,F2,F3,F4 "$PY" "$REPO/projects/tute-twin-cartoon-30s-20261108/tools/submit_i2v.py"
echo
read -r -p "按回车键关闭..." _
