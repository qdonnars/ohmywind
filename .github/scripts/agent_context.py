# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Write what an agent may read of an issue, before the agent starts.

The agents get no GitHub token: everything they need is put on disk here, by
plain code. It also bounds what a stranger can say to them on this public
repository:

- only the issue's author and the maintainer are quoted, other comments are
  counted and left out;
- with ``--until`` (the moment the maintainer armed the agent), anything
  written or edited later is left out, so an issue cannot be swapped after it
  was read and approved;
- images come from GitHub's own hosts only, at most ten, ten megabytes each,
  recognised by their first bytes.

Output: ``issue.md`` and ``image-N.ext`` in ``--out``; with ``--duplicates``,
``issues.md``, the titles of every issue.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

MAX_IMAGES = 10
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TEXT = 40_000
IMAGE_URL = re.compile(
    r"https://(?:github\.com/user-attachments/assets/"
    r"|(?:private-)?user-images\.githubusercontent\.com/"
    r"|raw\.githubusercontent\.com/)[^\]\"<>() \n]+"
)
MAGIC = ((b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF8", "gif"))
QUERY = """
query($owner:String!,$name:String!,$number:Int!) {
  repository(owner:$owner,name:$name) { issueOrPullRequest(number:$number) {
    ... on Issue { title body createdAt lastEditedAt author{login}
      comments(last:100){nodes{author{login} body createdAt lastEditedAt}} }
    ... on PullRequest { title body createdAt lastEditedAt author{login}
      comments(last:100){nodes{author{login} body createdAt lastEditedAt}} }
  } }
}
"""


def _login(node: dict) -> str:
    return (node.get("author") or {}).get("login") or "ghost"


def _late(node: dict, until: str | None) -> bool:
    # GitHub gives every date as ``YYYY-MM-DDTHH:MM:SSZ``: text order is time order.
    return until is not None and max(node["createdAt"], node.get("lastEditedAt") or "") > until


def readable(thread: dict, maintainer: str, until: str | None) -> tuple[list[dict], int]:
    """The comments the agent may read, and how many were left out."""
    allowed = {maintainer, _login(thread)}
    nodes = thread["comments"]["nodes"]
    kept = [c for c in nodes if _login(c) in allowed and not _late(c, until)]
    return kept, len(nodes) - len(kept)


def check_untouched(thread: dict, maintainer: str, until: str | None) -> None:
    """Refuse a body its author changed after the maintainer armed the agent."""
    if _login(thread) != maintainer and _late(thread, until):
        raise SystemExit("L'issue a été modifiée après l'armement : relisez-la, puis réarmez.")


def render(number: int, kind: str, thread: dict, comments: list[dict], left_out: int) -> str:
    parts = [
        f"# {kind} #{number} : {thread['title']}",
        f"Auteur : {_login(thread)}, le {thread['createdAt'][:16]}",
        thread["body"] or "(corps vide)",
    ]
    parts += [f"## {_login(c)}, le {c['createdAt'][:16]}\n\n{c['body']}" for c in comments]
    if left_out:
        parts.append(f"({left_out} commentaire(s) d'autres personnes ou trop récents, non repris)")
    return "\n\n".join(parts)[:MAX_TEXT] + "\n"


def image_extension(head: bytes) -> str | None:
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return next((ext for magic, ext in MAGIC if head.startswith(magic)), None)


def fetch_images(text: str, out: Path, first: int = 1) -> list[Path]:
    """Best effort: an image that fails leaves the agent with the text alone."""
    found: list[Path] = []
    for i, url in enumerate(list(dict.fromkeys(IMAGE_URL.findall(text)))[:MAX_IMAGES], first):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                data = response.read(MAX_IMAGE_BYTES + 1)
        except OSError as exc:
            print(f"image {i}: {exc}", file=sys.stderr)
            continue
        ext = image_extension(data[:12])
        if ext is None or len(data) > MAX_IMAGE_BYTES:
            print(f"image {i}: not an image, or too large", file=sys.stderr)
            continue
        path = out / f"image-{i}.{ext}"
        path.write_bytes(data)
        found.append(path)
    return found


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def load_thread(repo: str, number: int) -> dict:
    owner, name = repo.split("/")
    fields = ["-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}"]
    data = json.loads(_gh("api", "graphql", "-f", f"query={QUERY}", *fields))
    return data["data"]["repository"]["issueOrPullRequest"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--pr", type=int, help="the pull request already open for the issue")
    parser.add_argument("--maintainer", default="qdonnars")
    parser.add_argument("--until", help="ignore what was written or edited after this date")
    parser.add_argument("--duplicates", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    texts = []
    for kind, number in (("Issue", args.issue), ("PR", args.pr)):
        if number is None:
            continue
        thread = load_thread(args.repo, number)
        if kind == "Issue":
            check_untouched(thread, args.maintainer, args.until)
        comments, left_out = readable(thread, args.maintainer, args.until)
        text = render(number, kind, thread, comments, left_out)
        (args.out / f"{kind.lower()}.md").write_text(text)
        texts.append(text)
    images = fetch_images("\n".join(texts), args.out)
    print(f"{len(images)} image(s)")

    if args.duplicates:
        listing = ["issue", "list", "--repo", args.repo, "--state", "all", "--limit", "500"]
        titles = _gh(*listing, "--json", "number,state,title", "--jq",
                     '.[]|"#\\(.number) [\\(.state)] \\(.title)"')  # fmt: skip
        (args.out / "issues.md").write_text(titles)
    return 0


if __name__ == "__main__":
    sys.exit(main())
