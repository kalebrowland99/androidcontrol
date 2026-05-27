#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"

detect_ip() {
  local iface ip

  iface="$(route get default 2>/dev/null | awk '/interface:/ {print $2; exit}')"
  if [ -n "${iface:-}" ]; then
    ip="$(ipconfig getifaddr "$iface" 2>/dev/null || true)"
    if [ -n "$ip" ]; then
      printf '%s\n' "$ip"
      return 0
    fi
  fi

  for iface in en0 en1 en2; do
    ip="$(ipconfig getifaddr "$iface" 2>/dev/null || true)"
    if [ -n "$ip" ]; then
      printf '%s\n' "$ip"
      return 0
    fi
  done

  return 1
}

if [ -f ".env" ]; then
  set -a
  # shellcheck disable=SC1091
  . ".env"
  set +a
fi

if [ -z "${STF_PUBLIC_IP:-}" ]; then
  STF_PUBLIC_IP="$(detect_ip)"
  export STF_PUBLIC_IP
fi

if [ -z "${STF_PUBLIC_IP:-}" ]; then
  echo "Could not detect LAN IP. Set STF_PUBLIC_IP in .env and try again." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "docker was not found. Install Docker Desktop or add its CLI to PATH." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "Starting Docker Desktop..."
  open -a Docker

  for _ in $(seq 1 24); do
    if docker info >/dev/null 2>&1; then
      break
    fi
    sleep 5
  done
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker did not become ready. Open Docker Desktop and try again." >&2
  exit 1
fi

start_group_control() {
  local pid_file=".group-control.pid"
  local log_file="group-control.log"

  if [ -f "$pid_file" ]; then
    local old_pid
    old_pid="$(cat "$pid_file" 2>/dev/null || true)"
    if [ -n "$old_pid" ] && kill -0 "$old_pid" >/dev/null 2>&1; then
      echo "Group Control is already running on http://127.0.0.1:7210"
      return 0
    fi
  fi

  echo "Starting Group Control backend on http://127.0.0.1:7210..."
  python3 ./scripts/group-control-server.py --host 0.0.0.0 --port 7210 --no-open >"$log_file" 2>&1 &
  echo "$!" > "$pid_file"
}

echo "Starting ADB..."
./scripts/start-adb-server.sh

echo
start_group_control

echo
echo "Starting STF with STF_PUBLIC_IP=${STF_PUBLIC_IP}..."
docker compose up -d

echo
docker compose ps

STF_URL="http://${STF_PUBLIC_IP}:7100"

echo
echo "STF URL: ${STF_URL}"
echo "Batch Control backend: http://${STF_PUBLIC_IP}:7210"
echo "Recent STF device status:"
docker compose logs --no-color stf |
  python3 -c "import sys; lines=sys.stdin.read().splitlines(); print('registered', sum('Registered device' in line for line in lines)); print('fully_operational', sum('Fully operational' in line for line in lines)); print('errors', sum((' ERR/' in line or ' FTL/' in line) for line in lines))"

echo
echo "Waiting for STF, then opening your browser at ${STF_URL}..."
for _ in $(seq 1 45); do
  if curl -sf -o /dev/null "http://127.0.0.1:7100" 2>/dev/null; then
    open "$STF_URL"
    echo "Opened ${STF_URL}"
    exit 0
  fi
  sleep 2
done

open "$STF_URL"
echo "Opened ${STF_URL} (STF may still be starting — refresh if needed)"
