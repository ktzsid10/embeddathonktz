#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"
VENV_PY="${VENV_PY:-$HOME/venvs/kisansetu/bin/python}"
VENV_UVICORN="${VENV_UVICORN:-$HOME/venvs/kisansetu/bin/uvicorn}"

mkdir -p logs

echo "Checking Ollama at ${OLLAMA_URL}..."
curl -sf "${OLLAMA_URL}/api/tags" >/dev/null || {
  echo "ERROR: Ollama is not reachable at ${OLLAMA_URL}. Start Ollama first." >&2
  exit 1
}

echo "Starting FastAPI backend on :8000..."
PYTHONPATH=. "$VENV_UVICORN" src.api:app --host 0.0.0.0 --port 8000 > logs/api.log 2>&1 &
API_PID=$!

echo "Starting KisanSetu Telegram bot (v7)..."
PYTHONPATH=. "$VENV_PY" -u src/telegram_bot.py > logs/bot.log 2>&1 &
BOT_PID=$!

cleanup() {
  echo ""
  echo "Stopping KisanSetu (API=${API_PID}, BOT=${BOT_PID})..."
  kill "$API_PID" "$BOT_PID" 2>/dev/null || true
  wait "$API_PID" "$BOT_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Live. Tail logs with: tail -f logs/api.log logs/bot.log"
wait -n "$API_PID" "$BOT_PID"
