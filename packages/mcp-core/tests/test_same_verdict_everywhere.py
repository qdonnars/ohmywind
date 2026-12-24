# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""A pass whose current is unknown, or known to be too low, is said by every tool.

``passes.json`` holds every pass of the map with the source that answers there
and whether its value stands. The same list is held against the passage engine
in ``data-adapters`` and against the REST API in ``api``, so the three agree
with one another pass by pass.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from openwind_data.adapters.base import GLOBAL_CURRENT_SOURCE
from openwind_data.currents.pass_verdict import passes_at
from openwind_data.testing import OneSourceAdapter

from openwind_mcp_core import build_server

PASSES = json.loads(
    (Path(__file__).parents[2] / "web/public/methodologie/tidal/passes.json").read_text()
)["passes"]
DAY = {"start": "2026-05-01T00:00Z", "end": "2026-05-02T00:00Z"}


async def _ask(tool: str, lat: float, lon: float, source: str) -> dict:
    server = build_server(adapter=OneSourceAdapter(source))
    result = await server.call_tool(tool, {"lat": lat, "lon": lon, **DAY})
    return result.structured_content


@pytest.mark.parametrize("p", PASSES, ids=lambda p: p["name"])
async def test_the_two_tools_say_what_the_map_says(p) -> None:
    at = (p["lat"], p["lon"], p["source"])
    forecast = await _ask("get_marine_forecast", *at)
    stream = await _ask("get_tidal_stream", *at)
    low = passes_at(*at).underestimated
    if "unknown" in p:
        figure = passes_at(*at).unknown.max_spring_kt
        for said in (forecast["current_unknown"], stream["reason"]):
            assert "unknown current" in said and f"{figure:g} kt" in said
            assert "get_marine_forecast" not in said
        assert "current" not in forecast
        assert stream["covered"] is False and "points" not in stream
        return
    assert "current_unknown" not in forecast
    assert ("warning" in forecast["current"]) == (low is not None)
    if low is not None:
        assert f"{low.max_spring_kt:g} kt" in forecast["current"]["warning"]
    if p["source"] == GLOBAL_CURRENT_SOURCE:
        # This tool spends no weather request: it sends to the other one.
        assert stream["covered"] is False and "get_marine_forecast" in stream["reason"]
    else:
        assert stream["covered"] is True
        assert stream.get("warning") == forecast["current"].get("warning")


@pytest.mark.parametrize(
    ("name", "figure"),
    [
        ("Gulf of Corryvreckan", "8.5 kt"),
        ("Merry Men of Mey (Pentland Firth)", "10 kt"),
        ("Menai Strait - The Swellies", "8 kt"),
        ("Falls of Lora (Connel)", "12 kt"),
    ],
)
async def test_the_great_races_no_source_sees(name: str, figure: str) -> None:
    p = next(p for p in PASSES if p["name"] == name)
    forecast = await _ask("get_marine_forecast", p["lat"], p["lon"], p["source"])
    assert "current" not in forecast
    assert name in forecast["current_unknown"] and figure in forecast["current_unknown"]


async def test_a_mile_off_the_pass_its_distance_is_said() -> None:
    p = next(p for p in PASSES if p["name"] == "Gulf of Corryvreckan")
    forecast = await _ask("get_marine_forecast", p["lat"] + 1 / 60, p["lon"], p["source"])
    assert "Gulf of Corryvreckan (1.0 nm from this point)" in forecast["current_unknown"]


async def test_water_no_source_describes_is_not_left_out() -> None:
    """The Rance above its dam: an answer without a current would read as slack water."""
    forecast = await _ask("get_marine_forecast", 48.575, -1.985, "marc_manw_250m")
    assert "current" not in forecast
    assert forecast["current_unknown"].startswith("unknown current: no source")
