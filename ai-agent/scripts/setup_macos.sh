#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
agent_dir="$(cd -- "${script_dir}/.." && pwd)"
venv_dir="${agent_dir}/.venv"

python_bin=""
if [[ -n "${PYTHON_BIN:-}" ]]; then
  python_bin="$(command -v "${PYTHON_BIN}" || true)"
else
  for candidate in python3.14 python3.13 python3.12 python3.11; do
    if command -v "${candidate}" >/dev/null 2>&1; then
      python_bin="$(command -v "${candidate}")"
      break
    fi
  done
fi

if [[ -z "${python_bin}" ]]; then
  echo "未找到已安装的 Python 3.11-3.14；脚本不会安装解释器。" >&2
  echo "请将 PYTHON_BIN 指向本机已有的兼容 Python。" >&2
  exit 1
fi

if ! "${python_bin}" - <<'PY'
import sys
raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 15) else 1)
PY
then
  echo "Python 版本不受支持：${python_bin}（需要 3.11-3.14）" >&2
  exit 1
fi

host_arch="$(uname -m)"
python_arch="$("${python_bin}" -c 'import platform; print(platform.machine())')"
if [[ "${host_arch}" == "arm64" && "${python_arch}" != "arm64" ]]; then
  echo "拒绝在 Apple Silicon 上使用 ${python_arch} Python：${python_bin}" >&2
  echo "请改用 /opt/homebrew/bin/python3.13 等原生 ARM64 Python。" >&2
  exit 1
fi

if [[ -e "${venv_dir}" && ! -x "${venv_dir}/bin/python" ]]; then
  echo "${venv_dir} 不是可用的 macOS 虚拟环境。" >&2
  echo "如果它来自 Windows，请先将其移出该路径；脚本不会自动删除或覆盖它。" >&2
  exit 1
fi

if [[ ! -e "${venv_dir}" ]]; then
  "${python_bin}" -m venv "${venv_dir}"
fi

"${venv_dir}/bin/python" -m pip install --upgrade pip
"${venv_dir}/bin/python" -m pip install -r "${agent_dir}/requirements.txt"

if [[ ! -e "${agent_dir}/.env.local" ]]; then
  umask 077
  cp "${agent_dir}/.env.example" "${agent_dir}/.env.local"
  echo "已创建 .env.local 模板；启动前请填入本机配置。"
fi
chmod 600 "${agent_dir}/.env.local"

echo "macOS 虚拟环境已就绪：${venv_dir}"
echo "Python: $("${venv_dir}/bin/python" -c 'import sys; print(sys.version.split()[0])') (${python_arch})"
echo "配置完 .env.local 后执行：${agent_dir}/scripts/run_macos.sh"
