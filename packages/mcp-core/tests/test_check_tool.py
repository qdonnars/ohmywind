# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``check_passage`` through the server, on a tidal atlas."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.testing import DeterministicMarineAdapter
from test_tidal_stream import _write_atlas

from openwind_mcp_core import build_server

DEPARTURE = datetime.fromisoformat("2026-05-01T06:00+02:00")
IN_ATLAS = [{"lat": 48.355, "lon": -4.795}, {"lat": 48.33, "lon": -4.75}]
IN_THE_MED = [{"lat": 43.29, "lon": 5.37}, {"lat": 43.00, "lon": 6.20}]


class _CountingAdapter(DeterministicMarineAdapter):
    calls = 0

    async def fetch(self, *args, **kwargs):
        type(self).calls += 1
        return await super().fetch(*args, **kwargs)


@pytest.fixture
def server(tmp_path: Path):
    _CountingAdapter.calls = 0
    square = [[-5.5, 47.5], [-4.5, 47.5], [-4.5, 49.0], [-5.5, 49.0], [-5.5, 47.5]]
    atlas_dir = _write_atlas(tmp_path, "FINIS", 250, square, (48.35, -4.80))
    return build_server(
        adapter=CompositeMarineAdapter(
            upstream=_CountingAdapter(), marc=MarcAtlasRegistry.from_directory(atlas_dir)
        )
    )


async def _call(server, tool: str, **args) -> CallToolResult:
    result = await server.call_tool(tool, {"departure": DEPARTURE.isoformat(), **args})
    assert isinstance(result, CallToolResult)
    return result


async def test_check_passage_costs_no_weather_request(server) -> None:
    out = (await _call(server, "check_passage", waypoints=IN_ATLAS)).structured_content
    assert _CountingAdapter.calls == 0
    assert out["suggest"]["look_up_access"] == ["departure", "arrival"]
    assert "draught_m" in out["suggest"]["ask"]
    assert out["departure_end"]["datum"] == "ZH"
    assert out["departure_end"]["high_waters"] and out["departure_end"]["low_waters"]
    tools = {t.name: t for t in await server.list_tools()}
    assert not tools["check_passage"].meta


async def test_check_passage_in_the_mediterranean_says_compute(server) -> None:
    out = (
        await _call(
            server, "check_passage", waypoints=IN_THE_MED[:1] * 1 + [{"lat": 43.21, "lon": 5.53}]
        )
    ).structured_content
    assert out["suggest"] == {"look_up_access": [], "ask": []}


async def test_a_length_given_as_a_draught_is_refused(server) -> None:
    with pytest.raises(ToolError, match="draught_m"):
        await _call(server, "check_passage", waypoints=IN_ATLAS, draught_m=32)


async def test_the_next_step_names_only_what_plan_passage_accepts(server) -> None:
    # A name it does not take would be refused, or dropped in silence.
    out = (await _call(server, "check_passage", waypoints=IN_ATLAS)).structured_content
    tools = {t.name: t for t in await server.list_tools()}
    accepted = tools["plan_passage"].input_schema["properties"]
    for name in ("draught_m", "night_ok", "departure_access", "arrival_access"):
        assert name in accepted or name not in out["next_step"]
