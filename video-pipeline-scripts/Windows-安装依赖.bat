@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Windows-安装依赖.ps1"
if errorlevel 1 echo 安装未完成，请查看上方错误信息。
pause
