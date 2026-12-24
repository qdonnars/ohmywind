#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Stop hook: what the turn wrote passes ruff, and no text gained an em dash.

``ruff-on-edit.sh`` only sees the Edit and Write tools, while most files are
written by shell commands. This one looks at the files instead, whichever tool
wrote them: those changed since the turn began, in the current worktree and in
the ones the turn's commands name.

Silent when all is well, and never twice in a row (``stop_hook_active``). What
was already there on ``origin/dev`` is not reported: for ruff the finding must
be new, for the dash the line must be one the branch adds.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

DEADLINE_S = 4.0
MAX_WORKTREES = 6
MAX_LINES = 12
DASH = "\N{EM DASH}"
# What the CI lints, and what it also wants formatted.
LINTED = re.compile(r"packages/[^/]+/.*\.py|(\.github/scripts|\.claude)/.*\.py")
FORMATTED = re.compile(r"packages/.*")
TEXTS = re.compile(r"packages/web/src/i18n/.*\.ts|CHANGELOG(\.en)?\.md")

_started = time.monotonic()


def execute(*command: str, cwd: Path, stdin: str | None = None) -> tuple[int, str] | None:
    """Exit code and output, or None when the command is missing or out of time."""
    left = DEADLINE_S - (time.monotonic() - _started)
    if left <= 0:
        return None
    try:
        done = subprocess.run(
            command,
            cwd=cwd,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=left,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError):
        return None
    return done.returncode, done.stdout


def run(*command: str, cwd: Path, stdin: str | None = None) -> str | None:
    """The output, None on failure. ruff exits 1 when it has something to say."""
    done = execute(*command, cwd=cwd, stdin=stdin)
    return done[1] if done and done[0] in (0, 1) else None


def turn(transcript: str) -> tuple[float, str]:
    """When the turn began, and the inputs of its tool calls as one text."""
    try:
        with open(transcript, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 8_000_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return time.time() - 3600, ""
    inputs: list[str] = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "assistant" and isinstance(content, list):
            inputs += [
                json.dumps(block.get("input"), ensure_ascii=False)
                for block in content
                if isinstance(block, dict) and block.get("type") == "tool_use"
            ]
        if entry.get("type") == "user" and not entry.get("isMeta") and _is_prompt(content):
            try:
                began = datetime.fromisoformat(entry["timestamp"]).timestamp()
            except (KeyError, ValueError):
                break
            return began, "\n".join(inputs)
    return time.time() - 3600, "\n".join(inputs)


def _is_prompt(content: object) -> bool:
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(
        isinstance(block, dict) and block.get("type") == "tool_result" for block in content
    )


def worktrees(cwd: Path, inputs: str) -> list[Path]:
    """The worktree the session is in, then those its commands name."""
    here = run("git", "rev-parse", "--show-toplevel", cwd=cwd)
    if not here:
        return []
    roots = [Path(here.strip())]
    listing = run("git", "worktree", "list", "--porcelain", cwd=cwd) or ""
    for line in listing.splitlines():
        if not line.startswith("worktree "):
            continue
        root = Path(line.removeprefix("worktree "))
        named = re.search(rf"(?<![\w-]){re.escape(root.name)}(?![\w-])", inputs)
        if named and root not in roots:
            roots.append(root)
    return roots[:MAX_WORKTREES]


def changed(root: Path, base: str, since: float) -> list[str]:
    """Files the branch changed or created, touched since the turn began."""
    tracked = run("git", "diff", "--name-only", "-z", "--diff-filter=d", base, cwd=root) or ""
    new = run("git", "ls-files", "-o", "--exclude-standard", "-z", cwd=root) or ""
    names = sorted({n for n in (tracked + new).split("\0") if n})
    kept = []
    for name in names:
        try:
            if (root / name).stat().st_mtime >= since - 1:
                kept.append(name)
        except OSError:
            continue
    return kept


def _lint(root: Path, name: str, content: str) -> list[tuple[str, int, str]] | None:
    command = ("uvx", "--offline", "ruff", "check", "--output-format", "json")
    out = run(*command, "--stdin-filename", name, "-", cwd=root, stdin=content)
    try:
        found = json.loads(out or "")
    except ValueError:
        return None
    return [(f["code"] or "syntax", f["location"]["row"], f["message"]) for f in found]


def ruff(root: Path, names: list[str], base: str) -> list[str]:
    if not names:
        return []
    problems = []
    quick = run("uvx", "--offline", "ruff", "check", "-q", *names, cwd=root)
    if quick:
        for name in names:
            now = _lint(root, name, (root / name).read_text(errors="replace"))
            if not now:
                continue
            old = run("git", "show", f"{base}:{name}", cwd=root)
            before = Counter(code for code, *_ in (_lint(root, name, old) or [])) if old else {}
            after = Counter(code for code, *_ in now)
            problems += [
                f"{name}:{row}: {code} {message}"
                for code, row, message in now
                if after[code] > before.get(code, 0)
            ]
    layout = ("uvx", "--offline", "ruff", "format", "--check", "-q")
    formatted = [n for n in names if FORMATTED.fullmatch(n)]
    if formatted and (execute(*layout, *formatted, cwd=root) or (0,))[0] == 1:
        problems += [
            f"{name}: à formater (uvx ruff format {name})"
            for name in formatted
            if (execute(*layout, name, cwd=root) or (0,))[0] == 1
        ]
    return problems


def dashes(root: Path, names: list[str], base: str) -> list[str]:
    problems = []
    for name in names:
        diff = run("git", "diff", "-U0", "--no-color", base, "--", name, cwd=root)
        if diff:
            lines = diff.splitlines()
            removed = {x[1:].strip() for x in lines if x.startswith("-") and x[:4] != "--- "}
            added = [x[1:].strip() for x in lines if x.startswith("+") and x[:4] != "+++ "]
            added = [x for x in added if x not in removed]
        elif run("git", "ls-files", "--", name, cwd=root):
            added = []
        else:  # a new file, which git diff does not show
            added = (root / name).read_text(errors="replace").splitlines()
        problems += [f"{name}: tiret cadratin : {x.strip()[:100]}" for x in added if DASH in x]
    return problems


def problems_of(cwd: Path, transcript: str, elsewhere: bool = True) -> list[str]:
    since, inputs = turn(transcript)
    out = []
    for root in worktrees(cwd, inputs if elsewhere else ""):
        base = (run("git", "merge-base", "HEAD", "origin/dev", cwd=root) or "HEAD").strip()
        names = changed(root, base or "HEAD", since)
        found = ruff(root, [n for n in names if LINTED.fullmatch(n)], base)
        found += dashes(root, [n for n in names if TEXTS.fullmatch(n)], base)
        out += [f"{root.name}/{problem}" for problem in found]
    return out


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if event.get("stop_hook_active"):
        return 0
    # An agent still at work in another worktree is not done writing there.
    alone = not any(t.get("type") == "subagent" for t in event.get("background_tasks") or [])
    problems = problems_of(Path(event.get("cwd") or "."), event.get("transcript_path") or "", alone)
    if problems:
        more = len(problems) - MAX_LINES
        lines = problems[:MAX_LINES] + ([f"et {more} autres"] if more > 0 else [])
        reason = "À corriger avant de rendre la main, dans ce que vous venez d'écrire :\n"
        print(json.dumps({"decision": "block", "reason": reason + "\n".join(lines)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
