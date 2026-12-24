# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The merge guard, run as Claude Code runs it: JSON in, JSON out, a fake ``gh``."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).parents[1] / "guard_main_merge.py"
# Pull request 10 goes to main, 20 to dev, the current branch's to main.
FAKE_GH = """#!/bin/sh
case "$3" in
  10|*/pull/10|--json) echo main ;;
  20) echo dev ;;
  *) echo "no pull request" >&2; exit 1 ;;
esac
"""


@pytest.fixture
def ask_hook(tmp_path):
    gh = tmp_path / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}

    def ask(command: str) -> str | None:
        event = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "cwd": str(tmp_path),
        }
        done = subprocess.run(
            [sys.executable, HOOK],
            input=json.dumps(event),
            capture_output=True,
            check=False,
            text=True,
            env=env,
        )
        assert done.returncode == 0, done.stderr
        if not done.stdout:
            return None
        output = json.loads(done.stdout)["hookSpecificOutput"]
        assert output["hookEventName"] == "PreToolUse" and output["permissionDecisionReason"]
        return output["permissionDecision"]

    return ask


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 10 --squash",
        "gh pr merge --squash --delete-branch 10",
        "gh pr merge 10 -s -d",
        "gh pr merge 10 -ds",
        "gh pr merge 10 --rebase",
        "gh pr merge https://github.com/o/r/pull/10 --squash",
        "gh pr merge --squash",
        "git fetch && gh pr merge 10 --squash | cat",
        "cd /tmp\ngh pr merge 10 \\\n  --squash",
        "GH_TOKEN=x gh -R o/r pr merge 10 --squash",
        "if true; then gh pr merge 10 --squash; fi",
        "bash -c 'gh pr merge 10 --squash'",
        "gh pr merge 20 --squash && gh pr merge 10 --squash",
        "gh api -X PUT repos/o/r/pulls/10/merge -f merge_method=squash",
    ],
)
def test_a_squash_into_main_is_refused(ask_hook, command: str) -> None:
    assert ask_hook(command) == "deny"


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 10 --merge",
        "gh pr merge 10",
        "gh pr merge",
        "gh pr merge 10 --auto --merge",
        'gh pr merge 10 --merge --subject "release --squash"',
        "gh api --method PUT repos/o/r/pulls/10/merge",
    ],
)
def test_a_merge_commit_into_main_is_asked(ask_hook, command: str) -> None:
    assert ask_hook(command) == "ask"


@pytest.mark.parametrize(
    "command",
    ["gh pr merge 999 --squash", "for n in 1 2; do gh pr merge $n --squash; done"],
)
def test_a_base_that_cannot_be_read_is_asked(ask_hook, command: str) -> None:
    assert ask_hook(command) == "ask"


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 20 --squash --delete-branch",
        "gh pr view 10 --json mergeable",
        "gh api repos/o/r/pulls/10/merge",
        "git merge origin/main",
        "git commit -m 'gh pr merge 10 --squash'",
        "echo gh pr merge 10 --squash",
        "cat > notes.md <<'EOF'\ngh pr merge 10 --squash\nEOF\nls",
        "ls",
        "",
    ],
)
def test_the_rest_is_left_alone(ask_hook, command: str) -> None:
    assert ask_hook(command) is None


def test_an_input_that_is_not_json_changes_nothing() -> None:
    done = subprocess.run(
        [sys.executable, HOOK], input="?", capture_output=True, text=True, check=False
    )
    assert (done.returncode, done.stdout) == (0, "")
