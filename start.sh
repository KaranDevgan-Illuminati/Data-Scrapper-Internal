#!/usr/bin/env bash
# Dev launcher. Starts backend (uvicorn) and frontend (vite) together.
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"

# Backend
(
  cd "$ROOT/backend"
  if [ ! -d venv ]; then python3 -m venv venv; fi
  source venv/bin/activate
  pip install -q -r requirements.txt
  # Playwright chromium (idempotent)
  python -m playwright install chromium firefox >/dev/null 2>&1 || true
  uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload &
  echo $! > /tmp/illuminati_backend.pid
) &

# Frontend
(
  cd "$ROOT/frontend"
  [ -d node_modules ] || npm install
  npm run dev
)
wait
