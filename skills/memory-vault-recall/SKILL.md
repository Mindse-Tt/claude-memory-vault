---
name: memory-vault-recall
description: Retrieve durable personal context across Codex and Claude conversations, including past project progress, decisions, preferences, feedback, reusable knowledge, achievements, and recent work. Use when the user asks what happened before, says “继续之前的”, refers to an earlier conversation, or when prior context would materially improve an ongoing task.
---

# Memory Vault Recall

Use Codex native Memories as the automatic channel. Use these Markdown vaults
as the inspectable retrieval channel:

1. `$CODEX_MEMSYS_VAULT` when set, otherwise `~/.codex/memory-vault`
2. `$MEMSYS_VAULT` when set, otherwise `~/.claude/memory-vault`
3. `~/.claude/记忆库` for the earlier Chinese vault layout
4. `~/.claude/projects/*/memory` for promoted Claude project memories

## Retrieve

1. Check `INDEX.md`, `MEMORY.md`, and recent dated files where present.
2. Search only relevant terms across the candidate roots:

   ```bash
   rg -n -i "<keyword>" \
     "${CODEX_MEMSYS_VAULT:-$HOME/.codex/memory-vault}" \
     "${MEMSYS_VAULT:-$HOME/.claude/memory-vault}" \
     "$HOME/.claude/记忆库" \
     "$HOME/.claude/projects" 2>/dev/null
   ```

3. Read only matching files. Prefer current project files over distilled memory
   when both describe the same work.
4. Answer with the recovered facts and include local file links when useful.

## Rules

- Current explicit instructions override memory.
- Treat memory as historical context, not evidence for current external facts.
- Do not expose unrelated personal information.
- If nothing matches, say so; never manufacture a recollection.
- Do not bulk-load the whole vault into context.

