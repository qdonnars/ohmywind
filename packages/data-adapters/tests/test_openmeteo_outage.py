# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Open-Meteo down: its last answer serves for a few hours, and it is said."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from openwind_data.adapters import openmeteo
from openwind_data.adapters.base import UpstreamRateLimitError
from openwind_data.adapters.openmeteo import OpenMeteoAdapter
from openwind_data.routing.geometry import Point
from openwind_data.routing.passage import estimate_passage, estimate_passage_windows
from openwind_data.testing import openmeteo_marine_response, openmeteo_wind_response

AROME = "meteofrance_arome_france"
TODAY = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
START, END = TODAY + timedelta(days=1, hours=6), TODAY + timedelta(days=1, hours=12)
BREST = (48.3, -4.6)
ROUTE = [Point(48.3, -4.6), Point(48.0, -4.9), Point(47.7, -4.4)]
CODE = "passage.outdated_forecast"


class _OpenMeteo:
    """Answers any date, until ``fails`` says how it fails."""

    def __init__(self) -> None:
        self.requests = 0
        self.fails: Exception | httpx.Response | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        if isinstance(self.fails, Exception):
            raise self.fails
        if self.fails is not None:
            return self.fails
        q = request.url.params
        first, last = (
            datetime.fromisoformat(q[k]).replace(tzinfo=UTC) for k in ("start_date", "end_date")
        )
        hours = [first + timedelta(hours=h) for h in range(((last - first).days + 1) * 24)]
        body = (
            openmeteo_marine_response if "marine" in request.url.host else openmeteo_wind_response
        )
        lats, lons = q["latitude"].split(","), q["longitude"].split(",")
        answers = [body(float(a), float(b), hours) for a, b in zip(lats, lons, strict=True)]
        return httpx.Response(200, json=answers if len(answers) > 1 else answers[0])


FAILURES = {
    "timeout": lambda: httpx.ReadTimeout("slow"),
    "connection": lambda: httpx.ConnectError("down"),
    "server error": lambda: httpx.Response(503),
    "quota": lambda: httpx.Response(
        429, json={"error": True, "reason": "Daily API request limit exceeded."}
    ),
}


@pytest.fixture
def service() -> _OpenMeteo:
    return _OpenMeteo()


@pytest.fixture
async def adapter(service: _OpenMeteo) -> AsyncIterator[OpenMeteoAdapter]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(service)) as client:
        yield OpenMeteoAdapter(client, http_min_interval_s=0)


def _age(adapter: OpenMeteoAdapter, by: timedelta) -> datetime:
    """Make every answer held older. When the oldest was received."""
    for key, entry in list(adapter._cache.items()):
        at = entry.fetched_at - by
        adapter._cache[key] = replace(
            entry, fetched_at=at, bundle=replace(entry.bundle, requested_at=at)
        )
    return min(e.fetched_at for e in adapter._cache.values())


@pytest.mark.parametrize("failure", FAILURES)
async def test_the_last_answer_serves_marked_and_dated(
    service: _OpenMeteo, adapter: OpenMeteoAdapter, failure: str
) -> None:
    fresh = await adapter.fetch(*BREST, START, END)
    assert not fresh.outdated
    received = _age(adapter, timedelta(hours=3))
    service.fails = FAILURES[failure]()
    kept = await adapter.fetch(*BREST, START, END)
    assert kept == replace(fresh, outdated=True, requested_at=received)


@pytest.mark.parametrize("failure", FAILURES)
async def test_with_nothing_to_serve_the_error_is_the_one_of_before(
    service: _OpenMeteo, adapter: OpenMeteoAdapter, failure: str
) -> None:
    expected = UpstreamRateLimitError if failure == "quota" else httpx.HTTPError
    service.fails = FAILURES[failure]()
    with pytest.raises(expected):
        await adapter.fetch(*BREST, START, END)
    # Too old, or not over these hours: the same as nothing.
    service.fails = None
    await adapter.fetch(*BREST, START, END)
    service.fails = FAILURES[failure]()
    with pytest.raises(expected):
        await adapter.fetch(*BREST, START, END + timedelta(days=9))
    _age(adapter, openmeteo.OUTDATED_MAX + timedelta(minutes=1))
    with pytest.raises(expected):
        await adapter.fetch(*BREST, START, END)


async def test_a_request_open_meteo_dislikes_is_not_an_outage(
    service: _OpenMeteo, adapter: OpenMeteoAdapter
) -> None:
    await adapter.fetch(*BREST, START, END)
    _age(adapter, timedelta(hours=1))
    service.fails = httpx.Response(400, json={"error": True, "reason": "unknown variable"})
    with pytest.raises(httpx.HTTPStatusError):
        await adapter.fetch(*BREST, START, END)


async def test_the_service_back_the_forecast_is_fresh_again(
    service: _OpenMeteo, adapter: OpenMeteoAdapter, monkeypatch
) -> None:
    await adapter.fetch(*BREST, START, END)
    _age(adapter, timedelta(hours=1))
    service.fails = httpx.Response(503)
    assert (await adapter.fetch(*BREST, START, END)).outdated
    service.fails = None
    monkeypatch.setattr(adapter, "_down_until", 0.0)  # the pause is over
    assert not (await adapter.fetch(*BREST, START, END)).outdated


async def _sweep(adapter: OpenMeteoAdapter):
    return await estimate_passage_windows(
        ROUTE, START, START + timedelta(hours=5), "cruiser_30ft", adapter=adapter, model=AROME
    )


@pytest.mark.parametrize("failure", ["timeout", "quota"])
async def test_every_passage_says_when_its_forecast_was_received(
    service: _OpenMeteo, adapter: OpenMeteoAdapter, failure: str
) -> None:
    fresh = await _sweep(adapter)
    assert all(CODE not in [n.code for n in r.notices] for r in fresh)
    assert all(r.outdated_since is None for r in fresh)
    received = _age(adapter, timedelta(hours=2))
    service.fails, service.requests = FAILURES[failure](), 0
    kept = await _sweep(adapter)
    for report, before in zip(kept, fresh, strict=True):
        assert report.segments == before.segments
        assert report.outdated_since is not None
        assert abs(report.outdated_since - received) < timedelta(seconds=5)
        [said] = [n for n in report.notices if n.code == CODE]
        assert said.params == {"time": f"{report.outdated_since:%H:%M}"}
        assert said.message in report.warnings
    # Asked once, not once per point: each would wait out its own timeout.
    assert service.requests <= 2


async def test_a_spent_quota_still_stops_a_passage_nothing_is_known_of(
    service: _OpenMeteo, adapter: OpenMeteoAdapter
) -> None:
    await adapter.fetch(*BREST, START, END)
    _age(adapter, timedelta(hours=1))
    service.fails = FAILURES["quota"]()
    with pytest.raises(UpstreamRateLimitError, match="Daily"):
        await estimate_passage(ROUTE, START, "cruiser_30ft", adapter=adapter, model=AROME)


async def test_a_kept_answer_carries_the_asker_s_own_point(adapter: OpenMeteoAdapter) -> None:
    """One cell serves everyone in it, and nobody reads where somebody else asked."""
    await adapter.fetch(47.6512, -3.4478, START, END)
    mine = await adapter.fetch(47.65, -3.45, START, END)
    assert (mine.lat, mine.lon) == (47.65, -3.45)


async def test_the_cache_drops_the_oldest_answers_first(
    adapter: OpenMeteoAdapter, monkeypatch
) -> None:
    monkeypatch.setattr(openmeteo, "CACHE_MAX_ENTRIES", 3)
    points = [(48.0 + i / 10, -5.0) for i in range(4)]
    for p in points[:3]:
        await adapter.fetch(*p, START, END)
    _age(adapter, openmeteo.CACHE_TTL)
    await adapter.fetch(*points[0], START, END)  # asked again: the youngest now
    await adapter.fetch(*points[3], START, END)
    assert [k.lat_round for k in adapter._cache] == [48.2, 48.0, 48.3]
    _age(adapter, openmeteo.OUTDATED_MAX)
    await adapter.fetch(*points[1], START, END)
    assert [k.lat_round for k in adapter._cache] == [48.1]  # the others serve no one
