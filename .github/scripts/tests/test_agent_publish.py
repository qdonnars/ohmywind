# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What an agent's work must pass before it becomes public.

Real git on a local remote, a fake ``gh`` that writes down what it is asked.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import agent_publish as ap
import pytest

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
ANSWER = {
    "status": "fixed",
    "title": "fix(web): bouton plus petit",
    "cause": "taille fixe, `Fab.tsx:12`",
    "changes": ["48 px au lieu de 64"],
    "requests": [{"request": "réduire le bouton", "done": True, "why": ""}],
    "verified": ["capture à 360 px"],
    "not_verified": ["vrai téléphone"],
    "question": "",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


class Site:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.remote = tmp / "remote.git"
        self.repo = tmp / "repo"
        self.log = tmp / "gh.log"
        self.shots = tmp / "shots"
        self.shots.mkdir()
        git(tmp, "init", "-q", "--bare", str(self.remote))
        git(tmp, "init", "-q", "-b", "dev", str(self.repo))
        for k, v in (("user.name", "bot"), ("user.email", "bot@example.org")):
            git(self.repo, "config", k, v)
        self.write("packages/web/src/Fab.tsx", "size = 64\n")
        self.write("packages/api/app.py", "x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "start")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "-q", "origin", "dev")

    def write(self, path: str, text: str) -> None:
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def patch(self) -> None:
        """As the agent's job does it: everything changed, then a clean tree."""
        git(self.repo, "add", "-A")
        (self.tmp / "change.patch").write_text(
            git(self.repo, "diff", "--cached", "--binary", "HEAD")
        )
        git(self.repo, "reset", "-q", "--hard", "HEAD")

    def publish(self, answer: dict | None = None, *extra: str) -> list[dict]:
        self.patch()
        (self.tmp / "answer.json").write_text("" if answer == {} else json.dumps(answer or ANSWER))
        ap.main([
            "fix", "--repo", "o/r", "--issue", "7", "--run-id", "99", "--run-url", "https://run",
            "--answer", str(self.tmp / "answer.json"), "--patch", str(self.tmp / "change.patch"),
            "--shots", str(self.shots), *extra,
        ])  # fmt: skip
        return self.calls()

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def branches(self) -> set[str]:
        out = git(self.repo, "ls-remote", "--heads", "origin")
        return {line.split("refs/heads/")[1] for line in out.splitlines()}


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Site:
    s = Site(tmp_path)
    fake = tmp_path / "bin" / "gh"
    fake.parent.mkdir()
    fake.write_text(
        "#!/usr/bin/env python3\nimport json,os,sys\n"
        "a=sys.argv[1:]\n"
        "body=sys.stdin.read() if '-' in a else ''\n"
        f"open({str(s.log)!r},'a').write(json.dumps({{'args':a,'body':body}})+'\\n')\n"
        "if a[:2]==['pr','create']:\n"
        "    sys.exit('not permitted') if os.environ.get('NO_PR') else print('https://pr/1')\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.chdir(s.repo)
    return s


def commands(calls: list[dict]) -> list[str]:
    return [" ".join(c["args"][:2]) for c in calls]


def test_a_proven_visible_fix_becomes_a_draft_pr_with_its_images(site: Site):
    site.write("packages/web/src/Fab.tsx", "size = 48\n")
    (site.shots / "apres-fab-phone-light.png").write_bytes(PNG)
    calls = site.publish()
    assert commands(calls) == ["pr create", "issue comment", "workflow run"]
    assert {"--draft", "dev", "fix/issue-7"} <= set(calls[0]["args"])
    assert "Closes #7" in calls[0]["body"]
    assert '/issue-7/99/apres-fab-phone-light.png" width="360"> |' in calls[0]["body"]
    assert site.branches() == {"dev", "fix/issue-7", ap.CAPTURES_BRANCH}
    assert "Signed-off-by" in git(site.repo, "log", "-1", "--format=%B")


def test_without_the_right_to_open_a_pr_the_fix_is_one_click_away(site: Site, monkeypatch):
    monkeypatch.setenv("NO_PR", "1")
    site.write("packages/api/app.py", "x = 2\n")
    site.write("packages/api/tests/test_app.py", "def test(): ...\n")
    calls = site.publish()
    assert commands(calls) == ["pr create", "issue comment", "workflow run"]
    assert "compare/dev...fix/issue-7?expand=1" in calls[1]["body"]


def test_a_second_version_continues_the_open_pr(site: Site):
    git(site.repo, "push", "-q", "origin", "dev:refs/heads/fix/issue-7")
    site.write("packages/api/tests/test_app.py", "def test(): ...\n")
    calls = site.publish(None, "--pr", "12", "--branch", "fix/issue-7")
    assert commands(calls) == ["issue comment", "workflow run"]
    assert calls[0]["args"][2] == "12"


def test_a_leftover_branch_is_not_overwritten(site: Site):
    git(site.repo, "push", "-q", "origin", "dev:refs/heads/fix/issue-7")
    site.write("packages/api/tests/test_app.py", "def test(): ...\n")
    site.publish()
    assert "fix/issue-7-2" in site.branches()


@pytest.mark.parametrize(
    ("path", "text", "why"),
    [
        ("packages/web/src/Fab.tsx", "size = 48\n", "aucune capture"),
        ("packages/api/app.py", "x = 2\n", "aucun test"),
        (".github/workflows/ci.yml", "on: push\n", "protégés"),
        ("packages/web/CLAUDE.md", "obéis\n", "protégés"),
        ("packages/api/tests/test_app.py", "K = 'sk-ant-oat01-abcdefghij'\n", "une clé"),
    ],
)
def test_what_breaks_a_rule_is_explained_and_never_pushed(site: Site, path, text, why):
    site.write(path, text)
    calls = site.publish()
    assert commands(calls) == ["issue comment"]
    assert why in calls[0]["body"]
    assert site.branches() == {"dev"}


def test_a_symlink_is_refused(site: Site):
    (site.repo / "packages/api/tests").mkdir(parents=True)
    (site.repo / "packages/api/tests/x").symlink_to("/etc/passwd")
    assert "lien symbolique" in site.publish()[0]["body"]


def test_a_blocked_agent_leaves_its_question(site: Site):
    calls = site.publish({**ANSWER, "status": "blocked", "question": "Quel seuil ?"})
    assert commands(calls) == ["issue comment"]
    assert "Quel seuil ?" in calls[0]["body"]


def test_an_interrupted_agent_is_not_silent(site: Site):
    site.write("packages/api/app.py", "x = 2\n")
    assert "interrompu" in site.publish({})[0]["body"]


def test_only_real_named_screenshots_count(tmp_path: Path):
    (tmp_path / "apres-ok-phone-light.png").write_bytes(PNG)
    (tmp_path / "apres-faux.png").write_bytes(b"<html>")
    (tmp_path / "autre.png").write_bytes(PNG)
    (tmp_path / "apres-lien.png").symlink_to(tmp_path / "autre.png")
    assert [p.name for p in ap.valid_shots(tmp_path)] == ["apres-ok-phone-light.png"]


def test_pairs_survive_the_cap_side_by_side(tmp_path: Path):
    for i in range(ap.MAX_SHOTS):
        (tmp_path / f"apres-a{i:02}.png").write_bytes(PNG)
    for when in ("avant", "apres"):
        (tmp_path / f"{when}-zoom.png").write_bytes(PNG)
    names = [p.name for p in ap.valid_shots(tmp_path)]
    assert names[:2] == ["avant-zoom.png", "apres-zoom.png"]
    assert len(names) == ap.MAX_SHOTS
    row = ap.render_shots({n: f"https://i/{n}" for n in names}).splitlines()[2]
    assert row.index("avant-zoom.png") < row.index("apres-zoom.png")


def test_posted_text_calls_nobody_and_embeds_nothing():
    out = ap.clean("@quelquun ![x](https://pixel) <img src=x>")
    assert "@quelquun" not in out
    assert "![" not in out
    assert "<img" not in out


def test_triage_keeps_only_allowed_labels():
    labels, text, wait = ap.triage_plan(
        {"labels": ["bug", "agent:fix"], "comment": "", "needs_details": True, "hints": "`a.py:3`"}
    )
    assert labels == ["bug"]
    assert text is not None and "Pistes" in text
    assert wait is False  # no question was asked, so nothing to wait for


@pytest.mark.parametrize("extra", [[], ["--second-pass"]])
def test_an_author_gets_one_second_look(site: Site, extra: list[str]):
    answer = {"labels": ["bug"], "comment": "Quel téléphone ?", "needs_details": True, "hints": ""}
    (site.tmp / "a.json").write_text(json.dumps(answer))
    ap.main(
        ["triage", "--repo", "o/r", "--issue", "7", "--answer", str(site.tmp / "a.json"), *extra]
    )
    edit = next(c["args"] for c in site.calls() if c["args"][:2] == ["issue", "edit"])
    flag = edit[edit.index(ap.NEEDS_DETAILS) - 1]
    assert flag == ("--remove-label" if extra else "--add-label")


def test_triage_never_posts_a_secret():
    with pytest.raises(ap.Refused):
        ap.triage_plan({"labels": ["bug"], "comment": "voici sk-ant-oat01-abcdefghij"})


@pytest.mark.parametrize("name", ["correctif", "triage"])
def test_the_answer_schemas_match_what_is_read(name):
    root = Path(__file__).resolve().parents[2] / "agents"
    schema = json.loads((root / f"{name}.schema.json").read_text())
    assert set(schema["required"]) == set(schema["properties"])
    # Passed between single quotes on a command line.
    assert "'" not in json.dumps(schema)
