#!/bin/bash
set -u

ROOT="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$ROOT/runtime/mac/bin" ]; then
  export PATH="$ROOT/runtime/mac/bin:$PATH"
fi
if [ -d "$ROOT/OpenMontage/.venv-mac/bin" ]; then
  export PATH="$ROOT/OpenMontage/.venv-mac/bin:$PATH"
fi

echo "川科特视频剪辑 - Mac 环境检查"
echo ""

python3 --version 2>/dev/null || echo "[缺少] Python 3.10+"
node --version 2>/dev/null || echo "[缺少] Node.js 18+（建议 22+）"
ffmpeg -version 2>/dev/null | head -n 1 || echo "[缺少] FFmpeg"
if command -v piper >/dev/null 2>&1 && [ -f "$ROOT/runtime/voices/piper/zh_CN-huayan-medium.onnx" ]; then
  echo "Piper 中文离线配音：已安装"
else
  echo "[缺少] Piper 中文离线配音"
fi

echo ""
echo "若有缺少项，请先安装，再运行 Mac-安装依赖.command。"
read -r -p "按回车键关闭..." _
