#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
agent_dir="$(cd -- "${script_dir}/.." && pwd)"
python_bin="${agent_dir}/.venv/bin/python"

if [[ ! -x "${python_bin}" ]]; then
  echo "未找到 macOS 虚拟环境：${python_bin}" >&2
  echo "请先执行 ${agent_dir}/scripts/setup_macos.sh" >&2
  exit 1
fi
if [[ ! -f "${agent_dir}/.env.local" ]]; then
  echo "缺少 ${agent_dir}/.env.local；请根据 .env.example 创建。" >&2
  exit 1
fi

env_mode="$(stat -f '%Lp' "${agent_dir}/.env.local")"
if [[ "${env_mode}" != "600" && "${env_mode}" != "400" ]]; then
  echo ".env.local 权限过宽（${env_mode}）；请先执行 chmod 600 '${agent_dir}/.env.local'。" >&2
  exit 1
fi

cd "${agent_dir}"
exec "${python_bin}" -m uvicorn app.main:app --host 127.0.0.1 --port 8090
