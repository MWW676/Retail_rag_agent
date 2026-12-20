#!/usr/bin/env bash
# One command for development: API on :8000 and the front end (hot reload) on :5173.
# Open http://localhost:5173. Ctrl+C stops both.   Usage:  bash webapp/dev.sh
# (Works with the bash that ships with macOS: no features newer than bash 3.2.)
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
fi
if [ ! -d webapp/web/node_modules ]; then (cd webapp/web && npm install) || exit 1; fi

# Reload the API only when its own code or src/ changes (not when data/ or the front end changes).
"$PY" -m uvicorn webapp.api.main:app --reload --reload-dir webapp/api --reload-dir src --port 8000 &
API_PID=$!
(cd webapp/web && exec npm run dev) &
WEB_PID=$!

trap 'kill "$API_PID" "$WEB_PID" 2>/dev/null; wait 2>/dev/null; exit 0' INT TERM
trap 'kill "$API_PID" "$WEB_PID" 2>/dev/null' EXIT
wait
