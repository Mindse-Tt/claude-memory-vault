# 🧠 Claude Memory Vault — Claude Code + Codex

> English ｜ [中文文档](README.zh-CN.md)

> Give Claude Code and Codex a **persistent memory**. For Claude Code, a tiny background
> model distills what happened and files it into a structured personal vault —
> so your AI assistant stops forgetting your projects, your decisions, and your preferences.
>
> 给 Claude Code 装一套**永久记忆**。每次会话结束,后台用一个便宜的小模型把这次对话
> **提炼**并**分流归档**到一个结构化记忆库——让你的 AI 助手不再"失忆"。

![architecture](assets/architecture.png)

<p align="center"><a href="assets/architecture.svg">Editable SVG source</a></p>

<p align="center">
  <em>Zero new cost · runs on Haiku · never blocks your session · fully reversible</em><br>
  <em>零额外成本 · 用 Haiku · 不打断会话 · 可一键关停</em>
</p>

---

## The problem / 痛点

Every new Claude Code conversation starts from zero. It forgets your project background,
your past decisions, the bugs you already solved, and how you like to work. You re-explain
yourself, every single time.

每开一个新对话,Claude 就把之前聊的全忘了——项目背景、做过的决策、踩过的坑、你的工作习惯,
全部归零,每次都得重新交代。

## The idea / 思路

Claude Code already auto-saves a **full transcript** of every session as `jsonl`. That's a
free, complete raw-material stream. We don't need to capture anything — we just need to
**distill** it. So:

1. **Capture** is free — Claude Code already writes the transcripts.
2. A **SessionEnd hook** fires a cheap headless model (Haiku) to distill the session.
3. A **3-role team** (Archivist / Distiller / Observer) turns it into structured JSON.
4. The result is **routed** into a multi-dimensional vault, and a tiny number of durable
   facts get **promoted** into always-on memory that loads at the start of every session.
5. You **recall** anything later via the `/recall` skill, or just rely on the always-on facts.

---

## Architecture / 架构

```
┌─────────────────────────────────────────────────────────────────────────┐
│  ① CAPTURE (free)   Claude Code auto-writes every session → *.jsonl       │
│                     (messages / timestamps / cwd / git branch)            │
└───────────────────────────────┬───────────────────────────────────────────┘
                                 │ session ends (SessionEnd)
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  ② TRIGGER          settings.json hook → distill.sh                        │
│   guard: MEMSYS_RUNNING? ─ yes → exit (no recursion)                       │
│          no → nohup background distill.py (non-blocking)                    │
└───────────────────────────────┬───────────────────────────────────────────┘
                                 │ stdin: {transcript_path}
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  ③ DISTILL (Haiku · 3 roles)   parse jsonl → denoise → feed model          │
│     ┌───────────┐  ┌───────────┐  ┌───────────┐                            │
│     │ Archivist │  │ Distiller │  │ Observer  │                            │
│     │ what/did/ │  │ reusable  │  │ habits/   │                            │
│     │ result    │  │ knowledge │  │ durable   │                            │
│     └─────┬─────┘  └─────┬─────┘  └─────┬─────┘                            │
│           └────── structured JSON ──────┘                                  │
│     idempotent: session_id + fingerprint · swallow errors · exit 0 always  │
└───────────────────────────────┬───────────────────────────────────────────┘
                                 │ route
        ┌────────────────────────┼─────────────────────────────┐
        ▼                        ▼                              ▼
┌────────────────────────────────────────────┐   ┌──────────────────────────┐
│  ④ VAULT  ~/.claude/memory-vault/            │   │  PROMOTE (few durable)   │
│   daily/ · projects/ · knowledge/            │   │  project memory dir      │
│   preferences/ · resume/ · weekly/  +INDEX   │   │  auto-*.md + MEMORY.md   │
│                                              │   │  → auto-loaded each       │
│   weekly consolidation every 7 days ◀────────┼── │     session               │
└────────────────────────────────────────────┘   └──────────────────────────┘
        │                                                       │
        └───────────────────────┬───────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  ⑤ RECALL (two channels)                                                   │
│   always-on  → auto-*.md loaded at startup; Claude just knows (no call)    │
│   retrieval  → /recall skill: read INDEX, then grep the vault on demand    │
└─────────────────────────────────────────────────────────────────────────┘
```

One sentence: **session → free jsonl → SessionEnd hook → Haiku 3-role distill →
routed into 6 vault dimensions + top facts promoted to always-on memory → recalled
anytime.**

---

## Quickstart / 快速开始

**Requirements**: [Claude Code](https://claude.com/claude-code), Python 3, a working `claude` CLI.

```bash
git clone https://github.com/Mindse-Tt/claude-memory-vault.git
cd claude-memory-vault
bash install.sh
```

### Codex

The Codex adapter is not a Claude hook copy. It reads Codex's own session JSONL,
distills with an ephemeral `codex exec` process, and writes to a separate
`~/.codex/memory-vault`. It also enables native Memories and installs a
cross-provider recall skill:

```bash
git clone https://github.com/Mindse-Tt/claude-memory-vault.git
cd claude-memory-vault
bash install-codex.sh
```

Restart Codex after installation. New conversations can then reuse locally
stored memories automatically. You can also ask Codex to recall Claude history;
the installed skill searches both the Codex vault and existing Claude vaults.

To avoid relying on a session-end event that Codex does not expose, the adapter
uses two complementary triggers:

- a macOS LaunchAgent runs every day at **02:10**, processing at most **8**
  sessions that have been idle for at least 60 minutes;
- a Codex `SessionStart` hook performs a bounded two-session backlog sweep.

Both paths are idempotent. The headless distiller uses `codex exec --ephemeral`
with hooks disabled, so its own work is not captured as another memory session.

![Codex daily bounded distillation pipeline](assets/codex-daily-pipeline.png)

<p align="center"><a href="assets/codex-daily-pipeline.svg">Editable SVG source</a></p>

The installer backs up `~/.codex/config.toml`, preserves unrelated settings,
and enables:

```toml
[features]
memories = true

[memories]
generate_memories = true
use_memories = true
disable_on_external_context = false
```

> Codex Memories are opt-in and may be marked experimental by your installed
> Codex version. The Markdown vault remains the portable, readable fallback.
> Current instructions always override remembered context.

The installer:
- creates the Codex vault at `~/.codex/memory-vault/`
- installs the `memory-vault-recall` skill
- installs the engine under `~/.codex/memory-system/`
- adds a Codex `SessionStart` hook in `~/.codex/hooks.json`
- installs `~/Library/LaunchAgents/com.mindset.codex-memory-vault.plist`
- backs up existing Codex config, hooks, instructions, and scheduler files

Try it immediately, without waiting for a session to end:

```bash
MEMSYS_PROVIDER=codex CODEX_MEMSYS_VAULT="$HOME/.codex/memory-vault" \
  python3 distill.py --sweep --limit 8 --since-days 30 --min-idle-minutes 60
```

---

## Why two recall channels? / 为什么是两条召回通道

| Channel | Where | When it fires | Cost |
|---|---|---|---|
| **Always-on** | project memory `auto-*.md` | loaded at every session start | free (already in context) |
| **Retrieval** | `/recall` over the vault | on demand, you ask | a few greps |

On Codex, the equivalent channels are native Memories (automatic injection) and
the `memory-vault-recall` skill (explicit, inspectable retrieval across both
Codex and Claude history).

The always-on channel holds only a **handful** of durable facts (promotion is deliberately
stingy — *less is more*). Everything else is fully archived and grep-able. You get "Claude
just remembers the important stuff" **plus** "nothing is ever lost".

---

## Design guarantees / 关键设计保障

| Guarantee | How |
|---|---|
| Never blocks you | background `nohup`, all exceptions swallowed, exit code always 0 |
| No recursion blow-up | `MEMSYS_RUNNING` guard — the headless distill session won't re-trigger the hook |
| No duplicate writes | `session_id` + content fingerprint idempotency |
| Cheap | runs on Haiku; per-session cost is tiny |
| Reliable on flaky `SessionEnd` | `SessionStart --sweep` backfills any sessions the end-hook missed |
| Reversible | remove the two hooks from `settings.json` (a backup is saved on install) |

> On some environments `SessionEnd` is unreliable; the `SessionStart --sweep` mode makes the
> system robust by reprocessing anything that was missed (idempotency prevents double work).

---

## Configuration / 配置

All optional, via environment variables:

| Var | Default | Meaning |
|---|---|---|
| `MEMSYS_VAULT` | `~/.claude/memory-vault` | where the vault lives |
| `MEMSYS_AUTOMEM` | auto-detected | always-on project memory dir |
| `MEMSYS_PROJECTS` | `~/.claude/projects` | where Claude Code stores transcripts |
| `MEMSYS_MODEL` | `haiku` | model used for distillation |
| `MEMSYS_PROVIDER` | `auto` | `claude` or `codex` transcript/model adapter |
| `CODEX_MEMSYS_VAULT` | `~/.codex/memory-vault` | Codex Markdown vault |
| `CODEX_MEMSYS_SESSIONS` | `~/.codex/sessions` | Codex session JSONL root |
| `MEMSYS_DAILY_LIMIT` | `8` | maximum new sessions per scheduled run |
| `MEMSYS_SINCE_DAYS` | `30` | scheduled lookback window |
| `MEMSYS_MIN_IDLE_MINUTES` | `60` | do not summarize active sessions |

---

## Maintenance / 维护

```bash
# manually distill one transcript
python3 distill.py /path/to/transcript.jsonl

# watch the run log
tail -f ~/.claude/memory-vault/.state/distill.log

# disable: remove the two distill.sh hooks from ~/.claude/settings.json
```

Codex:

```bash
launchctl print "gui/$(id -u)/com.mindset.codex-memory-vault"
tail -f ~/.codex/memory-vault/.state/distill.log
```

---

## License

MIT © 2026. Built with Claude Code.

If this saved you from re-explaining your project for the 100th time, a ⭐ is appreciated.
