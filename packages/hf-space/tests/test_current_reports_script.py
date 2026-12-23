# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``scripts/current_reports.py`` on a directory: list, show, delete, purge."""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest

_SCRIPT = pathlib.Path(__file__).parents[3] / "scripts" / "current_reports.py"


@pytest.fixture
def run(tmp_path):
    spec = importlib.util.spec_from_file_location("current_reports", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    announced = {
        "speed_kn": 3.8,
        "direction_to_deg": 350,
        "source": "marc_finis_250m",
        "origin": "recomputed",
    }
    for number, received, answers, said in (
        ("AAA-AAA", "2026-12-20", {"current": "as_announced"}, announced),
        ("BBB-BBB", "2026-12-19", {"seen": "some", "toward": "NW"}, None),
        ("CCC-CCC", "2020-01-01", {"current": "opposite", "note": "vu\nau raz"}, announced),
        ("DDD-DDD", "2026-12-21", {"turn": "later", "turn_gap": "over_1h"}, announced),
    ):
        report = {
            "number": number,
            "at": f"{received}T10:00:00Z",
            "lat": 48.0,
            "lon": -4.7,
            "answers": answers,
            "announced": said,
        }
        document = {"received_at": f"{received}T12:00:00Z", "report": report}
        (tmp_path / f"{number}.json").write_text(json.dumps(document))
    return lambda *args: module.main(["--dir", str(tmp_path), *args])


def test_the_wrong_way_round_comes_first(run, capsys) -> None:
    assert run("list") == 0
    lines = capsys.readouterr().out.splitlines()
    assert [text.split(" | ")[0] for text in lines] == ["CCC-CCC", "DDD-DDD", "BBB-BBB", "AAA-AAA"]
    assert "DANS L'AUTRE SENS" in lines[0]
    assert "« vu au raz »" in lines[0]


def test_a_number_erased_is_gone(run, tmp_path, capsys) -> None:
    assert run("delete", "aaaaaa") == 0
    assert not (tmp_path / "AAA-AAA.json").exists()
    assert run("show", "AAA-AAA") == 1
    assert run("delete", "AAA-AAA") == 1


def test_purge_shows_before_it_erases(run, tmp_path, capsys) -> None:
    assert run("purge", "--dry-run") == 0
    assert (tmp_path / "CCC-CCC.json").exists()
    assert run("purge") == 0
    assert "CCC-CCC" in capsys.readouterr().out
    assert not (tmp_path / "CCC-CCC.json").exists()
