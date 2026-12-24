# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""A comparison of departures never holds the server, nor outlives its caller."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fake_requests import FakeRequest
from openwind_data.compute import ComputeGate

from openwind_api.routes import passage as passage_routes

DEPARTURE = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
SWEEP = {
    "waypoints": [[43.30, 5.35], [43.00, 6.20]],
    "departure": DEPARTURE.isoformat(),
    "latest_departure": (DEPARTURE + timedelta(hours=6)).isoformat(),
    "archetype": "cruiser_40ft",
}


async def test_the_loop_turns_during_a_comparison(monkeypatch) -> None:
    turned = threading.Event()
    seen: list[bool] = []

    async def compute(*_args, **_kwargs):
        seen.append(turned.wait(2))
        return []

    monkeypatch.setattr(passage_routes, "estimate_passage_windows", compute)
    answer = asyncio.ensure_future(passage_routes.api_passage(FakeRequest(SWEEP)))
    await asyncio.sleep(0.01)
    turned.set()  # reached only if the loop is free
    assert (await answer).status_code == 200
    assert seen == [True]


async def test_too_many_comparisons_are_refused_with_a_wait_the_web_app_reads() -> None:
    request = FakeRequest(SWEEP)
    request.app.state.services.compute = ComputeGate(max_sweeps=0)
    response = await passage_routes.api_passage(request)
    body = json.loads(bytes(response.body))
    assert response.status_code == 429
    assert body["code"] == "rate_limited"
    assert body["retry_after"] > 0
    assert response.headers["Retry-After"] == str(body["retry_after"])


async def test_a_caller_gone_stops_the_calculation(monkeypatch) -> None:
    steps = 0

    async def compute(*_args, **_kwargs):
        nonlocal steps
        while True:
            steps += 1
            time.sleep(0.001)
            await asyncio.sleep(0)

    async def hang_up() -> dict:
        await asyncio.sleep(0.03)
        return {"type": "http.disconnect"}

    monkeypatch.setattr(passage_routes, "estimate_passage_windows", compute)
    request = FakeRequest(SWEEP)
    request.receive = hang_up
    gate = request.app.state.services.compute
    assert (await passage_routes.api_passage(request)).status_code == 499
    async with asyncio.timeout(3):
        while gate.stats()["sweeps"]["jobs"]:
            await asyncio.sleep(0.001)
    reached = steps
    await asyncio.sleep(0.01)
    assert 0 < steps == reached


@pytest.mark.parametrize("extra", [{}, {"latest_departure": None}], ids=["sweep", "single"])
async def test_an_engine_error_keeps_its_code(extra) -> None:
    response = await passage_routes.api_passage(FakeRequest(SWEEP | extra | {"archetype": "raft"}))
    assert json.loads(bytes(response.body))["code"] == "unknown_archetype"
