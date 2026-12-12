#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
RUN_DIR="$ROOT/.run"
mkdir -p "$RUN_DIR"

service_matches() {
  local service="$1" pid="$2" command cwd
  command="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)"
  case "$service" in
    api) [[ "$command" == *uvicorn* && ( "$command" == *"$BACKEND"* || "$cwd" == "$BACKEND" ) ]] ;;
    frontend) [[ "$command" == *vite* && ( "$command" == *"$FRONTEND"* || "$cwd" == "$FRONTEND" ) ]] ;;
  esac
}

service_pids() {
  local service="$1" port pid pid_file
  if [ "$service" = api ]; then port=8000; else port=5173; fi
  pid_file="$RUN_DIR/$service.pid"
  if [ -f "$pid_file" ]; then
    pid="$(cat "$pid_file")"
    if kill -0 "$pid" 2>/dev/null && service_matches "$service" "$pid"; then
      echo "$pid"
    else
      rm -f "$pid_file"
    fi
  fi
  if command -v lsof >/dev/null 2>&1; then
    for pid in $(lsof -nP -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true); do
      if service_matches "$service" "$pid"; then
        case " $(cat "$pid_file" 2>/dev/null || true) " in *" $pid "*) ;; *) echo "$pid" ;; esac
      fi
    done
  fi
}

stop_tree() {
  local pid child
  pid="$1"
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    stop_tree "$child"
  done
  kill -TERM "$pid" 2>/dev/null || true
}

stop_app() {
  local service pid
  for service in frontend api; do
    while IFS= read -r pid; do
      [ -n "$pid" ] || continue
      echo "Stopping $service (PID $pid)..."
      stop_tree "$pid"
    done <<EOF
$(service_pids "$service")
EOF
    rm -f "$RUN_DIR/$service.pid"
  done

  if command -v docker >/dev/null 2>&1 && docker --context colima inspect oracle-free >/dev/null 2>&1; then
    if [ "$(docker --context colima inspect --format '{{.State.Running}}' oracle-free)" = "true" ]; then
      echo "Stopping Oracle Database container..."
      docker --context colima stop oracle-free >/dev/null
    fi
  fi
  echo "People Atlas is stopped. Colima remains running."
}

api_pids="$(service_pids api)"
frontend_pids="$(service_pids frontend)"
if [ -n "$api_pids$frontend_pids" ]; then
  stop_app
  exit 0
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required to start Oracle. Install or start Colima, then try again."
  exit 1
fi
if ! docker --context colima info >/dev/null 2>&1; then
  if ! command -v colima >/dev/null 2>&1; then
    echo "Colima is not available. Start your Docker runtime, then try again."
    exit 1
  fi
  echo "Starting Colima..."
  colima start
fi
if ! docker --context colima inspect oracle-free >/dev/null 2>&1; then
  echo "The oracle-free container was not found. See the Oracle setup in README.md."
  exit 1
fi
if [ "$(docker --context colima inspect --format '{{.State.Running}}' oracle-free)" != "true" ]; then
  echo "Starting Oracle Database..."
  docker --context colima start oracle-free >/dev/null
fi

echo "Waiting for Oracle Database..."
oracle_ready=false
for attempt in $(seq 1 60); do
  if docker --context colima exec -i -u oracle oracle-free sqlplus -s "/ as sysdba" >/dev/null 2>&1 <<'SQL'
WHENEVER SQLERROR EXIT 1
SELECT 1 FROM dual;
EXIT
SQL
  then
    oracle_ready=true
    break
  fi
  sleep 2
done
if [ "$oracle_ready" != "true" ]; then
  echo "Oracle did not become ready within 2 minutes. Check: docker --context colima logs oracle-free"
  exit 1
fi

if [ ! -x "$BACKEND/.venv/bin/python" ]; then
  echo "Creating Python environment..."
  python3 -m venv "$BACKEND/.venv"
fi
if ! "$BACKEND/.venv/bin/python" -c 'import fastapi, uvicorn, oracledb, dotenv' >/dev/null 2>&1; then
  echo "Installing backend packages..."
  "$BACKEND/.venv/bin/python" -m pip install -r "$BACKEND/requirements.txt"
fi
if [ ! -x "$FRONTEND/node_modules/.bin/vite" ]; then
  echo "Installing frontend packages..."
  (cd "$FRONTEND" && npm install)
fi

for port in 8000 5173; do
  if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use by another process. Stop it or close that app, then run this script again."
    exit 1
  fi
done

echo "Starting People Atlas API and React frontend..."
nohup bash -c 'cd "$1" || exit 1; shift; exec "$@"' _ "$BACKEND" \
  "$BACKEND/.venv/bin/python" -m uvicorn app.main:app --reload --reload-dir app --port 8000 \
  >"$RUN_DIR/api.log" 2>&1 </dev/null &
echo "$!" > "$RUN_DIR/api.pid"
nohup bash -c 'cd "$1" || exit 1; shift; exec "$@"' _ "$FRONTEND" \
  "$FRONTEND/node_modules/.bin/vite" --host 127.0.0.1 \
  >"$RUN_DIR/frontend.log" 2>&1 </dev/null &
echo "$!" > "$RUN_DIR/frontend.pid"

sleep 2
if ! service_matches api "$(cat "$RUN_DIR/api.pid")" || ! service_matches frontend "$(cat "$RUN_DIR/frontend.pid")"; then
  echo "A server did not start correctly. Check logs in $RUN_DIR."
  stop_app
  exit 1
fi
echo "People Atlas is running: http://127.0.0.1:5173"
echo "API docs: http://127.0.0.1:8000/docs"
echo "Run ./run.sh again to stop People Atlas and its Oracle container."
