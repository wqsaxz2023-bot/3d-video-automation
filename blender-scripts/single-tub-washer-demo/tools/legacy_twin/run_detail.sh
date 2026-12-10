#!/bin/bash
# 依次（一次只开一个 Blender，控制内存）生成细节 GLB
set -euo pipefail
cd "$(dirname "$0")/.."
B="$HOME/Documents/Codex/2026-10-05/referenced-chatgpt-conversation-this-is-an/work/电商图片/Blender.app/Contents/MacOS/Blender"
mkdir -p web/assets/detail build/detail_reports
for batch in ${@:-drum_upper drum_lower front_upper front_lower rear_shell}; do
  $HOME/Documents/Codex/抖音工作流/bin/clip-python -I -c "import json,sys; p=json.load(open('build/detail_src/plan.json')); json.dump(p['$batch']['parts'], open('build/detail_src/$batch.ratios.json','w'))"
  "$B" -b --factory-startup --python tools/blender_detail.py -- "build/detail_src/$batch.obj" "web/assets/detail/$batch.glb" "build/detail_src/$batch.ratios.json" "build/detail_reports/$batch.json" 2>&1 | grep -vE '^(Read|Blender quit|$)' | tail -15
done
ls -la web/assets/detail
