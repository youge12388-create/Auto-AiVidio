#!/usr/bin/env bash
# Auto-AiVidio macOS / Linux 一键环境初始化脚本
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "[1/4] 检查 Python 环境..."
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "错误：未找到 python3，请先安装 Python 3.10+。" >&2
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[2/4] 创建虚拟环境 .venv ..."
  "$PYTHON_BIN" -m venv .venv
else
  echo "[2/4] 复用已有虚拟环境 .venv"
fi

echo "[3/4] 安装 Python 依赖与 Playwright Chromium..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install chromium

echo "[4/4] 检查 FFmpeg 与运行自检测试..."
.venv/bin/python -c "import sys; sys.path.insert(0, 'src'); from koubo.config import resolve_ffmpeg_binaries; print('FFmpeg OK:', resolve_ffmpeg_binaries())"
.venv/bin/python -m unittest discover -s tests -v

echo ""
echo "初始化完成！可将口播原片放入 projects/<项目名>/input.mp4 后运行："
echo "  .venv/bin/python make_video.py prep projects/<项目名>"
