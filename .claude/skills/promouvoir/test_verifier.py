# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The release checks, on a small repository and a fake ``gh``."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("verifier.py")


def git(root: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null"]
    subprocess.run(["git", *identity, *args], cwd=root, check=True, capture_output=True)


def release(root: Path, version: str = "1.2.0", date: str = "2026-12-28", server: str = "") -> None:
    (root / "packages/web").mkdir(parents=True, exist_ok=True)
    (root / "packages/web/package.json").write_text(json.dumps({"version": version}))
    (root / "server.json").write_text(json.dumps({"version": server or version}))
    for name in ("CHANGELOG.md", "CHANGELOG.en.md"):
        (root / name).write_text(f"# Journal\n\n## {version} · {date} · Titre\n\n- a\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", "version")


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    """``origin`` with main at 1.1.0, and a dev ahead of it."""
    (tmp_path / "bin").mkdir()
    gh = tmp_path / "bin/gh"
    gh.write_text(
        '#!/bin/sh\n[ "$2" = list ] && echo \'[{"number":7,"mergeable":"MERGEABLE"}]\'\nexit 0\n'
    )
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    release(origin, "1.1.0", "2026-12-01")
    git(origin, "tag", "v1.1.0")
    git(origin, "checkout", "-q", "-b", "dev")
    git(tmp_path, "clone", "-q", str(origin), "copie")
    monkeypatch.chdir(tmp_path / "copie")
    return origin


def check(when: str, version: str = "1.2.0") -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, SCRIPT, when, version], capture_output=True, text=True, check=False
    )
    assert not done.stderr, done.stderr
    return done.returncode, done.stdout


def test_a_ready_release_passes_before_and_after(repo) -> None:
    release(repo)
    code, said = check("avant")
    assert code == 0, said
    assert "#7" in said
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "promotion", "dev")
    code, said = check("apres")
    assert code == 0, said


def test_a_squash_is_seen_afterwards(repo) -> None:
    release(repo)
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--squash", "dev")
    git(repo, "commit", "-q", "-m", "promotion")
    code, said = check("apres")
    assert code == 1 and "merge commit" in said


@pytest.mark.parametrize(
    "wrong,said",
    [
        ({"date": "Prochaine version"}, "non datée"),
        ({"server": "1.1.0"}, "server.json"),
        ({"version": "1.3.0"}, "package.json"),
    ],
)
def test_a_version_half_raised_is_refused(repo, wrong: dict, said: str) -> None:
    release(repo, **wrong)
    code, output = check("avant")
    assert code == 1 and said in output


def test_a_version_already_tagged_is_refused(repo) -> None:
    release(repo)
    git(repo, "tag", "v1.2.0")
    code, output = check("avant")
    assert code == 1 and "existe déjà" in output


def test_diverged_branches_are_refused(repo) -> None:
    release(repo)
    git(repo, "checkout", "-q", "main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "correctif direct")
    code, output = check("avant")
    assert code == 1 and "ancêtre" in output
