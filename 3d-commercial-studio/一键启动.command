#!/bin/bash
# 川科特 3D Commercial Studio 一键启动：启动本地服务并打开浏览器
cd "$(dirname "$0")"
if [ ! -d node_modules ]; then echo "首次运行，安装依赖…"; npm install || exit 1; fi
if lsof -ti tcp:5273 >/dev/null 2>&1; then echo "服务已在运行"; else (npm run dev > data/server.log 2>&1 &); fi
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:5273/api/bootstrap && break; sleep 1; done
open http://127.0.0.1:5273/
echo "已打开 http://127.0.0.1:5273/（关闭此窗口不影响服务；停止服务：pkill -f 'tsx server/index.ts'）"
