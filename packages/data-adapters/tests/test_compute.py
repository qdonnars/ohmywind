# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The compute gate: heavy work leaves the event loop, a few jobs at a time."""

from __future__ import annotations

import asyncio
import threading
import time

import httpx
import pytest
import respx

from openwind_data.adapters.openmeteo import FORECAST_URL, MARINE_URL, OpenMeteoAdapter
from openwind_data.compute import ComputeGate, ServerBusyError, at_home
from tests.test_openmeteo_single_flight import END, START


async def _until(condition) -> None:
    async with asyncio.timeout(3):
        while not condition():
            await asyncio.sleep(0.001)


async def test_the_loop_turns_while_a_job_computes() -> None:
    turned = threading.Event()

    async def compute() -> bool:
        await asyncio.sleep(0)
        return turned.wait(2)

    job = asyncio.ensure_future(ComputeGate().run(compute))
    await asyncio.sleep(0.01)
    turned.set()  # reached only if the loop is free
    assert await job


async def test_sweeps_take_turns_and_a_short_job_does_not_wait_for_them() -> None:
    gate = ComputeGate()
    release = threading.Event()
    started: list[int] = []

    def sweep(i: int) -> int:
        started.append(i)
        release.wait(3)
        return i

    jobs = [asyncio.ensure_future(gate.run(lambda i=i: sweep(i), sweep=True)) for i in range(3)]
    await _until(lambda: started)
    assert await gate.run(lambda: "quick") == "quick"
    assert started == [0]
    assert gate.stats()["sweeps"]["jobs"] == 3
    release.set()
    assert await asyncio.gather(*jobs) == [0, 1, 2]
    assert started == [0, 1, 2]
    assert gate.stats()["sweeps"]["jobs"] == 0


async def test_a_full_line_and_a_long_wait_are_refused() -> None:
    gate = ComputeGate(max_sweeps=2, max_wait_s=0.05)
    release = threading.Event()
    first = asyncio.ensure_future(gate.run(lambda: release.wait(3), sweep=True))
    second = asyncio.ensure_future(gate.run(lambda: None, sweep=True))
    await asyncio.sleep(0)
    with pytest.raises(ServerBusyError) as refused:
        await gate.run(lambda: None, sweep=True)
    assert refused.value.retry_after_s > 0
    with pytest.raises(ServerBusyError):
        await second  # no slot in time
    release.set()
    assert await first
    assert gate.stats()["sweeps"] == {"jobs": 0, "max_jobs": 2, "refused": 2}
    await gate.run(lambda: None, sweep=True)  # the line is free again


async def test_a_caller_who_gives_up_stops_its_job_and_frees_the_slot() -> None:
    gate = ComputeGate()
    steps = 0

    async def compute() -> None:
        nonlocal steps
        while True:
            steps += 1
            time.sleep(0.001)
            await asyncio.sleep(0)

    with pytest.raises(TimeoutError):
        await asyncio.wait_for(gate.run(compute, sweep=True), 0.05)
    await _until(lambda: gate.stats()["sweeps"]["jobs"] == 0)
    reached = steps
    assert await gate.run(lambda: "next", sweep=True) == "next"
    assert steps == reached


async def test_a_job_leaves_its_slot_while_it_waits_for_the_network() -> None:
    gate = ComputeGate()
    home = asyncio.get_running_loop()
    answered = asyncio.Event()
    order: list[str] = []

    async def network() -> str:
        assert asyncio.get_running_loop() is home
        order.append("asked")
        await answered.wait()
        return "forecast"

    async def waiting() -> str:
        answer = await at_home(network)
        order.append("back")
        return answer

    job = asyncio.ensure_future(gate.run(waiting, sweep=True))
    await _until(lambda: order)
    await gate.run(lambda: order.append("other"), sweep=True)
    answered.set()
    assert await job == "forecast"
    assert order == ["asked", "other", "back"]


async def test_an_error_and_a_context_cross_the_thread() -> None:
    async def fail() -> None:
        raise ValueError("lat 99 out of range")

    with pytest.raises(ValueError, match="lat 99"):
        await ComputeGate().run(fail)


@respx.mock
async def test_jobs_share_one_adapter_its_connections_and_its_flights(
    forecast_marseille_arome, marine_porquerolles
) -> None:
    async def slowly(payload: dict) -> httpx.Response:
        await asyncio.sleep(0.02)
        return httpx.Response(200, json=payload)

    forecast = respx.get(FORECAST_URL).mock(side_effect=lambda _: slowly(forecast_marseille_arome))
    respx.get(MARINE_URL).mock(side_effect=lambda _: slowly(marine_porquerolles))
    gate = ComputeGate()
    async with httpx.AsyncClient() as client:
        adapter = OpenMeteoAdapter(client, http_min_interval_s=0.001)
        bundles = await asyncio.gather(
            *[
                gate.run(lambda: adapter.fetch(lat=43.30, lon=5.35, start=START, end=END))
                for _ in range(6)
            ]
        )
    assert forecast.call_count == 1
    assert all(b.wind_by_model == bundles[0].wind_by_model for b in bundles)
