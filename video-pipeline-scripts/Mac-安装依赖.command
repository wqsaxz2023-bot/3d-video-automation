#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
PYTHON_BIN=""

if [ -d "$ROOT/runtime/mac/bin" ]; then
  export PATH="$ROOT/runtime/mac/bin:$PATH"
fi
if [ -d "$REPO/.venv-mac/bin" ]; then
  export PATH="$REPO/.venv-mac/bin:$PATH"
fi

if [ -x "$ROOT/runtime/mac/bin/python3" ]; then
  PYTHON_BIN="$ROOT/runtime/mac/bin/python3"
fi

if [ -z "$PYTHON_BIN" ]; then
  for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
fi

if [ -z "$PYTHON_BIN" ]; then
  echo "未找到 Python 3.10+。请先安装后重试。"
  echo "Homebrew 用户可执行：brew install python"
  read -r -p "按回车键关闭..." _
  exit 1
fi

if ! command -v node >/dev/null 2>&1; then
  echo "未找到 Node.js 18+（建议安装 22+）。"
  read -r -p "按回车键关闭..." _
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "未找到 FFmpeg。Homebrew 用户可执行：brew install ffmpeg"
  read -r -p "按回车键关闭..." _
  exit 1
fi

cd "$REPO"
echo "正在创建 Mac 专用环境：.venv-mac"
"$PYTHON_BIN" -m venv .venv-mac
PY="$REPO/.venv-mac/bin/python"
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r requirements.txt
"$PY" -m pip install piper-tts || echo "Piper TTS 安装失败，可稍后重试；其余功能可继续使用。"

echo "正在安装 Remotion 依赖..."
(cd remotion-composer && npm install)
npx --yes hyperframes --version >/dev/null 2>&1 || echo "HyperFrames 预热失败，可稍后联网重试。"

[ -f .env ] || cp .env.example .env
mkdir -p projects music_library

echo ""
echo "安装完成。环境位置：OpenMontage/.venv-mac"
echo "接下来双击 Mac-启动工作区.command。"
read -r -p "按回车键关闭..." _
