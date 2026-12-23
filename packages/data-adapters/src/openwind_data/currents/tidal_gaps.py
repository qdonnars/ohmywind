# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The known passes no fine source serves, and those a source reads too low.

``tidal_gaps.geojson`` next to this module lists passes and races, with the
spring current the literature publishes for them, produced by
``scripts/build_tidal_world_map.py`` from the 2026-09 exploration
(``docs/tidal-world/``). The data is a snapshot: adding an atlas means
regenerating the file, which the map builder does in one command.

Nothing here is said of a source from the size of its grid alone. A value is
withheld or warned about where it was compared with a published current, or
where its source cannot see a pass; anywhere else the source is trusted.

A ``pass`` is one no fine source serves. It may carry ``unresolved_by``: the
source labels of the atlases that cover it but miss its current, measured by
the builder as a reconstructed maximum below half the published spring current
within 3 km (an 800 m grid has no cell in a 150 m channel: NorKyst reads
0.3 kt a kilometre from Saltstraumen). :func:`unresolved_pass_at` is how the
confidence tag learns that a fine grid is blind there.

A pass may also carry ``served_by``: the sources whose stream turns there
within an hour of the published time or, where none is published, with nothing
against it (``docs/tidal-world/zones-inconnues.md`` says which). Only a wrong
direction is dangerous, so their value is kept, and :func:`unknown_pass_along`
lets them by.

The other kind, ``underestimated_pass``, only ever warns: every
pass where some served source, fine or coarse, answers within 500 m under
60 % of the published current, with the ratio the builder measured for each
such source (``underestimated_by``). It backs
:func:`underestimated_pass_along`, which the engine, the API and the web (its
own copy of the rule) use to quote the published figure. Under a quarter of it
the value goes too (:func:`too_weak_passes_along`): the current is "unknown".

``max_spring_kt`` is the high end of what is published, the figure a skipper is
given and the one the ratios are measured against. ``unresolved_by`` alone was
measured against the lower one (``max_spring_kt`` in the gazetteer).

numpy only, loaded once, no runtime dependency on the atlases.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import numpy as np

from openwind_data.currents.levels import LEVELS

# The blind spot of a grid around a channel it does not resolve: the spike
# on NorKyst measured 1.8 kt at 2.9 km from Saltstraumen in the approach and
# 0.3 kt closer in, so within 3 km the atlas value must not read as fine.
DEFAULT_UNRESOLVED_RADIUS_KM = 3.0
# How close a leg must come to a pass for its measured ratio to speak of that
# leg. The ratio is taken within 500 m; a hand-drawn leg up a channel strays
# as far again. A leg 3 km off the Étel bar is not in the Étel current.
DEFAULT_UNDERESTIMATED_RADIUS_KM = 1.0
_KM_PER_DEG = 111.0


@dataclass(frozen=True, slots=True)
class BlindPass:
    """A pass near the point or leg whose current the source cannot see."""

    zone: str
    max_spring_kt: float | None  # the published spring current, if known
    distance_km: float


@dataclass(frozen=True, slots=True)
class UnderestimatedPass:
    """A pass on the way whose current the source of the leg reads too low."""

    zone: str
    max_spring_kt: float  # the published spring current
    ratio: float  # what the source holds of it at springs, 0 to 0.6
    distance_km: float


@dataclass(frozen=True, slots=True)
class _Pass:
    name: str
    lat: float
    lon: float
    max_spring_kt: float | None
    unresolved_by: frozenset[str] = frozenset()  # source labels blind to this pass
    served_by: frozenset[str] = frozenset()  # source labels kept here all the same


@dataclass(frozen=True, slots=True)
class _Measured:
    name: str
    lat: float
    lon: float
    max_spring_kt: float
    underestimated_by: dict[str, float]  # source label -> ratio


@dataclass(frozen=True, slots=True)
class _Gaps:
    passes: tuple[_Pass, ...]
    pass_lat: np.ndarray
    pass_lon: np.ndarray
    # Apart from ``passes``: a pass listed here changes no answer of the
    # functions the engine calls today.
    measured: tuple[_Measured, ...] = ()


def _polygons(geometry: dict) -> list[list[list[list[float]]]]:
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return list(geometry["coordinates"])
    return []


@lru_cache(maxsize=1)
def _load() -> _Gaps:
    text = resources.files("openwind_data.currents").joinpath("tidal_gaps.geojson").read_text()
    fc = json.loads(text)
    passes = []
    measured = []
    for feat in fc["features"]:
        props = feat.get("properties") or {}
        if props.get("kind") == "pass":
            lon, lat = feat["geometry"]["coordinates"]
            kt = props.get("max_spring_kt")
            passes.append(
                _Pass(
                    str(props["name"]),
                    float(lat),
                    float(lon),
                    None if kt is None else float(kt),
                    frozenset(str(x) for x in props.get("unresolved_by") or ()),
                    frozenset(str(x) for x in props.get("served_by") or ()),
                )
            )
        elif props.get("kind") == "underestimated_pass":
            lon, lat = feat["geometry"]["coordinates"]
            measured.append(
                _Measured(
                    str(props["name"]),
                    float(lat),
                    float(lon),
                    float(props["max_spring_kt"]),
                    {str(k): float(v) for k, v in props["underestimated_by"].items()},
                )
            )
    return _Gaps(
        passes=tuple(passes),
        pass_lat=np.array([p.lat for p in passes], dtype=float),
        pass_lon=np.array([p.lon for p in passes], dtype=float),
        measured=tuple(measured),
    )


def _in_ring(lon: float, lat: float, ring: np.ndarray) -> bool:
    """Ray casting, vectorised over the ring's edges."""
    x = ring[:, 0]
    y = ring[:, 1]
    xj = np.roll(x, 1)
    yj = np.roll(y, 1)
    crosses = (y > lat) != (yj > lat)
    with np.errstate(divide="ignore", invalid="ignore"):
        x_at = (xj - x) * (lat - y) / (yj - y) + x
    return bool(np.count_nonzero(crosses & (lon < x_at)) % 2)


def _in_polygon(lon: float, lat: float, outer: np.ndarray, holes: tuple[np.ndarray, ...]) -> bool:
    return _in_ring(lon, lat, outer) and not any(_in_ring(lon, lat, h) for h in holes)


def _pass_distances_km(gaps: _Gaps, lat: float, lon: float) -> np.ndarray:
    return np.hypot(
        (gaps.pass_lat - lat) * _KM_PER_DEG,
        (gaps.pass_lon - lon) * _KM_PER_DEG * np.cos(np.deg2rad(lat)),
    )


def _leg_distances_km(
    pass_lat: np.ndarray,
    pass_lon: np.ndarray,
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> np.ndarray:
    """Distance from each pass to the leg (a segment), flat earth around the leg."""
    k = _KM_PER_DEG * np.cos(np.deg2rad((lat1 + lat2) / 2))
    ax, ay = lon1 * k, lat1 * _KM_PER_DEG
    bx, by = lon2 * k, lat2 * _KM_PER_DEG
    px, py = pass_lon * k, pass_lat * _KM_PER_DEG
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 == 0.0:
        return np.hypot(px - ax, py - ay)
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / length2, 0.0, 1.0)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _blind_pass(gaps: _Gaps, d: np.ndarray, source: str, radius_km: float) -> BlindPass | None:
    for i in np.argsort(d):
        if d[i] > radius_km:
            break
        p = gaps.passes[int(i)]
        if source in p.unresolved_by:
            return BlindPass(p.name, p.max_spring_kt, float(d[i]))
    return None


def unresolved_pass_at(
    lat: float,
    lon: float,
    source: str | None,
    *,
    radius_km: float = DEFAULT_UNRESOLVED_RADIUS_KM,
) -> BlindPass | None:
    """The nearest pass within ``radius_km`` that the atlas behind ``source`` misses.

    ``source`` is the ``current_source`` label of the leg. ``None`` when no
    pass is near, or when the near ones are resolved by that source: a 90 m
    atlas in the Elbe is not blind, an 800 m one at Saltstraumen is.
    """
    if not source:
        return None
    gaps = _load()
    if not gaps.passes:
        return None
    return _blind_pass(gaps, _pass_distances_km(gaps, lat, lon), source, radius_km)


def unresolved_pass_along(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    source: str | None,
    *,
    radius_km: float = DEFAULT_UNRESOLVED_RADIUS_KM,
) -> BlindPass | None:
    """Like :func:`unresolved_pass_at`, for a whole leg from ``(lat1, lon1)`` to ``(lat2, lon2)``.

    The engine samples a leg at its midpoint, 5 nm from either end on the
    default segment; a leg that crosses a blind channel still crosses it
    even when its midpoint sits 9 km away, so the blind spot is measured
    from the closest point of the leg.
    """
    if not source:
        return None
    gaps = _load()
    if not gaps.passes:
        return None
    return _blind_pass(
        gaps,
        _leg_distances_km(gaps.pass_lat, gaps.pass_lon, lat1, lon1, lat2, lon2),
        source,
        radius_km,
    )


def unknown_pass_along(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    source: str | None,
    *,
    fine: bool,
    radius_km: float = DEFAULT_UNRESOLVED_RADIUS_KM,
) -> BlindPass | None:
    """The nearest known pass within ``radius_km`` of the leg that its source cannot see.

    Where the engine stops quoting a current. A fine source (``fine``: SHOM,
    or an atlas at 1 km or finer) is blind only to the passes the builder
    measured it missing (``unresolved_by``); a coarse one, 2 km and up or the
    8 km global model, is blind to every pass of the list, since the list
    holds the passes no fine source serves. Within the blind spot the value
    on file is a coarse cell's average of a race, not a current anyone
    should add to a boat speed.

    Except where the source is one the pass is ``served_by``: weak or not, it
    runs the right way, and the closest value beats none. Asked with no
    source, to name a leg already known to be blind, a pass no source serves
    comes before one that some do.
    """
    gaps = _load()
    if not gaps.passes:
        return None
    d = _leg_distances_km(gaps.pass_lat, gaps.pass_lon, lat1, lon1, lat2, lon2)
    served: BlindPass | None = None
    for i in np.argsort(d):
        if d[i] > radius_km:
            break
        p = gaps.passes[int(i)]
        if source is not None and source in p.served_by:
            continue
        if not fine or (source is not None and source in p.unresolved_by):
            hit = BlindPass(p.name, p.max_spring_kt, float(d[i]))
            if source is not None or not p.served_by:
                return hit
            served = served or hit
    return served


def _low_passes(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    source: str | None,
    radius_km: float,
) -> list[UnderestimatedPass]:
    """Every pass within reach of the leg that ``source`` reads too low, the
    strongest published current first, then the nearest."""
    if not source:
        return []
    hits = [m for m in _load().measured if source in m.underestimated_by]
    if not hits:
        return []
    d = _leg_distances_km(
        np.array([m.lat for m in hits]),
        np.array([m.lon for m in hits]),
        lat1,
        lon1,
        lat2,
        lon2,
    )
    near = [
        UnderestimatedPass(m.name, m.max_spring_kt, m.underestimated_by[source], float(km))
        for m, km in zip(hits, d, strict=True)
        if km <= radius_km
    ]
    return sorted(near, key=lambda p: (-p.max_spring_kt, p.distance_km))


def underestimated_pass_along(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    source: str | None,
    *,
    radius_km: float = DEFAULT_UNDERESTIMATED_RADIUS_KM,
) -> UnderestimatedPass | None:
    """The pass within ``radius_km`` of the leg whose current ``source`` reads too low.

    ``source`` is the ``current_source`` label of the leg, fine or coarse;
    only the sources the builder measured near a pass are known. When the leg
    meets several such passes the one with the strongest published current wins,
    since that is the figure a skipper must hear, then the nearest.

    Says nothing of the direction: a source that turns at the wrong hour is
    a matter for the serving policy or the unknown zones, not for a warning
    about strength.
    """
    low = _low_passes(lat1, lon1, lat2, lon2, source, radius_km)
    return low[0] if low else None


def too_weak_passes_along(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    source: str | None,
    *,
    radius_km: float = DEFAULT_UNDERESTIMATED_RADIUS_KM,
) -> tuple[UnderestimatedPass, ...]:
    """The passes on the way whose current ``source`` misses: under a quarter of it.

    0.1 kt at the Étel bar where 6 run is no weak current, it is none at all.
    Its value is withheld, the water height stays, and the published figure is
    given. The strongest first.

    Asked with no source, to name a place whose value is already gone: the
    passes some source holds that badly.
    """
    if source:
        low = _low_passes(lat1, lon1, lat2, lon2, source, radius_km)
        return tuple(p for p in low if p.ratio < LEVELS.unknown_ratio)
    found: dict[str, UnderestimatedPass] = {}
    for label in sorted({k for m in _load().measured for k in m.underestimated_by}):
        for p in too_weak_passes_along(lat1, lon1, lat2, lon2, label, radius_km=radius_km):
            found.setdefault(p.zone, p)
    return tuple(sorted(found.values(), key=lambda p: (-p.max_spring_kt, p.distance_km)))


def known_passes_near(
    lat: float, lon: float, radius_km: float
) -> tuple[tuple[str, float, float], ...]:
    """The passes measured against a published current within ``radius_km``, nearest first.

    ``(name, lat, lon)``: whether their current is served is a question for
    the source that answers there, see :func:`too_weak_passes_along`.
    """
    measured = _load().measured
    if not measured:
        return ()
    d = _leg_distances_km(
        np.array([m.lat for m in measured]),
        np.array([m.lon for m in measured]),
        lat,
        lon,
        lat,
        lon,
    )
    return tuple(
        (measured[i].name, measured[i].lat, measured[i].lon)
        for i in np.argsort(d)
        if d[i] <= radius_km
    )
