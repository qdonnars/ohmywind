#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Take and give back the turn on dev, and refuse a pull request not ready for it.

    file.py prendre <PR> --nom "<session>"
    file.py rendre <PR> --resultat "<ce qui a été essayé>" [--rate]
    file.py voir

One session at a time holds dev. The turn is written in ``plan/file-dev.md`` of
the main checkout, which is not versioned: every worktree reads the same one.
``prendre`` checks the pull request (open, to dev, ready, no conflict), takes
the turn, waits for the required checks, and prints the merge command. It does
not merge: that command stays visible, and subject to the usual permissions.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HELD = "## Tenu par"
FREE = "libre"


def out(*command: str) -> str | None:
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def queue_path() -> Path:
    if given := os.environ.get("OHMYWIND_FILE_DEV"):
        return Path(given)
    # The first worktree git lists is the main checkout.
    listing = out("git", "worktree", "list", "--porcelain") or ""
    return Path(listing.split("\n", 1)[0].removeprefix("worktree ")) / "plan/file-dev.md"


def holder(text: str) -> str:
    """The line under "Tenu par"."""
    found = re.search(rf"^{HELD}\n+(.*)$", text, re.MULTILINE)
    if found is None:
        raise SystemExit(f"pas de section « {HELD} » dans la file")
    return found[1].strip()


def is_free(line: str) -> bool:
    return re.match(rf"{FREE}\b", line, re.IGNORECASE) is not None


def edit(path: Path, change: Callable[[str], str]) -> None:
    """Read, change and write with the file locked: two sessions cannot both win."""
    with path.open("r+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        text = change(f.read())
        f.seek(0)
        f.write(text)
        f.truncate()


def with_holder(text: str, line: str) -> str:
    return text.replace(f"{HELD}\n{_gap(text)}{holder(text)}", f"{HELD}\n{_gap(text)}{line}", 1)


def _gap(text: str) -> str:
    return re.search(rf"^{HELD}\n(\n*)", text, re.MULTILINE)[1]


def now() -> str:
    return datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d %H:%M")


def pull_request(number: int) -> dict:
    fields = "number,title,state,isDraft,baseRefName,headRefOid,mergeable,mergeCommit"
    raw = out("gh", "pr", "view", str(number), "--json", fields)
    if raw is None:
        raise SystemExit(f"PR #{number} illisible : gh est-il connecté ?")
    return json.loads(raw)


def not_ready(pr: dict) -> str | None:
    """Why this pull request cannot be delivered to dev."""
    if pr["baseRefName"] != "dev":
        return f"elle vise {pr['baseRefName']}, et cette commande ne livre que dev"
    if pr["state"] != "OPEN":
        return f"elle est {pr['state']}"
    if pr["isDraft"]:
        return "c'est un brouillon"
    if pr["mergeable"] == "CONFLICTING":
        return "elle est en conflit avec dev"
    return None


def take(number: int, name: str) -> int:
    pr = pull_request(number)
    if why := not_ready(pr):
        print(f"#{number} : {why}")
        return 1
    path = queue_path()

    def change(text: str) -> str:
        if not is_free(holder(text)):
            raise SystemExit(f"dev est tenu : {holder(text)}")
        return with_holder(text, f"{name}, #{number}, {now()}")

    edit(path, change)
    print(f"tour pris dans {path}")
    checks = ["gh", "pr", "checks", str(number), "--required", "--watch", "--fail-fast"]
    if subprocess.run(checks, check=False).returncode != 0:
        edit(path, lambda text: with_holder(text, FREE))
        print("CI rouge : tour rendu, rien n'est fusionné")
        return 1
    # The commit whose checks were just read: a push since then stops the merge.
    if pull_request(number)["headRefOid"] != pr["headRefOid"]:
        edit(path, lambda text: with_holder(text, FREE))
        print("la PR a reçu un commit pendant l'attente : tour rendu, recommencer")
        return 1
    print(
        f"\nPrête. Fusionner :\ngh pr merge {number} --squash --match-head-commit {pr['headRefOid']}"
    )
    return 0


def give_back(number: int, result: str, failed: bool) -> int:
    pr = pull_request(number)
    commit = (pr.get("mergeCommit") or {}).get("oid", "")[:8] or "non fusionnée"
    verdict = "essai raté" if failed else "essai vert"

    def change(text: str) -> str:
        line = holder(text)
        if not re.search(rf"#{number}\b", line):
            raise SystemExit(f"ce tour n'est pas celui de #{number} : {line}")
        name = line.split(f", #{number}")[0]
        entry = f"- {now()}, {name}, #{number} ({pr['title']}, {commit}) : {verdict}. {result}"
        return with_holder(text, FREE).rstrip("\n") + f"\n{entry}\n"

    edit(queue_path(), change)
    print("journal écrit, dev est libre")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prendre")
    p.add_argument("pr", type=int)
    p.add_argument("--nom", required=True, help="qui tient dev")
    r = commands.add_parser("rendre")
    r.add_argument("pr", type=int)
    r.add_argument("--resultat", required=True, help="une phrase pour le journal")
    r.add_argument("--rate", action="store_true", help="l'essai a échoué")
    commands.add_parser("voir")
    args = parser.parse_args(argv)
    if args.command == "prendre":
        return take(args.pr, args.nom)
    if args.command == "rendre":
        return give_back(args.pr, args.resultat, args.rate)
    print(holder(queue_path().read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
