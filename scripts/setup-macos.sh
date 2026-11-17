#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
AGENT_ROOT="${PROJECT_ROOT}/ai-agent"
FRONTEND_ROOT="${PROJECT_ROOT}/frontend"
BACKEND_POM="${PROJECT_ROOT}/backend/pom.xml"

select_python() {
  if [[ -n "${STREAMFLEX_PYTHON:-}" ]]; then
    printf '%s\n' "${STREAMFLEX_PYTHON}"
    return
  fi

  # Prefer the Python already installed on this Mac for the current project.
  if [[ -x "/opt/homebrew/bin/python3.13" ]]; then
    printf '%s\n' "/opt/homebrew/bin/python3.13"
    return
  fi

  local candidate
  for candidate in python3.14 python3.13 python3.12 python3.11 python3; do
    if command -v "${candidate}" >/dev/null 2>&1; then
      command -v "${candidate}"
      return
    fi
  done

  return 1
}

PYTHON_EXECUTABLE="$(select_python || true)"
if [[ -z "${PYTHON_EXECUTABLE}" ]]; then
  echo "[StreamFlex] 未找到本机现有的 Python 3.11-3.14；也可通过 STREAMFLEX_PYTHON 指定现有解释器。" >&2
  exit 1
fi

if ! "${PYTHON_EXECUTABLE}" -c 'import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 15) else 1)'; then
  echo "[StreamFlex] AI Agent 需要本机现有的 Python 3.11-3.14：${PYTHON_EXECUTABLE}" >&2
  exit 1
fi

if ! "${PYTHON_EXECUTABLE}" -c 'import ssl; print(ssl.OPENSSL_VERSION)'; then
  echo "[StreamFlex] 当前 Python 无法加载 SSL，AI Agent 无法连接模型服务。请先修复该 Python 对应的 OpenSSL 链接；Homebrew Python 可尝试：brew link --force openssl@3" >&2
  exit 1
fi

if [[ -d "${AGENT_ROOT}/.venv" && ! -x "${AGENT_ROOT}/.venv/bin/python" ]]; then
  echo "[StreamFlex] 发现不可用的 ai-agent/.venv（可能来自 Windows）。" >&2
  echo "[StreamFlex] 请先手动移除该目录，再重新运行此脚本。" >&2
  exit 1
fi

if [[ ! -x "${AGENT_ROOT}/.venv/bin/python" ]]; then
  echo "[StreamFlex] 正在用 ${PYTHON_EXECUTABLE} 创建 macOS 虚拟环境…"
  "${PYTHON_EXECUTABLE}" -m venv "${AGENT_ROOT}/.venv"
fi

HOST_ARCH="$(uname -m)"
VENV_ARCH="$("${AGENT_ROOT}/.venv/bin/python" -c 'import platform; print(platform.machine())')"
if [[ "${HOST_ARCH}" == "arm64" && "${VENV_ARCH}" != "arm64" ]]; then
  echo "[StreamFlex] 虚拟环境架构不匹配：主机为 arm64，Python 为 ${VENV_ARCH}。" >&2
  exit 1
fi

if ! "${AGENT_ROOT}/.venv/bin/python" -c 'import ssl; print(ssl.OPENSSL_VERSION)'; then
  echo "[StreamFlex] AI Agent 虚拟环境中的 Python 无法加载 SSL，已停止安装流程。请修复 Python/OpenSSL 链接后重试。" >&2
  exit 1
fi

"${AGENT_ROOT}/.venv/bin/python" -m pip install --upgrade pip
"${AGENT_ROOT}/.venv/bin/python" -m pip install -r "${AGENT_ROOT}/requirements.txt"

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "[StreamFlex] 未找到本机现有的 Node.js/npm。" >&2
  exit 1
fi

node - <<'NODE'
const [major, minor] = process.versions.node.split('.').map(Number)
if (!((major === 20 && minor >= 19) || (major === 22 && minor >= 12) || major > 22)) {
  console.error(`[StreamFlex] 当前 Node.js ${process.versions.node} 不满足 Vite 要求；请使用 20.19+ 或 22.12+。`)
  process.exit(1)
}
NODE

npm ci --prefix "${FRONTEND_ROOT}"

if ! command -v java >/dev/null 2>&1 || ! command -v mvn >/dev/null 2>&1; then
  echo "[StreamFlex] 未找到本机现有的 Java/Maven。" >&2
  exit 1
fi

JAVA_VERSION="$(java -XshowSettings:properties -version 2>&1 | awk -F'= ' '/^[[:space:]]*java.version =/ { print $2; exit }')"
JAVA_MAJOR="${JAVA_VERSION%%.*}"
if [[ "${JAVA_MAJOR}" == "1" ]]; then
  JAVA_REST="${JAVA_VERSION#*.}"
  JAVA_MAJOR="${JAVA_REST%%.*}"
fi
if [[ -z "${JAVA_MAJOR}" || "${JAVA_MAJOR}" -lt 17 ]]; then
  echo "[StreamFlex] 当前 Java ${JAVA_VERSION:-unknown} 不满足 JDK 17+ 要求。" >&2
  exit 1
fi

MAVEN_VERSION="$(mvn -version 2>&1 | awk 'NR == 1 { print $3 }')"
MAVEN_MAJOR="${MAVEN_VERSION%%.*}"
MAVEN_REST="${MAVEN_VERSION#*.}"
MAVEN_MINOR="${MAVEN_REST%%.*}"
if [[ -z "${MAVEN_MAJOR}" || "${MAVEN_MAJOR}" -lt 3 || ( "${MAVEN_MAJOR}" -eq 3 && "${MAVEN_MINOR}" -lt 9 ) ]]; then
  echo "[StreamFlex] 当前 Maven ${MAVEN_VERSION:-unknown} 不满足 Maven 3.9+ 要求。" >&2
  exit 1
fi

echo "[StreamFlex] 使用本机 Python：${PYTHON_EXECUTABLE}"
echo "[StreamFlex] 使用本机 Java：$(command -v java) (${JAVA_VERSION})"
echo "[StreamFlex] 使用本机 Maven：$(command -v mvn) (${MAVEN_VERSION})"

mvn -f "${BACKEND_POM}" -DskipTests compile

echo "[StreamFlex] macOS 开发环境已就绪。"
echo "[StreamFlex] 启动命令：npm run dev:macos"
