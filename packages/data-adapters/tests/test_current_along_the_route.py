# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Where an atlas answers, the current is read where the boat is.

The seed is Brest to Lorient on 2026-12-23: the leg through the Raz de Sein is
ten miles long, its middle falls in quiet water, and the passage was computed
with 2.3 kt at the most where the boat meets 6.3.

The race here is drawn: a mile of strong stream on a ten-mile leg due south,
in a steady wind. No atlas value is committed.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

import pytest

from openwind_data.adapters.base import ForecastBundle, SeaSeries
from openwind_data.currents.confidence import unknown_current_at
from openwind_data.routing.complexity import score_complexity
from openwind_data.routing.geometry import Point
from openwind_data.routing.passage import (
    PassageReport,
    estimate_passage,
    estimate_passage_for_arrival,
)
from tests.test_passage_crossing_time import AROME, FrozenAdapter

DEPARTURE = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)
# A hair under ten miles, read in 21 equal shares. The scenes are cut on them, so
# that the durations expected are exact.
NORTH, SOUTH = Point(48.10, -5.40), Point(48.10 - 9.98 / 60, -5.40)
ATLAS = "marc_finis_250m"
GIRONDE_BAR = Point(45.6026, -1.2247)
SAINT_MALO = Point(48.642, -2.037)
BEAM = (12.0, 90.0)
LEG_NM = 9.98
SHARE = LEG_NM / 21
RACE = 3 * SHARE

Stream = Callable[[float, float, datetime], tuple[float, float]]


@dataclass(frozen=True)
class Place:
    lat: float
    lon: float
    source: str | None
    stream: Stream
    blind: bool = False
    alone: bool = False

    def tide_only(self, when: datetime) -> bool:
        return self.alone

    def known_from(self, source: str | None) -> bool:
        if source == "unknown" or self.blind:
            return False
        return unknown_current_at(self.lat, self.lon, source) is None

    def at(self, when: datetime) -> tuple[float, float]:
        return self.stream(self.lat, self.lon, when)


class DrawnAdapter(FrozenAdapter):
    """Still water in the weather service, a drawn stream in the atlas.

    ``source_at`` says which atlas answers at a latitude, ``None`` for none.
    """

    def __init__(
        self,
        stream: Stream,
        *,
        source_at: Callable[[float], str | None] = lambda lat: ATLAS,
        blind_at: Callable[[float], bool] = lambda lat: False,
        alone: bool = False,
        wind: tuple[float, float] = BEAM,
        sea: Stream = lambda lat, lon, when: (0.0, 0.0),
    ) -> None:
        super().__init__(sea, wind=lambda t: wind)
        self.atlas = stream
        self.source_at = source_at
        self.blind_at = blind_at
        self.alone = alone
        self.asked: list[int] = []

    def streams(self) -> DrawnAdapter:
        return self

    def along(
        self, lat1: float, lon1: float, lat2: float, lon2: float, count: int
    ) -> tuple[Place, ...]:
        self.asked.append(count)
        lats = [lat1 + (i + 0.5) / count * (lat2 - lat1) for i in range(count)]
        return tuple(
            Place(lat, lon1, self.source_at(lat), self.atlas, self.blind_at(lat), self.alone)
            for lat in lats
        )


def shares_down(lat: float) -> float:
    return (NORTH.lat - lat) * 60 / SHARE


def race(first: int, speed_kn: float, to: float) -> Stream:
    """Stream over three shares of the leg from the ``first``, still water elsewhere."""

    def stream(lat: float, lon: float, when: datetime) -> tuple[float, float]:
        return (speed_kn, to) if first <= shares_down(lat) < first + 3 else (0.0, to)

    return stream


async def sail(adapter: FrozenAdapter, **kwargs: object) -> PassageReport:
    return await estimate_passage(
        [NORTH, SOUTH],
        DEPARTURE,
        "cruiser_30ft",
        adapter=adapter,
        model=AROME,
        segment_length_nm=20.0,
        use_wave_correction=False,
        **kwargs,  # type: ignore[arg-type]
    )


async def test_a_race_off_the_middle_of_the_leg_is_met() -> None:
    (leg,) = (await sail(DrawnAdapter(race(4, 3.0, 0.0)))).segments
    assert leg.current_speed_kn == 0.0, "the middle of the leg is in still water"
    assert leg.current_max_kn == 3.0
    assert leg.current_max_direction_to_deg == 0.0
    # The race against three knots, the rest at boat speed.
    v = leg.boat_speed_kn
    assert leg.duration_h == pytest.approx((LEG_NM - RACE) / v + RACE / (v - 3.0), rel=0.002)


async def test_a_race_at_the_middle_is_not_charged_to_the_whole_leg() -> None:
    (leg,) = (await sail(DrawnAdapter(race(9, 3.0, 0.0)))).segments
    assert leg.current_speed_kn == 3.0
    v = leg.boat_speed_kn
    assert leg.duration_h == pytest.approx((LEG_NM - RACE) / v + RACE / (v - 3.0), rel=0.002)


async def test_the_stream_is_that_of_the_hour_the_boat_is_at_the_race() -> None:
    """A race eight miles down that runs only for the first hour: the boat misses it."""
    still_running = DEPARTURE + timedelta(hours=1)
    drawn = race(17, 4.0, 0.0)

    def stream(lat: float, lon: float, when: datetime) -> tuple[float, float]:
        return drawn(lat, lon, when) if when < still_running else (0.0, 0.0)

    (leg,) = (await sail(DrawnAdapter(stream))).segments
    assert leg.current_max_kn == 0.0
    assert leg.duration_h == pytest.approx(leg.distance_nm / leg.boat_speed_kn, rel=1e-6)


async def test_solving_for_the_arrival_meets_the_same_race() -> None:
    def turning(lat: float, lon: float, when: datetime) -> tuple[float, float]:
        hours = (when - DEPARTURE).total_seconds() / 3600
        along = 3.0 * math.sin(2 * math.pi * hours / 12.4) * (1.0 if lat < 48.0 else 0.2)
        return abs(along), 180.0 if along >= 0 else 0.0

    adapter = DrawnAdapter(turning)
    forward = await sail(adapter)
    backward = await estimate_passage_for_arrival(
        [NORTH, SOUTH],
        forward.arrival_time,
        "cruiser_30ft",
        adapter=adapter,
        model=AROME,
        segment_length_nm=20.0,
        use_wave_correction=False,
    )
    drift = backward.report.departure_time - DEPARTURE
    assert abs(drift) < timedelta(minutes=2)
    assert backward.report.segments[0].current_max_kn == pytest.approx(
        forward.segments[0].current_max_kn, abs=0.05
    )


async def test_wind_against_the_race_is_said_even_off_the_middle() -> None:
    """Wind from the north, race setting north: the sea breaks there."""
    report = await sail(DrawnAdapter(race(2, 3.0, 0.0), wind=(12.0, 0.0)))
    assert report.segments[0].sea_flag == "wind_against_current"
    score = score_complexity(report)
    assert score.wind_against_current
    (warning,) = [w for w in score.warnings if w.kind == "current"]
    assert warning.params is not None and warning.params["current_range"] == "3.0"


async def test_a_pass_no_source_sees_makes_the_leg_unknown_and_the_rest_still_counts() -> None:
    adapter = DrawnAdapter(
        lambda lat, lon, when: (2.0, 180.0), blind_at=lambda lat: shares_down(lat) > 17
    )
    (leg,) = (await sail(adapter)).segments
    assert (leg.current_speed_kn, leg.current_max_kn) == (None, None)
    assert leg.current_source == "unknown"
    v = leg.boat_speed_kn
    assert leg.duration_h == pytest.approx(17 * SHARE / (v + 2.0) + 4 * SHARE / v, rel=0.002)


async def test_past_the_edge_of_the_atlas_the_weather_service_is_read() -> None:
    adapter = DrawnAdapter(
        lambda lat, lon, when: (2.0, 180.0),
        source_at=lambda lat: ATLAS if shares_down(lat) < 11 else None,
        sea=lambda lat, lon, when: (1.0, 0.0),
    )
    (leg,) = (await sail(adapter)).segments
    v = leg.boat_speed_kn
    assert leg.duration_h == pytest.approx(
        11 * SHARE / (v + 2.0) + 10 * SHARE / (v - 1.0), rel=0.002
    )


async def test_with_no_atlas_on_the_way_nothing_changes() -> None:
    def sea(lat: float, lon: float, when: datetime) -> tuple[float, float]:
        return 1.0 + (when - DEPARTURE).total_seconds() / 36000, 0.0

    plain = await sail(FrozenAdapter(sea, wind=lambda t: BEAM))
    drawn = await sail(
        DrawnAdapter(lambda lat, lon, when: (9.0, 0.0), source_at=lambda lat: None, sea=sea)
    )
    assert drawn == plain
    assert plain.segments[0].current_max_kn is None


async def test_the_readings_are_half_a_mile_apart_and_bounded() -> None:
    adapter = DrawnAdapter(lambda lat, lon, when: (0.5, 0.0))
    await sail(adapter)
    assert adapter.asked == [21]
    adapter.asked.clear()
    await estimate_passage(
        [NORTH, Point(44.0, -5.40)], DEPARTURE, "cruiser_30ft", adapter=adapter, model=AROME
    )
    assert 200 <= sum(adapter.asked) <= 200 + 2 * len(adapter.asked)


async def test_a_race_already_in_the_weather_is_not_spread_past_its_atlas() -> None:
    """The web app's series: the current of an atlas, under its label, one per few miles."""

    class Overlaid(DrawnAdapter):
        async def fetch(self, *args: object, **kwargs: object) -> ForecastBundle:
            bundle = await super().fetch(*args, **kwargs)  # type: ignore[arg-type]
            points = tuple(replace(p, current_source=ATLAS) for p in bundle.sea.points)
            return replace(bundle, sea=SeaSeries(points))

    adapter = Overlaid(
        lambda lat, lon, when: (2.0, 180.0),
        source_at=lambda lat: ATLAS if shares_down(lat) < 11 else None,
        sea=lambda lat, lon, when: (4.0, 0.0),
    )
    (leg,) = (await sail(adapter)).segments
    v = leg.boat_speed_kn
    assert leg.duration_h == pytest.approx(11 * SHARE / (v + 2.0) + 10 * SHARE / v, rel=0.002)


async def test_each_part_of_a_leg_is_held_against_the_atlas_read_there() -> None:
    # Into the Gironde: AQUI reads less than half of the current on the bar,
    # another atlas answers at the middle of the leg, where the report takes its
    # source.
    def drawn(lat: float) -> str:
        return "marc_aqui_250m" if lat > 45.59 else ATLAS

    route = [Point(45.49, GIRONDE_BAR.lon), GIRONDE_BAR]
    adapter = DrawnAdapter(lambda lat, lon, when: (0.1, 0.0), source_at=drawn)
    report = await estimate_passage(
        route, DEPARTURE, "cruiser_30ft", adapter=adapter, segment_length_nm=20.0
    )
    assert [s.current_source for s in report.segments] == [ATLAS]
    [low] = [n for n in report.notices if n.code == "currents.underestimated"]
    assert low.params["zones"] == "Barre de la Gironde"


async def test_a_harbour_mouth_too_weak_to_read_does_not_hide_the_stream_outside() -> None:
    # Ten miles out of Saint-Malo under MANW: a quarter of the current within a
    # kilometre of the entrance, three knots of fair stream after it.
    route = [SAINT_MALO, Point(SAINT_MALO.lat + 9.98 / 60, SAINT_MALO.lon)]
    adapter = DrawnAdapter(
        lambda lat, lon, when: (3.0, 0.0), source_at=lambda lat: "marc_manw_250m"
    )
    report = await estimate_passage(
        route, DEPARTURE, "cruiser_30ft", adapter=adapter, segment_length_nm=20.0
    )
    (leg,) = report.segments
    assert leg.current_source == "marc_manw_250m" and leg.current_speed_kn == 3.0
    # The first shares are sailed without current, and only those.
    v = leg.boat_speed_kn
    lost = sum((i + 0.5) * SHARE * 1.85 <= 1.0 for i in range(21))
    assert lost >= 1
    assert leg.duration_h == pytest.approx(
        lost * SHARE / v + (21 - lost) * SHARE / (v + 3.0), rel=0.002
    )
    [unknown] = [n for n in report.notices if n.code.startswith("currents.")]
    assert unknown.code == "currents.unknown"
    assert unknown.params == {"zones": "Saint-Malo (entrée du port) 2.5 kn", "count": 1}


async def test_a_leg_whose_middle_is_in_the_pass_has_no_current() -> None:
    route = [
        Point(SAINT_MALO.lat - 0.02, SAINT_MALO.lon),
        Point(SAINT_MALO.lat + 0.02, SAINT_MALO.lon),
    ]
    adapter = DrawnAdapter(
        lambda lat, lon, when: (3.0, 0.0), source_at=lambda lat: "marc_manw_250m"
    )
    report = await estimate_passage(
        route, DEPARTURE, "cruiser_30ft", adapter=adapter, segment_length_nm=20.0
    )
    (leg,) = report.segments
    assert (leg.current_source, leg.current_speed_kn) == ("unknown", None)


@pytest.mark.parametrize("alone", [False, True])
async def test_the_tide_alone_is_told_with_its_distance(alone: bool) -> None:
    report = await sail(DrawnAdapter(race(4, 3.0, 0.0), alone=alone))
    told = [n.params for n in report.notices if n.code == "currents.tide_only"]
    assert told == ([{"nm": "10"}] if alone else [])
