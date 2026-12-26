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
fi

requirements="${SCRIPT_DIR}/requirements-build.txt"
if ! cmp -s "${requirements}" "${VENV_DIR}/requirements-installed.txt"; then
  "${VENV_DIR}/bin/python" -m pip install -r "${requirements}"
  cp "${requirements}" "${VENV_DIR}/requirements-installed.txt"
fi

exec "${VENV_DIR}/bin/python" "${SCRIPT_DIR}/gui/app.py" "$@"
