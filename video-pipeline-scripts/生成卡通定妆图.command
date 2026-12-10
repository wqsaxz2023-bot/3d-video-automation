#!/bin/bash
# 双击运行：用火山方舟 Seedream 生成熊妈妈、团团定妆图和 3 张场景图（共 6 张，约 ¥3.6）
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/runtime/mac/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
cd "$ROOT"
"$PY" "$ROOT/OpenMontage/projects/tute-twin-cartoon-30s-20261108/tools/gen_character_sheets.py"
echo
read -r -p "按回车键关闭..." _
