# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The external probe against a relay and a site that misbehave, without network."""

from __future__ import annotations

import json

import probe

OK = (200, json.dumps({"status": "ok", "problems": []}))
PAGE = (200, '<!doctype html><title>OhMyWind</title><script src="/assets/index-a1.js"></script>')
SCRIPT = (200, "const a=1;")
API, SITE = "https://api.test", "https://site.test"


def run(monkeypatch, answers: dict[str, list[tuple[int, str]]]) -> tuple[int, list[float]]:
    """Each URL gives its answers in turn, then repeats the last one."""
    pauses: list[float] = []

    def request(url: str, **_: object) -> tuple[int, str]:
        left = answers[url]
        return left.pop(0) if len(left) > 1 else left[0]

    monkeypatch.setattr(probe, "_request", request)
    monkeypatch.setattr(probe.time, "sleep", pauses.append)
    return probe.main(["--api", API, "--site", SITE]), pauses


def healthy() -> dict[str, list[tuple[int, str]]]:
    return {
        f"{API}/healthz": [OK],
        f"{SITE}/": [PAGE],
        f"{SITE}/assets/index-a1.js": [SCRIPT],
    }


def test_all_well_is_one_request_each(monkeypatch) -> None:
    assert run(monkeypatch, healthy()) == (0, [])


def test_a_server_that_wakes_up_is_not_an_alert(monkeypatch) -> None:
    """After 48 h without a visit the Space sleeps: the first answers are errors."""
    answers = healthy() | {f"{API}/healthz": [(503, "waking"), (0, "timed out"), OK]}
    code, pauses = run(monkeypatch, answers)
    assert code == 0
    assert len(pauses) == 2


def test_a_silent_server_is_one_after_every_try(monkeypatch, capsys) -> None:
    code, pauses = run(monkeypatch, healthy() | {f"{API}/healthz": [(0, "timed out")]})
    assert code == 1
    assert pauses == list(probe.PAUSES_S)
    assert sum(pauses) >= 300, "a restart of the Space takes a few minutes"
    assert "timed out" in capsys.readouterr().out


def test_a_server_without_its_atlases_is_an_alert(monkeypatch, capsys) -> None:
    sick = (200, json.dumps({"status": "degraded", "problems": ["no_shom_c2d"]}))
    code, _ = run(monkeypatch, healthy() | {f"{API}/healthz": [sick]})
    assert code == 1
    assert "no_shom_c2d" in capsys.readouterr().out


def test_a_page_whose_script_is_missing_is_an_alert(monkeypatch) -> None:
    """The host answers a missing file with the page itself: blank screen, status 200."""
    code, _ = run(monkeypatch, healthy() | {f"{SITE}/assets/index-a1.js": [PAGE]})
    assert code == 1


def test_the_site_is_checked_even_when_the_server_is_down(monkeypatch, capsys) -> None:
    down = {f"{API}/healthz": [(0, "timed out")], f"{SITE}/": [(522, "")]}
    code, _ = run(monkeypatch, healthy() | down)
    out = capsys.readouterr().out
    assert code == 1
    assert API in out and SITE in out
