# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Where a drawn route runs over land.

Two shorelines. The fine one (``FineLand``, OpenStreetMap at about 45 m)
where it holds the whole route: :func:`fine_land_faults`. The coarse mask
everywhere else, described below: it does not see an island narrower than
about 4 km, so a route over Groix, Porquerolles or Ushant used to be timed
without a word.

The engine times a polyline exactly as drawn. A small model asked for
Cherbourg to Guernsey drew the leg straight across the Cotentin and got back
a quiet 11 h 40 passage; Brest to Ouessant went over the Léon, Ajaccio to
Calvi over Corsica. This walks each leg along the great circle the engine
sails, every 0.1 nm, against the mask the tidal overlay already uses
(Natural Earth 10 m, pixels of about 1 km, the sea dilated by two pixels so
a harbour or a river mouth stays at sea). A hit is therefore a point a
couple of kilometres inland, never a quay or an anchorage under a cliff;
the price is that a spit narrower than about 4 km, the tombolos of Giens,
goes unseen.

Pure functions of the points and the shoreline: an empty mask (no file
shipped) finds nothing.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from openwind_data.currents.land_mask import LandMask
from openwind_data.routing.auto_route.repair import (
    M_PER_NM,
    FineLand,
    RepairParams,
    leg_land,
    nearest_sea,
)
from openwind_data.routing.geometry import (
    Point,
    haversine_distance,
    interpolate_great_circle,
    interpolate_great_circle_many,
)

# About 185 m: well under the mask's kilometre, so a crossing of one pixel
# is sampled at least five times.
STEP_NM = 0.1

# How close to a pixel edge, in pixels, a vectorised sample is re-done with
# the scalar interpolation. numpy's SIMD ``atan2`` may differ from
# ``math.atan2`` by an ulp, about 1e-12 of a pixel here, which can move a
# sample across an edge only when it sits on one; re-doing those few keeps
# the verdict exactly the one the point-by-point walk gave.
_EDGE_PIXELS = 1e-6


@dataclass(frozen=True, slots=True)
class LandCrossing:
    """A leg that runs over land.

    ``leg`` counts from 0 (waypoint 0 to waypoint 1); ``land_nm`` is the
    length of the leg sampled ashore; ``lat``/``lon`` is the first sample
    ashore, where the leg leaves the sea.
    """

    leg: int
    land_nm: float
    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class WaypointAshore:
    """A waypoint on land. ``index`` counts from 0.

    ``sea`` is the nearest open water and ``distance_m`` how far it is, both
    None when there is none within reach or when the coarse mask, which
    cannot tell, found the waypoint.
    """

    index: int
    sea: Point | None = None
    distance_m: float | None = None


@dataclass(frozen=True, slots=True)
class LandFaults:
    """What puts a route over land; empty for a route at sea.

    ``fine`` tells which shoreline answered.
    """

    ashore: list[WaypointAshore]
    crossings: list[LandCrossing]
    fine: bool = False

    def __bool__(self) -> bool:
        return bool(self.ashore or self.crossings)


# Less land than this in the whole route is not worth a refusal: a quay, a
# breakwater, a rock the shoreline draws in 45 m pixels, a leg cut a little
# short round a headland.
MIN_LAND_M = 300.0


def fine_land_faults(points: Sequence[Point], fine: FineLand) -> LandFaults | None:
    """What puts the route over land on the fine shoreline, None where it does not hold it all.

    A departure or an arrival within ``RepairParams.max_snap_m`` of open
    water is a harbour: its leg is measured from that water. Legs are
    straight on the grid, as the route repair and the maps draw them, not
    along the great circle the engine sails: a route the repair hands out
    then always passes this check.
    """
    region = fine.region_for(points)
    if region is None:
        return None
    pts = list(points)

    def legs() -> list[tuple[int, float, Point]]:
        found = []
        for i, (a, b) in enumerate(pairwise(pts)):
            hit = leg_land(region, a, b)
            if hit is not None:
                found.append((i, hit[0], hit[1]))
        return found

    # An end too far inland for a harbour is more than MIN_LAND_M from the
    # sea too, so a route that passes here has none, and costs no search.
    if sum(m for _, m, _ in legs()) < MIN_LAND_M:
        return LandFaults([], [], fine=True)

    reach = RepairParams().max_snap_m
    last = len(pts) - 1
    ashore: list[WaypointAshore] = []
    for i, p in enumerate(points):
        end = i in (0, last)
        if not end and not region.is_land(p):
            continue
        near = nearest_sea(region, p, 2 * reach)
        if end and near is not None and near[1] <= reach:
            pts[i] = near[0]
            continue
        ashore.append(WaypointAshore(i, *(near or (None, None))))
    crossed = legs()
    if sum(m for _, m, _ in crossed) < MIN_LAND_M:
        return LandFaults([], [], fine=True)
    return LandFaults(
        ashore,
        [
            LandCrossing(leg=i, land_nm=max(0.1, round(m / M_PER_NM, 1)), lat=p.lat, lon=p.lon)
            for i, m, p in crossed
        ],
        fine=True,
    )


def coarse_land_faults(points: Sequence[Point], mask: LandMask) -> LandFaults:
    """What puts the route over land on the coarse mask."""
    return LandFaults(
        [WaypointAshore(i) for i in waypoints_ashore(points, mask)], land_crossings(points, mask)
    )


def waypoints_ashore(points: Sequence[Point], mask: LandMask) -> list[int]:
    """Indices of the waypoints that sit on land, inland of the dilated shore."""
    return [i for i, p in enumerate(points) if mask.is_land(p.lat, p.lon)]


def land_crossings(
    points: Sequence[Point], mask: LandMask, *, step_nm: float = STEP_NM
) -> list[LandCrossing]:
    """The legs whose open stretch, between their two waypoints, runs over land.

    The waypoints themselves are not sampled: :func:`waypoints_ashore` names
    them, so a departure placed inland can be told as a misplaced point and
    not only as the legs that reach it.
    """
    if not mask.loaded:
        return []
    out: list[LandCrossing] = []
    for i, (a, b) in enumerate(pairwise(points)):
        length = haversine_distance(a, b)
        n = max(2, math.ceil(length / step_nm))
        ashore = np.flatnonzero(_samples_ashore(a, b, n, mask))
        if ashore.size:
            first = interpolate_great_circle(a, b, int(ashore[0] + 1) / n)
            out.append(
                LandCrossing(
                    leg=i,
                    land_nm=round(int(ashore.size) * length / n, 1),
                    lat=first.lat,
                    lon=first.lon,
                )
            )
    return out


def _samples_ashore(a: Point, b: Point, n: int, mask: LandMask) -> np.ndarray:
    """Whether each of the points ``k / n`` of the leg, ``k`` from 1 to ``n - 1``, is ashore.

    Vectorised: a 1 500 nm route is 15 000 samples, which the walk one point
    at a time in Python took tens of milliseconds over, and a hostile route
    of 50 waypoints across the globe several seconds.
    """
    fractions = np.arange(1, n) / n
    lats, lons = interpolate_great_circle_many(a, b, fractions)
    ashore = mask.is_land_many(lats, lons)
    rows = (lats - mask.lat0) / mask.pitch_deg
    cols = (lons - mask.lon0) / mask.pitch_deg
    with np.errstate(invalid="ignore"):
        on_edge = (np.abs(rows - np.round(rows)) < _EDGE_PIXELS) | (
            np.abs(cols - np.round(cols)) < _EDGE_PIXELS
        )
    for k in np.flatnonzero(on_edge):
        p = interpolate_great_circle(a, b, (int(k) + 1) / n)
        ashore[k] = mask.is_land(p.lat, p.lon)
    return ashore
