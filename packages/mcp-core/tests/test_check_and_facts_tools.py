# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``check_passage`` then ``plan_passage``, through the server, on a tidal atlas."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from mcp.types import CallToolResult
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.testing import DeterministicMarineAdapter
from test_tidal_stream import _write_atlas

from openwind_mcp_core import build_server
from openwind_mcp_core.server import PLAN_UI_FACTS_META_KEY, STEP_NOTE

DEPARTURE = datetime.fromisoformat("2026-05-01T06:00+02:00")
IN_ATLAS = [{"lat": 48.355, "lon": -4.795}, {"lat": 48.33, "lon": -4.75}]
IN_THE_MED = [{"lat": 43.29, "lon": 5.37}, {"lat": 43.00, "lon": 6.20}]
SILL = {"source": "https://www.port.example/acces", "name": "Port", "sill_m": 1.5}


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


async def _sweep(server, hours: int = 11, **args) -> CallToolResult:
    return await _call(
        server,
        "plan_passage",
        **{
            "waypoints": IN_ATLAS,
            "archetype": "cruiser_30ft",
            "latest_departure": (DEPARTURE + timedelta(hours=hours)).isoformat(),
            **args,
        },
    )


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


async def test_the_next_step_names_only_what_plan_passage_accepts(server) -> None:
    # A name it does not take would be refused, or dropped in silence.
    out = (await _call(server, "check_passage", waypoints=IN_ATLAS)).structured_content
    tools = {t.name: t for t in await server.list_tools()}
    accepted = tools["plan_passage"].input_schema["properties"]
    for name in ("draught_m", "night_ok", "departure_access", "arrival_access"):
        assert name in accepted and name in out["next_step"]


async def test_a_length_given_as_a_draught_is_refused(server) -> None:
    for tool in ("check_passage", "plan_passage"):
        with pytest.raises(Exception, match="draught_m"):
            await _call(server, tool, waypoints=IN_ATLAS, archetype="cruiser_30ft", draught_m=32)


async def test_the_step_asked_for_is_the_step_computed(server) -> None:
    out = (await _sweep(server, sweep_interval_hours=3)).structured_content
    assert out["sweep"]["interval_hours"] == 3 and len(out["windows"]) == 4
    assert out["sweep"]["note"] == STEP_NOTE
    assert STEP_NOTE not in out["meta_warnings"]
    assert "note" not in (await _sweep(server)).structured_content["sweep"]
    calm = (await _sweep(server, waypoints=IN_THE_MED, sweep_interval_hours=3)).structured_content
    assert "note" not in calm["sweep"]


async def test_a_sill_is_told_on_each_departure(server) -> None:
    result = await _sweep(server, draught_m=1.4, night_ok=False, departure_access=SILL)
    out = result.structured_content
    assert list(out)[:2] == ["mode", "sweep"]
    assert list(out).index("facts_by_departure") < list(out).index("windows")
    assert any("il manque" in str(facts) for facts in out["facts_by_departure"].values())
    assert len(out["facts_by_departure"]) == len(out["windows"])
    assert out["not_given"] == []
    [card] = result.meta[PLAN_UI_FACTS_META_KEY]["routes"]
    assert list(card["by_departure"]) == [w["departure"] for w in out["windows"]]
    assert card["context"] == ["tirant d'eau 1,40 m"]
    assert card["sources"] == "Règle du port : port.example, à confirmer auprès du port"
    # The card's own data stays out of what the model reads.
    assert PLAN_UI_FACTS_META_KEY not in result.content[0].text
    for text in (json.dumps(out, ensure_ascii=False), json.dumps(card, ensure_ascii=False)):
        for banned in ("impossible", "conseillé", "meilleur"):
            assert banned not in text


async def test_a_skipped_check_is_said_and_the_plan_stands(server) -> None:
    out = (await _sweep(server)).structured_content
    assert out["look_up_access"] == ["departure", "arrival"]
    assert "draught_m" in out["not_given"]
    assert "look_up_access" not in (await _sweep(server, draught_m=1.4)).structured_content


async def test_an_alternative_to_another_harbour_leaves_the_rule_behind(server) -> None:
    elsewhere = [IN_ATLAS[0], {"lat": 48.36, "lon": -4.72}]
    out = (
        await _sweep(
            server,
            draught_m=1.4,
            arrival_access=SILL,
            alternatives=[{"label": "Ailleurs", "waypoints": elsewhere}],
        )
    ).structured_content
    [other] = out["alternatives"]
    assert "Port :" in str(out["facts_by_departure"])
    assert "Port :" not in str(other["facts_by_departure"])


async def test_single_mode_lists_its_facts(server) -> None:
    out = (
        await _call(
            server,
            "plan_passage",
            waypoints=IN_ATLAS,
            archetype="cruiser_30ft",
            draught_m=9.0,
            departure_access=SILL,
        )
    ).structured_content
    assert "il manque" in out["facts"][0]


async def test_a_rule_without_its_source_is_refused(server) -> None:
    with pytest.raises(Exception, match="source"):
        await _sweep(server, departure_access={"sill_m": 2.0})
