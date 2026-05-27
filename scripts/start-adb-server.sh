#!/usr/bin/env bash
set -euo pipefail

ADB_BIN="${ADB_BIN:-adb}"
ADB_SERVER_PORT="${ADB_SERVER_PORT:-5037}"

if ! command -v "$ADB_BIN" >/dev/null 2>&1; then
  echo "adb was not found. Install Android platform-tools, then run this script again." >&2
  exit 1
fi

echo "Restarting ADB on 0.0.0.0:${ADB_SERVER_PORT} so Docker can reach it..."
"$ADB_BIN" kill-server >/dev/null 2>&1 || true
"$ADB_BIN" -a -P "$ADB_SERVER_PORT" start-server

echo
echo "Connected devices:"
"$ADB_BIN" devices -l

echo
echo "ADB is ready for STF. Keep this Mac on a private trusted network while ADB is exposed."
