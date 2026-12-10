#!/bin/bash
# 双击运行：重做 02 团团（奶油白）、03 母子同框和 04-06 白天场景（共 5 张，约 ¥3.0），存到 v2 文件夹
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/runtime/mac/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
cd "$ROOT"
SHEET_VERSION=v2 SHEET_ONLY=02,03,04,05,06 "$PY" "$ROOT/OpenMontage/projects/tute-twin-cartoon-30s-20261108/tools/gen_character_sheets.py"
echo
read -r -p "按回车键关闭..." _
