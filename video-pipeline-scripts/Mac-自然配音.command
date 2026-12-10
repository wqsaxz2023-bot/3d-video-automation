#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/runtime/tts-mac/bin/python"
if [ ! -x "$PY" ]; then
  echo "自然配音环境尚未安装。"
  read -r -p "按回车关闭..." _
  exit 1
fi
export HF_HOME="$ROOT/runtime/huggingface"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
echo "先修改工作区中的 配音文案.txt；本次将生成你选定的 C 清晰解说女声。"
echo "生成时请暂时关闭大型软件，8GB内存电脑需要等待。"
if "$PY" "$ROOT/启动与安装/自然配音.py"; then
  open "$ROOT/审核区/配音试听"
else
  echo "本次生成未完成，请保留错误提示以便检查。"
fi
read -r -p "按回车关闭..." _
