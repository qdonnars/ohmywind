# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Every tool call has a deadline.

It is what a client that never hears back gets instead of a hung session:
an error the model can read and act on.
"""

from __future__ import annotations

import asyncio
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from openwind_data.adapters.base import (
    ForecastBundle,
    SeaSeries,
    WindPoint,
    WindSeries,
)
from openwind_data.compute import ComputeGate

from openwind_mcp_core import build_server
from openwind_mcp_core.guards import (
    DEFAULT_TOOL_TIMEOUT_S,
    ToolTimeoutError,
    guarded,
    tool_timeout_from_env,
)

DEPARTURE = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
PLAN_ARGS = {
    "waypoints": [{"lat": 43.30, "lon": 5.35}, {"lat": 43.00, "lon": 6.20}],
    "departure": DEPARTURE.isoformat(),
    "archetype": "cruiser_40ft",
}


class _RecordingAdapter:
    """Answers steady wind, after ``delay``, and notes the thread it ran on."""

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay
        self.threads: set[int] = set()

    async def fetch(self, lat, lon, start, end, models=None) -> ForecastBundle:
        self.threads.add(threading.get_ident())
        if self.delay:
            await asyncio.sleep(self.delay)
        models = models or ["meteofrance_arome_france"]
        points = []
        t = start
        while t <= end:
            points.append(WindPoint(time=t, speed_kn=12.0, direction_deg=0.0, gust_kn=None))
            t += timedelta(hours=1)
        return ForecastBundle(
            lat=lat,
            lon=lon,
            start=start,
            end=end,
            wind_by_model={m: WindSeries(model=m, points=tuple(points)) for m in models},
            sea=SeaSeries(points=()),
            requested_at=start,
        )


async def test_a_tool_past_its_deadline_returns_an_error_the_model_can_act_on() -> None:
    server = build_server(adapter=_RecordingAdapter(delay=5), tool_timeout_s=0.2)
    with pytest.raises(ToolError) as caught:
        await server.call_tool(
            "get_marine_forecast",
            {
                "lat": 43.3,
                "lon": 5.35,
                "start": DEPARTURE.isoformat(),
                "end": (DEPARTURE + timedelta(hours=6)).isoformat(),
            },
        )
    message = str(caught.value)
    assert "stopped this get_marine_forecast call after 0.2 s" in message
    assert "Try the same call again" in message
    assert isinstance(caught.value.__cause__, ToolTimeoutError)


async def test_a_slow_plan_is_stopped_with_a_hint_for_the_sweep() -> None:
    server = build_server(adapter=_RecordingAdapter(delay=5), tool_timeout_s=0.2)
    with pytest.raises(ToolError, match="sweep_interval_hours"):
        await server.call_tool("plan_passage", PLAN_ARGS)


class _BusyAdapter(_RecordingAdapter):
    """Computes without ever yielding, as the engine does between two departures."""

    async def fetch(self, *args, **kwargs) -> ForecastBundle:
        time.sleep(0.02)
        return await super().fetch(*args, **kwargs)


async def test_the_deadline_stops_a_plan_that_computes() -> None:
    gate = ComputeGate()
    adapter = _BusyAdapter()
    server = build_server(adapter=adapter, tool_timeout_s=0.1, compute=gate)
    started = time.monotonic()
    with pytest.raises(ToolError, match=r"after 0\.1 s"):
        await server.call_tool(
            "plan_passage",
            PLAN_ARGS | {"latest_departure": (DEPARTURE + timedelta(days=2)).isoformat()},
        )
    assert time.monotonic() - started < 1
    assert threading.get_ident() not in adapter.threads
    async with asyncio.timeout(3):
        while gate.stats()["sweeps"]["jobs"]:
            await asyncio.sleep(0.01)


async def test_a_busy_server_says_so_to_the_model() -> None:
    server = build_server(adapter=_RecordingAdapter(), compute=ComputeGate(max_short=0))
    with pytest.raises(ToolError, match=r"busy with other calculations.*Try the same request"):
        await server.call_tool("plan_passage", PLAN_ARGS)


@pytest.mark.parametrize("timeout_s", [0, 5], ids=["no deadline", "deadline"])
async def test_the_message_of_any_exception_survives(timeout_s: float) -> None:
    """The SDK withholds the text of what is not a ``ToolError``.

    The model would read "Error executing tool plan_passage" where the tool
    said which argument to correct.
    """

    async def refuse() -> None:
        raise ValueError("lat 99 out of range [-90, 90]")

    with pytest.raises(ToolError, match=r"^lat 99 out of range") as caught:
        await guarded(refuse, timeout_s=timeout_s, gate=ComputeGate())()
    assert isinstance(caught.value.__cause__, ValueError)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("", DEFAULT_TOOL_TIMEOUT_S), ("30", 30.0), ("0", 0.0), ("soon", DEFAULT_TOOL_TIMEOUT_S)],
)
def test_timeout_from_env(raw: str, expected: float) -> None:
    assert tool_timeout_from_env({"OPENWIND_MCP_TOOL_TIMEOUT_S": raw}) == expected


def test_the_default_deadline_is_ninety_seconds() -> None:
    assert DEFAULT_TOOL_TIMEOUT_S == 90.0
