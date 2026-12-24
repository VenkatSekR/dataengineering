#!/usr/bin/env bash
set -euo pipefail

# Ensure Homebrew binaries (cloudflared, node, npm) are found from macOS Shortcuts.app
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

VELOX_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$VELOX_DIR/.." && pwd)"
RUNTIME_DIR="$VELOX_DIR/.runtime"
SERVER_PID_FILE="$RUNTIME_DIR/velox.pid"
TUNNEL_PID_FILE="$RUNTIME_DIR/tunnel.pid"
SERVER_LOG="$RUNTIME_DIR/velox.log"
TUNNEL_LOG="$RUNTIME_DIR/tunnel.log"
PORT="${VELOX_PORT:-8000}"

mkdir -p "$RUNTIME_DIR"

# Locate Python virtual environment (workspace .venv -> local .venv -> system python3)
if [[ -x "$REPO_ROOT/.venv/bin/uvicorn" ]]; then
  UVICORN_BIN="$REPO_ROOT/.venv/bin/uvicorn"
elif [[ -x "$VELOX_DIR/.venv/bin/uvicorn" ]]; then
  UVICORN_BIN="$VELOX_DIR/.venv/bin/uvicorn"
elif command -v uvicorn >/dev/null 2>&1; then
  UVICORN_BIN="$(command -v uvicorn)"
else
  echo "Error: uvicorn not found. Install backend/requirements.txt in your .venv first."
  exit 1
fi

is_running() {
  local pid_file="$1"
  if [[ -f "$pid_file" ]]; then
    local pid
    pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [[ -n "$pid" ]]; then
      if kill -0 "$pid" 2>/dev/null; then
        return 0
      fi
      # Only remove stale PID file if process genuinely does not exist
      if ! ps -p "$pid" >/dev/null 2>&1; then
        rm -f "$pid_file"
      else
        return 0
      fi
    fi
  fi
  return 1
}

get_lan_ip() {
  ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "127.0.0.1"
}

get_pin_note() {
  local auth_file="$VELOX_DIR/backend/auth_config.json"
  if [[ -n "${VELOX_PIN:-}" ]]; then
    echo "Custom PIN from VELOX_PIN env var"
  elif [[ -f "$auth_file" ]]; then
    local hint
    hint="$(python3 -c "import json; d=json.load(open('$auth_file')); print(d.get('initial_pin_hint') or 'Configured in backend/auth_config.json')" 2>/dev/null || echo "Configured in backend/auth_config.json")"
    echo "$hint"
  else
    echo "Auto-generated on first boot (check $SERVER_LOG)"
  fi
}

build_frontend() {
  echo "Building Velox frontend..."
  (cd "$VELOX_DIR/frontend" && npm run build)
}

start_server() {
  if is_running "$SERVER_PID_FILE"; then
    echo "Velox is already running (PID $(cat "$SERVER_PID_FILE"))."
  else
    if [[ ! -d "$VELOX_DIR/frontend/dist" ]]; then
      build_frontend
    fi

    echo "Starting Velox server on port $PORT..."
    (
      cd "$VELOX_DIR"
      nohup "$UVICORN_BIN" backend.main:app --host 0.0.0.0 --port "$PORT" >"$SERVER_LOG" 2>&1 &
      echo $! >"$SERVER_PID_FILE"
    )

    for _ in {1..20}; do
      if curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
        break
      fi
      sleep 0.4
    done
  fi

  local lan_ip
  lan_ip="$(get_lan_ip)"
  echo ""
  echo "Velox is running:"
  echo "  Mac URL:       http://127.0.0.1:$PORT"
  echo "  iPhone (WiFi): http://$lan_ip:$PORT"
  echo "  Terminal PIN:  $(get_pin_note)"
  echo "  Logs:          $SERVER_LOG"
  echo ""
}

find_tailscale() {
  if command -v tailscale >/dev/null 2>&1; then
    command -v tailscale
  elif [[ -x "/Applications/Tailscale.app/Contents/MacOS/Tailscale" ]]; then
    echo "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
  else
    return 1
  fi
}

start_tailscale() {
  local ts_bin
  if ! ts_bin="$(find_tailscale)"; then
    echo "Tailscale is not installed yet."
    echo "Install it via Mac App Store ('Tailscale') or: brew install --cask tailscale-app"
    exit 1
  fi

  start_server

  if ! "$ts_bin" status >/dev/null 2>&1; then
    if [[ -d "/Applications/Tailscale.app" ]]; then
      open -a Tailscale
      echo "Opening Tailscale app — sign in via the Tailscale menu bar icon, then re-run: ./velox.sh tailscale"
      exit 0
    fi
    echo "Tailscale is not connected. Sign in or run: $ts_bin up"
    exit 1
  fi

  local ts_ip ts_dns
  ts_ip="$("$ts_bin" ip -4 2>/dev/null | head -n 1 || true)"
  ts_dns="$("$ts_bin" status --json 2>/dev/null | python3 -c "import json,sys; d=json.load(sys.stdin); print((d.get('Self',{}).get('DNSName') or '').rstrip('.'))" 2>/dev/null || true)"

  echo "Tailscale Private Access (Mac & iPhone over WiFi or 5G):"
  if [[ -n "$ts_ip" ]]; then
    echo "  Direct URL: http://$ts_ip:$PORT"
  fi
  if [[ -n "$ts_dns" ]]; then
    if "$ts_bin" serve --bg "$PORT" >/dev/null 2>&1; then
      echo "  HTTPS URL:  https://$ts_dns"
    else
      echo "  MagicDNS:   http://$ts_dns:$PORT"
    fi
  fi
  echo ""
}

start_tunnel() {
  if ! command -v cloudflared >/dev/null 2>&1; then
    echo "Error: cloudflared is not installed (brew install cloudflared)."
    exit 1
  fi

  start_server

  if is_running "$TUNNEL_PID_FILE"; then
    echo "Cloudflare Tunnel is already running (PID $(cat "$TUNNEL_PID_FILE"))."
  else
    echo "Starting Cloudflare Tunnel..."
    nohup cloudflared tunnel --url "http://127.0.0.1:$PORT" --no-autoupdate >"$TUNNEL_LOG" 2>&1 &
    echo $! >"$TUNNEL_PID_FILE"

    for _ in {1..25}; do
      if grep -qoE "https://[a-zA-Z0-9-]+\.trycloudflare\.com" "$TUNNEL_LOG" 2>/dev/null; then
        break
      fi
      if grep -qE "status 429|Tunnelstore request failed" "$TUNNEL_LOG" 2>/dev/null; then
        echo "Error: Cloudflare Quick Tunnel is temporarily rate-limited (429)."
        echo "Wait a few minutes before retrying './velox.sh tunnel', or use './velox.sh restart'"
        echo "to reload Velox without restarting the tunnel (or use a permanent Named Tunnel / Tailscale)."
        kill "$(cat "$TUNNEL_PID_FILE")" 2>/dev/null || true
        rm -f "$TUNNEL_PID_FILE"
        exit 1
      fi
      sleep 0.5
    done
  fi

  local cf_url
  cf_url="$(grep -oE "https://[a-zA-Z0-9-]+\.trycloudflare\.com" "$TUNNEL_LOG" | head -n 1 || true)"
  if [[ -n "$cf_url" ]]; then
    local reachable=0
    for _ in {1..10}; do
      if curl -4 -sf -o /dev/null --max-time 3 "$cf_url/api/health" 2>/dev/null; then
        reachable=1
        break
      fi
      sleep 1
    done
    echo "Cloudflare HTTPS URL (Mac & iPhone anywhere):"
    echo "  $cf_url"
    if [[ "$reachable" -eq 0 ]]; then
      echo "  Warning: DNS did not propagate yet (or Cloudflare throttled this Quick Tunnel)."
      echo "  If Safari shows 'server not reachable', wait 2-3 mins and run: ./velox.sh stop && ./velox.sh tunnel"
    fi
  else
    echo "Tunnel starting — check logs at $TUNNEL_LOG"
  fi
  echo ""
}

stop_server() {
  local stopped=0
  if is_running "$SERVER_PID_FILE"; then
    kill "$(cat "$SERVER_PID_FILE")" 2>/dev/null || true
    rm -f "$SERVER_PID_FILE"
    echo "Stopped Velox server."
    stopped=1
  fi
  # Clean up any orphaned listener on $PORT if PID file was stale/missing
  if command -v lsof >/dev/null 2>&1; then
    local orphan_pids
    orphan_pids="$(lsof -ti :"$PORT" 2>/dev/null || true)"
    if [[ -n "$orphan_pids" ]]; then
      echo "$orphan_pids" | xargs kill 2>/dev/null || true
      stopped=1
    fi
  fi
  sleep 0.4
  return $stopped
}

stop_all() {
  local stopped=0
  if is_running "$TUNNEL_PID_FILE"; then
    kill "$(cat "$TUNNEL_PID_FILE")" 2>/dev/null || true
    rm -f "$TUNNEL_PID_FILE"
    echo "Stopped Cloudflare Tunnel."
    stopped=1
  fi
  if ! stop_server; then
    stopped=1
  fi
  if [[ "$stopped" -eq 0 ]]; then
    echo "Velox is not currently running."
  fi
}

show_status() {
  if is_running "$SERVER_PID_FILE"; then
    echo "Velox Server:      RUNNING (PID $(cat "$SERVER_PID_FILE"), http://127.0.0.1:$PORT)"
  else
    echo "Velox Server:      STOPPED"
  fi

  local ts_bin ts_ip
  if ts_bin="$(find_tailscale 2>/dev/null)"; then
    ts_ip="$("$ts_bin" ip -4 2>/dev/null | head -n 1 || true)"
    if [[ -n "$ts_ip" ]]; then
      echo "Tailscale IP:      RUNNING (http://$ts_ip:$PORT)"
    else
      echo "Tailscale:         INSTALLED (Not connected)"
    fi
  fi

  if is_running "$TUNNEL_PID_FILE"; then
    local cf_url
    cf_url="$(grep -oE "https://[a-zA-Z0-9-]+\.trycloudflare\.com" "$TUNNEL_LOG" 2>/dev/null | head -n 1 || true)"
    echo "Cloudflare Tunnel: RUNNING (PID $(cat "$TUNNEL_PID_FILE")${cf_url:+, $cf_url})"
  else
    echo "Cloudflare Tunnel: STOPPED"
  fi
}

case "${1:-}" in
  start)
    start_server
    ;;
  tailscale|ts)
    start_tailscale
    ;;
  tunnel)
    start_tunnel
    ;;
  stop)
    stop_all
    ;;
  restart)
    stop_server || true
    start_server
    if is_running "$TUNNEL_PID_FILE"; then
      cf_url="$(grep -oE "https://[a-zA-Z0-9-]+\.trycloudflare\.com" "$TUNNEL_LOG" 2>/dev/null | head -n 1 || true)"
      if [[ -n "$cf_url" ]]; then
        echo "Cloudflare Tunnel kept alive: $cf_url"
      fi
    fi
    ;;
  status)
    show_status
    ;;
  build)
    build_frontend
    ;;
  toggle)
    if is_running "$SERVER_PID_FILE"; then
      stop_all
    else
      start_server
    fi
    ;;
  *)
    echo "Velox Paper Trading Terminal"
    echo ""
    echo "Usage: ./velox.sh <command>"
    echo ""
    echo "Commands:"
    echo "  start      Start Velox locally (Mac + iPhone Wi-Fi)"
    echo "  tailscale  Start Velox over private Tailscale mesh (Mac & iPhone anywhere)"
    echo "  tunnel     Start Velox + Cloudflare HTTPS tunnel (legacy fallback)"
    echo "  stop       Stop Velox server and Cloudflare tunnel"
    echo "  toggle     Start if stopped, or stop if already running"
    echo "  restart    Restart Velox server"
    echo "  status     Show running status and active URLs"
    echo "  build      Rebuild the frontend production bundle"
    exit 1
    ;;
esac
