#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
VENV="$BACKEND/.venv"
RUN_DIR="$ROOT/.run"
API_PORT=8001
WEB_PORT=5174
mkdir -p "$RUN_DIR"

service_matches() {
  local service="$1" pid command_line cwd
  pid="$2"
  command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)"
  case "$service" in
    api) [[ "$command_line" == *uvicorn* && ( "$command_line" == *"$BACKEND"* || "$cwd" == "$BACKEND" ) ]] ;;
    frontend) [[ "$command_line" == *vite* && ( "$command_line" == *"$FRONTEND"* || "$cwd" == "$FRONTEND" ) ]] ;;
  esac
}

service_pids() {
  local service="$1" port pid pid_file
  if [ "$service" = api ]; then port="$API_PORT"; else port="$WEB_PORT"; fi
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
        case " $(cat "$pid_file" 2>/dev/null || true) " in
          *" $pid "*) ;;
          *) echo "$pid" ;;
        esac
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

stop_services() {
  local service pid
  for service in frontend api; do
    while IFS= read -r pid; do
      [ -n "$pid" ] || continue
      echo "Stopping PeopleSphere $service (PID $pid)..."
      stop_tree "$pid"
    done <<EOF
$(service_pids "$service")
EOF
    rm -f "$RUN_DIR/$service.pid"
  done

  if [ -f "$RUN_DIR/oracle-started" ]; then
    if people_atlas_is_running; then
      echo "Leaving Oracle running because People Atlas is using it."
    elif command -v docker >/dev/null 2>&1 && docker --context colima inspect oracle-free >/dev/null 2>&1; then
      if [ "$(docker --context colima inspect --format '{{.State.Running}}' oracle-free)" = "true" ]; then
        echo "Stopping the Oracle container started by PeopleSphere..."
        docker --context colima stop oracle-free >/dev/null
      fi
      rm -f "$RUN_DIR/oracle-started"
    fi
  fi
  echo "PeopleSphere Bank is stopped. Colima remains running."
}

people_atlas_is_running() {
  local port pid command_line cwd
  for port in 8000 5173; do
    for pid in $(lsof -nP -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true); do
      command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
      cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)"
      if [[ "$cwd" == *"/people-atlas/"* ]] || [[ "$command_line" == *"people-atlas"* ]]; then
        return 0
      fi
    done
  done
  return 1
}

port_in_use() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
}

wait_for_oracle() {
  local attempt
  echo "Waiting for Oracle Database..."
  for attempt in $(seq 1 60); do
    if docker --context colima exec -i -u oracle oracle-free sqlplus -s "/ as sysdba" >/dev/null 2>&1 <<'SQL'
WHENEVER SQLERROR EXIT 1
SELECT 1 FROM dual;
EXIT
SQL
    then
      return 0
    fi
    sleep 2
  done
  echo "Oracle did not become ready. Check: docker --context colima logs oracle-free" >&2
  return 1
}

start_oracle() {
  if ! command -v docker >/dev/null 2>&1; then
    echo "Docker is required for Oracle. Start Colima or Docker, then try again." >&2
    return 1
  fi
  if ! docker --context colima info >/dev/null 2>&1; then
    if ! command -v colima >/dev/null 2>&1; then
      echo "Colima is unavailable. Start your Docker runtime, then try again." >&2
      return 1
    fi
    echo "Starting Colima..."
    colima start
  fi
  if ! docker --context colima inspect oracle-free >/dev/null 2>&1; then
    echo "The oracle-free container was not found. See the Oracle setup in README.md." >&2
    return 1
  fi
  if [ "$(docker --context colima inspect --format '{{.State.Running}}' oracle-free)" != "true" ]; then
    echo "Starting Oracle Database..."
    docker --context colima start oracle-free >/dev/null
    touch "$RUN_DIR/oracle-started"
  fi
  wait_for_oracle
}

ensure_dependencies() {
  if [ ! -x "$VENV/bin/python" ]; then
    echo "Creating backend Python environment..."
    python3 -m venv "$VENV"
  fi
  if ! "$VENV/bin/python" -c 'import fastapi, uvicorn, oracledb, dotenv' >/dev/null 2>&1; then
    echo "Installing backend packages..."
    "$VENV/bin/python" -m pip install -r "$BACKEND/requirements.txt"
  fi
  if [ ! -x "$FRONTEND/node_modules/.bin/vite" ]; then
    echo "Installing frontend packages..."
    (cd "$FRONTEND" && npm ci)
  fi
}

start_services() {
  local api_pids frontend_pids
  api_pids="$(service_pids api)"
  frontend_pids="$(service_pids frontend)"
  if [ -n "$api_pids" ] && [ -n "$frontend_pids" ]; then
    echo "PeopleSphere Bank is already running: http://127.0.0.1:$WEB_PORT"
    return 0
  fi

  for port in "$API_PORT" "$WEB_PORT"; do
    if port_in_use "$port"; then
      echo "Port $port is in use by another app. PeopleSphere uses API $API_PORT and web $WEB_PORT; check the listener before retrying." >&2
      return 1
    fi
  done

  ensure_dependencies
  start_oracle

  echo "Starting PeopleSphere Bank API and frontend..."
  nohup bash -c 'cd "$1" || exit 1; shift; exec "$@"' _ "$BACKEND" \
    "$VENV/bin/python" -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port "$API_PORT" \
    >"$RUN_DIR/api.log" 2>&1 </dev/null &
  echo "$!" > "$RUN_DIR/api.pid"
  nohup bash -c 'cd "$1" || exit 1; shift; exec "$@"' _ "$FRONTEND" \
    "$FRONTEND/node_modules/.bin/vite" --host 127.0.0.1 --port "$WEB_PORT" --strictPort \
    >"$RUN_DIR/frontend.log" 2>&1 </dev/null &
  echo "$!" > "$RUN_DIR/frontend.pid"

  sleep 2
  if ! service_matches api "$(cat "$RUN_DIR/api.pid")" || ! service_matches frontend "$(cat "$RUN_DIR/frontend.pid")"; then
    echo "A service did not start. Check logs in $RUN_DIR." >&2
    stop_services
    return 1
  fi
  echo "Customer portal: http://127.0.0.1:$WEB_PORT"
  echo "Staff view:      http://127.0.0.1:$WEB_PORT/admin"
  echo "API docs:        http://127.0.0.1:$API_PORT/docs"
  echo "Logs:            $RUN_DIR/"
  if ! curl -fsS "http://127.0.0.1:$API_PORT/api/v1/health" | grep -q '"database":"connected"'; then
    echo "The API started, but Oracle is not connected. Check $RUN_DIR/api.log."
  fi
}

show_status() {
  if [ -n "$(service_pids api)" ]; then echo "API:      running on $API_PORT"; else echo "API:      stopped"; fi
  if [ -n "$(service_pids frontend)" ]; then echo "Frontend: running on $WEB_PORT"; else echo "Frontend: stopped"; fi
  if command -v docker >/dev/null 2>&1 && docker --context colima inspect oracle-free >/dev/null 2>&1; then
    echo "Oracle:   $(docker --context colima inspect --format '{{.State.Status}}' oracle-free)"
  else
    echo "Oracle:   unavailable"
  fi
}

MODE="${1:-toggle}"
case "$MODE" in
  start) start_services ;;
  stop) stop_services ;;
  status) show_status ;;
  toggle)
    if [ -n "$(service_pids api)$(service_pids frontend)" ]; then stop_services; else start_services; fi
    ;;
  *) echo "Usage: $0 [start|stop|status]" >&2; exit 2 ;;
esac
