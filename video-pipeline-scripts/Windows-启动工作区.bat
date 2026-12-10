@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Windows-启动工作区.ps1"
if errorlevel 1 echo 启动失败，请先运行 Windows-检查环境.bat 和 Windows-安装依赖.bat。
pause
