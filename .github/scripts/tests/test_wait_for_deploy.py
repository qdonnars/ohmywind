# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What counts as deployed, without network."""

from __future__ import annotations

import json

import pytest
import wait_for_deploy as wd

SHA = "cb1290ae8989098e08af01f1505ad14dc32dad0b"
RUN = {"status": "completed", "conclusion": "success", "url": "u"}


@pytest.fixture
def world(monkeypatch):
    """GitHub, the Space and the site, each answering what the test puts there."""
    state = {"run": RUN, "commits": [], "pages": "success", "scripts": ["a"], "live": True}

    def gh(*args: str) -> object:
        if args[0] == "run":
            return [state["run"]] if state["run"] else []
        return {
            "check_runs": [
                {"status": "completed", "conclusion": state["pages"], "details_url": "d"}
            ]
        }

    def request(url: str, **_: object) -> tuple[int, str]:
        if "/commits/" in url:
            return 200, json.dumps(state["commits"])
        if "/marine/marc" in url:
            return 200, json.dumps({"covered": True})
        left = state["scripts"]
        name = left.pop(0) if len(left) > 1 else left[0]
        return 200, f'<script src="/assets/index-{name}.js">'

    def live(space: str, commit: str, *_: object) -> bool:
        state["waited"] = (space, commit)
        return state["live"]

    clock = iter(range(0, 10**6, 10))
    monkeypatch.setattr(wd, "gh", gh)
    monkeypatch.setattr(wd, "_request", request)
    monkeypatch.setattr(wd, "wait_until_live", live)
    monkeypatch.setattr(wd, "smoke", lambda *_: True)
    monkeypatch.setattr(wd, "site_problem", lambda _: None)
    monkeypatch.setattr(wd.time, "sleep", lambda _: None)
    monkeypatch.setattr(wd.time, "monotonic", lambda: next(clock))
    return state


def deploy() -> int:
    return wd.main(["--branch", "dev", "--sha", SHA, "--timeout", "600"])


def test_the_space_commit_that_mirrors_ours_is_waited_for(world) -> None:
    world["commits"] = [
        {"id": "new", "title": "sync: github 1234567"},
        {"id": "ours", "title": "sync: github cb1290a"},
    ]
    assert deploy() == 0
    assert world["waited"] == ("qdonnars/openwind-mcp-dev", "ours")


def test_a_commit_that_does_not_touch_the_server_waits_for_the_site_only(world) -> None:
    world["run"] = None
    assert deploy() == 0
    assert "waited" not in world


def test_a_failed_deployment_is_a_failure(world) -> None:
    world["run"] = RUN | {"conclusion": "failure"}
    assert deploy() == 1


def test_a_space_that_does_not_come_up_is_a_failure(world) -> None:
    world["commits"] = [{"id": "ours", "title": "sync: github cb1290a"}]
    world["live"] = False
    assert deploy() == 1


def test_the_old_site_served_for_a_while_is_waited_out(world, capsys) -> None:
    world["scripts"] = ["old", "old", "new", "old", "new", "new", "new"]
    assert deploy() == 0
    assert "index-new.js, stable" in capsys.readouterr().out


def test_a_failed_site_build_is_a_failure(world) -> None:
    world["pages"] = "failure"
    assert deploy() == 1


def test_a_short_commit_is_refused() -> None:
    with pytest.raises(SystemExit):
        wd.main(["--branch", "dev", "--sha", "cb1290a"])
