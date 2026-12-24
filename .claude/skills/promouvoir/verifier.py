#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What docs/releases.md asks before and after a promotion, checked, never done.

    verifier.py avant 1.17.0   # on origin/dev, before asking for the merge
    verifier.py apres 1.17.0   # on origin/main, before tagging

Reads git and GitHub, changes nothing. Exits 1 when something is missing.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

JOURNALS = ("CHANGELOG.md", "CHANGELOG.en.md")


def out(*command: str) -> str | None:
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def show(ref: str, path: str) -> str:
    return out("git", "show", f"{ref}:{path}") or ""


def content_problems(ref: str, version: str) -> list[str]:
    """The four places that carry the version, and the date in the two journals."""
    problems = []
    for path in ("packages/web/package.json", "server.json"):
        found = json.loads(show(ref, path) or "{}").get("version")
        if found != version:
            problems.append(f"{path} : version {found}")
    dates = set()
    for path in JOURNALS:
        head = re.search(r"^## (.+)$", show(ref, path), re.MULTILINE)
        parts = head[1].split(" · ") if head else []
        if len(parts) < 3 or parts[0] != version:
            problems.append(
                f"{path} : la première section est « {head[1] if head else 'absente'} »"
            )
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]):
            problems.append(f"{path} : section non datée (« {parts[1]} »)")
        else:
            dates.add(parts[1])
    if len(dates) > 1:
        problems.append(f"les deux journaux n'ont pas la même date : {', '.join(sorted(dates))}")
    return problems


def before(version: str) -> list[str]:
    problems = content_problems("origin/dev", version)
    if out("git", "rev-parse", "-q", "--verify", f"refs/tags/v{version}"):
        problems.append(f"le tag v{version} existe déjà")
    if out("git", "merge-base", "--is-ancestor", "origin/main", "origin/dev") is None:
        problems.append("main n'est pas un ancêtre de dev : réaligner dev avant de promouvoir")
    raw = out("gh", "pr", "list", "--base", "main", "--head", "dev", "--json", "number,mergeable")
    pulls = json.loads(raw or "[]")
    if not pulls:
        problems.append("pas de PR ouverte de dev vers main")
        return problems
    number = str(pulls[0]["number"])
    if pulls[0]["mergeable"] == "CONFLICTING":
        problems.append(f"la PR #{number} est en conflit")
    if out("gh", "pr", "checks", number) is None:
        problems.append(f"les vérifications de la PR #{number} ne sont pas toutes vertes")
    print(f"PR de promotion : #{number}")
    return problems


def after(version: str) -> list[str]:
    problems = content_problems("origin/main", version)
    parents = (out("git", "rev-list", "--parents", "-n", "1", "origin/main") or "").split()[1:]
    if len(parents) != 2:
        problems.append("le dernier commit de main n'est pas un merge commit")
    print(f"commit de main : {out('git', 'rev-parse', 'origin/main')}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("when", choices=("avant", "apres"))
    parser.add_argument("version")
    args = parser.parse_args(argv)
    if out("git", "fetch", "-q", "origin", "main", "dev", "--tags") is None:
        print("git fetch a échoué : les réponses datent peut-être")
    problems = (before if args.when == "avant" else after)(args.version)
    last = out("git", "describe", "--tags", "--abbrev=0", "--match", "v*", "origin/main")
    listing = last and out(
        "git", "diff", "--stat", last, "origin/dev", "--", "marketing/store-listing"
    )
    if listing:
        print(f"fiche des stores changée depuis {last} : à publier (docs/releases.md, point 6)")
    for problem in problems:
        print(f"MANQUE  {problem}")
    print("à corriger d'abord" if problems else "prêt")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
