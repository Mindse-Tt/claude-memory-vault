#!/bin/bash
# Hook entry. Hands the transcript to the distillation engine in the background,
# returns immediately, never blocks session exit.
# 钩子入口: 把 transcript 交给提炼引擎后台处理, 立即返回, 不阻塞会话退出。
#
# Recursion guard: when the engine's own headless `claude -p` finishes,
# MEMSYS_RUNNING is set, so we skip.
# 防递归: 提炼引擎调起的 headless claude 结束时 MEMSYS_RUNNING 已置位, 直接跳过。
[ -n "$MEMSYS_RUNNING" ] && exit 0

INPUT="$(cat)"          # SessionEnd passes JSON (with transcript_path) on stdin
MODE="$1"               # "--sweep" for SessionStart backfill; empty for SessionEnd

PY="$(command -v python3 || echo /usr/bin/python3)"
SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/distill.py"
LOGDIR="${MEMSYS_VAULT:-$HOME/.claude/memory-vault}/.state"
mkdir -p "$LOGDIR"

# Background, detached from the session process group; stdin carries the transcript JSON.
nohup bash -c "printf '%s' \"\$0\" | '$PY' '$SCRIPT' $MODE >> '$LOGDIR/hook.out' 2>&1" "$INPUT" >/dev/null 2>&1 &
disown 2>/dev/null

exit 0
