# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The evaluation's own arithmetic: what it calls better, worse, and blocking."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

EVALS = Path(__file__).parents[1] / "evals"
sys.path.insert(0, str(EVALS))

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


def test_the_questions_are_distinct_and_every_exemption_exists() -> None:
    ids = [q.id for q in questions.QUESTIONS]
    assert len(ids) == len(set(ids))
    named = {name for q in questions.QUESTIONS for name in q.auto | q.judge}
    assert questions.NEEDS_PLAN <= named | set(questions.COMMON_TRIP)
