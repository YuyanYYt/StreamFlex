#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
agent_dir="$(cd -- "${script_dir}/.." && pwd)"
python_bin="${agent_dir}/.venv/bin/python"

if [[ ! -x "${python_bin}" ]]; then
  echo "未找到 ${python_bin}；请先执行 setup_macos.sh。" >&2
  exit 1
fi

host_arch="$(uname -m)"
python_arch="$("${python_bin}" -c 'import platform; print(platform.machine())')"
if [[ "${host_arch}" == "arm64" && "${python_arch}" != "arm64" ]]; then
  echo "架构检查失败：主机为 arm64，Python 为 ${python_arch}。" >&2
  exit 1
fi

cd "${agent_dir}"
"${python_bin}" -m pip check
"${python_bin}" -m compileall -q app tests
"${python_bin}" -m unittest discover -s tests -v
"${python_bin}" - <<'PY'
import platform

import av
import fastapi
import numpy
import PIL
import pydantic
import uvicorn
import volcenginesdkarkruntime

from app.agent import VideoFrameTool

print("native dependency imports: OK")
print(f"python architecture: {platform.machine()}")
print(f"PyAV: {av.__version__}; FastAPI: {fastapi.__version__}; Pydantic: {pydantic.__version__}")
PY

echo "macOS 离线自检通过。"
