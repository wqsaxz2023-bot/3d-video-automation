$ErrorActionPreference = "Continue"
Write-Host "川科特视频剪辑 - Windows 环境检查"
Write-Host ""

if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 --version } elseif (Get-Command python -ErrorAction SilentlyContinue) { & python --version } else { Write-Host "[缺少] Python 3.10+" }
if (Get-Command node -ErrorAction SilentlyContinue) { & node --version } else { Write-Host "[缺少] Node.js 18+（建议 22+）" }
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { & ffmpeg -version | Select-Object -First 1 } else { Write-Host "[缺少] FFmpeg" }

Write-Host ""
Write-Host "若有缺少项，请先安装，再运行 Windows-安装依赖.bat。"
