#!/usr/bin/env bash
# Local launcher for the NBA total tracker (macOS / Apple Silicon).
# Uses the project venv, frees a stale port, starts the server, opens the browser.
set -euo pipefail

cd "$(dirname "$0")"

PORT="${PORT:-8765}"

# Pick an interpreter: project venv first, then python3 (this Mac has no bare `python`).
if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="python3"
else
  echo "No Python found. Install python3 or create .venv." >&2
  exit 1
fi

# Make sure deps are present (no-op if already installed).
"$PY" -c "import fastapi, uvicorn, httpx" 2>/dev/null || {
  echo "Installing dependencies..."
  "$PY" -m pip install -r requirements.txt
}

# Free the port if a previous run is still holding it.
STALE="$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null || true)"
if [ -n "$STALE" ]; then
  echo "Port $PORT held by PID $STALE — stopping it."
  kill "$STALE" 2>/dev/null || true
  sleep 1
fi

echo "Starting on http://localhost:$PORT  (Ctrl-C to stop)"
# Open the browser shortly after the server comes up.
( sleep 2; open "http://localhost:$PORT" >/dev/null 2>&1 || true ) &

exec env PORT="$PORT" "$PY" proj-total.py
