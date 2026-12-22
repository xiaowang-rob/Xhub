#!/usr/bin/env bash
set -euo pipefail

# One-click Linux launcher for Xhub-tool (PySide6 GUI + Python SDK).
# Note: Linux USB access may require a udev rule for the XHub VID/PID or running with appropriate permissions.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv-linux"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [ ! -d "${VENV_DIR}" ]; then
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
  "${VENV_DIR}/bin/pip" install --upgrade pip
  "${VENV_DIR}/bin/pip" install -r "${SCRIPT_DIR}/requirements-build.txt"
fi

exec "${VENV_DIR}/bin/python" "${SCRIPT_DIR}/sdk/xhub_qt.py" "$@"
