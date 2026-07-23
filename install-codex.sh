#!/bin/bash
# Memory Vault — Codex adapter installer.
set -e

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODEX_DIR="${CODEX_HOME:-$HOME/.codex}"
CONFIG="$CODEX_DIR/config.toml"
SKILL_DIR="$CODEX_DIR/skills/memory-vault-recall"
AGENTS="$CODEX_DIR/AGENTS.md"
VAULT="${CODEX_MEMSYS_VAULT:-$CODEX_DIR/memory-vault}"

echo "==> Memory Vault for Codex"
echo "    repo:   $REPO_DIR"
echo "    codex:  $CODEX_DIR"
echo "    vault:  $VAULT"

mkdir -p "$CODEX_DIR" "$VAULT/.state" "$SKILL_DIR"
[ -f "$CONFIG" ] || touch "$CONFIG"

STAMP="$(date +%Y%m%d%H%M%S)"
cp "$CONFIG" "$CONFIG.bak.memory-vault.$STAMP"
[ ! -f "$AGENTS" ] || cp "$AGENTS" "$AGENTS.bak.memory-vault.$STAMP"

python3 "$REPO_DIR/scripts/install_codex.py" \
  --config "$CONFIG" \
  --agents "$AGENTS" \
  --skill-source "$REPO_DIR/skills/memory-vault-recall/SKILL.md" \
  --skill-target "$SKILL_DIR/SKILL.md"

echo ""
echo "==> Installed."
echo "    - enabled Codex native Memories"
echo "    - installed skill: memory-vault-recall"
echo "    - added durable recall guidance to: $AGENTS"
echo ""
echo "Restart Codex, then ask: 你还记得我的小红书项目吗？"
echo "No personal memory was copied to Git."

