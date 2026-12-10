$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Repo = Join-Path $Root "OpenMontage"

$PythonLauncher = $null
$PythonArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonLauncher = "py"
    $PythonArgs = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonLauncher = "python"
} else {
    throw "未找到 Python 3.10+。请从 python.org 安装，并勾选 Add Python to PATH。"
}

& $PythonLauncher @PythonArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if ($LASTEXITCODE -ne 0) { throw "Python 版本低于 3.10，请升级后重试。" }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "未找到 Node.js 18+，建议安装 Node.js 22+。" }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw "未找到 FFmpeg，请安装并加入 PATH。" }

Set-Location $Repo
Write-Host "正在创建 Windows 专用环境：.venv-win"
& $PythonLauncher @PythonArgs -m venv .venv-win
$Python = Join-Path $Repo ".venv-win\Scripts\python.exe"
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt
try { & $Python -m pip install piper-tts } catch { Write-Warning "Piper TTS 安装失败，可稍后重试；其余功能可继续使用。" }

Write-Host "正在安装 Remotion 依赖..."
Push-Location (Join-Path $Repo "remotion-composer")
try { & npm install } catch { & npx --yes npm install }
Pop-Location
try { & npx --yes hyperframes --version | Out-Null } catch { Write-Warning "HyperFrames 预热失败，可稍后联网重试。" }

if (-not (Test-Path (Join-Path $Repo ".env"))) { Copy-Item (Join-Path $Repo ".env.example") (Join-Path $Repo ".env") }
New-Item -ItemType Directory -Force -Path (Join-Path $Repo "projects"), (Join-Path $Repo "music_library") | Out-Null

Write-Host ""
Write-Host "安装完成。环境位置：OpenMontage\.venv-win"
Write-Host "接下来双击 Windows-启动工作区.bat。"
