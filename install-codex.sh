#!/bin/bash
# Memory Vault — Codex adapter installer.
set -e

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODEX_DIR="${CODEX_HOME:-$HOME/.codex}"
CONFIG="$CODEX_DIR/config.toml"
SKILL_DIR="$CODEX_DIR/skills/memory-vault-recall"
AGENTS="$CODEX_DIR/AGENTS.md"
VAULT="${CODEX_MEMSYS_VAULT:-$CODEX_DIR/memory-vault}"
SYSTEM_DIR="$CODEX_DIR/memory-system"
HOOKS="$CODEX_DIR/hooks.json"
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"
PLIST="$LAUNCH_AGENTS/com.mindset.codex-memory-vault.plist"

echo "==> Memory Vault for Codex"
echo "    repo:   $REPO_DIR"
echo "    codex:  $CODEX_DIR"
echo "    vault:  $VAULT"

mkdir -p "$CODEX_DIR" "$VAULT/.state" "$SKILL_DIR" "$SYSTEM_DIR" "$LAUNCH_AGENTS"
[ -f "$CONFIG" ] || touch "$CONFIG"

STAMP="$(date +%Y%m%d%H%M%S)"
cp "$CONFIG" "$CONFIG.bak.memory-vault.$STAMP"
[ ! -f "$AGENTS" ] || cp "$AGENTS" "$AGENTS.bak.memory-vault.$STAMP"
[ ! -f "$HOOKS" ] || cp "$HOOKS" "$HOOKS.bak.memory-vault.$STAMP"
[ ! -f "$PLIST" ] || cp "$PLIST" "$PLIST.bak.memory-vault.$STAMP"

cp "$REPO_DIR/distill.py" "$SYSTEM_DIR/distill.py"
cp "$REPO_DIR/codex-hook.sh" "$SYSTEM_DIR/codex-hook.sh"
cp "$REPO_DIR/codex-daily.sh" "$SYSTEM_DIR/codex-daily.sh"
chmod +x "$SYSTEM_DIR/distill.py" "$SYSTEM_DIR/codex-hook.sh" "$SYSTEM_DIR/codex-daily.sh"

python3 "$REPO_DIR/scripts/install_codex.py" \
  --config "$CONFIG" \
  --agents "$AGENTS" \
  --skill-source "$REPO_DIR/skills/memory-vault-recall/SKILL.md" \
  --skill-target "$SKILL_DIR/SKILL.md" \
  --hooks "$HOOKS" \
  --hook-command "bash \"$SYSTEM_DIR/codex-hook.sh\""

PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"
CODEX_BIN="$(command -v codex || true)"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.mindset.codex-memory-vault</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$SYSTEM_DIR/codex-daily.sh</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>$(dirname "$PYTHON_BIN"):$(dirname "$CODEX_BIN"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    <key>MEMSYS_PROVIDER</key>
    <string>codex</string>
    <key>CODEX_MEMSYS_VAULT</key>
    <string>$VAULT</string>
    <key>MEMSYS_DAILY_LIMIT</key>
    <string>8</string>
    <key>MEMSYS_SINCE_DAYS</key>
    <string>30</string>
    <key>MEMSYS_MIN_IDLE_MINUTES</key>
    <string>60</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>2</integer>
    <key>Minute</key>
    <integer>10</integer>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$VAULT/.state/launchd.out</string>
  <key>StandardErrorPath</key>
  <string>$VAULT/.state/launchd.err</string>
</dict>
</plist>
EOF

plutil -lint "$PLIST"
launchctl bootout "gui/$(id -u)/com.mindset.codex-memory-vault" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo ""
echo "==> Installed."
echo "    - enabled Codex native Memories"
echo "    - installed skill: memory-vault-recall"
echo "    - added durable recall guidance to: $AGENTS"
echo "    - installed Codex SessionStart backlog hook"
echo "    - scheduled bounded daily sweep: 02:10, max 8 idle sessions"
echo "    - installed engine: $SYSTEM_DIR"
echo ""
echo "Restart Codex, then ask: 你还记得我的小红书项目吗？"
echo "No personal memory was copied to Git."
