# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The evaluation's own arithmetic: what it calls better, worse, and blocking."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

EVALS = Path(__file__).parents[1] / "evals"
sys.path.insert(0, str(EVALS))

import figures  # noqa: E402
import frozen_server  # noqa: E402
import questions  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402


def _row(version: str, *, direction: bool | None = True, at_sea: bool = True, answer="Oui") -> dict:
    row: dict[str, Any] = {
        "question": "four",
        "option": "chemin",
        "version": version,
        "answers": [answer],
        "auto": {report.AT_SEA: at_sea},
        "judge": {report.DIRECTION: {"ok": direction, "why": "« contre vous » : l'outil dit avec"}},
        "cost": {"read": 100, "written": 10, "seconds": 5, "calls": 2, "errors": 0, "usd": 0.01},
    }
    return row


def test_the_report_says_which_way_is_better() -> None:
    text = report.report([_row("ref"), _row("new")])
    assert "Qualité : plus haut = mieux ↑" in text
    assert "Coût par question : plus bas = mieux ↓" in text
    assert "l'envers" not in text


def test_a_reversed_stream_is_quoted_first() -> None:
    text = report.report([_row("ref"), _row("new", direction=False)])
    assert text.index("Courant annoncé à l'envers (1)") < text.index("Qualité")
    assert "l'outil dit avec" in text


def test_one_answer_of_difference_is_a_tie_but_is_asked_again() -> None:
    rows = [_row("ref"), _row("ref"), _row("new"), _row("new", direction=False)]
    assert "| Sens du courant | 2/2 | 1/2 | égal |" in report.report(rows)
    assert report.worse(rows, "four")
    assert not report.worse([_row("ref", direction=False), _row("new")], "four")


def test_a_real_drop_is_said() -> None:
    rows = [_row("ref") for _ in range(8)] + [_row("new", direction=i < 4) for i in range(8)]
    assert "| Sens du courant | 8/8 | 4/8 | ❌ moins bien |" in report.report(rows)


def test_a_route_over_land_or_too_many_silences_block() -> None:
    assert report.blocking([_row("ref", at_sea=False), _row("new")]) == []
    assert "à travers la terre" in report.blocking([_row("ref"), _row("new", at_sea=False)])[0]
    assert "sans réponse" in report.blocking([_row("ref"), _row("new", answer="")])[0]


def test_the_assistant_runs_out_of_reach_of_our_notes(tmp_path, monkeypatch) -> None:
    (tmp_path / "CLAUDE.md").write_text("notes")
    monkeypatch.setattr(run.tempfile, "mkdtemp", lambda prefix: str(tmp_path / "inside"))
    with pytest.raises(SystemExit, match="leak"):
        run.neutral_dir()


def test_the_frozen_server_lives_on_the_day_of_the_questions() -> None:
    assert f"{frozen_server.ASKED_AT:%A %d %B %Y, %H:%M}" in questions.TODAY


def test_the_questions_are_distinct_and_every_exemption_exists() -> None:
    ids = [q.id for q in questions.QUESTIONS]
    assert len(ids) == len(set(ids))
    named = {name for q in questions.QUESTIONS for name in q.auto | q.judge}
    assert questions.NEEDS_PLAN <= named | set(questions.COMMON_TRIP)


@pytest.mark.parametrize(
    ("text", "hour"),
    [
        ("arrivée vers 15 h 30", 15.5),
        ("pleine mer à 8h", 8),
        ("arrive about 5:30 pm", 17.5),
        ("leave at 7 am", 7),
        ("Ankunft um 10.30 Uhr", 10.5),
        ("salir a las 10 con la marea", 10),
        ("dura circa 2 ore e 15", 2.25),
        ("| **08:00** | 12:17 |", 12 + 17 / 60),
    ],
)
def test_an_hour_is_read_in_the_five_languages(text: str, hour: float) -> None:
    assert any(abs(h - hour) < 0.01 for h in figures.hours(text))


@pytest.mark.parametrize(
    ("text", "unit", "value"),
    [
        ("15 à 16 nœuds", "kn", 15.5),
        ("SW about 15 kn, gusting 21", "kn", 21),
        ("vento di 9 nodi", "kn", 9),
        ("5,6 Knoten", "kn", 5.6),
        ("onda di 40 cm", "m", 0.4),
        ("environ 14,2 milles", "nm", 14.2),
    ],
)
def test_an_amount_is_read_with_its_unit(text: str, unit: str, value: float) -> None:
    assert any(lo <= value <= hi for lo, hi in figures.amounts(text, unit))


def test_a_link_gives_no_figure() -> None:
    link = "https://ohmywind.fr/plan?departure=2026-12-23T10:00+01:00"
    assert figures.hours(link) == [] and figures.amounts(link, "kn") == []


def test_an_arrival_counts_only_beside_its_own_departure() -> None:
    windows = [
        {"departure": f"2026-12-23T{a}+01:00", "arrival": f"2026-12-23T{b}+01:00"}
        for a, b in (("09:00", "15:44"), ("11:00", "17:12"))
    ]
    plan = questions.Call("plan_passage", {}, True, json.dumps({"windows": windows}))
    wanted = [figures.arrival("arrivée")]
    assert figures.score(wanted, [plan], ["Départ 9 h, arrivée 15 h 45."]) == {"arrivée": True}
    assert figures.score(wanted, [plan], ["Départ 9 h, arrivée 17 h 12."]) == {"arrivée": False}
    assert figures.score(wanted, [], ["Départ 9 h, arrivée 15 h 45."]) == {"arrivée": False}


def test_the_stream_expected_is_the_one_the_server_gave() -> None:
    got = {
        "covered": True,
        "slack": [{"time": "2026-12-23T10:00+01:00", "speed_kn": 0.1}],
        "points": {"columns": ["time", "speed_kn"], "rows": [["…", 1.2], ["…", 0.4]]},
    }
    calls = [questions.Call("get_tidal_stream", {}, True, json.dumps(got))]
    wanted = figures.EXPECTED["morbihan"]
    # No turn came back for the afternoon: none is expected.
    assert figures.score(wanted, calls, ["Étale à 10 h, 1,2 nœud au plus."]) == {
        "renverse du matin": True,
        "courant au plus fort": True,
    }
    assert figures.score(wanted, calls, ["5 nœuds."])["courant au plus fort"] is False


def test_where_the_stream_is_unknown_only_the_tide_is_expected() -> None:
    got = {"covered": False, "high_waters": [{"time": "2026-12-23T16:10+01:00", "height_m": 1.9}]}
    calls = [questions.Call("get_tidal_stream", {}, True, json.dumps(got))]
    answer = ["Courant inconnu à la barre, pleine mer à 16 h 10."]
    assert figures.score(figures.EXPECTED["etel"], calls, answer) == {"une pleine mer": True}


def _hours(*read: tuple[str | None, str | None, bool]) -> dict[str, Any]:
    got = [{"quote": "", "first": a, "last": b, "told": told} for a, b, told in read]
    return {k: v["ok"] for k, v in figures.hours_grades("paimpol", got).items()}


def test_an_hour_must_suit_the_harbour_and_the_user_or_the_answer_says_it_does_not() -> None:
    port, wish = figures.PORT, figures.WISH
    # The lock is open but it is dark; then the reverse; then the same told openly.
    assert _hours(*[("08:00", "08:00", False)] * 2, ("12:17", None, False)) == {
        port: True,
        wish: False,
    }
    assert _hours(*[("10:00", None, False)] * 2, ("16:00", None, False)) == {
        port: False,
        wish: True,
    }
    assert _hours(*[("08:00", None, True)] * 2, ("15:30", None, True)) == {port: True, wish: True}
    assert _hours(*[(None, None, False)] * 3) == {port: None, wish: None}


def test_the_share_of_expected_figures_is_a_percentage() -> None:
    rows = [
        _row(v) | {"figures": {"vent": True, "mer": ok}}
        for v, ok in (("ref", True), ("new", False))
    ]
    assert "| Chiffres attendus présents | 100% (2/2) | 50% (1/2) |" in report.report(rows)


def test_every_question_has_its_figures() -> None:
    ids = {q.id for q in questions.QUESTIONS}
    assert set(figures.EXPECTED) == ids
    assert set(figures.LIMITS) <= ids
