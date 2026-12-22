# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Check what an agent produced, then publish it. No model runs here.

The agents work in a job that can write nothing: they leave a patch, a few
screenshots and a structured answer. This script, taken from ``main`` and run
in a job that never executes the patched code, decides what becomes public:

- ``fix``: a branch and a draft pull request towards ``dev``, or a comment;
- ``triage``: labels from a fixed list and at most one comment.

A fix without proof is not published as a fix. The proof is an "after"
screenshot when the patch changes what the app shows, a test otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

LABELS = {
    "bug",
    "documentation",
    "duplicate",
    "enhancement",
    "good first issue",
    "help wanted",
    "invalid",
    "question",
    "wontfix",
}
NEEDS_DETAILS = "à préciser"
CAPTURES_BRANCH = "captures-agent"

# What an agent never changes: its own rules, and what runs with secrets.
PROTECTED = re.compile(
    r"^(\.github/|\.githooks/|\.claude/|\.gitmodules$|\.gitattributes$|(.*/)?CLAUDE\.md$"
    r"|(.*/)?\.npmrc$|(.*/)?wrangler\.toml$|(.*/)?Dockerfile$)"
)
# Allowed, but the reader must look: it brings in or runs other people's code.
WATCHED = re.compile(
    r"(^|/)(package(-lock)?\.json|pyproject\.toml|uv\.lock|.*\.gradle|vite\.config\.ts)$"
)
VISIBLE = re.compile(r"^packages/web/(src/.*\.(tsx|css)|src/i18n/|index\.html|public/)")
TEST = re.compile(r"(^|/)(tests?/|test_[^/]+\.py$|[^/]+\.test\.(ts|tsx|js|mjs)$)")
SECRET = re.compile(
    r"sk-ant-[\w-]{8,}|gh[opsur]_\w{20,}|github_pat_\w{20,}|hf_\w{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)
SHOT = re.compile(r"^(avant|apres)-[a-z0-9-]+\.png$")
MAX_SHOTS = 12
MAX_SHOT_BYTES = 3 * 1024 * 1024
MAX_FILES = 60


class Refused(Exception):
    """The agent's work breaks a rule: say why, publish nothing of it."""


@dataclass(frozen=True)
class Change:
    path: str
    mode: str
    status: str


def clean(text: object, limit: int = 4000) -> str:
    """Agent text made safe to post: no mention, no embedded remote image."""
    out = str(text or "").strip()[:limit]
    out = out.replace("![", "[").replace("<!--", "").replace("<img", "&lt;img")
    return re.sub(r"@(?=\w)", "@\u200b", out)


def refuse_secrets(*texts: str) -> None:
    if any(SECRET.search(t) for t in texts):
        raise Refused("le résultat contient ce qui ressemble à une clé ou un jeton")


def parse_raw(raw: str) -> list[Change]:
    """``git diff --cached --raw --no-renames -z``."""
    fields = raw.split("\0")
    return [
        Change(path=path, mode=meta.split()[1], status=meta.split()[4])
        for meta, path in zip(fields[::2], fields[1::2], strict=False)
        if meta
    ]


def check_changes(changes: list[Change]) -> None:
    if not changes:
        raise Refused("aucun fichier modifié")
    if len(changes) > MAX_FILES:
        raise Refused(f"{len(changes)} fichiers modifiés, trop pour un correctif")
    if bad := [c.path for c in changes if PROTECTED.search(c.path)]:
        raise Refused("fichiers protégés modifiés : " + ", ".join(f"`{p}`" for p in bad))
    if bad := [c.path for c in changes if c.mode in ("120000", "160000")]:
        raise Refused("lien symbolique ou sous-module : " + ", ".join(f"`{p}`" for p in bad))


def valid_shots(folder: Path) -> list[Path]:
    """The screenshots worth publishing. Anything else in the folder is ignored.

    Before/after pairs come first: they are what a reader needs when the cap cuts.
    """
    if not folder.is_dir():
        return []
    kept = [
        p
        for p in sorted(folder.iterdir())
        if SHOT.match(p.name)
        and p.is_file()
        and not p.is_symlink()
        and p.stat().st_size <= MAX_SHOT_BYTES
        and p.read_bytes()[:4] == b"\x89PNG"
    ]
    subjects = [p.name.split("-", 1)[1] for p in kept]
    # Pairs, then what only exists after; "avant" sorts after "apres", so flip.
    kept.sort(
        key=lambda p: (
            subjects.count(p.name.split("-", 1)[1]) < 2,
            p.name.split("-", 1)[1],
            p.name.startswith("apres-"),
        )
    )
    return kept[:MAX_SHOTS]


def missing_proof(changes: Iterable[Change], shots: list[Path]) -> str | None:
    paths = [c.path for c in changes]
    if any(VISIBLE.search(p) and not TEST.search(p) for p in paths):
        if not any(s.name.startswith("apres-") for s in shots):
            return "le changement se voit à l'écran, mais aucune capture ne le montre"
    elif not any(TEST.search(p) for p in paths):
        return "aucun test ne montre que le défaut est corrigé"
    return None


def bullets(items: Iterable[object]) -> str:
    return "\n".join(f"- {clean(i, 600)}" for i in items) or "- rien à signaler"


def render_shots(shots: dict[str, str]) -> str:
    """One row per subject, before and after side by side, readable on a phone."""
    rows: dict[str, dict[str, str]] = {}
    for name, url in shots.items():
        when, subject = name.removesuffix(".png").split("-", 1)
        rows.setdefault(subject, {})[when] = f'<img src="{url}" width="360">'
    lines = [f"| {k} | {v.get('avant', '')} | {v.get('apres', '')} |" for k, v in rows.items()]
    return "\n".join(["| | Avant | Après |", "|---|---|---|", *lines])


def render_body(issue: int, answer: dict, changes: list[Change], shots: dict[str, str]) -> str:
    asked = [
        f"{'✅' if r.get('done') else '❌'} {r.get('request', '')}"
        + (f" ({r['why']})" if r.get("why") else "")
        for r in answer.get("requests", [])
    ]
    parts = [
        f"Closes #{issue}",
        f"## Cause\n\n{clean(answer.get('cause'))}",
        f"## Ce qui change\n\n{bullets(answer.get('changes', []))}",
        f"## Demandes de l'issue\n\n{bullets(asked)}",
        f"## Vérifié\n\n{bullets(answer.get('verified', []))}",
        f"## Pas vérifié\n\n{bullets(answer.get('not_verified', []))}",
    ]
    if shots:
        parts.append(f"## Captures\n\n{render_shots(shots)}")
    if watched := [c.path for c in changes if WATCHED.search(c.path)]:
        parts.append(
            "## À relire de près\n\nDépendances ou outillage : "
            + ", ".join(f"`{p}`" for p in watched)
        )
    return "\n\n".join(parts)


def render_stop(answer: dict, reason: str | None, run_url: str) -> str:
    head = (
        f"Pas de correctif publié : {reason}."
        if reason
        else "Pas de correctif : il faut d'abord trancher un point."
    )
    parts = [head]
    if answer.get("cause"):
        parts.append(f"**Diagnostic.** {clean(answer['cause'])}")
    if answer.get("question"):
        parts.append(f"**Question.** {clean(answer['question'])}")
    parts.append(f"[Détail du run et travail produit]({run_url})")
    return "\n\n".join(parts)


def triage_plan(answer: dict) -> tuple[list[str], str | None, bool]:
    """Labels to add, comment to post, and whether the author must answer."""
    labels = sorted(set(answer.get("labels", [])) & LABELS)
    parts = [clean(answer.get("comment"), 1500)]
    if hints := clean(answer.get("hints"), 1500):
        parts.append(
            f"<details><summary>Pistes pour la correction</summary>\n\n{hints}\n\n</details>"
        )
    comment = "\n\n".join(p for p in parts if p) or None
    if comment:
        refuse_secrets(comment)
    return labels, comment, bool(answer.get("needs_details") and answer.get("comment"))


# --- What talks to git and GitHub -----------------------------------------


def run(*cmd: str, cwd: Path | None = None, stdin: str | None = None) -> str:
    done = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"{' '.join(cmd[:3])}: {done.stderr.strip()}")
    return done.stdout


def comment(repo: str, number: int, body: str) -> None:
    run("gh", "issue", "comment", str(number), "--repo", repo, "--body-file", "-", stdin=body)


def publish_shots(shots: list[Path], repo: str, issue: int, run_id: str) -> dict[str, str]:
    """Push the images to a branch of their own: a pull request cannot carry them."""
    if not shots:
        return {}
    tree = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "captures"
    if run("git", "ls-remote", "origin", f"refs/heads/{CAPTURES_BRANCH}"):
        run("git", "fetch", "--depth", "1", "origin", CAPTURES_BRANCH)
        run("git", "worktree", "add", "--detach", str(tree), "FETCH_HEAD")
    else:
        run("git", "worktree", "add", "--orphan", "-b", CAPTURES_BRANCH, str(tree))
    folder = f"issue-{issue}/{run_id}"
    (tree / folder).mkdir(parents=True)
    for s in shots:
        (tree / folder / s.name).write_bytes(s.read_bytes())
    run("git", "add", "-A", cwd=tree)
    # Cloudflare Pages builds every branch it sees, this one has no site.
    run("git", "commit", "-q", "-m", f"captures: issue {issue} [skip ci] [CF-Pages-Skip]", cwd=tree)
    run("git", "push", "-q", "origin", f"HEAD:refs/heads/{CAPTURES_BRANCH}", cwd=tree)
    sha = run("git", "rev-parse", "HEAD", cwd=tree).strip()
    root = f"https://raw.githubusercontent.com/{repo}/{sha}/{folder}"
    return {s.name: f"{root}/{s.name}" for s in shots}


def free_branch(issue: int) -> str:
    taken = run("git", "ls-remote", "--heads", "origin", f"fix/issue-{issue}*")
    names = [f"fix/issue-{issue}", *(f"fix/issue-{issue}-{n}" for n in range(2, 50))]
    return next(n for n in names if f"refs/heads/{n}\n" not in taken)


def publish_fix(args: argparse.Namespace) -> None:
    """Runs from the root of a checkout of the exact commit the agent started from."""
    where = args.pr or args.issue
    answer = json.loads(args.answer.read_text() or "{}")
    try:
        if not answer:
            raise Refused("le travail s'est interrompu avant la fin")
        patch = args.patch.read_text(errors="replace") if args.patch.exists() else ""
        refuse_secrets(json.dumps(answer), patch)
        if answer.get("status") != "fixed":
            comment(args.repo, where, render_stop(answer, None, args.run_url))
            return
        if not patch:
            raise Refused("aucun fichier modifié")
        run("git", "apply", "--index", "--whitespace=nowarn", str(args.patch.resolve()))
        changes = parse_raw(run("git", "diff", "--cached", "--raw", "--no-renames", "-z"))
        check_changes(changes)
        shots = valid_shots(args.shots)
        if reason := missing_proof(changes, shots):
            raise Refused(reason)
    except Refused as exc:
        comment(args.repo, where, render_stop(answer, str(exc), args.run_url))
        return

    title = clean(answer["title"], 100).splitlines()[0]
    run("git", "commit", "-q", "-s", "-m", f"{title}\n\nRefs #{args.issue}")
    branch = args.branch or free_branch(args.issue)
    # Never forced: if the branch moved meanwhile, someone else's work wins.
    run("git", "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    body = render_body(
        args.issue, answer, changes, publish_shots(shots, args.repo, args.issue, args.run_id)
    )

    if args.pr:
        comment(
            args.repo, args.pr, body.replace(f"Closes #{args.issue}", "Nouvelle version poussée.")
        )
    else:
        new = ["gh", "pr", "create", "--repo", args.repo, "--draft", "--base", "dev"]
        try:
            url = run(
                *new, "--head", branch, "--title", title, "--body-file", "-", stdin=body
            ).strip()
            comment(args.repo, args.issue, f"Correctif proposé, avec ses preuves : {url}")
        except RuntimeError as exc:
            # The repository may forbid pull requests from workflows.
            print(exc, file=sys.stderr)
            link = f"https://github.com/{args.repo}/compare/dev...{branch}?expand=1"
            comment(args.repo, args.issue, f"Correctif prêt. [Ouvrir la PR]({link})\n\n{body}")
    # A push made with the workflow's own token starts no workflow, except this way.
    run("gh", "workflow", "run", "ci.yml", "--repo", args.repo, "--ref", branch)


def publish_triage(args: argparse.Namespace) -> None:
    answer = json.loads(args.answer.read_text() or "{}")
    labels, text, needs_details = triage_plan(answer)
    if not labels and not text:
        raise SystemExit("le triage n'a rien rendu")
    edit: list[str] = []
    # One second look, never a third: a talkative author cannot spend the quota.
    if needs_details and not args.second_pass:
        run("gh", "label", "create", NEEDS_DETAILS, "--repo", args.repo, "--force",
            "--color", "FBCA04", "--description", "L'auteur doit répondre à une question")  # fmt: skip
        labels.append(NEEDS_DETAILS)
    elif args.second_pass:
        edit += ["--remove-label", NEEDS_DETAILS]
    for label in labels:
        edit += ["--add-label", label]
    if edit:
        run("gh", "issue", "edit", str(args.issue), "--repo", args.repo, *edit)
    if text:
        comment(args.repo, args.issue, text)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("what", choices=["fix", "triage"])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--answer", type=Path, required=True)
    parser.add_argument("--patch", type=Path, default=Path("none"))
    parser.add_argument("--shots", type=Path, default=Path("none"))
    parser.add_argument("--pr", type=int)
    parser.add_argument("--branch")
    parser.add_argument("--second-pass", action="store_true")
    parser.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    parser.add_argument("--run-url", default="")
    args = parser.parse_args(argv)
    (publish_fix if args.what == "fix" else publish_triage)(args)


if __name__ == "__main__":
    main()
