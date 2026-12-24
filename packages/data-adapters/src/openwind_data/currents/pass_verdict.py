# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What the known passes say of a current: the one rule every reader goes through.

A source answers at a place, or along a leg. :func:`passes_along` says whether a
pass nearby takes that answer away, or makes it too weak, and gives the
published figure to tell the sailor instead. The cascade
(:mod:`~openwind_data.currents.router`), the passage engine, the REST API and
the MCP tools all ask here: a pass cannot be "unknown" in a plan and a quiet
2 kt in a forecast.

It holds the three questions of :mod:`~openwind_data.currents.tidal_gaps`, in
the order that decides:

1. ``blind``: a pass within 3 km that the source cannot see. No value.
2. ``weak``: passes within 1 km the source holds at less than a quarter. No
   value either.
3. ``low``: a pass within 1 km the source reads too low. The value stays, with
   the published figure beside it.

What comes before the passes is not here: the documented zones
(:mod:`~openwind_data.currents.unknown_zones`) and the dead water of an atlas,
where no source answers at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from openwind_data.currents.narrow_pass import source_confidence
from openwind_data.currents.tidal_gaps import (
    BlindPass,
    UnderestimatedPass,
    too_weak_passes_along,
    underestimated_pass_along,
    unknown_pass_along,
)
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE


@dataclass(frozen=True, slots=True)
class UnknownCurrent:
    """A pass that takes the current away: which one, why, and what is published."""

    zone: str
    reason: str  # "unresolved" or "too_weak"
    source: str | None
    max_spring_kt: float | None
    distance_km: float

    def as_json(self) -> dict[str, Any]:
        return {
            "zone": self.zone,
            "reason": self.reason,
            "fields": ["current"],
            "source": self.source,
            "max_spring_kt": self.max_spring_kt,
        }


@dataclass(frozen=True, slots=True)
class PassVerdict:
    """The passes that qualify the current of ``source``, at a place or along a leg."""

    source: str | None
    blind: BlindPass | None = None
    weak: tuple[UnderestimatedPass, ...] = ()
    low: UnderestimatedPass | None = None

    @property
    def unknown(self) -> UnknownCurrent | None:
        """Why the value must not be shown, ``None`` when it may."""
        if self.blind is not None:
            b = self.blind
            return UnknownCurrent(b.zone, "unresolved", self.source, b.max_spring_kt, b.distance_km)
        if self.weak:
            w = self.weak[0]
            return UnknownCurrent(w.zone, "too_weak", self.source, w.max_spring_kt, w.distance_km)
        return None

    @property
    def underestimated(self) -> UnderestimatedPass | None:
        """The pass whose published current goes with the answer.

        ``None`` beside a pass the source cannot see: "too low" would speak of
        a value nobody shows.
        """
        return self.low if self.blind is None else None


@lru_cache(maxsize=8192)
def passes_along(
    lat1: float, lon1: float, lat2: float, lon2: float, source: str | None
) -> PassVerdict:
    """The verdict on a leg, for the ``current_source`` label that answers on it.

    Remembered: a sweep asks the same legs at every departure. A current with
    no label counts as one of a coarse source, which sees no pass.
    """
    if source == UNKNOWN_CURRENT_SOURCE:
        return PassVerdict(source)  # already withheld, by a zone or by dead water
    leg = (lat1, lon1, lat2, lon2)
    fine = source_confidence(source) == "high"
    return PassVerdict(
        source,
        blind=unknown_pass_along(*leg, source, fine=fine),
        weak=too_weak_passes_along(*leg, source) if source else (),
        low=underestimated_pass_along(*leg, source),
    )


def passes_at(lat: float, lon: float, source: str | None) -> PassVerdict:
    """:func:`passes_along`, for one place."""
    return passes_along(lat, lon, lat, lon, source)
