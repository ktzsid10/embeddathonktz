#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-$HOME/venvs/kisansetu/bin/python}"

trap 'kill 0' EXIT
cd "$ROOT"
PYTHONPATH=. "$PY" -m uvicorn src.api:app --host 127.0.0.1 --port 8000 --reload &
(cd "$ROOT/frontend" && npm run dev) &
wait
