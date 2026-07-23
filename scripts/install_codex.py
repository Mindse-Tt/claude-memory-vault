#!/usr/bin/env python3
"""Install the Codex adapter without overwriting unrelated configuration."""

import argparse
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
    text = set_toml_key(text, "memories", "generate_memories", "true")
    text = set_toml_key(text, "memories", "use_memories", "true")
    text = set_toml_key(text, "memories", "disable_on_external_context", "false")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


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
    args = parser.parse_args()

    update_config(os.path.abspath(args.config))
    update_agents(os.path.abspath(args.agents))
    os.makedirs(os.path.dirname(os.path.abspath(args.skill_target)), exist_ok=True)
    shutil.copyfile(args.skill_source, args.skill_target)


if __name__ == "__main__":
    main()

