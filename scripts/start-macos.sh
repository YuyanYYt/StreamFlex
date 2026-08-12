#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"

if [[ ! -x "${PROJECT_ROOT}/ai-agent/.venv/bin/python" ]]; then
  echo "[StreamFlex] 尚未创建 macOS Python 虚拟环境。请先运行 npm run setup:macos。" >&2
  exit 1
fi

if [[ ! -x "${PROJECT_ROOT}/frontend/node_modules/.bin/vite" ]]; then
  echo "[StreamFlex] 前端依赖尚未安装。请先运行 npm run setup:macos。" >&2
  exit 1
fi

if ! command -v java >/dev/null 2>&1 || ! command -v mvn >/dev/null 2>&1; then
  echo "[StreamFlex] 未找到本机现有的 Java/Maven。" >&2
  exit 1
fi

echo "[StreamFlex] Python：${PROJECT_ROOT}/ai-agent/.venv/bin/python"
echo "[StreamFlex] Java：$(command -v java)"
echo "[StreamFlex] Maven：$(command -v mvn)"

if command -v nc >/dev/null 2>&1 && nc -z -w 1 127.0.0.1 6379 >/dev/null 2>&1; then
  echo "[StreamFlex] 6379 端口已有服务，启动器将尝试复用。"
elif command -v redis-server >/dev/null 2>&1; then
  echo "[StreamFlex] 已找到本机 Redis，启动器将启动它。"
else
  echo "[StreamFlex] 本机未找到 Redis，将以数据库回退模式启动。"
fi

cd "${PROJECT_ROOT}/backend"
exec mvn -Dspring-boot.run.main-class=com.streamflex.backend.LocalStackLauncher spring-boot:run
