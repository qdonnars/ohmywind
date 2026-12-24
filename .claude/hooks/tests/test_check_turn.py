# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The end-of-turn check, run as Claude Code runs it, on a small repository."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

HOOK = Path(__file__).parents[1] / "check_turn.py"
DASH = "\N{EM DASH}"
DICT = "packages/web/src/i18n/fr/common.ts"
CODE = "packages/api/src/a.py"

pytestmark = pytest.mark.skipif(
    shutil.which("uvx") is None
    or subprocess.run(["uvx", "ruff", "--version"], capture_output=True, check=False).returncode
    != 0,
    reason="needs ruff through uvx",
)


def git(root: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null"]
    subprocess.run(["git", *identity, *args], cwd=root, check=True, capture_output=True)


def write(root: Path, name: str, text: str, age_s: float = 0) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if age_s:
        then = time.time() - age_s
        os.utime(path, (then, then))


@pytest.fixture
def repo(tmp_path) -> Path:
    """``origin/dev`` already holds one dash and one unused import."""
    root = tmp_path / "depot"
    root.mkdir()
    git(root, "init", "-q", "-b", "travail")
    write(root, DICT, f'export default {{\n  a: "vent {DASH} fort",\n}};\n', age_s=9999)
    write(root, CODE, "import os\n", age_s=9999)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "update-ref", "refs/remotes/origin/dev", "HEAD")
    return root


def stop(
    root: Path, commands: list[str] | None = None, active: bool = False, agents: int = 0
) -> str | None:
    """The reason given for going on, None when the turn may end."""
    now = datetime.now(UTC)
    began = datetime.fromtimestamp(now.timestamp() - 60, UTC).isoformat()
    lines = [{"type": "user", "timestamp": began, "message": {"content": "corrige"}}]
    for command in commands or []:
        block = {"type": "tool_use", "name": "Bash", "input": {"command": command}}
        lines.append({"type": "assistant", "message": {"content": [block]}})
        result = {"type": "tool_result", "content": "ok"}
        lines.append(
            {"type": "user", "timestamp": now.isoformat(), "message": {"content": [result]}}
        )
    transcript = root.parent / "t.jsonl"
    transcript.write_text("\n".join(json.dumps(line) for line in lines))
    event = {
        "hook_event_name": "Stop",
        "cwd": str(root),
        "transcript_path": str(transcript),
        "stop_hook_active": active,
        "background_tasks": [{"type": "subagent", "status": "running"}] * agents,
    }
    started = time.monotonic()
    done = subprocess.run(
        [sys.executable, HOOK], input=json.dumps(event), capture_output=True, check=False, text=True
    )
    assert time.monotonic() - started < 5
    assert done.returncode == 0, done.stderr
    if not done.stdout:
        return None
    answer = json.loads(done.stdout)
    assert answer["decision"] == "block"
    return answer["reason"]


def test_a_turn_that_wrote_nothing_is_silent(repo) -> None:
    assert stop(repo) is None


def test_what_dev_already_holds_is_not_reported(repo) -> None:
    write(repo, DICT, (repo / DICT).read_text() + 'export const b = "mer";\n')
    write(repo, CODE, "import os\n\nX = 1\n")
    assert stop(repo) is None


def test_an_added_dash_is_reported(repo) -> None:
    write(repo, DICT, (repo / DICT).read_text() + f'export const b = "mer {DASH} forte";\n')
    reason = stop(repo)
    assert reason and "mer" in reason and "vent" not in reason


def test_a_line_only_moved_is_not_an_addition(repo) -> None:
    write(repo, DICT, f'// en-tete\nexport default {{\n    a: "vent {DASH} fort",\n}};\n')
    assert stop(repo) is None


def test_a_new_changelog_counts_and_another_text_does_not(repo) -> None:
    write(repo, "docs/note.md", f"a {DASH} b\n")
    assert stop(repo) is None
    write(repo, "CHANGELOG.md", f"- vent {DASH} fort\n")
    assert "CHANGELOG.md" in (stop(repo) or "")


def test_a_new_lint_error_is_reported_even_once_committed(repo) -> None:
    write(repo, CODE, "import os\nimport sys\n")
    git(repo, "commit", "-qam", "travail")
    assert "F401" in (stop(repo) or "")


def test_a_badly_laid_out_file_is_reported(repo) -> None:
    write(repo, "packages/api/src/b.py", "x = {  'a':1 }\n")
    assert "ruff format" in (stop(repo) or "")


def test_a_file_of_an_earlier_turn_is_not_reported(repo) -> None:
    write(repo, "packages/api/src/b.py", "x = {  'a':1 }\n", age_s=3600)
    assert stop(repo) is None


def test_never_twice_in_a_row(repo) -> None:
    write(repo, "packages/api/src/b.py", "import os\n")
    assert stop(repo) is not None
    assert stop(repo, active=True) is None


def test_another_worktree_counts_when_the_commands_name_it(repo) -> None:
    git(repo, "worktree", "add", "-q", "../depot-autre", "-b", "autre")
    write(repo.parent / "depot-autre", "packages/api/src/b.py", "import os\n")
    assert stop(repo, ["ls"]) is None
    command = ["cd ../depot-autre && python x.py"]
    assert "depot-autre/" in (stop(repo, command) or "")
    assert stop(repo, command, agents=1) is None, "an agent may still be writing there"


def test_outside_a_repository_it_is_silent(tmp_path) -> None:
    (tmp_path / "ici").mkdir()
    assert stop(tmp_path / "ici") is None
