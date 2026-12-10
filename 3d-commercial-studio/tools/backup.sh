#!/bin/bash
# 备份工程数据（工程、版本、产品资料库、文档）；不含 cache/ 与 node_modules/
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="$HOME/Documents/川科特Studio备份"
mkdir -p "$DEST"
F="$DEST/studio_$(date +%Y%m%d_%H%M%S).tgz"
tar -czf "$F" data library docs src server tools package.json package-lock.json README.md
echo "已备份：$F"
