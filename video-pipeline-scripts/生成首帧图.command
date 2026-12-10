#!/bin/bash
# 双击运行：生成产品段首帧静图（Seedream，约 ¥0.6/张）。可加参数只重做部分，例如：FRAME_ONLY=F2,F4
ROOT="$(cd "$(dirname "$0")" && pwd)"
REPO="$ROOT/OpenMontage"
export PATH="$ROOT/runtime/mac/bin:$PATH"
PY="$REPO/.venv-mac/bin/python"
cd "$REPO"
FRAME_VERSION="${FRAME_VERSION:-v1}" "$PY" "$REPO/projects/tute-twin-cartoon-30s-20261108/tools/gen_first_frames.py"
echo
read -r -p "按回车键关闭..." _
