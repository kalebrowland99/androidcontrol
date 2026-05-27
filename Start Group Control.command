#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"

echo "Starting Android Farm Group Control..."
echo

python3 ./scripts/group-control-server.py

echo
echo "Group Control stopped. You can close this window."
