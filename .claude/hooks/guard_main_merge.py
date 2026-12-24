#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""PreToolUse hook on Bash: a merge into ``main`` is a merge commit, and is asked.

``main`` is production, and a squash there makes it diverge from ``dev``. For
each ``gh pr merge`` (or its ``gh api`` form) of the command, the base of the
pull request is read from GitHub, then:

- base ``main``, squash or rebase: refused;
- base ``main``, merge commit: the maintainer is asked;
- base that cannot be read (a variable, no network): the maintainer is asked;
- any other base: no opinion, the usual permissions apply.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys

PROTECTED = "main"
# `gh pr merge` options followed by a value, which is not the pull request.
WITH_VALUE = {"-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email"}
WITH_VALUE |= {"--match-head-commit"}
SEPARATORS = {";", "&", "&&", "|", "||", "(", ")", "{", "}", "!", "\n"}
# Words that may stand before a command, on the same line.
PREFIXES = {"do", "then", "else", "if", "while", "until", "time", "env", "command", "sudo", "nohup"}
SHELLS = {"bash", "sh", "zsh", "dash"}


def without_heredocs(command: str) -> str:
    """The text of a heredoc is data, except when a shell reads it."""
    lines, kept, end = command.split("\n"), [], None
    for line in lines:
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        kept.append(line)
        found = re.search(r"<<-?\s*(['\"]?)(\w+)\1", line)
        if found and not re.search(r"\b(bash|sh|zsh)\b[^|;&]*<<", line):
            end = found[2]
    return "\n".join(kept)


def simple_commands(command: str, depth: int = 0) -> list[list[str]]:
    """The commands of a line, as words. Those of a ``bash -c "..."`` included."""
    text = without_heredocs(command).replace("\\\n", " ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    words = list(lexer)
    out: list[list[str]] = [[]]
    for word in words:
        if word in SEPARATORS or set(word) <= set(";&|()\n"):
            out.append([])
        else:
            out[-1].append(word)
    commands = []
    for found in out:
        while found and (found[0] in PREFIXES or re.match(r"\w+=", found[0])):
            found = found[1:]
        if not found:
            continue
        commands.append(found)
        name = found[0].rsplit("/", 1)[-1]
        if depth < 3 and (name == "eval" or (name in SHELLS and "-c" in found)):
            for word in found[1:]:
                if "merge" in word:
                    commands += simple_commands(word, depth + 1)
    return commands


def merge_of(words: list[str]) -> tuple[str | None, str | None, str] | None:
    """(pull request, repository, method) of a merge command, None for any other."""
    if words[0].rsplit("/", 1)[-1] != "gh":
        return None
    repo, rest, i = None, [], 1
    while i < len(words):
        word = words[i]
        if word in ("-R", "--repo") and i + 1 < len(words):
            repo, i = words[i + 1], i + 2
        elif word.startswith("--repo="):
            repo, i = word.partition("=")[2], i + 1
        else:
            rest.append(word)
            i += 1
    if rest[:1] == ["api"]:
        found = next((re.search(r"repos/([^/]+/[^/]+)/pulls/([^/]+)/merge$", w) for w in rest
                      if "/pulls/" in w and w.endswith("/merge")), None)  # fmt: skip
        if found is None or not re.search(r"(-X|--method)[ =]?PUT\b", " ".join(rest)):
            return None  # without PUT, this address only says whether it is merged
        method = next((w.partition("=")[2] for w in rest if w.startswith("merge_method=")), "merge")
        owner = found[1] if "{" not in found[1] and "$" not in found[1] else None
        return found[2], owner, method
    if rest[:2] != ["pr", "merge"]:
        return None
    number, method, skip = None, "", False
    for word in rest[2:]:
        if skip:
            skip = False
        elif word in WITH_VALUE:
            skip = True
        elif word == "--squash" or re.fullmatch(r"-[a-z]*s[a-z]*", word):
            method = "squash"
        elif word == "--rebase" or re.fullmatch(r"-[a-z]*r[a-z]*", word):
            method = "rebase"
        elif not word.startswith("-") and number is None:
            number = word
    return number, repo, method or "merge"


def base_of(number: str | None, repo: str | None, cwd: str | None) -> str | None:
    """The branch the pull request goes to, None when GitHub does not say."""
    command = ["gh", "pr", "view", *([number] if number else []), "--json", "baseRefName"]
    command += ["-q", ".baseRefName", *(["--repo", repo] if repo else [])]
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() or None if done.returncode == 0 else None


def decide(command: str, cwd: str | None) -> tuple[str, str] | None:
    if "merge" not in command or "gh" not in command:
        return None
    try:
        commands = simple_commands(command)
    except ValueError:  # quotes the shell itself would refuse, or beyond this reader
        if re.search(r"\bgh\b.*\bpr\s+merge\b", command):
            return "ask", "Un merge que ce contrôle ne sait pas lire. Vise-t-il main ?"
        return None
    verdict = None
    for words in commands:
        merge = merge_of(words)
        if merge is None:
            continue
        number, repo, method = merge
        name = f"La PR {number}" if number else "La PR de cette branche"
        base = base_of(number, repo, cwd)
        if base == PROTECTED and method != "merge":
            return "deny", (
                f"{name} va vers main : merge commit seulement (--merge), jamais {method}. "
                "Un squash fait diverger main et dev. Voir docs/releases.md."
            )
        if base == PROTECTED:
            verdict = "ask", f"{name} va vers main : c'est une mise en production."
        elif base is None and verdict is None:
            verdict = "ask", f"{name} : impossible de lire vers quelle branche elle va."
    return verdict


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    verdict = decide(command, event.get("cwd"))
    if verdict:
        output = {
            "hookEventName": "PreToolUse",
            "permissionDecision": verdict[0],
            "permissionDecisionReason": verdict[1],
        }
        print(json.dumps({"hookSpecificOutput": output}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
