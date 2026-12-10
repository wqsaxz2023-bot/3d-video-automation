$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Repo = Join-Path $Root "OpenMontage"
$Python = Join-Path $Repo ".venv-win\Scripts\python.exe"

if (-not (Test-Path $Python)) { throw "尚未安装 Windows 专用环境。请先运行 Windows-安装依赖.bat。" }
$env:KAVOTRA_VIDEO_HOME = $Root
Set-Location $Repo
Write-Host "正在打开 OpenMontage 本地制作看板..."
Write-Host "关闭此窗口会停止本次看板服务。"
& $Python -m backlot open
