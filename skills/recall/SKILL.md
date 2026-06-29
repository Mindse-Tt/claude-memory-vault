---
name: recall
description: Quickly and accurately retrieve past interactions, project progress, reusable knowledge, working preferences, and resume material from the personal memory vault (~/.claude/memory-vault). Use when the user wants to look back at "what did I do before / where is project X / find achievements for my resume / how did I solve that problem / what's my preference on X". Can also be invoked proactively before a new task to pull relevant history.
---

# recall · Memory Vault retrieval

The personal memory vault lives at `~/.claude/memory-vault/` (override with `$MEMSYS_VAULT`),
written automatically by the SessionEnd hook after each session. Structure:

| Dir | Content | Good for |
|------|------|-----------|
| `daily/YYYY-MM-DD.md` | per-day session summaries | "what was I doing last Wednesday" |
| `projects/<slug>.md` | rolling per-project state | "where is project X" |
| `knowledge/<topic>.md` | reusable solutions/decisions/pitfalls | "how did I fix that bug", sourcing a new skill |
| `preferences/preferences.md` | working habits & feedback | "what did I say I prefer" |
| `resume/achievements.md` · `skills.md` | achievement & skill bank | resume, self-review |
| `weekly/YYYY-Www.md` | weekly consolidation | "this week/month overview" |
| `INDEX.md` | master index | read first to get the lay of the land |

## Retrieval flow (fast → precise)

1. **Read `INDEX.md` first** to see which projects/knowledge topics/recent days exist, narrowing scope.
2. **Then grep keywords** across the whole vault (use `rg -n`, fall back to `grep -rn`):
   ```bash
   rg -n "<keyword>" ~/.claude/memory-vault/ 2>/dev/null || grep -rn "<keyword>" ~/.claude/memory-vault/
   ```
   - by date:    `ls ~/.claude/memory-vault/daily/`
   - by project: `cat ~/.claude/memory-vault/projects/<slug>.md`
   - for resume: `cat ~/.claude/memory-vault/resume/achievements.md ~/.claude/memory-vault/resume/skills.md`
3. **Read only the files that matched** — don't dump everything. Answer the user's specific question concisely.
4. If the user wants a **resume/weekly/self-summary**, turn matched achievements into usable bullets (verb-first, quantified).

## Principles

- Index first, then read narrowly. Answer what was **actually asked**.
- If nothing matches, say so honestly — don't fabricate.
- For time queries, look at `daily/` filenames (they are dates) first.
- This is the *retrieval* channel; the few high-value durable facts also live in the
  always-on project memory dir (auto-loaded each session), no recall needed.
