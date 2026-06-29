#!/bin/bash
# Claude Memory Vault — installer
# Wires the SessionStart (backfill) + SessionEnd (per-session) hooks into
# ~/.claude/settings.json, creates the vault, and installs the /recall skill.
#
# Safe & reversible: backs up settings.json first; uninstall = remove the two hooks.
set -e

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_DIR="$HOME/.claude"
SETTINGS="$CLAUDE_DIR/settings.json"
VAULT="${MEMSYS_VAULT:-$CLAUDE_DIR/memory-vault}"

echo "==> Claude Memory Vault installer"
echo "    repo:     $REPO_DIR"
echo "    vault:    $VAULT"

# 1) dirs
mkdir -p "$VAULT/.state" "$CLAUDE_DIR/skills/recall"
chmod +x "$REPO_DIR/distill.sh" "$REPO_DIR/distill.py"

# 2) install /recall skill
cp "$REPO_DIR/skills/recall/SKILL.md" "$CLAUDE_DIR/skills/recall/SKILL.md"
echo "    installed skill: /recall"

# 3) wire hooks into settings.json (Python does the JSON merge safely)
[ -f "$SETTINGS" ] || echo '{}' > "$SETTINGS"
cp "$SETTINGS" "$SETTINGS.bak.$(date +%Y%m%d%H%M%S)"

REPO_DIR="$REPO_DIR" python3 - "$SETTINGS" <<'PY'
import json, os, sys
settings_path = sys.argv[1]
repo = os.environ["REPO_DIR"]
with open(settings_path) as f:
    s = json.load(f)
hooks = s.setdefault("hooks", {})
def ensure(event, cmd):
    arr = hooks.setdefault(event, [])
    for grp in arr:
        for h in grp.get("hooks", []):
            if "distill.sh" in h.get("command", ""):
                h["command"] = cmd  # update path in place
                return
    arr.append({"hooks": [{"type": "command", "command": cmd}]})
ensure("SessionStart", f'bash "{repo}/distill.sh" --sweep')
ensure("SessionEnd",   f'bash "{repo}/distill.sh"')
with open(settings_path, "w") as f:
    json.dump(s, f, ensure_ascii=False, indent=2)
print("    wired hooks: SessionStart(--sweep) + SessionEnd")
PY

echo ""
echo "==> Done. New Claude Code sessions will auto-distill into: $VAULT"
echo "    Try it now (no need to wait for a session to end):"
echo "      python3 \"$REPO_DIR/distill.py\" --sweep"
echo "    Then ask Claude:  /recall  what did I work on this week?"
echo ""
echo "    Uninstall: remove the two 'distill.sh' hooks from $SETTINGS"
