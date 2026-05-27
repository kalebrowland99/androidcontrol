#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "Starting Android Farm (STF + Batch Control)..."
echo

./start.sh

echo
echo "Done. You can close this window when finished."
