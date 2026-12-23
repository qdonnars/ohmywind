# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Do two sources we trust say the same thing at a point?

Trust starts at the source. It drops when an official reference says
otherwise (``confidence``), or when another source as trustworthy does: this
module answers the second question, from the atlases on disk, at any point of
the sea.

Two sources are compared only when:

- they come from different producers. The seven MARC atlases are one model run
  at several scales: their agreement proves nothing;
- the other one is fine enough to see what the served one sees. A 1.5 km cell
  averages a channel with the water beside it: that is no contradiction of a
  250 m cell.

The comparison is made where both hold a value. An atlas has a cell
everywhere, the SHOM only points: MARC near the SHOM is judged at the SHOM's
own point, up to ``SHOM_NEAR_KM`` away, and never moved to it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING

import numpy as np

from openwind_data.currents.harmonic import TideClock, Waves
from openwind_data.currents.levels import is_official
from openwind_data.currents.marc_atlas import MS_TO_KN

if TYPE_CHECKING:
    from openwind_data.currents.marc_atlas import AtlasMeta, MarcAtlasRegistry
    from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

# East and north, in knots.
_Vectors = tuple[np.ndarray, np.ndarray]

# How far the SHOM's nearest point still speaks of the same water.
SHOM_NEAR_KM = 2.0
# An atlas this fine sees what a SHOM point sees.
FINE_M = 1000
# How much coarser than the served one the other atlas may be.
COARSER = 2.5
# A gap a boat does not feel: under it, two weak currents agree.
SAME_KT = 0.25
# Under this current there is no turn of the stream worth timing.
TIMED_FROM_KT = 0.5

_START = datetime(2026, 3, 1, tzinfo=UTC)
_STEP_MIN = 30
# A fortnight, spring and neap: the highest coefficient at Brest is 100.
_TIMES = [_START + timedelta(minutes=_STEP_MIN * i) for i in range(15 * 24 * 60 // _STEP_MIN)]
_MAX_LAG = 180 // _STEP_MIN


@dataclass(frozen=True, slots=True)
class Agreement:
    """The served source against the closest thing to a second opinion."""

    other: str  # the ``current_source`` label it was compared with
    ratio: float  # our strongest current over theirs
    wrong_way_pct: float  # of the strong hours, how often they point apart
    lag_min: float | None  # ours behind (+) or ahead (-); None in weak currents


def compare(ours: _Vectors, theirs: _Vectors, other: str) -> Agreement:
    """Pure: two series of the same fortnight, east and north, in knots."""
    (u, v), (x, y) = ours, theirs
    mine, their = np.hypot(u, v), np.hypot(x, y)
    top, ref = float(mine.max()), float(their.max())
    ratio = 1.0 if abs(top - ref) <= SAME_KT else (top / ref if ref > 0 else np.inf)
    strong = their >= max(float(np.percentile(their, 75)), TIMED_FROM_KT)
    if not strong.any() or top < TIMED_FROM_KT:
        return Agreement(other, ratio, 0.0, None)
    wrong = 100.0 * float(np.mean((u * x + v * y < 0)[strong]))
    m = _MAX_LAG
    fit = [
        float(np.mean((x * np.roll(u, -j) + y * np.roll(v, -j))[m:-m])) for j in range(-m, m + 1)
    ]
    return Agreement(other, ratio, wrong, float(_STEP_MIN * (int(np.argmax(fit)) - m)))


@lru_cache(maxsize=1)
def _clock() -> TideClock:
    return TideClock(_TIMES)


@dataclass(frozen=True, eq=False, slots=True)
class Sources:
    """The atlases and the SHOM points a server holds, for second opinions.

    Compared by identity: one instance per server, its answers are remembered.
    """

    marc: MarcAtlasRegistry
    shom: ShomC2dRegistry

    # The fortnight at each reference port of the SHOM: the costly part.
    _phases: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)

    def agreement(self, lat: float, lon: float, source: str) -> Agreement | None:
        """``source`` against another trusted source here, ``None`` without one."""
        # Eleven metres: the taps and legs that fall on the same cell.
        return _agreement(self, round(lat, 4), round(lon, 4), source)

    def _shom(self, lat: float, lon: float) -> tuple[_Vectors, str] | None:
        idx = self.shom.locate(lat, lon)
        if idx is None:
            return None
        port = str(self.shom.ref_port_keys[idx])
        if port not in self._phases:
            self._phases[port] = self.shom.phases(idx, _TIMES)
        return self.shom.stream(idx, self._phases[port]), self.shom.source_label(idx)

    def _atlas(self, atlas: AtlasMeta, lat: float, lon: float) -> _Vectors | None:
        found = self.marc.current_of(atlas, lat, lon)
        if found is None or found.dead or not found.u or not found.v:
            return None
        clock = _clock()
        return (
            clock.predict(Waves.of(found.u)) * MS_TO_KN,
            clock.predict(Waves.of(found.v)) * MS_TO_KN,
        )

    def _against(
        self, ours: _Vectors | None, others: Iterable[AtlasMeta], lat: float, lon: float
    ) -> Agreement | None:
        if ours is None:
            return None
        for atlas in others:
            theirs = self._atlas(atlas, lat, lon)
            if theirs is not None:
                return compare(ours, theirs, atlas.source_label)
        return None

    def _agreement(self, lat: float, lon: float, source: str) -> Agreement | None:
        if is_official(source):
            found = self._shom(lat, lon)
            fine = (a for a in self.marc.candidates(lat, lon) if a.resolution_m <= FINE_M)
            return self._against(found and found[0], fine, lat, lon)
        served = next((a for a in self.marc.atlases if a.source_label == source), None)
        if served is None:
            return None
        if served.resolution_m <= FINE_M:
            point = self.shom.nearest_point(lat, lon, SHOM_NEAR_KM)
            theirs = self._shom(*point) if point else None
            ours = self._atlas(served, *point) if point else None
            if ours is not None and theirs is not None:
                return compare(ours, theirs[0], theirs[1])
        others = (
            a
            for a in self.marc.candidates(lat, lon)
            if a.source_short != served.source_short
            and a.resolution_m <= COARSER * served.resolution_m
        )
        return self._against(self._atlas(served, lat, lon), others, lat, lon)


@lru_cache(maxsize=8192)
def _agreement(on: Sources, lat: float, lon: float, source: str) -> Agreement | None:
    return on._agreement(lat, lon, source)
