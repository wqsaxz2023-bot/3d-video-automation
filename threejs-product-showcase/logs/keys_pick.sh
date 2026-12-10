#!/bin/sh
# 局部复查：sh logs/keys_pick.sh A "110,715,765,915" 
cd "$(dirname "$0")/.." && "$HOME/Documents/Codex/抖音工作流/bin/python" tools/capture.py keys --product "$1" --size "${3:-540x960}" --frames "$2" --outdir logs/pick --prefix "pick_$1" | tail -1
