#!/usr/bin/env bash
set -euo pipefail

echo "== OS =="
uname -a || true
if [[ -f /etc/os-release ]]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  echo "DISTRO=${NAME:-unknown} ${VERSION_ID:-}"
fi

echo
echo "== Python =="
if ! command -v python3 >/dev/null 2>&1; then
  echo "FAIL: python3 not found. On Ubuntu: sudo apt install -y python3 python3-venv python3-pip"
  exit 1
fi
python3 --version

echo
echo "== venv module =="
if ! python3 -c "import venv" >/dev/null 2>&1; then
  echo "FAIL: python3 venv module missing. On Ubuntu: sudo apt install -y python3-venv"
  exit 1
fi
echo "OK: venv available"

echo
echo "== Project deps (optional quick import check) =="
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ -x .venv/bin/python ]]; then
  .venv/bin/python -c "import streamlit,pandas,pytest; print('OK: streamlit/pandas/pytest importable')" || echo "WARN: activate venv and pip install -r requirements.txt"
else
  echo "INFO: .venv not created yet (run: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt)"
fi

echo
echo "== GitHub CLI (optional) =="
if command -v gh >/dev/null 2>&1; then
  echo "OK: gh at $(command -v gh)"
  gh --version | head -n 1 || true
else
  echo "INFO: gh not found — Fixture PR-42 still works. For GitHub PR URL mode see docs/UBUNTU.md"
fi

echo
echo "== Ollama (optional) =="
if command -v ollama >/dev/null 2>&1; then
  echo "OK: ollama at $(command -v ollama)"
else
  echo "INFO: ollama not found — LLM synthesis will use deterministic fallback"
fi

echo
echo "Environment check finished."
