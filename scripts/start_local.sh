#!/bin/zsh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
WIDGET_DIR="$ROOT_DIR/frontend/live2d-widget"
PYTHON_BIN="$ROOT_DIR/.backend-run-venv/bin/python"
PORT="${PORT:-5001}"
APP_URL="http://127.0.0.1:${PORT}/"

function fail_with_message() {
  echo ""
  echo "启动失败：$1"
  exit 1
}

echo "正在准备启动实时数字人知识库助手..."

[[ -f "$BACKEND_DIR/.env" ]] || fail_with_message "未找到 backend/.env，请先补齐配置。"
[[ -x "$PYTHON_BIN" ]] || fail_with_message "未找到 Python 运行环境，请先创建 .backend-run-venv。"

if ! command -v npm >/dev/null 2>&1; then
  fail_with_message "未检测到 npm，请先安装 Node.js 后再启动。"
fi

if [[ ! -d "$WIDGET_DIR/node_modules" ]]; then
  echo "正在安装前端依赖..."
  (cd "$WIDGET_DIR" && npm install)
fi

if [[ ! -f "$ROOT_DIR/frontend/static/dist/live2d-avatar/live2d-avatar-widget.iife.js" ]]; then
  echo "正在构建数字人前端资源..."
  (cd "$WIDGET_DIR" && npm run build)
fi

if command -v lsof >/dev/null 2>&1 && lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  fail_with_message "端口 ${PORT} 已被占用，请先释放端口或设置其他 PORT。"
fi

echo "检查 MongoDB 连接..."
if ! "$PYTHON_BIN" - <<'PY' >/dev/null 2>&1
import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("backend/.env")
uri = os.getenv("MONGO_URI")
if not uri:
    raise SystemExit(1)

client = MongoClient(uri, serverSelectionTimeoutMS=3000)
client.admin.command("ping")
PY
then
  fail_with_message "MongoDB 未就绪，请确认数据库已启动且 MONGO_URI 可用。"
fi

echo "启动 Flask 服务，访问地址：$APP_URL"
open "$APP_URL" >/dev/null 2>&1 || true

cd "$BACKEND_DIR"
PORT="$PORT" "$PYTHON_BIN" run.py
