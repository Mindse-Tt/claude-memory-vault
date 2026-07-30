#!/bin/bash
# Daily bounded Codex history distillation.
set -u

SYSTEM_DIR="${CODEX_HOME:-$HOME/.codex}/memory-system"
VAULT="${CODEX_MEMSYS_VAULT:-${CODEX_HOME:-$HOME/.codex}/memory-vault}"
PY="$(command -v python3 || echo /usr/bin/python3)"
mkdir -p "$VAULT/.state"

exec env \
  MEMSYS_PROVIDER=codex \
  CODEX_MEMSYS_VAULT="$VAULT" \
  MEMSYS_DAILY_LIMIT="${MEMSYS_DAILY_LIMIT:-8}" \
  MEMSYS_SINCE_DAYS="${MEMSYS_SINCE_DAYS:-30}" \
  MEMSYS_MIN_IDLE_MINUTES="${MEMSYS_MIN_IDLE_MINUTES:-60}" \
  "$PY" "$SYSTEM_DIR/distill.py" --sweep \
  --limit "${MEMSYS_DAILY_LIMIT:-8}" \
  --since-days "${MEMSYS_SINCE_DAYS:-30}" \
  --min-idle-minutes "${MEMSYS_MIN_IDLE_MINUTES:-60}"
