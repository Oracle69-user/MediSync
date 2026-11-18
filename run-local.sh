#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PIDS=""

cleanup() {
  for pid in $PIDS; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT INT TERM

start_tunnel() {
  if curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then return; fi
  echo "Opening the home-server Ollama tunnel..."
  ssh -N -L 127.0.0.1:11434:127.0.0.1:11434 home &
  tunnel_pid=$!
  PIDS="$PIDS $tunnel_pid"
  tries=0
  until curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ] || ! kill -0 "$tunnel_pid" 2>/dev/null; then
      echo "Could not connect to Ollama through 'ssh home'. Check the home server and try again." >&2
      exit 1
    fi
    sleep 1
  done
}

start_core_backend() {
  if curl -sS --max-time 2 http://127.0.0.1:8000/api/schema/ >/dev/null 2>&1; then return; fi
  (
    cd "$ROOT_DIR/backend"
    if [ -f .env ]; then set -a; . ./.env; set +a; fi
    python3 manage.py migrate --noinput
    exec env CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-http://localhost:3000,http://127.0.0.1:3000}" \
      MEDISYNC_OLLAMA_URL="${MEDISYNC_OLLAMA_URL:-http://127.0.0.1:11434}" \
      MEDISYNC_RAG_LLM_MODEL="${MEDISYNC_RAG_LLM_MODEL:-qwen3.5:9b}" \
      MEDISYNC_RAG_EMBEDDING_MODEL="${MEDISYNC_RAG_EMBEDDING_MODEL:-nomic-embed-text:latest}" \
      python3 manage.py runserver 127.0.0.1:8000
  ) &
  backend_pid=$!
  PIDS="$PIDS $backend_pid"
  wait_for_url http://127.0.0.1:8000/api/schema/ "$backend_pid" 30 "MediSync API"
}

start_hospital_backend() {
  if curl -sS --max-time 2 http://127.0.0.1:8001/api/dashboard/ >/dev/null 2>&1; then return; fi
  (
    cd "$ROOT_DIR/hospitalmanagement/backend"
    if [ -f .env ]; then set -a; . ./.env; set +a; fi
    python3 manage.py migrate --noinput
    if ! python3 manage.py shell -c "from django.contrib.auth.models import User; raise SystemExit(0 if User.objects.exists() else 1)"; then
      python3 manage.py seed_demo
    fi
    exec env CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-http://localhost:3000,http://127.0.0.1:3000},http://localhost:3001,http://127.0.0.1:3001,http://localhost:3002,http://127.0.0.1:3002" \
      python3 manage.py runserver 127.0.0.1:8001
  ) &
  backend_pid=$!
  PIDS="$PIDS $backend_pid"
  wait_for_url http://127.0.0.1:8001/api/auth/me/ "$backend_pid" 30 "Hospital Management API"
}

wait_for_url() {
  url=$1
  pid=$2
  limit=$3
  label=$4
  tries=0
  until curl -sS --max-time 2 "$url" >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge "$limit" ] || ! kill -0 "$pid" 2>/dev/null; then
      echo "$label did not start. Check its Python dependencies and local .env file." >&2
      exit 1
    fi
    sleep 1
  done
}

start_frontend() {
  port=$1
  directory=$2
  api_url=$3
  if curl -sS --max-time 2 "http://127.0.0.1:$port/" >/dev/null 2>&1; then return; fi
  (
    cd "$directory"
    exec env PORT="$port" BROWSER=none REACT_APP_API_URL="$api_url" REACT_APP_HOSPITAL_API_URL=http://127.0.0.1:8001/api REACT_APP_HOSPITAL_APP_URL=http://localhost:3001 npm start
  ) &
  frontend_pid=$!
  PIDS="$PIDS $frontend_pid"
  wait_for_url "http://127.0.0.1:$port/" "$frontend_pid" 60 "Frontend on port $port"
}

start_tunnel
start_core_backend
start_hospital_backend
start_frontend 3000 "$ROOT_DIR/frontend" /api
start_frontend 3002 "$ROOT_DIR/frontend" /api
start_frontend 3001 "$ROOT_DIR/hospitalmanagement/frontend" http://127.0.0.1:8001/api

echo "MediSync sign-in: http://localhost:3000 or http://localhost:3002"
echo "Hospital Management app: http://localhost:3001"
echo "The MediSync sign-in page can route you into Hospital Management."
echo "Press Ctrl+C to stop services started by this script."
while :; do sleep 3600; done
