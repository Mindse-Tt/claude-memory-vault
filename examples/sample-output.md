# Sample output / 提炼效果示例

What the vault looks like after a few sessions. (Illustrative, anonymized.)
记忆库跑几次之后长这样(示意,已脱敏)。

### `daily/2026-06-29.md`
```markdown
# 2026-06-29 session log

## 15:42 · Add permanent memory to Claude Code  ·  `my-app`
**Summary**
- Wired SessionEnd hook to distill transcripts in the background
- Used Haiku 3-role prompt (Archivist/Distiller/Observer) → JSON
- Routed output into daily/projects/knowledge/preferences/resume

**Decisions**
- Promote durable facts stingily (0-2 per session) to avoid context bloat
```

### `projects/my-app.md`
```markdown
# Project: my-app
> cwd: `/Users/me/code/my-app`

### 2026-06-29 15:42 — Add permanent memory to Claude Code
- Background, non-blocking, exit-0-always design
- SessionStart --sweep backfills missed sessions
```

### `knowledge/hooks.md`
```markdown
# hooks
- SessionEnd can be unreliable on some setups; pair it with a SessionStart
  --sweep backfill + idempotency for robustness  ( 2026-06-29 · my-app )
```

### Always-on memory `auto-claude-memory-vault.md`
```markdown
---
name: auto-claude-memory-vault
description: Memory vault distills every session into ~/.claude/memory-vault; recall via /recall
metadata:
  type: project
---
Memory vault distills every session into ~/.claude/memory-vault; recall via /recall.

_(distilled by memory-vault on 2026-06-29 from `my-app` session)_
```

### Using it later
```
You:    /recall how did I make the hook reliable?
Claude: You paired SessionEnd with a SessionStart --sweep backfill and made
        distillation idempotent (session_id + fingerprint), so missed sessions
        get reprocessed without double-writing. (knowledge/hooks.md, 2026-06-29)
```
