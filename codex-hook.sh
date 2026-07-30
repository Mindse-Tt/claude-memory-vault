#!/bin/bash
# Codex SessionStart safety net. The daily LaunchAgent is the primary trigger.
[ -n "$MEMSYS_RUNNING" ] && exit 0

SYSTEM_DIR="${CODEX_HOME:-$HOME/.codex}/memory-system"
VAULT="${CODEX_MEMSYS_VAULT:-${CODEX_HOME:-$HOME/.codex}/memory-vault}"
PY="$(command -v python3 || echo /usr/bin/python3)"
mkdir -p "$VAULT/.state"

nohup env \
  MEMSYS_PROVIDER=codex \
  CODEX_MEMSYS_VAULT="$VAULT" \
  MEMSYS_DAILY_LIMIT="${MEMSYS_START_LIMIT:-2}" \
  "$PY" "$SYSTEM_DIR/distill.py" --sweep --limit "${MEMSYS_START_LIMIT:-2}" \
  --since-days "${MEMSYS_SINCE_DAYS:-14}" --min-idle-minutes "${MEMSYS_MIN_IDLE_MINUTES:-60}" \
  >> "$VAULT/.state/hook.out" 2>&1 </dev/null &

exit 0
