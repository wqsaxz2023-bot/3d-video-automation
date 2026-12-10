#!/bin/bash
# 双击运行：重画收尾首帧 F4（修正机身厚度，约 ¥0.6）
ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
export PATH="$ROOT/runtime/mac/bin:$PATH"
PY="$REPO/.venv-mac/bin/python"
cd "$REPO"
FRAME_VERSION=v3 FRAME_ONLY=F4 "$PY" "$REPO/projects/tute-twin-cartoon-30s-20261108/tools/gen_first_frames.py"
echo
read -r -p "按回车键关闭..." _
