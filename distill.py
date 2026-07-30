#!/usr/bin/env python3
"""
Claude Memory Vault · Distillation Engine
记忆中枢 · 提炼引擎

Reads one Claude Code session transcript (jsonl) -> asks a cheap headless model
(Haiku) to distill it with a 3-role "agent team" -> routes the result into a
multi-dimensional personal memory vault, and promotes a tiny number of durable
facts into always-on auto-memory.

读取一次会话的 transcript(jsonl) -> 调 Haiku 无头模型用「三角色」提炼
-> 分流写入记忆库的多个维度, 并把极少数耐久事实提升到常驻 auto-memory。

Design principles / 设计原则:
- Never interrupt the user's session: swallow all exceptions, always exit 0.
- Idempotent: dedupe by session_id + content fingerprint.
- Recursion-safe: set MEMSYS_RUNNING=1 when calling claude -p so the hook skips.
- Cheap: uses Haiku; per-session cost is tiny.

Config via environment variables / 通过环境变量配置:
  MEMSYS_VAULT     vault dir         (default ~/.claude/memory-vault)
  MEMSYS_AUTOMEM   auto-memory dir   (default auto-detected project memory dir)
  MEMSYS_PROJECTS  projects glob root(default ~/.claude/projects)
  MEMSYS_MODEL     model             (default haiku)

Standalone (test):  python3 distill.py <transcript.jsonl>
Hook mode:          reads SessionEnd JSON (with transcript_path) from stdin.
"""
import argparse
import os, sys, json, re, hashlib, subprocess, shutil, datetime, glob, tempfile

HOME = os.path.expanduser("~")

PROVIDER = os.environ.get("MEMSYS_PROVIDER", "auto").lower()
if PROVIDER == "auto":
    PROVIDER = "codex" if "CODEX_MEMSYS_VAULT" in os.environ else "claude"

DEFAULT_VAULT = os.path.join(HOME, ".codex" if PROVIDER == "codex" else ".claude", "memory-vault")
VAULT = os.environ.get(
    "CODEX_MEMSYS_VAULT" if PROVIDER == "codex" else "MEMSYS_VAULT",
    os.environ.get("MEMSYS_VAULT", DEFAULT_VAULT),
)
STATE = os.path.join(VAULT, ".state")
LOG = os.path.join(STATE, "distill.log")
PROCESSED = os.path.join(STATE, "processed.json")
DEFAULT_SESSIONS_ROOT = os.path.join(HOME, ".codex", "sessions") if PROVIDER == "codex" else os.path.join(HOME, ".claude", "projects")
PROJECTS_ROOT = os.environ.get(
    "CODEX_MEMSYS_SESSIONS" if PROVIDER == "codex" else "MEMSYS_PROJECTS",
    os.environ.get("MEMSYS_PROJECTS", DEFAULT_SESSIONS_ROOT),
)


def _home_slug():
    """Claude Code names project dirs by replacing '/' with '-' in the cwd."""
    return HOME.replace("/", "-")


def _detect_automem():
    """Find the always-on project memory dir (the one auto-loaded each session)."""
    env = os.environ.get("MEMSYS_AUTOMEM")
    if env:
        return env
    # Prefer the project dir matching $HOME; else newest project memory holding MEMORY.md
    primary = os.path.join(PROJECTS_ROOT, _home_slug(), "memory")
    if os.path.isdir(primary):
        return primary
    cands = glob.glob(os.path.join(PROJECTS_ROOT, "*", "memory"))
    cands = [c for c in cands if os.path.exists(os.path.join(c, "MEMORY.md"))]
    if cands:
        return max(cands, key=os.path.getmtime)
    return primary  # may not exist yet; promotion is skipped if absent


AUTO_MEM_DIR = _detect_automem()
AUTO_MEM_INDEX = os.path.join(AUTO_MEM_DIR, "MEMORY.md")

DIGEST_BUDGET = 18000      # max transcript chars fed to the model
PER_MSG_CAP = 1200         # truncate a single message
MODEL = os.environ.get("MEMSYS_MODEL", "")
CALL_TIMEOUT = 150


def log(msg):
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{_now_iso()}] {msg}\n")
    except Exception:
        pass


def _now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _today():
    return datetime.datetime.now().strftime("%Y-%m-%d")


def find_claude():
    c = shutil.which("claude")
    if c:
        return c
    for p in [
        os.path.join(HOME, ".claude", "local", "claude"),
        "/usr/local/bin/claude",
        "/opt/homebrew/bin/claude",
    ]:
        if os.path.exists(p):
            return p
    return None


def find_codex():
    c = shutil.which("codex")
    if c:
        return c
    for p in ["/usr/local/bin/codex", "/opt/homebrew/bin/codex"]:
        if os.path.exists(p):
            return p
    return None


def find_model_cli():
    return find_codex() if PROVIDER == "codex" else find_claude()


# ---------- transcript parsing ----------

def _text_from_content(content):
    """Extract plain text from message.content, dropping tool noise & injections."""
    if content is None:
        return ""
    if isinstance(content, str):
        return _clean(content)
    if isinstance(content, list):
        parts = []
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") in ("text", "input_text", "output_text"):
                parts.append(_clean(b.get("text", "")))
            # skip tool_use / tool_result / thinking / image
        return "\n".join(p for p in parts if p)
    return ""


def _clean(s):
    if not s:
        return ""
    s = re.sub(r"<system-reminder>.*?</system-reminder>", "", s, flags=re.S)
    return s.strip()


def _parse_claude_line(d, meta):
    if d.get("type") not in ("user", "assistant"):
        return None
    m = d.get("message")
    if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
        return None
    meta["cwd"] = meta["cwd"] or d.get("cwd")
    meta["branch"] = meta["branch"] or d.get("gitBranch")
    meta["session_id"] = meta["session_id"] or d.get("sessionId")
    return m.get("role"), _text_from_content(m.get("content")), d.get("timestamp")


def _parse_codex_line(d, meta):
    dtype, payload = d.get("type"), d.get("payload") or {}
    if dtype == "session_meta":
        meta["cwd"] = meta["cwd"] or payload.get("cwd")
        meta["session_id"] = meta["session_id"] or payload.get("id") or payload.get("session_id")
        return None
    if dtype != "response_item" or payload.get("type") != "message":
        return None
    role = payload.get("role")
    if role not in ("user", "assistant"):
        return None
    text = _text_from_content(payload.get("content"))
    # App-generated context is infrastructure noise, not user memory.
    if role == "user" and (
        text.lstrip().startswith("<environment_context>")
        or text.lstrip().startswith("<developer")
        or text.lstrip().startswith("<permissions")
    ):
        return None
    return role, text, d.get("timestamp")


def parse_transcript(path):
    msgs = []
    meta = {"cwd": None, "branch": None, "session_id": None}
    first_ts = last_ts = None
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                item = _parse_codex_line(d, meta) if d.get("type") in ("session_meta", "response_item") else _parse_claude_line(d, meta)
                if not item:
                    continue
                role, text, ts = item
                if ts:
                    if first_ts is None:
                        first_ts = ts
                    last_ts = ts
                if not text:
                    continue
                if len(text) > PER_MSG_CAP:
                    text = text[:PER_MSG_CAP] + " …(truncated)"
                msgs.append((role, text))
    except FileNotFoundError:
        log(f"transcript not found: {path}")
    return {
        "messages": msgs,
        "cwd": meta["cwd"] or HOME,
        "branch": meta["branch"],
        "session_id": meta["session_id"],
        "first_ts": first_ts,
        "last_ts": last_ts,
    }


def build_digest(messages):
    """Join into feed text; when over budget, keep head (intent) + tail (result)."""
    lines = [("User" if r == "user" else "Assistant") + ": " + t for r, t in messages]
    full = "\n\n".join(lines)
    if len(full) <= DIGEST_BUDGET:
        return full
    head = full[: int(DIGEST_BUDGET * 0.35)]
    tail = full[-int(DIGEST_BUDGET * 0.6):]
    return head + "\n\n…(middle omitted)…\n\n" + tail


def project_slug(cwd):
    base = os.path.basename(cwd.rstrip("/")) or "home"
    base = re.sub(r"[^\w一-鿿\-]+", "-", base).strip("-")
    return base or "home"


# ---------- distillation ----------

PROMPT_TMPL = """You are the distillation team for a personal "memory vault", three roles
collaborating to distill the full session below between me (the user) and an AI assistant.

[Archivist] Objectively record what this session actually did and what resulted.
[Distiller] Compress the process into reusable knowledge (solutions/decisions/pitfalls).
[Observer]  Note the user's working habits/preferences/feedback, and durable facts.

Output ONLY one JSON object (no explanation, no markdown fences), with fields:
{{
  "title": "one-line title (<=10 words)",
  "project": "{project}",
  "summary": ["3-5 key points of this session, each short"],
  "decisions": ["key decisions made, [] if none"],
  "knowledge": [{{"topic":"tag", "note":"reusable solution/pitfall, short"}}],
  "preferences": ["observed user habits/preferences/feedback, [] if none"],
  "achievements": ["resume-worthy outcomes, verb-first, quantified, [] if none"],
  "skills": ["tech/tools/methods shown, words or short phrases"],
  "durable_facts": [{{"slug":"kebab-case-slug", "desc":"fact worth remembering every session, short, 0-2 items, less is more"}}]
}}

Session cwd: {cwd}  branch: {branch}
=== SESSION START ===
{digest}
=== SESSION END ==="""


def _run_claude(claude_bin, prompt):
    model_args = ["--model", MODEL] if MODEL else []
    proc = subprocess.run(
        [claude_bin, "-p", *model_args, "--output-format", "json"],
        input=prompt, capture_output=True, text=True, timeout=CALL_TIMEOUT,
        env={**os.environ, "MEMSYS_RUNNING": "1"},
    )
    if proc.returncode != 0:
        return None, f"model nonzero rc={proc.returncode} stderr={proc.stderr[:300]}"
    result_text = proc.stdout.strip()
    try:
        outer = json.loads(result_text)
        if isinstance(outer, dict) and "result" in outer:
            result_text = outer["result"]
    except Exception:
        pass
    return result_text, None


def _codex_schema(kind="session"):
    if kind == "weekly":
        return {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "highlights": {"type": "array", "items": {"type": "string"}},
                "progress": {"type": "array", "items": {"type": "string"}},
                "resume_worthy": {"type": "array", "items": {"type": "string"}},
                "next": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["highlights", "progress", "resume_worthy", "next"],
        }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "title": {"type": "string"},
            "project": {"type": "string"},
            "summary": {"type": "array", "items": {"type": "string"}},
            "decisions": {"type": "array", "items": {"type": "string"}},
            "knowledge": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                "properties": {"topic": {"type": "string"}, "note": {"type": "string"}},
                "required": ["topic", "note"]}},
            "preferences": {"type": "array", "items": {"type": "string"}},
            "achievements": {"type": "array", "items": {"type": "string"}},
            "skills": {"type": "array", "items": {"type": "string"}},
            "durable_facts": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                "properties": {"slug": {"type": "string"}, "desc": {"type": "string"}},
                "required": ["slug", "desc"]}},
        },
        "required": ["title", "project", "summary", "decisions", "knowledge",
                     "preferences", "achievements", "skills", "durable_facts"],
    }


def _run_codex(codex_bin, prompt, schema_kind="session"):
    schema = _codex_schema(schema_kind)
    with tempfile.TemporaryDirectory(prefix="memory-vault-") as tmp:
        schema_path = os.path.join(tmp, "schema.json")
        output_path = os.path.join(tmp, "result.json")
        with open(schema_path, "w", encoding="utf-8") as f:
            json.dump(schema, f, ensure_ascii=False)
        cmd = [
            codex_bin, "exec", "--ephemeral", "--skip-git-repo-check",
            "--ignore-user-config", "--disable", "hooks", "--sandbox", "read-only",
            "-C", HOME, "--output-schema", schema_path,
            "--output-last-message", output_path, "-",
        ]
        if MODEL:
            cmd[2:2] = ["--model", MODEL]
        proc = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True,
            timeout=CALL_TIMEOUT, env={**os.environ, "MEMSYS_RUNNING": "1"},
        )
        if proc.returncode != 0:
            return None, f"codex nonzero rc={proc.returncode} stderr={proc.stderr[-500:]}"
        try:
            return _read(output_path).strip(), None
        except Exception as e:
            return None, f"codex output error: {e}"


def distill_with_model(model_cli, parsed):
    digest = build_digest(parsed["messages"])
    if not digest.strip():
        return None
    prompt = PROMPT_TMPL.format(
        project=project_slug(parsed["cwd"]),
        cwd=parsed["cwd"],
        branch=parsed["branch"] or "-",
        digest=digest,
    )
    try:
        result_text, err = _run_codex(model_cli, prompt, "session") if PROVIDER == "codex" else _run_claude(model_cli, prompt)
    except subprocess.TimeoutExpired:
        log("model call timeout"); return None
    except Exception as e:
        log(f"model call error: {e}"); return None
    if err:
        log(err); return None
    obj = _extract_json(result_text)
    if obj is None:
        log(f"could not parse model json; head={result_text[:200]}")
    return obj


def _extract_json(text):
    if not text:
        return None
    text = re.sub(r"```$", "", re.sub(r"^```(?:json)?", "", text.strip()).strip()).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    i, j = text.find("{"), text.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(text[i:j + 1])
        except Exception:
            return None
    return None


# ---------- write dimensions ----------

def _append(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def write_outputs(obj, parsed):
    day, now = _today(), datetime.datetime.now().strftime("%H:%M")
    slug = project_slug(parsed["cwd"])
    title = obj.get("title", "(untitled)")

    # 1) daily log
    daily = os.path.join(VAULT, "daily", f"{day}.md")
    block = [f"\n## {now} · {title}  ·  `{slug}`\n"]
    if obj.get("summary"):
        block.append("**Summary**\n" + "\n".join(f"- {s}" for s in obj["summary"]) + "\n")
    if obj.get("decisions"):
        block.append("**Decisions**\n" + "\n".join(f"- {s}" for s in obj["decisions"]) + "\n")
    if not os.path.exists(daily):
        _append(daily, f"# {day} session log\n")
    _append(daily, "\n".join(block) + "\n")

    # 2) rolling project state
    proj = os.path.join(VAULT, "projects", f"{slug}.md")
    if not os.path.exists(proj):
        _append(proj, f"# Project: {slug}\n\n> cwd: `{parsed['cwd']}`\n")
    pblock = [f"\n### {day} {now} — {title}\n"]
    if obj.get("summary"):
        pblock.append("\n".join(f"- {s}" for s in obj["summary"]) + "\n")
    _append(proj, "\n".join(pblock))

    # 3) knowledge (dedup-append by topic)
    for k in obj.get("knowledge", []) or []:
        topic = (k.get("topic") or "misc").strip()
        note = (k.get("note") or "").strip()
        if not note:
            continue
        tslug = re.sub(r"[^\w一-鿿\-]+", "-", topic).strip("-") or "misc"
        kpath = os.path.join(VAULT, "knowledge", f"{tslug}.md")
        existing = _read(kpath)
        if note[:30] in existing:
            continue
        if not existing:
            _append(kpath, f"# {topic}\n")
        _append(kpath, f"\n- {note}  _( {day} · {slug} )_\n")

    # 4) preferences (global dedup-append)
    pref_path = os.path.join(VAULT, "preferences", "preferences.md")
    pref_existing = _read(pref_path)
    if not pref_existing:
        _append(pref_path, "# Working habits & preferences\n")
    for p in obj.get("preferences", []) or []:
        p = p.strip()
        if p and p[:25] not in pref_existing:
            _append(pref_path, f"- {p}  _( {day} )_\n")
            pref_existing += p

    # 5) resume material
    if obj.get("achievements"):
        ach = os.path.join(VAULT, "resume", "achievements.md")
        ach_existing = _read(ach)
        if not ach_existing:
            _append(ach, "# Achievement bank\n")
        for a in obj["achievements"]:
            a = a.strip()
            if a and a[:25] not in ach_existing:
                _append(ach, f"- {a}  _( {day} · {slug} )_\n")
                ach_existing += a
    if obj.get("skills"):
        sk = os.path.join(VAULT, "resume", "skills.md")
        sk_existing = _read(sk)
        if not sk_existing:
            _append(sk, "# Skill list\n")
        for s in obj["skills"]:
            s = s.strip()
            if s and f"`{s}`" not in sk_existing:
                _append(sk, f"- `{s}`\n")
                sk_existing += f"`{s}`"

    # 6) promote durable facts to always-on auto-memory
    promote_durable(obj.get("durable_facts", []) or [], slug)


def promote_durable(facts, slug):
    if not facts or not os.path.isdir(AUTO_MEM_DIR):
        return
    index = _read(AUTO_MEM_INDEX)
    day = _today()
    for fct in facts[:2]:
        fslug = re.sub(r"[^a-z0-9\-]+", "-", (fct.get("slug") or "").lower()).strip("-")
        desc = (fct.get("desc") or "").strip()
        if not fslug or not desc:
            continue
        fname = f"auto-{fslug}.md"
        fpath = os.path.join(AUTO_MEM_DIR, fname)
        if os.path.exists(fpath) or desc[:20] in index:
            continue
        body = (
            f"---\nname: auto-{fslug}\n"
            f"description: {desc}\nmetadata:\n  type: project\n---\n\n"
            f"{desc}\n\n_(distilled by memory-vault on {day} from `{slug}` session)_\n"
        )
        try:
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(body)
            _append(AUTO_MEM_INDEX, f"- [{fname}]({fname}) — {desc}\n")
            index += desc
            log(f"promoted durable fact: {fslug}")
        except Exception as e:
            log(f"promote error: {e}")


# ---------- index ----------

def rebuild_index():
    lines = ["# Memory Vault · Index", "", f"_last updated: {_now_iso()}_", ""]
    def section(title, pattern, reverse=False, limit=None):
        items = sorted(glob.glob(os.path.join(VAULT, pattern)), reverse=reverse)
        if limit:
            items = items[:limit]
        if items:
            lines.append(f"## {title}")
            sub = os.path.dirname(pattern)
            for p in items:
                b = os.path.basename(p)
                lines.append(f"- [{sub}/{b}]({sub}/{b})")
            lines.append("")
    section("Recent daily", "daily/*.md", reverse=True, limit=14)
    section("Projects", "projects/*.md")
    section("Knowledge", "knowledge/*.md")
    lines += ["## Other", "- [preferences/preferences.md](preferences/preferences.md)",
              "- [resume/achievements.md](resume/achievements.md) · [resume/skills.md](resume/skills.md)",
              "- weekly/ — weekly consolidation"]
    with open(os.path.join(VAULT, "INDEX.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# ---------- idempotency state ----------

def load_processed():
    try:
        return json.loads(_read(PROCESSED) or "{}")
    except Exception:
        return {}


def save_processed(d):
    try:
        with open(PROCESSED, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=0)
    except Exception:
        pass


# ---------- weekly consolidation (opportunistic) ----------

def maybe_consolidate(model_cli):
    state = load_processed()
    last = state.get("_last_consolidate")
    today = _today()
    if last:
        try:
            if (datetime.datetime.now() - datetime.datetime.strptime(last, "%Y-%m-%d")).days < 7:
                return
        except Exception:
            pass
    logs = sorted(glob.glob(os.path.join(VAULT, "daily", "*.md")), reverse=True)[:7]
    corpus = "\n\n".join(_read(p) for p in logs)
    if len(corpus.strip()) < 200:
        return
    prompt = (
        "Below are my session logs from the past week. Consolidate into a weekly JSON (JSON only):\n"
        '{"highlights":["3-6 highlights"],"progress":["per-project progress"],'
        '"resume_worthy":["resume-worthy outcomes"],"next":["suggested next steps"]}\n\n'
        + corpus[:20000]
    )
    try:
        result_text, err = _run_codex(model_cli, prompt, "weekly") if PROVIDER == "codex" else _run_claude(model_cli, prompt)
        obj = _extract_json(result_text) if not err else None
        if err:
            log(f"consolidate {err}")
    except Exception as e:
        log(f"consolidate error: {e}"); obj = None
    if obj:
        wk = datetime.datetime.now().strftime("%Y-W%U")
        parts = [f"# Weekly {wk}\n", f"_{today}_\n"]
        for k, h in [("highlights", "Highlights"), ("progress", "Progress"),
                     ("resume_worthy", "Resume-worthy"), ("next", "Next")]:
            if obj.get(k):
                parts.append(f"\n## {h}\n" + "\n".join(f"- {x}" for x in obj[k]) + "\n")
        os.makedirs(os.path.join(VAULT, "weekly"), exist_ok=True)
        with open(os.path.join(VAULT, "weekly", f"{wk}.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(parts))
        log(f"consolidated week {wk}")
    state["_last_consolidate"] = today
    save_processed(state)


# ---------- main flow ----------

def resolve_transcript():
    """Priority: argv -> stdin JSON(transcript_path) -> newest jsonl in projects."""
    if len(sys.argv) > 1 and sys.argv[1] != "--sweep" and os.path.exists(sys.argv[1]):
        return sys.argv[1]
    try:
        data = "" if sys.stdin.isatty() else sys.stdin.read()
    except Exception:
        data = ""
    if data.strip():
        try:
            tp = json.loads(data).get("transcript_path")
            if tp and os.path.exists(tp):
                return tp
        except Exception:
            pass
    pattern = os.path.join(PROJECTS_ROOT, "**", "*.jsonl") if PROVIDER == "codex" else os.path.join(PROJECTS_ROOT, "*", "*.jsonl")
    cands = glob.glob(pattern, recursive=PROVIDER == "codex")
    return max(cands, key=os.path.getmtime) if cands else None


HEADLESS_SIGNATURES = ("distillation team for a personal", "session logs from the past week")


def is_headless(parsed):
    for role, text in parsed["messages"][:2]:
        if role == "user" and any(s in text for s in HEADLESS_SIGNATURES):
            return True
    return False


def _fingerprint(parsed):
    return hashlib.md5((str(len(parsed["messages"])) + (parsed["last_ts"] or "")).encode()).hexdigest()


def process_one(path, model_cli, state):
    """Distill a single transcript. Returns 'ok' / 'skip' / 'fail'."""
    parsed = parse_transcript(path)
    if not parsed["messages"] or is_headless(parsed):
        return "skip"
    sid = parsed["session_id"] or os.path.basename(path)
    fp = _fingerprint(parsed)
    if state.get(sid) == fp:
        return "skip"
    obj = distill_with_model(model_cli, parsed)
    if not obj:
        log(f"distill produced nothing: {os.path.basename(path)}"); return "fail"
    try:
        write_outputs(obj, parsed)
        rebuild_index()
    except Exception as e:
        log(f"write error: {e}"); return "fail"
    state[sid] = fp
    save_processed(state)
    log(f"OK session={sid} title={obj.get('title','')}")
    return "ok"


def _prelude():
    if os.environ.get("MEMSYS_RUNNING"):
        return None  # recursion guard
    os.makedirs(STATE, exist_ok=True)
    model_cli = find_model_cli()
    if not model_cli:
        log(f"{PROVIDER} binary not found; abort")
        return None
    return model_cli


def main():
    model_cli = _prelude()
    if not model_cli:
        return
    path = resolve_transcript()
    if not path:
        log("no transcript resolved; abort"); return
    state = load_processed()
    process_one(path, model_cli, state)
    try:
        maybe_consolidate(model_cli)
    except Exception as e:
        log(f"consolidate wrap error: {e}")


def _session_candidates():
    pattern = os.path.join(PROJECTS_ROOT, "**", "*.jsonl") if PROVIDER == "codex" else os.path.join(PROJECTS_ROOT, "*", "*.jsonl")
    return glob.glob(pattern, recursive=PROVIDER == "codex")


def sweep(limit=0, since_days=0, min_idle_minutes=0):
    """Backfill mode: process every not-yet-distilled session (SessionStart use)."""
    model_cli = _prelude()
    if not model_cli:
        return
    now = datetime.datetime.now().timestamp()
    cands = sorted(_session_candidates(), key=os.path.getmtime, reverse=True)
    if since_days:
        cutoff = now - since_days * 86400
        cands = [p for p in cands if os.path.getmtime(p) >= cutoff]
    if min_idle_minutes:
        idle_cutoff = now - min_idle_minutes * 60
        cands = [p for p in cands if os.path.getmtime(p) <= idle_cutoff]
    state = load_processed()
    n_ok = 0
    for path in cands:
        if limit and n_ok >= limit:
            break
        try:
            if process_one(path, model_cli, state) == "ok":
                n_ok += 1
        except Exception as e:
            log(f"sweep item error {os.path.basename(path)}: {e}")
    log(f"sweep done: {n_ok} newly distilled")
    try:
        maybe_consolidate(model_cli)
    except Exception as e:
        log(f"consolidate wrap error: {e}")


if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("transcript", nargs="?")
        parser.add_argument("--sweep", action="store_true")
        parser.add_argument("--limit", type=int, default=int(os.environ.get("MEMSYS_DAILY_LIMIT", "0")))
        parser.add_argument("--since-days", type=int, default=int(os.environ.get("MEMSYS_SINCE_DAYS", "0")))
        parser.add_argument("--min-idle-minutes", type=int, default=int(os.environ.get("MEMSYS_MIN_IDLE_MINUTES", "0")))
        args = parser.parse_args()
        if args.sweep:
            sweep(args.limit, args.since_days, args.min_idle_minutes)
        else:
            main()
    except Exception as e:
        log(f"fatal: {e}")
    sys.exit(0)
