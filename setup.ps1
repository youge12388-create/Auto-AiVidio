# Auto-AiVidio Windows 一键环境初始化脚本
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

# 中文 Windows 默认 GBK：统一 UTF-8，避免子进程文本解码导致测试与组件检索误报
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

Write-Host "[1/4] 检查 Python 环境..." -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    throw "未找到 Python 3.10+，请先安装 Python 并勾选 Add to PATH。"
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[2/4] 创建虚拟环境 .venv ..." -ForegroundColor Cyan
    python -m venv .venv
} else {
    Write-Host "[2/4] 复用已有虚拟环境 .venv" -ForegroundColor Green
}

Write-Host "[3/4] 安装 Python 依赖与 Playwright Chromium..." -ForegroundColor Cyan
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\pip.exe" install -r requirements.txt
& ".venv\Scripts\python.exe" -m playwright install chromium

Write-Host "[4/4] 检查 FFmpeg 与运行自检测试..." -ForegroundColor Cyan
& ".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, 'src'); from koubo.config import resolve_ffmpeg_binaries; print('FFmpeg OK:', resolve_ffmpeg_binaries())"
& ".venv\Scripts\python.exe" -m unittest discover -s tests -v

Write-Host "`n初始化完成！可将口播原片放入 projects/<项目名>/input.mp4 后运行:" -ForegroundColor Green
Write-Host "  .venv\Scripts\python.exe make_video.py prep projects/<项目名>" -ForegroundColor Yellow
