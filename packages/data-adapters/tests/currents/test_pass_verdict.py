# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""One verdict on the current at a pass, and the cascade and the engine hold to it.

``mcp-core`` and ``api`` hold their own answers against the same list,
``passes.json`` (``test_same_verdict_everywhere.py`` in both).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from openwind_data.currents.pass_verdict import passes_at
from openwind_data.currents.router import answering_source
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE
from openwind_data.routing import estimate_passage
from openwind_data.routing.geometry import Point
from openwind_data.testing import DeterministicMarineAdapter, OneSourceAdapter

PASSES = json.loads(
    (Path(__file__).parents[4] / "packages/web/public/methodologie/tidal/passes.json").read_text()
)["passes"]
DEPARTURE = datetime(2026, 5, 1, 6, tzinfo=UTC)


@pytest.mark.parametrize("p", PASSES, ids=lambda p: p["name"])
async def test_the_cascade_and_the_engine_say_what_the_map_says(p) -> None:
    lat, lon = p["lat"], p["lon"]
    adapter = OneSourceAdapter(p["source"])
    verdict = passes_at(lat, lon, answering_source(adapter, lat, lon))
    assert (verdict.unknown is not None) == ("unknown" in p)

    bundle = await adapter.fetch(lat, lon, DEPARTURE, DEPARTURE + timedelta(hours=3))
    withheld = all(s.current_speed_kn is None for s in bundle.sea.points)
    assert withheld == ("unknown" in p)
    assert {s.current_source for s in bundle.sea.points} == {
        UNKNOWN_CURRENT_SOURCE if withheld else p["source"]
    }
    assert any(s.tide_height_m is not None for s in bundle.sea.points)

    # A few hundred metres across the pass.
    leg = [Point(lat, lon - 0.003), Point(lat, lon + 0.003)]
    report = await estimate_passage(leg, DEPARTURE, "cruiser_30ft", adapter=adapter)
    said = {n.code: n.params for n in report.notices}
    [segment] = report.segments
    if "unknown" in p:
        assert segment.current_source == UNKNOWN_CURRENT_SOURCE
        assert verdict.unknown is not None
        assert verdict.unknown.zone in said["currents.unknown"]["zones"]
        return
    assert segment.current_source == p["source"]
    assert "currents.unknown" not in said
    low = verdict.underestimated
    assert ("currents.underestimated" in said) == (low is not None)
    if low is not None:
        assert low.zone in said["currents.underestimated"]["zones"]


def test_without_an_atlas_the_global_model_answers() -> None:
    assert answering_source(DeterministicMarineAdapter(), 48.0, -5.0) == "openmeteo_smoc"


def test_a_pass_the_source_cannot_see_is_not_called_too_low() -> None:
    p = next(p for p in PASSES if p["name"] == "Gulf of Corryvreckan")
    verdict = passes_at(p["lat"], p["lon"], "cmems_nws_1500m")
    assert verdict.low is not None  # measured at 38 %
    assert verdict.unknown is not None and verdict.unknown.reason == "unresolved"
    assert verdict.underestimated is None


def test_a_current_already_withheld_is_left_to_its_reason() -> None:
    p = next(p for p in PASSES if p["name"] == "Gulf of Corryvreckan")
    assert passes_at(p["lat"], p["lon"], UNKNOWN_CURRENT_SOURCE).unknown is None
