#!/usr/bin/env python3
"""Install the Codex adapter without overwriting unrelated configuration."""

import argparse
import json
import os
import re
import shutil


BEGIN = "<!-- memory-vault:begin -->"
END = "<!-- memory-vault:end -->"
BLOCK = f"""{BEGIN}
## Personal memory vault

Use the `memory-vault-recall` skill when prior conversations, project history,
decisions, preferences, feedback, or ongoing work could materially improve the
answer. Search narrowly and cite the local memory file used. Explicit current
instructions override memory. Never invent a memory when no source matches.
{END}"""


def set_toml_key(text, section, key, value):
    section_re = re.compile(
        rf"(?ms)^\[{re.escape(section)}\]\s*$.*?(?=^\[|\Z)"
    )
    match = section_re.search(text)
    assignment = f"{key} = {value}"
    if not match:
        suffix = "" if not text or text.endswith("\n") else "\n"
        return text + suffix + f"\n[{section}]\n{assignment}\n"

    body = match.group(0)
    key_re = re.compile(rf"(?m)^\s*{re.escape(key)}\s*=.*$")
    if key_re.search(body):
        body = key_re.sub(assignment, body)
    else:
        body = body.rstrip() + "\n" + assignment + "\n"
    return text[: match.start()] + body + text[match.end() :]


def update_config(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    text = set_toml_key(text, "features", "memories", "true")
    text = set_toml_key(text, "features", "hooks", "true")
    text = set_toml_key(text, "memories", "generate_memories", "true")
    text = set_toml_key(text, "memories", "use_memories", "true")
    text = set_toml_key(text, "memories", "disable_on_external_context", "false")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def update_hooks(path, command):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}
    hooks = data.setdefault("hooks", {})
    starts = hooks.setdefault("SessionStart", [])
    managed = {
        "matcher": "startup|resume",
        "hooks": [{
            "type": "command",
            "command": command,
            "timeout": 10,
            "statusMessage": "Checking recent memory backlog",
        }],
    }
    starts = [
        item for item in starts
        if "memory-system/codex-hook.sh" not in json.dumps(item, ensure_ascii=False)
    ]
    starts.append(managed)
    hooks["SessionStart"] = starts
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def update_agents(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    managed_re = re.compile(
        re.escape(BEGIN) + r".*?" + re.escape(END), flags=re.S
    )
    if managed_re.search(text):
        text = managed_re.sub(BLOCK, text)
    else:
        text = text.rstrip() + ("\n\n" if text.strip() else "") + BLOCK + "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--agents", required=True)
    parser.add_argument("--skill-source", required=True)
    parser.add_argument("--skill-target", required=True)
    parser.add_argument("--hooks")
    parser.add_argument("--hook-command")
    args = parser.parse_args()

    update_config(os.path.abspath(args.config))
    update_agents(os.path.abspath(args.agents))
    if args.hooks and args.hook_command:
        update_hooks(os.path.abspath(args.hooks), args.hook_command)
    os.makedirs(os.path.dirname(os.path.abspath(args.skill_target)), exist_ok=True)
    shutil.copyfile(args.skill_source, args.skill_target)


if __name__ == "__main__":
    main()
