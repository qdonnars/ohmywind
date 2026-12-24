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
that water. With the global model's parts on hand (``currents.surface``), it
answers here too, and every tide gets the general circulation and the wave
drift added to it.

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

from openwind_data.adapters.base import GLOBAL_CURRENT_SOURCE
from openwind_data.currents.confidence import unknown_current_at
from openwind_data.currents.harmonic import TideClock, Waves
from openwind_data.currents.marc_atlas import MS_TO_KN, MarcAtlasRegistry
from openwind_data.currents.marc_atlas import cache_stats as _registry_stats
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.surface import GlobalParts
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE, unknown_zone_at

# East and north, in knots, at each hour of a day, both midnights included.
_Day = tuple[list[float], list[float]]
_HOURS = 25


@dataclass(slots=True)
class StreamPoint:
    """The stream at one place."""

    lat: float
    lon: float
    # The label of the source of the tide, ``"unknown"`` where the cascade
    # withholds the current, ``None`` where only the caller's current covers.
    source: str | None
    _streams: AtlasStreams = field(repr=False)
    _shom: int | None = None
    _waves: tuple[Waves, Waves] | None = field(default=None, repr=False)
    _days: dict[date, _Day] = field(default_factory=dict, repr=False)
    _blind: dict[str | None, bool] = field(default_factory=dict, repr=False)

    def known_from(self, source: str | None) -> bool:
        """Whether a current from ``source`` can be believed here.

        False beside a known pass that ``source`` cannot see, or whose current
        it hardly holds (:func:`~openwind_data.currents.confidence.unknown_current_at`).
        """
        if source == UNKNOWN_CURRENT_SOURCE:
            return False
        if source not in self._blind:
            self._blind[source] = unknown_current_at(self.lat, self.lon, source) is not None
        return not self._blind[source]

    def tide_only(self, when: datetime) -> bool:
        """Whether the rest of the current is missing here (:meth:`GlobalParts.missed`).

        Only where an atlas speaks: elsewhere the forecast's own total stands,
        and holds everything.
        """
        if self.source in (None, GLOBAL_CURRENT_SOURCE, UNKNOWN_CURRENT_SOURCE):
            return False
        return self._streams.misses(self, when)

    def at(self, when: datetime) -> tuple[float, float] | None:
        """The stream at ``when``: speed in knots, true direction it sets to.

        Read between two hours as a vector, like the engine reads its own
        series. ``None`` past the last day of the global model's parts, where
        they alone answer.
        """
        utc = when.astimezone(UTC)
        day = utc.date()
        if day not in self._days:
            self._days[day] = self._streams.day(self, day)
        east, north = self._days[day]
        h = utc.hour
        w = (utc.minute * 60 + utc.second + utc.microsecond / 1e6) / 3600.0
        # On the hour the next one does not count: it may lie past the last day.
        e = east[h] + w * (east[h + 1] - east[h]) if w else east[h]
        n = north[h] + w * (north[h + 1] - north[h]) if w else north[h]
        if math.isnan(e) or math.isnan(n):
            return None
        return math.hypot(e, n), math.degrees(math.atan2(e, n)) % 360.0


class AtlasStreams:
    """Every stream one estimate, or one sweep, reads. Built for it, dropped with it."""

    def __init__(
        self,
        marc: MarcAtlasRegistry,
        shom: ShomC2dRegistry | None,
        parts: GlobalParts | None = None,
    ) -> None:
        self._marc = marc
        self._shom = shom
        self._parts = parts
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
        if source is None and self._parts is not None and self._parts.sees(lat, lon):
            source = GLOBAL_CURRENT_SOURCE
        return StreamPoint(lat, lon, source, self, _waves=waves)

    def misses(self, point: StreamPoint, when: datetime) -> bool:
        return self._parts is not None and self._parts.missed(point.lat, point.lon, when)

    def day(self, point: StreamPoint, day: date) -> _Day:
        midnight = datetime.combine(day, time(), tzinfo=UTC)
        hours = [midnight + timedelta(hours=h) for h in range(_HOURS)]
        if point.source == GLOBAL_CURRENT_SOURCE and self._parts is not None:
            total = self._parts.total(point.lat, point.lon, hours)
            if total is None:
                nothing = [math.nan] * _HOURS
                return nothing, nothing
            return total[0].tolist(), total[1].tolist()
        east, north = self._tide(point, day, hours)
        extra = (
            None
            if self._parts is None
            else self._parts.added(point.lat, point.lon, hours, (east, north))
        )
        if extra is not None:
            east, north = east + extra[0], north + extra[1]
        return east.tolist(), north.tolist()

    def _tide(
        self, point: StreamPoint, day: date, hours: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray]:
        """The tide alone, from the atlas of the point."""
        if point._shom is not None:
            assert self._shom is not None
            key = (str(self._shom.ref_port_keys[point._shom]), day)
            if key not in self._phases:
                self._phases[key] = self._shom.phases(point._shom, hours)
            return self._shom.stream(point._shom, self._phases[key])
        if point._waves is None:
            raise ValueError(f"no atlas answers at ({point.lat:.4f}, {point.lon:.4f})")
        if day not in self._clocks:
            self._clocks[day] = TideClock(hours)
        clock = self._clocks[day]
        u, v = (clock.predict(w) * MS_TO_KN for w in point._waves)
        return u, v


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
