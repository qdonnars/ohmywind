#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Compare the MCP server of this checkout to dev with packages/mcp-core/evals.

    evaluer.py [--only fromveur,four] [--passes 2] [--again 3]           # says what it costs
    evaluer.py ... --lancer                                              # runs it

Without ``--lancer``, only the count of answers to pay for and what is missing.
With it: a copy of the reference is laid out in the main checkout's ``build/``
(reused when it is already there), both servers are installed from their
lockfiles, and ``run.py`` plays the questions. No request goes to Open-Meteo.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EVALS = ROOT / "packages/mcp-core/evals"
ATLASES = ("MARC_ATLAS_DIR", "SHOM_C2D_DIR")


def questions() -> list[str]:
    """Their identifiers, read without importing: the file needs the engine."""
    text = (EVALS / "questions.py").read_text(encoding="utf-8")
    return re.findall(r"^    Question\(\s*(?:id=)?\"([\w-]+)\"", text, re.MULTILINE)


def cost(asked: int, passes: int, again: int) -> tuple[int, int]:
    """Answers of the assistant, at least and at most. Each is then graded by a judge."""
    return asked * 2 * passes, asked * 2 * (passes + again)


def missing() -> list[str]:
    problems = [f"{name} ne désigne pas un dossier" for name in ATLASES
                if not Path(os.environ.get(name) or "/absent").is_dir()]  # fmt: skip
    mask = os.environ.get("LAND_MASK_DIR") or os.environ.get("MARC_ATLAS_DIR") or "/absent"
    if not (Path(mask) / "land_mask.npz").is_file():
        problems.append("land_mask.npz introuvable : donner LAND_MASK_DIR")
    problems += [f"commande absente : {c}" for c in ("claude", "uv") if shutil.which(c) is None]
    return problems


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def reference(ref: str) -> Path:
    """A plain copy of ``ref``, named after its commit: a worktree would stay in the list."""
    git("fetch", "-q", "origin")
    commit = git("rev-parse", "--short=8", ref)
    main = Path(git("worktree", "list", "--porcelain").split("\n", 1)[0].removeprefix("worktree "))
    folder = main / "build" / f"mcp-ref-{commit}"
    if not folder.exists():
        folder.parent.mkdir(exist_ok=True)
        partial = Path(tempfile.mkdtemp(prefix=".mcp-ref-", dir=folder.parent))
        with tempfile.TemporaryFile() as archive:
            subprocess.run(["git", "archive", commit], cwd=ROOT, check=True, stdout=archive)
            archive.seek(0)
            with tarfile.open(fileobj=archive) as tar:
                tar.extractall(partial, filter="data")
        partial.rename(folder)
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default="origin/dev", help="origin/main before a promotion")
    parser.add_argument("--only", default="", help="some questions, comma separated")
    parser.add_argument("--passes", type=int, default=2)
    parser.add_argument("--again", type=int, default=3)
    parser.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "ohmywind-eval")
    parser.add_argument("--lancer", action="store_true")
    args = parser.parse_args(argv)

    known = questions()
    only = [x for x in args.only.split(",") if x]
    if unknown := [x for x in only if x not in known]:
        parser.error(f"questions inconnues : {', '.join(unknown)}. Il y a : {', '.join(known)}")
    low, high = cost(len(only) or len(known), args.passes, args.again)
    print(f"{len(only) or len(known)} questions, {args.ref} contre {ROOT.name}")
    print(f"{low} réponses de l'assistant, jusqu'à {high} si des contrôles baissent,")
    print("chacune relue par un second modèle. Compté sur le compte de la commande claude.")
    problems = missing()
    for problem in problems:
        print(f"MANQUE  {problem}")
    if problems or not args.lancer:
        return 1 if problems else 0

    ref = reference(args.ref)
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    for checkout in (ref, ROOT):
        command = ["uv", "sync", "--frozen", "-q"]
        subprocess.run(command, cwd=checkout / "packages/mcp-core", check=True, env=env)
    python = ROOT / "packages/mcp-core/.venv/bin/python"
    command = [str(python), "run.py", "--ref", str(ref), "--new", str(ROOT)]
    command += ["--out", str(args.out.resolve()), "--names", f"{args.ref.split('/')[-1]},branche"]
    command += ["--passes", str(args.passes), "--again", str(args.again)]
    command += ["--only", args.only] if only else []
    done = subprocess.run(command, cwd=EVALS, env=env, check=False)
    print(f"rapport : {args.out.resolve() / 'report.md'}")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
