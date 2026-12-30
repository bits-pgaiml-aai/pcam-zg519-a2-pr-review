#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found. On Ubuntu run: sudo apt install -y python3 python3-venv python3-pip"
  exit 1
fi

if ! python3 -c "import venv" >/dev/null 2>&1; then
  echo "python3-venv missing. On Ubuntu run: sudo apt install -y python3-venv"
  exit 1
fi

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -U pip
pip install -r requirements.txt

if command -v gh >/dev/null 2>&1; then
  export GH_EXE="${GH_EXE:-$(command -v gh)}"
elif [[ -x /snap/bin/gh ]]; then
  export GH_EXE="${GH_EXE:-/snap/bin/gh}"
elif [[ -x /usr/bin/gh ]]; then
  export GH_EXE="${GH_EXE:-/usr/bin/gh}"
fi

export OLLAMA_HOST="${OLLAMA_HOST:-http://127.0.0.1:11434}"
export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:latest}"

echo "Starting Streamlit (Ubuntu/Linux)..."
if [[ -n "${GH_EXE:-}" ]]; then
  echo "Using GH_EXE=$GH_EXE"
fi
exec streamlit run app.py --server.address 127.0.0.1
