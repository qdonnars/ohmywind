# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The tidal stream wherever the boat is, read from the atlases alone.

A passage samples its weather once per segment, at the middle of it: wind and
waves change slowly enough for that. A tidal stream does not. On a ten-mile
leg through the Raz de Sein the middle may fall in quiet water, or on the race
itself and be charged to the whole leg. The atlases are local and cost no
request, so the stream can be read every half mile instead.

Same cascade as ``CompositeMarineAdapter`` (documented unknown zone, SHOM C2D,
harmonic atlas, else the global model), same hourly values, same interpolation
between two hours. Where no atlas answers, :attr:`StreamPoint.source` is
``None`` and the caller keeps the current it has: only the global model covers
that water, and its 8 km cell is no finer half a mile further on.

What makes it affordable is that the costly part does not depend on the place:
the astronomy of an hour (:class:`~openwind_data.currents.harmonic.TideClock`)
and the tide of a SHOM reference port are worked out once per day and shared by
every point of the route.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache

import numpy as np

from openwind_data.currents.harmonic import TideClock, Waves
from openwind_data.currents.marc_atlas import MS_TO_KN, MarcAtlasRegistry
from openwind_data.currents.marc_atlas import cache_stats as _registry_stats
from openwind_data.currents.narrow_pass import source_confidence
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.tidal_gaps import unknown_pass_along
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE, unknown_zone_at

# East and north, in knots, at each hour of a day, both midnights included.
_Day = tuple[list[float], list[float]]


@dataclass(slots=True)
class StreamPoint:
    """The stream at one place."""

    lat: float
    lon: float
    # The label of the atlas that answers, ``"unknown"`` where the cascade
    # withholds the current, ``None`` where only the global model covers.
    source: str | None
    _streams: AtlasStreams = field(repr=False)
    _shom: int | None = None
    _waves: tuple[Waves, Waves] | None = field(default=None, repr=False)
    _days: dict[date, _Day] = field(default_factory=dict, repr=False)
    _blind: dict[str | None, bool] = field(default_factory=dict, repr=False)

    def known_from(self, source: str | None) -> bool:
        """Whether a current from ``source`` can be believed here.

        False beside a known pass that ``source`` cannot see
        (:func:`~openwind_data.currents.tidal_gaps.unknown_pass_along`).
        """
        if source == UNKNOWN_CURRENT_SOURCE:
            return False
        if source not in self._blind:
            fine = source_confidence(source) == "high"
            blind = unknown_pass_along(self.lat, self.lon, self.lat, self.lon, source, fine=fine)
            self._blind[source] = blind is not None
        return not self._blind[source]

    def at(self, when: datetime) -> tuple[float, float]:
        """The stream at ``when``: speed in knots, true direction it sets to.

        Read between two hours as a vector, like the engine reads its own
        series. Only where an atlas answers.
        """
        utc = when.astimezone(UTC)
        day = utc.date()
        if day not in self._days:
            self._days[day] = self._streams.day(self, day)
        east, north = self._days[day]
        h = utc.hour
        w = (utc.minute * 60 + utc.second + utc.microsecond / 1e6) / 3600.0
        e = east[h] + w * (east[h + 1] - east[h])
        n = north[h] + w * (north[h + 1] - north[h])
        return math.hypot(e, n), math.degrees(math.atan2(e, n)) % 360.0


class AtlasStreams:
    """Every stream one estimate, or one sweep, reads. Built for it, dropped with it."""

    def __init__(self, marc: MarcAtlasRegistry, shom: ShomC2dRegistry | None) -> None:
        self._marc = marc
        self._shom = shom
        self._legs: dict[tuple[float, float, float, float, int], tuple[StreamPoint, ...]] = {}
        self._clocks: dict[date, TideClock] = {}
        self._phases: dict[tuple[str, date], tuple[np.ndarray, np.ndarray]] = {}

    def along(
        self, lat1: float, lon1: float, lat2: float, lon2: float, count: int
    ) -> tuple[StreamPoint, ...]:
        """The leg cut into ``count`` equal steps, the stream at the middle of each.

        The points lie on the straight line in degrees: over a leg of thirty
        miles it leaves the great circle by a few metres.
        """
        key = (lat1, lon1, lat2, lon2, count)
        if key not in self._legs:
            fractions = [(i + 0.5) / count for i in range(count)]
            self._legs[key] = tuple(
                self.point(lat1 + f * (lat2 - lat1), lon1 + f * (lon2 - lon1)) for f in fractions
            )
        return self._legs[key]

    def point(self, lat: float, lon: float) -> StreamPoint:
        """The cascade at (lat, lon)."""
        zone = unknown_zone_at(lat, lon)
        if zone is not None:
            withheld = "current" in zone.fields
            return StreamPoint(lat, lon, UNKNOWN_CURRENT_SOURCE if withheld else None, self)
        if self._shom is not None and self._shom.covers(lat, lon):
            idx = self._shom.locate(lat, lon)
            if idx is not None:
                return StreamPoint(lat, lon, self._shom.source_label(idx), self, _shom=idx)
        source, waves = _waves_at(self._marc, lat, lon)
        return StreamPoint(lat, lon, source, self, _waves=waves)

    def day(self, point: StreamPoint, day: date) -> _Day:
        midnight = datetime.combine(day, time(), tzinfo=UTC)
        hours = [midnight + timedelta(hours=h) for h in range(25)]
        if point._shom is not None:
            assert self._shom is not None
            key = (str(self._shom.ref_port_keys[point._shom]), day)
            if key not in self._phases:
                self._phases[key] = self._shom.phases(point._shom, hours)
            u, v = self._shom.stream(point._shom, self._phases[key])
            return u.tolist(), v.tolist()
        if point._waves is None:
            raise ValueError(f"no atlas answers at ({point.lat:.4f}, {point.lon:.4f})")
        if day not in self._clocks:
            self._clocks[day] = TideClock(hours)
        clock = self._clocks[day]
        u, v = (clock.predict(w) * MS_TO_KN for w in point._waves)
        return u.tolist(), v.tolist()


@lru_cache(maxsize=8192)
def _waves_at(
    marc: MarcAtlasRegistry, lat: float, lon: float
) -> tuple[str | None, tuple[Waves, Waves] | None]:
    """The label and the constants of the harmonic atlas at a point.

    Its own memo, and not ``MarcAtlasRegistry.cell_at``: a route reads two
    hundred points, which would push everyone else's out of a memo of five
    hundred, and keeps of each only the two currents, about one kilobyte. The
    points of a route come back identical from one request to the next.
    """
    cell = marc.current_constants_at(lat, lon)
    if cell is None:
        return None, None
    if cell.dead:
        return UNKNOWN_CURRENT_SOURCE, None
    if not cell.u or not cell.v:
        return None, None  # a height, no current: the global model's stands
    return cell.atlas.source_label, (Waves.of(cell.u), Waves.of(cell.v))


def cache_stats() -> dict[str, dict[str, int]]:
    """Every process-wide memo of the harmonic atlases, for a health check."""
    streams = _waves_at.cache_info()
    return {
        **_registry_stats(),
        "streams": {"entries": streams.currsize, "max_entries": streams.maxsize or 0},
    }
