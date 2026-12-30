#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt
if command -v gh >/dev/null 2>&1; then
  export GH_EXE="${GH_EXE:-$(command -v gh)}"
fi
exec streamlit run app.py
