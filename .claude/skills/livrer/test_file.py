# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The turn on dev, on a copy of the queue, with a fake ``gh``."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("file.py")
QUEUE = """# File

## Tenu par
libre

## Ordre prévu
1. rien

## Journal
- hier, X, #1 (a, b) : essai vert.
"""
# 1: to dev. 2: to main. 3: red checks. 4: in conflict.
FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
n = sys.argv[3]
if sys.argv[2] == "checks":
    sys.exit(1 if n == "3" else 0)
print(json.dumps({
    "number": int(n), "title": "fix: vent", "state": "OPEN", "isDraft": False,
    "baseRefName": "main" if n == "2" else "dev", "headRefOid": "f" * 40,
    "mergeable": "CONFLICTING" if n == "4" else "MERGEABLE",
    "mergeCommit": {"oid": "abcdef0123"} if os.environ.get("MERGED") else None,
}))
"""


@pytest.fixture
def queue(tmp_path, monkeypatch) -> Path:
    (tmp_path / "gh").write_text(FAKE_GH)
    (tmp_path / "gh").chmod(0o755)
    path = tmp_path / "file-dev.md"
    path.write_text(QUEUE)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("OHMYWIND_FILE_DEV", str(path))
    return path


def call(*args: str) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, SCRIPT, *args], capture_output=True, text=True, check=False
    )
    return done.returncode, done.stdout + done.stderr


def test_a_turn_from_start_to_end(queue, monkeypatch) -> None:
    code, said = call("prendre", "1", "--nom", "Vent")
    assert code == 0
    assert f"gh pr merge 1 --squash --match-head-commit {'f' * 40}" in said
    assert "Vent, #1, " in call("voir")[1]

    monkeypatch.setenv("MERGED", "1")
    assert call("rendre", "1", "--resultat", "Vu sur téléphone.")[0] == 0
    text = queue.read_text()
    assert call("voir")[1].strip() == "libre"
    last = text.rstrip().splitlines()[-1]
    assert ", Vent, #1 (fix: vent, abcdef01) : essai vert. Vu sur téléphone." in last
    # The rest of the file is untouched.
    assert text.startswith(QUEUE.rstrip("\n"))


def test_a_turn_already_taken_is_refused(queue) -> None:
    held = QUEUE.replace("libre", "Autre, #9, ce matin. Libre bientôt")
    queue.write_text(held)
    code, said = call("prendre", "1", "--nom", "Vent")
    assert code != 0 and "Autre, #9" in said
    assert queue.read_text() == held


@pytest.mark.parametrize("number,why", [("2", "main"), ("3", "CI rouge"), ("4", "conflit")])
def test_what_is_not_ready_leaves_dev_free(queue, number: str, why: str) -> None:
    code, said = call("prendre", number, "--nom", "Vent")
    assert code != 0 and why in said
    assert "gh pr merge" not in said
    assert queue.read_text() == QUEUE


def test_only_the_holder_gives_back(queue) -> None:
    call("prendre", "1", "--nom", "Vent")
    before = queue.read_text()
    assert call("rendre", "11", "--resultat", "x")[0] != 0
    assert queue.read_text() == before
