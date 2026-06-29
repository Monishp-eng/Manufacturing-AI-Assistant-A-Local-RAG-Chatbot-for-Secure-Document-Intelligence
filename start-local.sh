
#!/bin/bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR"
FRONTEND_DIR="$ROOT_DIR/frontend"
LOG_DIR="$ROOT_DIR/logs"
BACKEND_LOG="$LOG_DIR/backend.log"
FRONTEND_LOG="$LOG_DIR/frontend.log"
BACKEND_PID_FILE="$LOG_DIR/backend.pid"
FRONTEND_PID_FILE="$LOG_DIR/frontend.pid"

cleanup() {
  local exit_code=$?

  if [[ -f "$BACKEND_PID_FILE" ]]; then
    local backend_pid
    backend_pid="$(cat "$BACKEND_PID_FILE")"
    if kill -0 "$backend_pid" 2>/dev/null; then
      kill "$backend_pid" 2>/dev/null || true
    fi
  fi

  if [[ -f "$FRONTEND_PID_FILE" ]]; then
    local frontend_pid
    frontend_pid="$(cat "$FRONTEND_PID_FILE")"
    if kill -0 "$frontend_pid" 2>/dev/null; then
      kill "$frontend_pid" 2>/dev/null || true
    fi
  fi

  exit "$exit_code"
}

trap cleanup INT TERM EXIT

mkdir -p "$LOG_DIR"

cd "$BACKEND_DIR"

if [[ ! -d "venv" ]]; then
  python -m venv venv
fi

source venv/Scripts/activate

pip install -r requirements.txt >/dev/null

cd "$FRONTEND_DIR"

if [[ ! -d "node_modules" ]]; then
  npm install >/dev/null
fi

cd "$BACKEND_DIR"

uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 > "$BACKEND_LOG" 2>&1 &
echo $! > "$BACKEND_PID_FILE"

cd "$FRONTEND_DIR"
npm run dev -- --host 127.0.0.1 --port 5173 > "$FRONTEND_LOG" 2>&1 &
echo $! > "$FRONTEND_PID_FILE"

echo "Backend log: $BACKEND_LOG"
echo "Frontend log: $FRONTEND_LOG"
echo "Backend: http://127.0.0.1:8000"
echo "Frontend: http://127.0.0.1:5173"
echo "Press Ctrl+C to stop both servers."

wait