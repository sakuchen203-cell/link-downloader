#!/bin/zsh
# Mac 版启动：双击运行（第一次如果提示「无法验证开发者」，右键 → 打开）
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "第一次运行：正在准备 Python 环境（需要 Homebrew 装好的 uv 和 ffmpeg）……"
  uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements-mac.txt || exit 1
fi
nohup .venv/bin/python main.py >/dev/null 2>&1 &
