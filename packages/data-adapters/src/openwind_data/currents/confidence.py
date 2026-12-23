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

The pass wins over the zone around it: a radar averages over kilometres and
does not see a race. Nothing evaluated, nothing said.

A sailor's feedback never feeds this file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

import numpy as np

from openwind_data.currents.levels import speed_block, timing_level
from openwind_data.currents.narrow_pass import source_confidence
from openwind_data.currents.tidal_gaps import (
    _KM_PER_DEG,
    DEFAULT_PASS_RADIUS_KM,
    DEFAULT_UNDERESTIMATED_RADIUS_KM,
    TidalGap,
    _in_ring,
    tidal_gap_at,
    too_weak_passes_along,
    unknown_pass_along,
)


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
        return source == self.source or (self.source == "shom" and source.startswith("shom_c2d_"))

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

    @classmethod
    def of(cls, data: dict[str, Any]) -> Evaluations:
        passes = tuple(
            _Pass(p["name"], p["lat"], p["lon"], p["ratio"], p.get("late_min") or {})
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
        return cls(passes, tuple(zones))

    def at(self, lat: float, lon: float, source: str) -> dict[str, Any] | None:
        """The confidence block of ``source`` at a point, whatever is unknown there."""
        k = float(_KM_PER_DEG * np.cos(np.deg2rad(lat)))
        for p in self.passes:
            if abs(p.lat - lat) * _KM_PER_DEG > DEFAULT_UNDERESTIMATED_RADIUS_KM:
                continue
            km = float(np.hypot((p.lat - lat) * _KM_PER_DEG, (p.lon - lon) * k))
            # Passes lie kilometres apart: at most one is this close.
            if km <= DEFAULT_UNDERESTIMATED_RADIUS_KM and source in p.ratio:
                return _block(
                    p.name, "published", speed_block(p.ratio[source]), p.late_min.get(source)
                )
        for z in self.zones:
            if z.answers(source) and z.holds(lat, lon):
                return z.block()
        return None


def _block(
    place: str, basis: str, speed: dict[str, Any] | None, late_min: float | None
) -> dict[str, Any] | None:
    if speed is None and late_min is None:
        return None
    out: dict[str, Any] = {"place": place, "basis": basis}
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


def confidence_at(lat: float, lon: float, source: str | None) -> dict[str, Any] | None:
    """The ``confidence`` block of the API, ``None`` where nothing was evaluated.

    ``None`` as well where the current is unknown: there is no value to trust.
    """
    if source is None or unknown_current_at(lat, lon, source) is not None:
        return None
    return evaluations().at(lat, lon, source)


def doubtful_gap_at(
    lat: float, lon: float, source: str | None, *, pass_radius_km: float = DEFAULT_PASS_RADIUS_KM
) -> TidalGap | None:
    """The strong tide ``source`` is supposed too coarse for here, or ``None``.

    For a source that is not fine. :func:`tidal_gap_at` only supposes, from the
    size of the grid, that the current is announced too weak. Where it was
    compared with the real one and is good, or not under it, that is untrue.
    """
    gap = tidal_gap_at(lat, lon, pass_radius_km=pass_radius_km)
    if gap is None:
        return None
    speed = (confidence_at(lat, lon, source) or {}).get("speed")
    if speed is not None and (speed["level"] == "good" or not speed.get("under")):
        return None
    return gap
