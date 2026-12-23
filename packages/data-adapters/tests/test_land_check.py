# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Legs over land, against a synthetic mask: a block of land in an empty sea."""

from __future__ import annotations

import math
import time
from itertools import pairwise

import numpy as np
import pytest

from openwind_data.currents.land_mask import LandMask
from openwind_data.routing.auto_route.repair import BUNDLED_GRIDS_DIR, FineLand, repair_route
from openwind_data.routing.geometry import Point, haversine_distance, interpolate_great_circle
from openwind_data.routing.land_check import (
    STEP_NM,
    LandCrossing,
    fine_land_faults,
    land_crossings,
    waypoints_ashore,
)

PITCH = 0.01


@pytest.fixture
def mask() -> LandMask:
    # Sea from 47 N to 48 N and 5 W to 4 W, with an island from 47.4 N to
    # 47.6 N and 4.6 W to 4.4 W: 0.2 degrees of longitude, about 8.1 nm at
    # 47.5 N.
    land = np.zeros((100, 100), dtype=bool)
    land[40:60, 40:60] = True
    return LandMask(
        bits=np.packbits(land, axis=1), n_lat=100, n_lon=100, lat0=47.0, lon0=-5.0, pitch_deg=PITCH
    )


def test_a_leg_across_the_island_is_named_with_its_length_ashore(mask: LandMask) -> None:
    route = [Point(47.3, -4.9), Point(47.5, -4.9), Point(47.5, -4.1), Point(47.7, -4.1)]
    crossings = land_crossings(route, mask)
    assert [c.leg for c in crossings] == [1]
    assert crossings[0].land_nm == pytest.approx(8.1, abs=0.3)
    # Where the leg leaves the sea: the west shore of the island.
    assert crossings[0].lon == pytest.approx(-4.6, abs=0.01)
    assert crossings[0].lat == pytest.approx(47.5, abs=0.01)


def test_a_route_round_the_island_is_clear(mask: LandMask) -> None:
    route = [Point(47.5, -4.9), Point(47.3, -4.5), Point(47.5, -4.1)]
    assert land_crossings(route, mask) == []
    assert waypoints_ashore(route, mask) == []


def test_a_waypoint_inland_is_one_misplaced_point_not_two_crossings(mask: LandMask) -> None:
    # The leg from the shore to the inland point still crosses land on its
    # way in; the point itself is reported apart.
    route = [Point(47.5, -4.9), Point(47.5, -4.5), Point(47.8, -4.5)]
    assert waypoints_ashore(route, mask) == [1]
    assert [c.leg for c in land_crossings(route, mask)] == [0, 1]


def test_an_empty_mask_finds_nothing() -> None:
    route = [Point(47.5, -4.9), Point(47.5, -4.1)]
    assert land_crossings(route, LandMask.empty()) == []
    assert waypoints_ashore(route, LandMask.empty()) == []


def _walk_point_by_point(route: list[Point], mask: LandMask, step_nm: float = STEP_NM) -> list:
    """The walk ``land_crossings`` did before it was vectorised, kept as the reference."""
    out = []
    for i, (a, b) in enumerate(pairwise(route)):
        length = haversine_distance(a, b)
        n = max(2, math.ceil(length / step_nm))
        ashore = [
            p
            for p in (interpolate_great_circle(a, b, k / n) for k in range(1, n))
            if mask.is_land(p.lat, p.lon)
        ]
        if ashore:
            out.append(
                LandCrossing(i, round(len(ashore) * length / n, 1), ashore[0].lat, ashore[0].lon)
            )
    return out


def test_vectorised_walk_finds_what_the_point_by_point_walk_found(mask: LandMask) -> None:
    # Random legs over and around the island, plus legs laid exactly on pixel
    # edges (47.5 N, 4.6 W are edges of the 0.01 degree grid), where an ulp
    # of difference between numpy and math could flip a verdict.
    rng = np.random.default_rng(7)
    routes = [
        [Point(float(a), float(b)), Point(float(c), float(d))]
        for a, b, c, d in zip(
            rng.uniform(47.0, 48.0, 150),
            rng.uniform(-5.0, -4.0, 150),
            rng.uniform(47.0, 48.0, 150),
            rng.uniform(-5.0, -4.0, 150),
            strict=True,
        )
    ]
    routes += [
        [Point(47.5, -4.9), Point(47.5, -4.1)],
        [Point(47.2, -4.6), Point(47.8, -4.6)],
        [Point(47.4, -4.6), Point(47.6, -4.4)],
        [Point(47.3, -4.9), Point(47.5, -4.9), Point(47.5, -4.1), Point(47.7, -4.1)],
    ]
    found = 0
    for route in routes:
        expected = _walk_point_by_point(route, mask)
        assert land_crossings(route, mask) == expected, route
        found += bool(expected)
    assert 0 < found < len(routes)


def test_is_land_many_agrees_with_is_land(mask: LandMask) -> None:
    rng = np.random.default_rng(11)
    lats = np.concatenate([rng.uniform(46.5, 48.5, 2000), [47.4, 47.6, 46.99, 48.0, 47.5]])
    lons = np.concatenate([rng.uniform(-5.5, -3.5, 2000), [-4.6, -4.4, -4.5, -4.5, -5.0]])
    many = mask.is_land_many(lats, lons)
    assert many.tolist() == [mask.is_land(a, o) for a, o in zip(lats, lons, strict=True)]
    assert many.any() and not many.all()
    assert not LandMask.empty().is_land_many(lats, lons).any()


def test_a_leg_across_the_world_is_walked_quickly(mask: LandMask) -> None:
    # The audit's zigzag, 0 E to 179 E and back: 49 legs of 7 600 nm, 3.7
    # million samples. Point by point it took 4.5 to 8 s; vectorised, well
    # under a second. The route length cap refuses it upstream anyway, this
    # pins the walk itself.
    zigzag = [Point(45.0, 0.0 if i % 2 == 0 else 179.0) for i in range(50)]
    t = time.perf_counter()
    land_crossings(zigzag, mask)
    assert time.perf_counter() - t < 3.0


# The fine shoreline shipped with the package.


@pytest.fixture(scope="module")
def fine() -> FineLand:
    return FineLand.from_directory(BUNDLED_GRIDS_DIR)


ACROSS = {
    "Lorient to Groix by the middle of the island": [
        Point(47.7285, -3.3655),
        Point(47.6985, -3.3665),
        Point(47.63, -3.48),
        Point(47.615, -3.52),
    ],
    "north to south of Porquerolles": [Point(43.03, 6.20), Point(42.96, 6.21)],
    "east to west of Ushant": [Point(48.46, -5.00), Point(48.455, -5.16)],
    "west to east of Quiberon": [Point(47.52, -3.18), Point(47.52, -3.08)],
    "north-east to south-west of Belle-Ile": [Point(47.37, -3.12), Point(47.27, -3.27)],
}


@pytest.mark.parametrize("name", ACROSS)
def test_an_island_or_a_peninsula_is_seen(fine: FineLand, name: str) -> None:
    faults = fine_land_faults(ACROSS[name], fine)
    assert faults and faults.crossings and faults.fine
    assert faults.crossings[0].land_nm >= 0.2


def test_a_waypoint_on_an_island_is_named_with_its_nearest_water(fine: FineLand) -> None:
    route = ACROSS["Lorient to Groix by the middle of the island"]
    faults = fine_land_faults(route, fine)
    assert faults is not None
    (ashore,) = faults.ashore
    assert ashore.index == 2 and ashore.sea is not None
    assert ashore.distance_m == pytest.approx(169, abs=20)


# From one harbour to another, as they are drawn: their quays, their heads
# and the breakwaters in 45 m pixels are not a reason to refuse.
HARBOURS = {
    "Lorient to Port-Tudy": [
        Point(47.7285, -3.3655),
        Point(47.6985, -3.3665),
        Point(47.6795, -3.3905),
        Point(47.6465, -3.4455),
    ],
    "Saint-Malo to Granville, drawn by a model": [
        Point(48.65, -2.02),
        Point(48.69, -2.01),
        Point(48.73, -1.9),
        Point(48.76, -1.75),
        Point(48.833, -1.592),
    ],
    "Etel to Port-Tudy over the bar, drawn by a model": [
        Point(47.6575, -3.205),
        Point(47.63, -3.215),
        Point(47.625, -3.35),
        Point(47.6486, -3.4383),
    ],
}


@pytest.mark.parametrize("name", HARBOURS)
def test_a_route_between_harbours_passes(fine: FineLand, name: str) -> None:
    faults = fine_land_faults(HARBOURS[name], fine)
    assert faults is not None and not faults, faults


def test_an_end_far_inland_is_named(fine: FineLand) -> None:
    faults = fine_land_faults([Point(47.95, -3.10), Point(47.60, -3.30)], fine)
    assert faults is not None and [w.index for w in faults.ashore] == [0]


def test_no_answer_where_the_fine_shoreline_does_not_hold_the_route(fine: FineLand) -> None:
    assert fine_land_faults([Point(54.0, -5.0), Point(54.2, -4.5)], fine) is None
    assert fine_land_faults(ACROSS["east to west of Ushant"], FineLand()) is None


@pytest.mark.parametrize("name", ACROSS)
def test_the_route_the_repair_finds_passes(fine: FineLand, name: str) -> None:
    """Else the caller sends back the route it was given and is refused again."""
    faults = fine_land_faults(ACROSS[name], fine)
    assert faults is not None
    dropped = {w.index for w in faults.ashore}
    repair = repair_route(fine, [p for i, p in enumerate(ACROSS[name]) if i not in dropped])
    assert repair is not None and repair.refusal is None
    sent = [Point(round(p.lat, 5), round(p.lon, 5)) for p in repair.points]
    assert not fine_land_faults(sent, fine)
