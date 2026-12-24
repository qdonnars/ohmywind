# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Is OhMyWind up, seen from outside? Run by ``.github/workflows/probe.yml``.

Two questions, no forecast requested, so nothing is spent at Open-Meteo:

- the server, through the public relay: ``/healthz`` answers and says ``ok``
  (tidal atlases and land mask loaded);
- the site: the home page comes, and the script it names is a script. A file
  missing after a deployment is answered with the page itself, status 200, and
  the visitor sees a blank screen.

Each one is tried several times over about seven minutes before it counts as
down: the Space sleeps after 48 hours without a visit, and a deployment or a
restart takes a few minutes. Standard library only. Exits 0 when all is well,
1 otherwise.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections.abc import Callable

from wait_for_space import _annotate, _health, _request

# Between two tries. The sum is the longest silence taken for a restart.
PAUSES_S = (15, 45, 120, 240)


def server_problem(api: str) -> str | None:
    status, text = _request(f"{api}/healthz", timeout=60)
    return _health(text) if status == 200 else f"/healthz answered {status}: {text[:200]}"


def site_problem(site: str) -> str | None:
    status, page = _request(f"{site}/")
    if status != 200:
        return f"/ answered {status}: {page[:200]}"
    script = re.search(r'src="(/assets/index-[^"]+\.js)"', page)
    if script is None:
        return "/ names no script: this is not the app"
    status, text = _request(site + script[1])
    if status != 200 or text.lstrip().startswith("<"):
        return f"{script[1]} is not a script (status {status}): the page stays blank"
    return None


def check(base: str, problem_of: Callable[[str], str | None]) -> bool:
    for pause in (*PAUSES_S, None):
        problem = problem_of(base)
        if problem is None:
            print(f"ok   {base}", flush=True)
            return True
        if pause is None:
            _annotate("error", f"{base}: {problem}")
            return False
        print(f"{base}: {problem} (again in {pause} s)", flush=True)
        time.sleep(pause)
    raise AssertionError("unreachable")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api", required=True, help="the server, through its public relay")
    parser.add_argument("--site", required=True, help="the web app")
    args = parser.parse_args(argv)
    results = [
        check(args.api.rstrip("/"), server_problem),
        check(args.site.rstrip("/"), site_problem),
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
