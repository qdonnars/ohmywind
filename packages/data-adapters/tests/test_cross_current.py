# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""A current across the route costs time: the boat crabs to stay on it.

The current used to be projected on the route and nothing else, so a stream
setting square across it changed neither the speed nor the arrival. Weather
and current are constant here, the numbers can be redone by hand.
"""

from __future__ import annotations

import dataclasses
import math
from datetime import UTC, datetime, timedelta

import pytest

from openwind_data.adapters.base import (
    ForecastBundle,
    SeaPoint,
    SeaSeries,
    WindPoint,
    WindSeries,
)
from openwind_data.routing.archetypes import BoatPolar, get_polar
from openwind_data.routing.geometry import Point
from openwind_data.routing.passage import PassageReport, estimate_passage
from openwind_data.routing.passage.constants import MIN_BOAT_SPEED_KN
from openwind_data.routing.passage.physics import _apply_current, best_vmg_upwind

DEPARTURE = datetime(2026, 5, 14, 6, 0, tzinfo=UTC)
# Due north, far from any documented pass.
NORTHWARD = [Point(43.00, 5.00), Point(43.15, 5.00)]
NORTH, EAST, SOUTH, WEST = 0.0, 90.0, 180.0, 270.0
OVERPOWERED = "currents.overpowered"


class TestTriangle:
    def test_a_current_across_is_paid_out_of_the_boat_speed(self) -> None:
        # 5 kn through the water, 3 kt square across: the 3-4-5 triangle.
        for setting in (EAST, WEST):
            sog, held = _apply_current(5.0, NORTH, 3.0, setting) or (None, None)
            assert sog == pytest.approx(4.0)
            assert held

    def test_a_current_along_the_route_adds_or_subtracts_whole(self) -> None:
        assert _apply_current(5.0, NORTH, 2.0, NORTH) == (pytest.approx(7.0), True)
        assert _apply_current(5.0, NORTH, 2.0, SOUTH) == (pytest.approx(3.0), True)

    def test_a_current_on_the_quarter_does_both(self) -> None:
        sog, _ = _apply_current(6.0, NORTH, 2.0, 45.0) or (None, None)
        half = 2.0 * math.sqrt(0.5)
        assert sog == pytest.approx(math.sqrt(36.0 - half**2) + half)

    def test_no_current_data_is_not_a_zero_current(self) -> None:
        assert _apply_current(5.0, NORTH, None, None) is None
        assert _apply_current(5.0, NORTH, 0.0, EAST) == (pytest.approx(5.0), True)

    @pytest.mark.parametrize("across", [5.0, 7.0])
    def test_a_current_across_faster_than_the_boat_cannot_be_held(self, across: float) -> None:
        assert _apply_current(5.0, NORTH, across, EAST) == (MIN_BOAT_SPEED_KN, False)

    def test_a_boat_carried_off_its_route_still_goes_with_the_stream(self) -> None:
        # 6 kt to the north-east against 4 kn: 4.2 kt across, 4.2 kt along.
        # The route is lost, the boat is not stopped.
        sog, held = _apply_current(4.0, NORTH, 6.0, 45.0) or (None, None)
        assert sog == pytest.approx(6.0 * math.sqrt(0.5))
        assert not held

    def test_a_current_ahead_that_the_boat_cannot_stem(self) -> None:
        assert _apply_current(4.0, NORTH, 5.0, SOUTH) == (MIN_BOAT_SPEED_KN, False)
        # Barely stemmed: held, and floored all the same.
        assert _apply_current(4.0, NORTH, 3.8, SOUTH) == (MIN_BOAT_SPEED_KN, True)

    def test_tacks_absorb_a_current_across_up_to_what_they_have_to_spare(self) -> None:
        """Beating at 5 kn through the water to make 3.5 good along the route."""

        def beating(across: float) -> tuple[float, bool] | None:
            return _apply_current(3.5, NORTH, across, EAST, sailed_speed_kn=5.0)

        assert beating(2.0) == (pytest.approx(3.5), True)  # one tack longer, no time lost
        assert beating(4.0) == (pytest.approx(3.0), True)  # sqrt(25 - 16)
        assert beating(5.0) == (MIN_BOAT_SPEED_KN, False)

    def test_beating_and_reaching_meet_where_the_boat_stops_tacking(self) -> None:
        at_the_edge = _apply_current(5.0, NORTH, 3.0, EAST, sailed_speed_kn=5.0)
        assert at_the_edge == _apply_current(5.0, NORTH, 3.0, EAST)


class SteadyAdapter:
    """One wind, one current, which ``eases_at`` when it is given."""

    def __init__(
        self,
        tws_kn: float,
        twd_deg: float,
        current: tuple[float, float] | None,
        eases_at: datetime | None = None,
    ) -> None:
        self._wind = (tws_kn, twd_deg)
        self._current = current or (None, None)
        self._eases_at = eases_at

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        first = start.replace(minute=0, second=0, microsecond=0)
        hours = [first + timedelta(hours=h) for h in range((end - first) // timedelta(hours=1) + 2)]
        wind = tuple(WindPoint(t, *self._wind, None) for t in hours)
        speed, to = self._current
        sea = tuple(
            SeaPoint(
                t,
                0.0,
                None,
                None,
                None,
                None,
                0.0 if self._eases_at is not None and t >= self._eases_at else speed,
                to,
                None,
                "openmeteo_smoc",
            )
            for t in hours
        )
        return ForecastBundle(
            lat,
            lon,
            start,
            end,
            {m: WindSeries(m, wind) for m in models or ["icon_eu"]},
            SeaSeries(sea),
        )


async def _northward(
    current: tuple[float, float] | None,
    *,
    twd_deg: float = WEST,
    polar: BoatPolar | None = None,
    eases_at: datetime | None = None,
) -> PassageReport:
    return await estimate_passage(
        NORTHWARD,
        DEPARTURE,
        "cruiser_30ft",
        adapter=SteadyAdapter(12.0, twd_deg, current, eases_at),
        model="icon_eu",
        polar_override=polar,
    )


async def test_a_perpendicular_current_lengthens_the_passage() -> None:
    still = await _northward((0.0, EAST))
    crossed = await _northward((2.5, EAST))
    boat = still.segments[0].boat_speed_kn
    assert crossed.segments[0].boat_speed_kn == boat
    assert crossed.segments[0].sog_kn == pytest.approx(math.sqrt(boat**2 - 2.5**2))
    assert crossed.duration_h > still.duration_h * 1.05
    assert not crossed.notices


async def test_a_perpendicular_current_costs_a_beat_nothing_until_the_tacks_are_spent() -> None:
    polar = get_polar("cruiser_30ft")
    opt_twa, polar_speed = best_vmg_upwind(polar, 12.0)
    sailed = polar_speed * 0.75
    to_spare = sailed * math.sin(math.radians(opt_twa))
    still = await _northward((0.0, EAST), twd_deg=NORTH)
    below = await _northward((to_spare - 0.1, EAST), twd_deg=NORTH)
    above = await _northward((to_spare + 0.1, EAST), twd_deg=NORTH)
    assert below.duration_h == pytest.approx(still.duration_h)
    assert above.duration_h > still.duration_h
    assert above.segments[0].sog_kn == pytest.approx(math.sqrt(sailed**2 - (to_spare + 0.1) ** 2))
    assert OVERPOWERED not in {n.code for n in above.notices}


async def test_under_engine_the_triangle_is_that_of_the_motoring_speed() -> None:
    """Head to wind too: a boat under engine does not tack."""
    polar = dataclasses.replace(
        get_polar("cruiser_30ft"), motor_threshold_kn=9.0, motor_speed_kn=5.0
    )
    report = await _northward((3.0, EAST), twd_deg=NORTH, polar=polar)
    assert report.segments[0].motor_used
    assert report.segments[0].sog_kn == pytest.approx(4.0)


async def test_a_current_stronger_than_the_boat_is_said_with_its_figures() -> None:
    report = await _northward((8.0, EAST))
    seg = report.segments[0]
    assert seg.sog_kn == MIN_BOAT_SPEED_KN
    (said,) = [n for n in report.notices if n.code == OVERPOWERED]
    assert said.params == {
        "current_range": "8.0",
        "speed_range": f"{seg.boat_speed_kn:.1f}",
        "nm": f"{report.distance_nm:.0f}",
    }
    assert said.message in report.warnings
    assert seg.overpowered


async def test_a_current_that_overpowers_the_boat_for_a_while_only_holds_it_that_long() -> None:
    """Said all the same, though the current is gone by the middle of the leg."""
    still = await _northward((0.0, EAST))
    report = await _northward((12.0, EAST), eases_at=DEPARTURE + timedelta(hours=1))
    boat = still.segments[0].boat_speed_kn
    # The first hour in 6 kt, halfway to slack, at the floor. Then the way is free.
    assert boat < 6.0
    assert report.segments[0].overpowered and not still.segments[0].overpowered
    assert report.duration_h == pytest.approx(1 + (report.distance_nm - MIN_BOAT_SPEED_KN) / boat)
    assert report.segments[0].current_speed_kn == 0.0
    (said,) = [n for n in report.notices if n.code == OVERPOWERED]
    assert said.params["current_range"] == "6.0"
