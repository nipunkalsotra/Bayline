#!/bin/bash
set -euo pipefail

children=()
stop_children() {
  if ((${#children[@]})); then
    kill -TERM "${children[@]}" 2>/dev/null || true
    wait "${children[@]}" || true
  fi
}
trap stop_children EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

uvicorn --app-dir /app/mock-tools app:app --host 127.0.0.1 --port 8081 --workers 1 --no-access-log &
children+=("$!")
uvicorn agent.main:app --host 0.0.0.0 --port "${PORT:-10000}" --workers 1 \
  --timeout-graceful-shutdown 10 --no-access-log &
children+=("$!")

# Restart the whole unit if either process exits independently.
status=0
wait -n "${children[@]}" || status=$?
exit "$((status == 0 ? 1 : status))"
