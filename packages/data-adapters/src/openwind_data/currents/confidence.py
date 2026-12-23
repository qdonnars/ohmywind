# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Can the current announced here be trusted, and is it worth announcing at all?

One verdict per place and source, read by the API, the passage calculation, the
MCP server and the map builder, so a pass cannot read "good" on the map and
"unknown" in its card.

:func:`unknown_current_at` says where the value of ``source`` must not be
shown: a pass the source cannot see (``unresolved``, within 3 km), or one it
sees at less than a quarter of its strength (``too_weak``, within 1 km).

:func:`confidence_at` gives the levels elsewhere, from
``current_confidence.json`` next to this module, written by
``scripts/build_tidal_world_map.py``:

- a **pass** whose spring current is published, within the same 1 km: how much
  of it each source holds;
- a **measured zone**, where a radar or a current meter saw the water
  (``docs/tidal-world/evaluation.json``): the share of the measured peaks the
  served source gives, inside the shape of the measured points.

Trust starts at the source, and drops in two cases only:

1. **An official reference says otherwise**: a hydrographic office or a port
   (``published``), a radar or a current meter (``measured``). The pass wins
   over the zone around it: a radar averages over kilometres and does not see
   a race.
2. **Another source as trustworthy says otherwise** (``compared``, see
   ``agreement``): MARC against the SHOM, the Copernicus shelf model against
   MARC or the BSH. A reference of the first kind settles it.

Failing both, a source we recompute is held to its own producer's figures
(``recomputed``: the BSH, on days kept out of the analysis), and the SHOM,
served as published, is taken at its word (``official``). Elsewhere nothing is
said: the source is trusted, and the page says it was not assessed.

A figure from a website grades only a source too coarse to see the pass, where
the source has no authority either: 1.5 km cells in the Pentland Firth.

A sailor's feedback never feeds this file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import TYPE_CHECKING, Any

import numpy as np

from openwind_data.currents.levels import is_official, speed_block, timing_level
from openwind_data.currents.narrow_pass import source_confidence
from openwind_data.currents.tidal_gaps import (
    _KM_PER_DEG,
    DEFAULT_UNDERESTIMATED_RADIUS_KM,
    _in_ring,
    too_weak_passes_along,
    unknown_pass_along,
)

if TYPE_CHECKING:
    from openwind_data.currents.agreement import Agreement, Sources


@dataclass(frozen=True, slots=True)
class UnknownCurrent:
    """A pass that takes the current of its source away."""

    zone: str
    reason: str  # "unresolved" or "too_weak"
    source: str | None
    max_spring_kt: float | None

    def as_json(self) -> dict[str, Any]:
        return {
            "zone": self.zone,
            "reason": self.reason,
            "fields": ["current"],
            "source": self.source,
            "max_spring_kt": self.max_spring_kt,
        }


@dataclass(frozen=True, slots=True)
class _Pass:
    name: str
    lat: float
    lon: float
    ratio: dict[str, float]  # source label -> share of the published current
    late_min: dict[str, float]  # source label -> lag, where it could be measured
    official: bool = False  # published by an authority, not by a website


@dataclass(frozen=True, slots=True)
class _Zone:
    place: str
    source: str  # a label, or "shom" for every SHOM sheet
    ratio: float
    wrong_way_pct: float | None
    late_min: float | None
    rings: tuple[np.ndarray, ...]
    bbox: tuple[float, float, float, float]  # min lon, min lat, max lon, max lat

    def answers(self, source: str) -> bool:
        return source == self.source or (self.source == "shom" and is_official(source))

    def holds(self, lat: float, lon: float) -> bool:
        west, south, east, north = self.bbox
        if not (west <= lon <= east and south <= lat <= north):
            return False
        # Even-odd over outer rings and holes alike.
        return sum(_in_ring(lon, lat, ring) for ring in self.rings) % 2 == 1

    def block(self) -> dict[str, Any] | None:
        speed = speed_block(self.ratio, self.wrong_way_pct)
        return _block(self.place, "measured", speed, self.late_min)


@dataclass(frozen=True, slots=True)
class Evaluations:
    """What has been compared with the real current: passes, then measured zones."""

    passes: tuple[_Pass, ...]
    zones: tuple[_Zone, ...]
    controls: dict[str, dict[str, float]] = field(default_factory=dict)

    @classmethod
    def of(cls, data: dict[str, Any]) -> Evaluations:
        passes = tuple(
            _Pass(
                p["name"],
                p["lat"],
                p["lon"],
                p["ratio"],
                p.get("late_min") or {},
                bool(p.get("official")),
            )
            for p in data["passes"]
        )
        zones = []
        for z in data["zones"]:
            rings = tuple(np.asarray(r, dtype=float) for r in z["area"])
            pts = np.concatenate(rings)
            zones.append(
                _Zone(
                    z["place"],
                    z["source"],
                    z["ratio"],
                    z.get("wrong_way_pct"),
                    z.get("late_min"),
                    rings,
                    (*pts.min(axis=0).tolist(), *pts.max(axis=0).tolist()),
                )
            )
        return cls(passes, tuple(zones), data.get("controls") or {})

    def at(
        self, lat: float, lon: float, source: str, second: Sources | None = None
    ) -> dict[str, Any] | None:
        """The confidence block of ``source`` at a point, whatever is unknown there."""
        near = self._pass(lat, lon, source)
        if near is not None and (near.official or not sees_a_pass(source)):
            return _block(
                near.name, "published", speed_block(near.ratio[source]), near.late_min.get(source)
            )
        found = None if near is not None else self._measured(lat, lon, source)
        if found is None and second is not None:
            found = _compared(second.agreement(lat, lon, source), is_official(source))
        if found is None and source in self.controls:
            held = self.controls[source]
            found = _block(None, "recomputed", speed_block(held["ratio"]), held["turn_min"])
        if found is None and is_official(source):
            found = {"basis": "official", "speed": {"level": "good"}}
        if near is None:
            return found
        # The hours of a pass can be measured where its strength is only told.
        late = near.late_min.get(source)
        timing = {} if late is None else {"timing": {"level": timing_level(late)}}
        return {**found, "place": near.name, **timing} if found else None

    def _pass(self, lat: float, lon: float, source: str) -> _Pass | None:
        k = float(_KM_PER_DEG * np.cos(np.deg2rad(lat)))
        for p in self.passes:
            if abs(p.lat - lat) * _KM_PER_DEG > DEFAULT_UNDERESTIMATED_RADIUS_KM:
                continue
            km = float(np.hypot((p.lat - lat) * _KM_PER_DEG, (p.lon - lon) * k))
            # Passes lie kilometres apart: at most one is this close.
            if km <= DEFAULT_UNDERESTIMATED_RADIUS_KM and source in p.ratio:
                return p
        return None

    def _measured(self, lat: float, lon: float, source: str) -> dict[str, Any] | None:
        for z in self.zones:
            if z.answers(source) and z.holds(lat, lon):
                return z.block()
        return None


# A pass is a few hundred metres to a few kilometres wide.
SEES_A_PASS_M = 500


def sees_a_pass(source: str) -> bool:
    """Fine enough to be believed in a pass: the SHOM, and atlases to 500 m."""
    pitch = re.search(r"_(\d+)m$", source)
    return is_official(source) or (pitch is not None and int(pitch.group(1)) <= SEES_A_PASS_M)


def _compared(found: Agreement | None, official: bool) -> dict[str, Any] | None:
    if found is None:
        return None
    speed = speed_block(found.ratio, found.wrong_way_pct) or {"level": "poor", "under": True}
    if official and speed["level"] == "poor":
        # Another model says otherwise: a doubt, not a refutation of the office.
        speed = {**speed, "level": "fair"}
    return _block(None, "compared", speed, found.lag_min)


def _block(
    place: str | None, basis: str, speed: dict[str, Any] | None, late_min: float | None
) -> dict[str, Any] | None:
    if speed is None and late_min is None:
        return None
    out: dict[str, Any] = {"place": place, "basis": basis} if place else {"basis": basis}
    if speed is not None:
        out["speed"] = speed
    if late_min is not None:
        out["timing"] = {"level": timing_level(late_min)}
    return out


@lru_cache(maxsize=1)
def evaluations() -> Evaluations:
    """The file, read once."""
    text = resources.files("openwind_data.currents").joinpath("current_confidence.json").read_text()
    return Evaluations.of(json.loads(text))


def unknown_current_at(lat: float, lon: float, source: str | None) -> UnknownCurrent | None:
    """The pass that makes the current of ``source`` unknown here, or ``None``.

    ``source`` is the label of what answers, the global model included. The
    documented zones and the dead water of an atlas come before: there no
    source answers, and this has nothing to add.
    """
    fine = source_confidence(source) == "high"
    blind = unknown_pass_along(lat, lon, lat, lon, source, fine=fine)
    if blind is not None:
        return UnknownCurrent(blind.zone, "unresolved", source, blind.max_spring_kt)
    weak = too_weak_passes_along(lat, lon, lat, lon, source) if source else ()
    if weak:
        return UnknownCurrent(weak[0].zone, "too_weak", source, weak[0].max_spring_kt)
    return None


def confidence_at(
    lat: float, lon: float, source: str | None, second: Sources | None = None
) -> dict[str, Any] | None:
    """The ``confidence`` block of the API, ``None`` where nothing was evaluated.

    ``second`` holds the atlases to compare with; without it, only the file speaks.

    ``None`` as well where the current is unknown: there is no value to trust.
    """
    if source is None or unknown_current_at(lat, lon, source) is not None:
        return None
    return evaluations().at(lat, lon, source, second)
