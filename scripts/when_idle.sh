#!/usr/bin/env bash
# Runs a command only once nothing else is using the graphics card, the computer is calm
# and enough memory is free.
# Usage: scripts/when_idle.sh <command...>
set -u
MAX_LOAD=${MAX_LOAD:-10} MIN_FREE_MB=${MIN_FREE_MB:-4000} CALM_CHECKS=3
calm=0
while [ "$calm" -lt "$CALM_CHECKS" ]; do
  others=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null | wc -l)
  load=$(cut -d. -f1 /proc/loadavg)
  free_mb=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  if [ "$others" -eq 0 ] && [ "$load" -lt "$MAX_LOAD" ] && [ "$free_mb" -gt "$MIN_FREE_MB" ]; then calm=$((calm + 1)); else calm=0; fi
  sleep 4
done
echo "idle at $(date +%T), starting: $*"
exec "$@"
