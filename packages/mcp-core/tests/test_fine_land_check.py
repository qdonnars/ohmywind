# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``plan_passage`` against the fine shoreline shipped with the engine.

A real conversation asked for Lorient to Groix with a waypoint in the middle
of the island: the coarse mask does not see Groix, and the passage came back
timed across it without a word.
"""

from __future__ import annotations

import json
import re

import pytest
from test_server import _BASE_PLAN_ARGS, StubAdapter

from openwind_mcp_core import build_server

ACROSS_GROIX = [(47.7285, -3.3655), (47.6985, -3.3665), (47.63, -3.48), (47.615, -3.52)]
TO_PORT_TUDY = [(47.7285, -3.3655), (47.6985, -3.3665), (47.6795, -3.3905), (47.6465, -3.4455)]


def _args(*routes: list[tuple[float, float]]) -> dict:
    main, *others = [[{"lat": a, "lon": o} for a, o in r] for r in routes]
    args = _BASE_PLAN_ARGS | {"waypoints": main}
    if others:
        args |= {
            "route_label": "A",
            "alternatives": [
                {"label": f"B{i}", "waypoints": r} for i, r in enumerate(others, start=1)
            ],
        }
    return args


def _ready(text: str) -> list[dict]:
    found = re.search(r"send it as waypoints: (\[.*?\])", text)
    assert found, text
    return json.loads(found.group(1))


@pytest.fixture
def detour(monkeypatch):
    monkeypatch.setenv("OPENWIND_LAND_CHECK", "detour")


async def _refusal(adapter: StubAdapter, args: dict) -> str:
    server = build_server(adapter=adapter)
    with pytest.raises(Exception, match="no forecast was requested") as excinfo:
        await server.call_tool("plan_passage", args)
    assert adapter.fetch_calls == 0
    return str(excinfo.value)


async def test_a_route_over_an_island_is_refused_with_a_route_at_sea(detour) -> None:
    text = await _refusal(StubAdapter(), _args(ACROSS_GROIX))
    assert "waypoint 3 (47.630, -3.480) is inland (the nearest open water is at" in text
    assert "leg 2 (waypoint 2 to 3) runs about" in text
    assert "without waypoint 3" in text and "not the rocks and shoals" in text
    # The route handed back is one the same check lets through.
    ready = _ready(text)
    adapter = StubAdapter()
    await build_server(adapter=adapter).call_tool(
        "plan_passage", _BASE_PLAN_ARGS | {"waypoints": ready}
    )
    assert adapter.fetch_calls > 0
    # The ends stay where the user leaves and arrives.
    assert ready[0]["lat"] == pytest.approx(ACROSS_GROIX[0][0], abs=0.01)
    assert ready[-1]["lat"] == pytest.approx(ACROSS_GROIX[-1][0], abs=0.01)


async def test_only_the_route_over_land_is_refused(detour) -> None:
    text = await _refusal(StubAdapter(), _args(TO_PORT_TUDY, ACROSS_GROIX))
    assert 'route "B1": leg 2' in text and 'route "A"' not in text


async def test_without_the_search_the_legs_are_still_named(monkeypatch) -> None:
    """The first step back when the server suffers: the check alone, nearly free."""
    monkeypatch.setenv("OPENWIND_LAND_CHECK", "fine")
    text = await _refusal(StubAdapter(), _args(ACROSS_GROIX))
    assert "leg 2 (waypoint 2 to 3) runs about" in text and "Redraw it at sea" in text
    assert "send it as waypoints" not in text


async def test_a_search_that_fails_or_is_late_leaves_the_refusal_whole(detour) -> None:
    class Busy:
        def __init__(self) -> None:
            from openwind_data.routing.auto_route.dispatch import RepairPool

            self.fine = RepairPool().fine

        async def repair(self, points):
            raise RuntimeError("worker gone")

    server = build_server(adapter=StubAdapter(), repair_pool=Busy())
    with pytest.raises(Exception, match=r"leg 2 .*Redraw it at sea"):
        await server.call_tool("plan_passage", _args(ACROSS_GROIX))


async def test_coarse_is_the_way_back_to_the_old_check(monkeypatch) -> None:
    monkeypatch.setenv("OPENWIND_LAND_CHECK", "coarse")
    adapter = StubAdapter()
    await build_server(adapter=adapter).call_tool("plan_passage", _args(ACROSS_GROIX))
    assert adapter.fetch_calls > 0


async def test_a_route_at_sea_starts_no_worker(detour) -> None:
    from openwind_data.routing.auto_route.dispatch import RepairPool

    pool = RepairPool()
    await build_server(adapter=StubAdapter(), repair_pool=pool).call_tool(
        "plan_passage", _args(TO_PORT_TUDY)
    )
    assert pool._pool is None


async def test_the_description_says_which_check_runs(monkeypatch) -> None:
    said = {}
    for mode in ("detour", "fine", "coarse"):
        monkeypatch.setenv("OPENWIND_LAND_CHECK", mode)
        tools = {t.name: t for t in await build_server(adapter=object()).list_tools()}
        said[mode] = " ".join(tools["plan_passage"].description.split())
        assert "{detour}" not in said[mode] and "{land_rule}" not in said[mode]
    assert "the refusal gives a route at sea" in said["detour"]
    assert "about 300 m over land" in said["fine"]
    assert "gives a route at sea" not in said["fine"]
    assert "coarse land check" in said["coarse"]
