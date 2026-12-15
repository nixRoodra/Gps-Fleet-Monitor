#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_DIR="$BACKEND_DIR/.venv"

NO_SEED=0
if [[ "${1:-}" == "--no-seed" ]]; then
  NO_SEED=1
fi

echo "==> Preparing backend environment..."
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  python3 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install -e "$BACKEND_DIR[dev]"
fi

echo "==> Running database migrations (SQLite)..."
(cd "$BACKEND_DIR" && "$VENV_DIR/bin/alembic" upgrade head)

if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo "==> Installing frontend dependencies..."
  (cd "$FRONTEND_DIR" && npm install)
fi

BACKEND_PID=""
FRONTEND_PID=""
SIM_PID=""
cleanup() {
  echo ""
  echo "==> Stopping servers..."
  [[ -n "$SIM_PID" ]] && kill "$SIM_PID" 2>/dev/null || true
  [[ -n "$FRONTEND_PID" ]] && kill "$FRONTEND_PID" 2>/dev/null || true
  [[ -n "$BACKEND_PID" ]] && kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "==> Starting FastAPI backend on http://localhost:8000 ..."
(cd "$BACKEND_DIR" && "$VENV_DIR/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000) &
BACKEND_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

if [[ "$NO_SEED" -eq 0 ]]; then
  TOTAL_DEVICES=$("$VENV_DIR/bin/python" -c "import httpx; print(httpx.get('http://127.0.0.1:8000/api/v1/devices').json()['stats']['total'])")
  if [[ "$TOTAL_DEVICES" == "0" ]]; then
    echo "==> Seeding realistic historical GPS data..."
    "$VENV_DIR/bin/python" "$BACKEND_DIR/scripts/seed_demo.py" --once
  fi
  echo "==> Starting live 1-second GPS simulator..."
  "$VENV_DIR/bin/python" "$BACKEND_DIR/scripts/seed_demo.py" --stream-only &
  SIM_PID=$!
fi

echo "==> Starting Vite frontend on http://localhost:5173 ..."
(cd "$FRONTEND_DIR" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONTEND_PID=$!

echo ""
echo "GPS Fleet Monitor is LIVE!"
echo "  Dashboard : http://localhost:5173"
echo "  API Docs  : http://localhost:8000/docs"
echo "  Health    : http://localhost:8000/health"
echo ""
echo "Press Ctrl+C to stop both servers."

wait
