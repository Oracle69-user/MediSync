#!/bin/sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BACKEND_PID=
FRONTEND_PID=
OLLAMA_TUNNEL_PID=

cleanup() {
  [ -z "$FRONTEND_PID" ] || kill "$FRONTEND_PID" 2>/dev/null || true
  [ -z "$BACKEND_PID" ] || kill "$BACKEND_PID" 2>/dev/null || true
  [ -z "$OLLAMA_TUNNEL_PID" ] || kill "$OLLAMA_TUNNEL_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if ! curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "Opening the home-server Ollama tunnel..."
  ssh -N -L 127.0.0.1:11434:127.0.0.1:11434 home &
  OLLAMA_TUNNEL_PID=$!
  tries=0
  until curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ] || ! kill -0 "$OLLAMA_TUNNEL_PID" 2>/dev/null; then
      echo "Could not connect to Ollama through 'ssh home'. Check the home server and try again." >&2
      exit 1
    fi
    sleep 1
  done
fi

if ! curl -sS --max-time 2 http://127.0.0.1:8000/api/schema/ >/dev/null 2>&1; then
  (
    cd "$ROOT_DIR/backend"
    if [ -f .env ]; then
      set -a
      . ./.env
      set +a
    fi
    python3 manage.py migrate --noinput
    CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-http://localhost:3000,http://127.0.0.1:3000,http://localhost:3002,http://127.0.0.1:3002}" \
      MEDISYNC_OLLAMA_URL="${MEDISYNC_OLLAMA_URL:-http://127.0.0.1:11434}" \
      MEDISYNC_RAG_LLM_MODEL="${MEDISYNC_RAG_LLM_MODEL:-qwen3.5:9b}" \
      MEDISYNC_RAG_EMBEDDING_MODEL="${MEDISYNC_RAG_EMBEDDING_MODEL:-nomic-embed-text:latest}" \
      python3 manage.py runserver 127.0.0.1:8000
  ) &
  BACKEND_PID=$!
  tries=0
  until curl -sS --max-time 2 http://127.0.0.1:8000/api/schema/ >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ] || ! kill -0 "$BACKEND_PID" 2>/dev/null; then
      echo "Django did not start. Check Python dependencies and backend/.env." >&2
      exit 1
    fi
    sleep 1
  done
fi

if ! curl -sS --max-time 2 http://127.0.0.1:3000/ >/dev/null 2>&1; then
  (
    cd "$ROOT_DIR/frontend"
    PORT=3000 BROWSER=none npm start
  ) &
  FRONTEND_PID=$!
  tries=0
  until curl -sS --max-time 2 http://127.0.0.1:3000/ >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 60 ] || ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
      echo "React did not start. Check frontend dependencies." >&2
      exit 1
    fi
    sleep 1
  done
fi

echo "MediSync is ready at http://localhost:3000"
echo "Doctor, Reception, Pharmacy, Patient, and Hospital Management use the same sign-in page."
echo "Press Ctrl+C to stop services started by this script."
while :; do sleep 3600; done
