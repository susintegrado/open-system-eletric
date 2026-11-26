#!/usr/bin/env bash
# ==============================================================================
# start_dev.sh - Start Hermes Orchestrator (:8000) & Cockpit-SIN (:3000)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$ROOT_DIR/logs"

echo "=========================================================="
echo " Starting Hermes Orchestrator (:8000) & Cockpit-SIN (:3000)"
echo "=========================================================="

# 1. Start Backend
echo "[1/3] Starting backend (FastAPI / Uvicorn)..."
cd "$ROOT_DIR/hermes-orchestrator"
if command -v uv >/dev/null 2>&1; then
    uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload > "$ROOT_DIR/logs/backend.log" 2>&1 &
else
    python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload > "$ROOT_DIR/logs/backend.log" 2>&1 &
fi
BACKEND_PID=$!
echo "Backend PID: $BACKEND_PID (logs: logs/backend.log)"

# 2. Start Frontend
echo "[2/3] Starting frontend (React / Vite)..."
cd "$ROOT_DIR/cockpit-sin"
npm run dev -- --port 3000 --host 0.0.0.0 > "$ROOT_DIR/logs/frontend.log" 2>&1 &
FRONTEND_PID=$!
echo "Frontend PID: $FRONTEND_PID (logs: logs/frontend.log)"

# 3. Wait for services to be ready and run health check
echo "[3/3] Waiting for services to come online..."
sleep 5

MAX_ATTEMPTS=12
ATTEMPT=1
while [ $ATTEMPT -le $MAX_ATTEMPTS ]; do
    if curl -s http://localhost:8000/health >/dev/null && curl -s http://localhost:3000 >/dev/null; then
        echo "Services are responsive!"
        break
    fi
    echo "Waiting for services... ($ATTEMPT/$MAX_ATTEMPTS)"
    sleep 2
    ATTEMPT=$((ATTEMPT + 1))
done

# Run standardized health check
cd "$ROOT_DIR"
python scripts/health_check.py || true

echo "=========================================================="
echo " Dashboard: http://localhost:3000"
echo " API Docs:  http://localhost:8000/docs"
echo " Health:    http://localhost:8000/health"
echo "=========================================================="
