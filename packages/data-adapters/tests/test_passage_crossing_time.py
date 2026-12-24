# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The conditions of a segment are those of the hour the boat crosses it.

The seed is the Raz de Sein on 2026-12-23: leaving Camaret at 10:00, a slow
boat is at the Raz at 15:49, minutes from the turn of the tide, and the
current was read 3.8 h earlier, at the height of the opposing stream, because
the hours were laid out once at a cruising speed.

Weather and current are frozen here: a steady wind and a stream drawn as a
sine, turning at 15:45 local time like that day's. No atlas value is
committed (the atlases are under a no-redistribution commitment).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from openwind_data.adapters.base import (
    ForecastBundle,
    SeaPoint,
    SeaSeries,
    WindPoint,
    WindSeries,
)
from openwind_data.adapters.openmeteo import OpenMeteoAdapter
from openwind_data.routing.geometry import Point
from openwind_data.routing.notices import Notice
from openwind_data.routing.passage import (
    PassageReport,
    SegmentReport,
    estimate_passage,
    estimate_passage_for_arrival,
    estimate_passage_windows,
)
from openwind_data.routing.passage.sampling import _current_at
from openwind_data.testing import openmeteo_marine_response, openmeteo_wind_response

AROME = "meteofrance_arome_france"
RAZ_LAT = 48.04
CAMARET_AUDIERNE = [
    Point(48.28, -4.60),
    Point(48.25, -4.68),
    Point(48.09, -4.75),
    Point(47.99, -4.75),
    Point(48.00, -4.55),
]
DEPARTURE = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)
SLACK = datetime(2026, 12, 23, 14, 45, tzinfo=UTC)
TIDE_H = 12.42
# ``(TWS kn, TWD)``. Downwind in it a 30 ft cruiser is at the Raz at 15:49 local
# time, where a cruising speed lays it out before noon.
LIGHT_NORTHERLY = (7.7, 0.0)

Stream = Callable[[float, float, datetime], tuple[float, float]]


def raz_southbound_kn(when: datetime) -> float:
    """The stream at the Raz, positive southbound: against the boat before ``SLACK``."""
    return 4.5 * math.sin(2 * math.pi * ((when - SLACK).total_seconds() / 3600) / TIDE_H)


def raz_stream(lat: float, lon: float, when: datetime) -> tuple[float, float]:
    southbound = raz_southbound_kn(when) if abs(lat - RAZ_LAT) < 0.03 else 0.0
    return abs(southbound), 180.0 if southbound >= 0 else 0.0


class FrozenAdapter:
    """Hourly weather, wind and stream given as functions of the hour."""

    def __init__(
        self,
        stream: Stream,
        wind: Callable[[datetime], tuple[float, float]] = lambda t: LIGHT_NORTHERLY,
        wind_until: datetime | None = None,
    ) -> None:
        self._stream = stream
        self._wind = wind
        self._wind_until = wind_until
        self.models_asked: set[str] = set()

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        models = models or [AROME]
        self.models_asked.update(models)
        t = start.replace(minute=0, second=0, microsecond=0)
        hours: list[datetime] = []
        while t <= end:
            if t >= start:
                hours.append(t)
            t += timedelta(hours=1)
        wind = tuple(
            WindPoint(t, *self._wind(t), None)
            for t in hours
            if self._wind_until is None or t <= self._wind_until
        )
        sea = tuple(
            SeaPoint(
                t, 0.3, 6.0, 270.0, None, None, *self._stream(lat, lon, t), None, "openmeteo_smoc"
            )
            for t in hours
        )
        return ForecastBundle(
            lat, lon, start, end, {m: WindSeries(m, wind) for m in models}, SeaSeries(sea)
        )


def raz_segment(report: PassageReport) -> SegmentReport:
    return next(s for s in report.segments if abs((s.start.lat + s.end.lat) / 2 - RAZ_LAT) < 0.03)


def mid_time(seg: SegmentReport) -> datetime:
    return seg.start_time + (seg.end_time - seg.start_time) / 2


def southbound(seg: SegmentReport) -> float:
    assert seg.current_speed_kn is not None and seg.current_direction_to_deg is not None
    return -seg.current_speed_kn * math.cos(math.radians(seg.current_direction_to_deg))


async def test_the_raz_de_sein_is_read_when_the_boat_is_there() -> None:
    report = await estimate_passage(
        CAMARET_AUDIERNE,
        DEPARTURE,
        "cruiser_30ft",
        adapter=FrozenAdapter(raz_stream),
        model=AROME,
    )
    raz = raz_segment(report)
    at_raz = mid_time(raz)
    # The scene: 15:49 local time, minutes after the turn.
    assert abs(at_raz - datetime(2026, 12, 23, 14, 49, tzinfo=UTC)) < timedelta(minutes=5)
    # The stream of that instant. At the hour laid out at a cruising speed, it
    # was 4.4 kt against the boat.
    assert southbound(raz) == pytest.approx(raz_southbound_kn(at_raz), abs=0.05)
    assert abs(southbound(raz)) < 0.5
    assert report.max_sampling_drift_h is not None and report.max_sampling_drift_h < 0.1


async def test_every_segment_is_read_at_its_own_hour_in_both_directions() -> None:
    """The stream and the wind both change with the hour; each must match its segment."""

    def everywhere(lat: float, lon: float, when: datetime) -> tuple[float, float]:
        v = raz_southbound_kn(when) / 3
        return abs(v), 180.0 if v >= 0 else 0.0

    def hour_as_wind(when: datetime) -> tuple[float, float]:
        return LIGHT_NORTHERLY[0] + (when - DEPARTURE).total_seconds() / 3600 / 10, 0.0

    adapter = FrozenAdapter(everywhere, wind=hour_as_wind)
    forward = await estimate_passage(
        CAMARET_AUDIERNE,
        DEPARTURE,
        "cruiser_30ft",
        adapter=adapter,
        model=AROME,
    )
    backward = await estimate_passage_for_arrival(
        CAMARET_AUDIERNE,
        forward.arrival_time,
        "cruiser_30ft",
        adapter=adapter,
        model=AROME,
    )
    for report in (forward, backward.report):
        for seg in report.segments:
            at = mid_time(seg)
            assert southbound(seg) == pytest.approx(raz_southbound_kn(at) / 3, abs=0.1)
            # The wind stays the closest hour's, half an hour off at most.
            assert seg.tws_kn == pytest.approx(hour_as_wind(at)[0], abs=0.06)
    # Read at the right hours, the two walks tell the same passage.
    assert abs(backward.report.departure_time - DEPARTURE) < timedelta(minutes=15)


def _minute_by_minute(nm: float, boat_kn: float, along: Callable[[datetime], float]) -> float:
    """Hours to sail ``nm`` from ``DEPARTURE``, the stream read every minute."""
    left, t = nm, DEPARTURE
    while left > 0:
        left -= max(boat_kn + along(t), 0.5) / 60
        t += timedelta(minutes=1)
    return (t - DEPARTURE).total_seconds() / 3600


@pytest.mark.parametrize(
    ("nm", "turn_h"),
    [
        # Stopped at the start, let go when the stream eases, two hours later.
        pytest.param(4.8, 2.0, id="stopped-then-let-go"),
        # Ten miles at 2.4 kn: the stream turns twice before they are sailed.
        pytest.param(9.9, 1.0, id="two-turns-in-one-segment"),
        pytest.param(9.9, 4.0, id="against-first"),
    ],
)
async def test_the_current_is_followed_all_along_a_segment(nm: float, turn_h: float) -> None:
    """One reading per segment is not enough: whichever hour it is, it is wrong.

    Read at the start, a leg against a strong stream takes ten hours at the
    floor speed; read five hours on, one hour with a fair stream.
    """
    turn = DEPARTURE + timedelta(hours=turn_h)

    def southbound_at(when: datetime) -> float:
        return 3.5 * math.sin(2 * math.pi * ((when - turn).total_seconds() / 3600) / TIDE_H)

    def stream(lat: float, lon: float, when: datetime) -> tuple[float, float]:
        v = southbound_at(when)
        return abs(v), 180.0 if v >= 0 else 0.0

    report = await estimate_passage(
        [Point(48.10, -4.75), Point(48.10 - nm / 60, -4.75)],
        DEPARTURE,
        "cruiser_30ft",
        efficiency=0.42,
        adapter=FrozenAdapter(stream, wind=lambda t: (12.0, 90.0)),
        model=AROME,
    )
    (leg,) = report.segments
    expected = _minute_by_minute(leg.distance_nm, leg.boat_speed_kn, southbound_at)
    assert report.duration_h == pytest.approx(expected, abs=0.1)
    # The speed over ground is that of the whole leg, turn included.
    assert leg.sog_kn == pytest.approx(leg.distance_nm / leg.duration_h)


async def test_past_the_end_of_the_wind_the_last_hours_are_kept() -> None:
    """The boat outlasts the model: no other model asked, and the current still right."""
    adapter = FrozenAdapter(raz_stream, wind_until=DEPARTURE + timedelta(hours=5))
    report = await estimate_passage(
        CAMARET_AUDIERNE,
        DEPARTURE,
        "cruiser_30ft",
        adapter=adapter,
        model=AROME,
        model_chain=(AROME, "icon_eu"),
    )
    raz = raz_segment(report)
    assert adapter.models_asked == {AROME}
    assert southbound(raz) == pytest.approx(raz_southbound_kn(mid_time(raz)), abs=0.25)
    # And the report says how old that wind is.
    assert report.max_sampling_drift_h is not None and report.max_sampling_drift_h > 1.0


def _stale_wind(report: PassageReport) -> list[Notice]:
    return [n for n in report.notices if n.code == "passage.stale_wind"]


async def _camaret_audierne(wind_until: datetime | None) -> PassageReport:
    return await estimate_passage(
        CAMARET_AUDIERNE,
        DEPARTURE,
        "cruiser_30ft",
        adapter=FrozenAdapter(raz_stream, wind_until=wind_until),
        model=AROME,
    )


async def test_a_wind_kept_for_hours_past_the_forecast_is_said() -> None:
    """The figures of the last legs look like the others: only a notice tells them apart."""
    until = DEPARTURE + timedelta(hours=4)
    report = await _camaret_audierne(until)
    late = [s for s in report.segments if mid_time(s) - until > timedelta(hours=2)]
    assert late and len(late) < len(report.segments)
    [n] = _stale_wind(report)
    assert n.message in report.warnings
    assert n.params == {
        "gap_h": f"{report.max_sampling_drift_h:.0f}",
        "nm": f"{sum(s.distance_nm for s in late):.0f}",
    }


@pytest.mark.parametrize("hours_short", [None, 0.5, 1.5])
async def test_a_wind_an_hour_old_is_not_worth_a_notice(hours_short: float | None) -> None:
    """The forecast itself is no finer than that at the end of its run."""
    last = mid_time((await _camaret_audierne(None)).segments[-1])
    until = None if hours_short is None else last - timedelta(hours=hours_short)
    assert _stale_wind(await _camaret_audierne(until)) == []


class _CountingUpstream:
    """Open-Meteo's two endpoints, answering any date, counting the requests."""

    def __init__(self) -> None:
        self.requests = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        q = request.url.params
        day = datetime.fromisoformat(q["start_date"]).replace(tzinfo=UTC)
        last = datetime.fromisoformat(q["end_date"]).replace(tzinfo=UTC) + timedelta(hours=23)
        axis = [
            day + timedelta(hours=h) for h in range(int((last - day).total_seconds() // 3600) + 1)
        ]
        body = (
            openmeteo_marine_response if "marine" in request.url.host else openmeteo_wind_response
        )
        points = zip(q["latitude"].split(","), q["longitude"].split(","), strict=True)
        return httpx.Response(200, json=[body(float(a), float(b), axis) for a, b in points])


async def test_reading_the_right_hour_costs_no_request() -> None:
    """One batched call for the wind and one for the sea, however slow the boat."""
    # A real date, tomorrow at midnight UTC: the adapter checks the horizon.
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    departure = today + timedelta(days=1)

    async def requests(run) -> int:
        upstream = _CountingUpstream()
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            await run(OpenMeteoAdapter(client, http_min_interval_s=0))
        return upstream.requests

    assert (
        await requests(
            lambda a: estimate_passage(
                CAMARET_AUDIERNE, departure, "cruiser_30ft", efficiency=0.5, adapter=a, model=AROME
            )
        )
        == 2
    )
    # Backward from six in the morning, a slow boat leaves the day before.
    assert (
        await requests(
            lambda a: estimate_passage_for_arrival(
                CAMARET_AUDIERNE,
                departure + timedelta(hours=6),
                "cruiser_30ft",
                efficiency=0.5,
                adapter=a,
                model=AROME,
            )
        )
        == 2
    )
    assert (
        await requests(
            lambda a: estimate_passage_windows(
                CAMARET_AUDIERNE,
                departure,
                departure + timedelta(hours=24),
                "cruiser_30ft",
                efficiency=0.5,
                adapter=a,
                model=AROME,
            )
        )
        == 2
    )


def _sea(when: datetime, speed: float | None, to: float | None, source: str) -> SeaPoint:
    return SeaPoint(when, 1.0, 6.0, 270.0, None, None, speed, to, None, source)


def test_the_current_is_read_between_the_hours() -> None:
    one, two = DEPARTURE, DEPARTURE + timedelta(hours=1)
    points = (_sea(one, 2.0, 0.0, "a"), _sea(two, 1.0, 180.0, "a"))
    speed, to, source = _current_at(points, one + timedelta(minutes=20))
    assert (speed, source) == (pytest.approx(1.0), "a")
    assert to == pytest.approx(0.0, abs=1e-6)
    speed, to, _ = _current_at(points, one + timedelta(minutes=50))
    assert (speed, to) == (pytest.approx(0.5), pytest.approx(180.0))
    # On the hour, and outside the hours in hand: the hour as it is.
    assert _current_at(points, one) == (2.0, 0.0, "a")
    assert _current_at(points, two + timedelta(minutes=5)) == (1.0, 180.0, "a")


@pytest.mark.parametrize(
    "other",
    [
        pytest.param((1.0, 180.0, "b"), id="another-source"),
        pytest.param((None, None, "a"), id="no-current"),
    ],
)
def test_two_hours_that_do_not_compare_are_not_mixed(other) -> None:
    one, two = DEPARTURE, DEPARTURE + timedelta(hours=1)
    points = (_sea(one, 2.0, 0.0, "a"), _sea(two, *other))
    assert _current_at(points, one + timedelta(minutes=20)) == (2.0, 0.0, "a")
    assert _current_at(points, one + timedelta(minutes=40)) == other
    assert _current_at((), one) == (None, None, None)
