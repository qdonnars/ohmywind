# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Wait until a commit of dev or main is what the server and the site serve.

    python3 .github/scripts/wait_for_deploy.py --branch dev --sha <commit>

Run from a workstation after a merge, by the skills ``livrer`` and
``promouvoir``. It asks each side what it has, and never guesses from a delay:

- the server, when ``sync-hf-space.yml`` ran for this commit: the Space's own
  repository gets a commit named ``sync: github <commit>``, and
  ``wait_for_space`` then waits for the Space to run it and checks it;
- the site: the "Cloudflare Pages" check of the commit, then the same script
  named by the home page three times in a row, because the old site is still
  served for a minute or two.

Last, one tidal current is asked through the relay at an hour nobody asked
before: the relay keeps an answer for a day, so asking again what was asked
before the deployment shows the old one.

Needs ``gh`` signed in. No forecast is requested. Exits 0 when all is served.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta

from probe import site_problem
from wait_for_space import _request, smoke, wait_until_live

REPO = "qdonnars/ohmywind"
TARGETS = {
    "dev": {
        "space": "qdonnars/openwind-mcp-dev",
        "api": "https://mcp-dev.ohmywind.fr",
        "site": "https://dev.ohmywind.fr",
    },
    "main": {
        "space": "qdonnars/openwind-mcp",
        "api": "https://mcp.ohmywind.fr",
        "site": "https://ohmywind.fr",
    },
}
# The Fromveur: SHOM answers there, on every version since the first atlas.
PASS = (48.45, -5.03)


def gh(*args: str) -> object:
    done = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    return json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else None


def sync_run(sha: str) -> dict | None:
    """The deployment of the server for this commit, None when it needs none."""
    fields = "status,conclusion,url"
    runs = gh("run", "list", "-R", REPO, "--workflow", "sync-hf-space.yml", "--commit", sha,
              "--event", "push", "--json", fields)  # fmt: skip
    return runs[0] if isinstance(runs, list) and runs else None


def space_commit(space: str, sha: str) -> str | None:
    """The Space's commit that mirrors ours."""
    status, text = _request(f"https://huggingface.co/api/spaces/{space}/commits/main")
    if status != 200:
        return None
    title = f"sync: github {sha[:7]}"
    return next((c["id"] for c in json.loads(text) if c.get("title") == title), None)


def wait_server(target: dict, sha: str, deadline: float, pause_s: float) -> bool:
    # A run appears a few seconds after the push.
    run = sync_run(sha)
    for _ in range(3):
        if run is not None:
            break
        time.sleep(pause_s)
        run = sync_run(sha)
    if run is None:
        print("serveur : ce commit ne le change pas", flush=True)
        return True
    print(f"serveur : {run['url']}", flush=True)
    while time.monotonic() < deadline:
        run = sync_run(sha) or run
        commit = space_commit(target["space"], sha)
        if commit is None and run["status"] == "completed":
            if run["conclusion"] == "success":
                print("serveur : rien de nouveau à déployer", flush=True)
                return True
            print(f"serveur : déploiement {run['conclusion']}, voir {run['url']}", flush=True)
            return False
        if commit is not None:
            left = max(60.0, deadline - time.monotonic())
            host = target["space"].replace("/", "-")
            live = wait_until_live(target["space"], commit, None, left, pause_s)
            answers = [smoke(url, 6, 10) for url in (f"https://{host}.hf.space", target["api"])]
            return live and all(answers)
        time.sleep(pause_s)
    print("serveur : toujours pas déployé", flush=True)
    return False


def wait_site(target: dict, sha: str, deadline: float, pause_s: float) -> bool:
    path = f"repos/{REPO}/commits/{sha}/check-runs?check_name=Cloudflare%20Pages"
    while True:
        found = gh("api", path)
        runs = found.get("check_runs", []) if isinstance(found, dict) else []
        if runs and runs[0]["status"] == "completed":
            if runs[0]["conclusion"] != "success":
                print(f"site : build {runs[0]['conclusion']}, {runs[0]['details_url']}", flush=True)
                return False
            break
        if time.monotonic() > deadline:
            print("site : Cloudflare Pages n'a pas fini", flush=True)
            return False
        time.sleep(pause_s)
    seen: list[str | None] = []
    while time.monotonic() < deadline:
        _, page = _request(f"{target['site']}/?v={random.randrange(10**9)}")
        script = re.search(r"/assets/index-[^\"]+\.js", page)
        seen.append(script[0] if script else None)
        if len(seen) >= 3 and seen[-1] and len(set(seen[-3:])) == 1:
            problem = site_problem(target["site"])
            print(f"site : {seen[-1]}, {problem or 'stable'}", flush=True)
            return problem is None
        time.sleep(pause_s)
    print("site : la page change encore", flush=True)
    return False


def fresh_current(api: str) -> bool:
    """One tidal current at a minute drawn at random, so no cache can answer."""
    start = datetime.now(UTC).replace(second=0, microsecond=0)
    start += timedelta(minutes=random.randrange(1, 5 * 24 * 60))
    end = start + timedelta(hours=1)
    query = f"lat={PASS[0]}&lon={PASS[1]}&start={start:%Y-%m-%dT%H:%MZ}&end={end:%Y-%m-%dT%H:%MZ}"
    status, text = _request(f"{api}/api/v1/marine/marc?{query}")
    covered = status == 200 and json.loads(text).get("covered") is True
    print(f"courant au Fromveur, {start:%d/%m %H:%M} UTC : ", end="")
    print("servi" if covered else f"rien ({status}) {text[:200]}", flush=True)
    return covered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--branch", required=True, choices=sorted(TARGETS))
    parser.add_argument("--sha", required=True, help="the full commit, on that branch")
    parser.add_argument("--timeout", type=float, default=2700, help="seconds, in all")
    parser.add_argument("--interval", type=float, default=20)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9a-f]{40}", args.sha):
        parser.error("--sha wants the 40 characters of the commit")
    target = TARGETS[args.branch]
    deadline = time.monotonic() + args.timeout
    results = [
        wait_server(target, args.sha, deadline, args.interval),
        wait_site(target, args.sha, deadline, args.interval),
        fresh_current(target["api"]),
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
