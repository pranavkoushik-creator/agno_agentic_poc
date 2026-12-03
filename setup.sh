#!/usr/bin/env bash
# One-command setup for macOS / Linux / Git-Bash.  Usage: ./setup.sh [--skip-ingest] [--model qwen2.5:3b]
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"'
[ -d .venv ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate 2>/dev/null || source .venv/Scripts/activate
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt
python -m ayurvaidya.bootstrap "$@"
echo "Activate later with:  source .venv/bin/activate   (Windows: .venv\Scripts\Activate.ps1)"
