# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The published tide levels of the French ports, to check and set the atlas heights.

``port_levels.csv`` next to this module is drawn from the SHOM's « Références
altimétriques maritimes » (Licence Ouverte 2.0) by
``scripts/build_port_levels.py``: for each port of the Atlantic, Channel and
North Sea coasts, the mean level above chart datum and the mean range between
spring and neap tides. Two uses:

- **the chart datum.** An atlas's ``z0_hydro_m`` is the lowest tide it
  predicts over a nodal cycle. The SHOM's chart datum is a convention set port
  by port, 19 cm away at the median, lower nearly everywhere: heights read too low.
  ``shift_m`` is the gap at each port, and :func:`chart_datum_shift_m` spreads
  it between them. Each port predicted from the others alone, the median error
  drops from 19 to 8 cm;
- **the range.** A cell whose M2 is far from the port's describes other water
  (``serving_policy.HEIGHT_MAX_PORT_GAP``).

Nothing about a port's sill, gate or soundings: this is the level of the sea.
numpy only, loaded once.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import numpy as np

# Beyond this a port says nothing of the datum here: the atlas's own is kept.
DATUM_REACH_M = 30_000.0

# The mean of the spring and neap ranges is 2.09 times the M2 amplitude: the
# smaller constituents add up. Median over the 176 ports, against the atlases.
_RANGE_PER_M2 = 2.094

_M_PER_DEG = 111_000.0


@dataclass(frozen=True, slots=True)
class PortLevel:
    """One port: where it is, its mean level above chart datum, its mean range."""

    name: str
    lat: float
    lon: float
    mean_level_m: float
    mean_range_m: float
    # How much lower than the atlas's lowest tide the chart datum lies, metres.
    # None where the atlas has no sound cell to compare with.
    shift_m: float | None

    @property
    def m2_m(self) -> float:
        """The M2 amplitude its published range implies."""
        return self.mean_range_m / _RANGE_PER_M2


@lru_cache(maxsize=1)
def port_levels() -> tuple[PortLevel, ...]:
    """Every port of ``port_levels.csv``."""
    text = resources.files(__package__).joinpath("port_levels.csv").read_text("utf-8")
    return tuple(
        PortLevel(
            name=r["name"],
            lat=float(r["lat"]),
            lon=float(r["lon"]),
            mean_level_m=float(r["mean_level_m"]),
            mean_range_m=float(r["mean_range_m"]),
            shift_m=float(r["shift_m"]) if r["shift_m"] else None,
        )
        for r in csv.DictReader(text.splitlines())
    )


@lru_cache(maxsize=1)
def _positions() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ports = port_levels()
    return (
        np.array([p.lat for p in ports]),
        np.array([p.lon for p in ports]),
        np.array([np.nan if p.shift_m is None else p.shift_m for p in ports]),
    )


def _distances_m(lat: float, lon: float) -> np.ndarray:
    lats, lons, _ = _positions()
    return np.hypot((lats - lat) * _M_PER_DEG, (lons - lon) * _M_PER_DEG * np.cos(np.deg2rad(lat)))


def nearest_port(lat: float, lon: float, radius_m: float) -> PortLevel | None:
    """The closest port within ``radius_m``, if any."""
    d = _distances_m(lat, lon)
    i = int(np.argmin(d))
    return port_levels()[i] if d[i] <= radius_m else None


def chart_datum_shift_m(lat: float, lon: float) -> float:
    """How much lower than an atlas's lowest tide the chart datum lies here, in metres.

    The ports within ``DATUM_REACH_M``, weighted by the inverse square of
    their distance (one kilometre added, so that standing on a port reads
    that port without dividing by zero). Zero where none is that close.
    """
    shifts = _positions()[2]
    d = _distances_m(lat, lon)
    w = np.where((d <= DATUM_REACH_M) & np.isfinite(shifts), (d / 1000.0 + 1.0) ** -2.0, 0.0)
    total = float(w.sum())
    if total == 0.0:
        return 0.0
    return float((w * np.nan_to_num(shifts)).sum() / total)
