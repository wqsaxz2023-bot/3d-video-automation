#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
PY="$REPO/.venv-mac/bin/python"

if [ -d "$ROOT/runtime/mac/bin" ]; then
  export PATH="$ROOT/runtime/mac/bin:$PATH"
fi
if [ -d "$REPO/.venv-mac/bin" ]; then
  export PATH="$REPO/.venv-mac/bin:$PATH"
fi

if [ ! -x "$PY" ]; then
  echo "尚未安装 Mac 专用环境。请先运行 Mac-安装依赖.command。"
  read -r -p "按回车键关闭..." _
  exit 1
fi

export KAVOTRA_VIDEO_HOME="$ROOT"
cd "$REPO"
echo "正在打开 OpenMontage 本地制作看板..."
echo "关闭此窗口会停止本次看板服务。"
"$PY" -m backlot open
