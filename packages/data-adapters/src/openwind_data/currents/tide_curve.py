# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The height of the sea at a point over a period, or why it is not known.

The one door to a tide height for a passage's ends: the MCP server and the
REST API both come through here, so a harbour reads the same in the app and
in an assistant. ``tide_facts`` turns the curve into a reading; this module
finds the curve in the atlases.

Never silent: where no height can be given the answer is a
:class:`TideUnknown` with its reason, so a caller can say "unknown" instead of
showing nothing.

No weather request.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

from openwind_data.adapters.base import MarineDataAdapter
from openwind_data.currents.harmonic import predict
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.currents.tide_facts import TideCurve, curve_times, tide_reading
from openwind_data.currents.unknown_zones import unknown_zone_at
from openwind_data.routing.geometry import Point

# Why a height is unknown. Stable ids, for the callers to phrase:
# - ``no_atlas``: no height atlas reaches the point (the Mediterranean, a
#   harbour kilometres inland, a server without the atlases);
# - ``unknown_zone``: a documented water where no source is trusted (the
#   Rance above its barrage);
# - ``no_healthy_cell``: the atlas reaches the point, but every cell around
#   dries out or contradicts the range published for the port.
REASONS = frozenset({"no_atlas", "unknown_zone", "no_healthy_cell"})


@dataclass(frozen=True, slots=True)
class TideUnknown:
    """No height here, and why (one of :data:`REASONS`)."""

    reason: str


def tide_curve(
    adapter: MarineDataAdapter, lat: float, lon: float, start: datetime, end: datetime
) -> TideCurve | TideUnknown:
    """The tide curve at a point, framing ``start`` to ``end``.

    Above chart datum where the atlas cell knows it, around mean sea level
    otherwise (``TideCurve.datum`` says which).
    """
    if not isinstance(adapter, CompositeMarineAdapter):
        return TideUnknown("no_atlas")
    zone = unknown_zone_at(lat, lon)
    if zone is not None and "tide" in zone.fields:
        return TideUnknown("unknown_zone")
    height = adapter.marc.height_cell_at(lat, lon)
    if height is None:
        return TideUnknown("no_atlas")
    if not height.constants:
        return TideUnknown("no_healthy_cell")
    times = curve_times(start.astimezone(UTC), end.astimezone(UTC))
    curve = TideCurve.build(
        times,
        [float(v) for v in predict(times, height.constants)],
        source=height.atlas.source_label,
        z0_hydro_m=height.z0_hydro_m,
    )
    return curve if curve is not None else TideUnknown("no_healthy_cell")


def tide_ends(
    adapter: MarineDataAdapter,
    route: Sequence[Point],
    first_departure: datetime,
    last_arrival: datetime,
) -> tuple[TideCurve | TideUnknown, TideCurve | TideUnknown]:
    """The curves at the route's first and last waypoints, over the whole sweep."""
    start, end = route[0], route[-1]
    return (
        tide_curve(adapter, start.lat, start.lon, first_departure, last_arrival),
        tide_curve(adapter, end.lat, end.lon, first_departure, last_arrival),
    )


def tide_fields(
    adapter: MarineDataAdapter,
    curves: tuple[TideCurve | TideUnknown, TideCurve | TideUnknown],
    departure: datetime,
    arrival: datetime,
    tz: tzinfo | None,
    *,
    with_unknown: bool = False,
) -> dict[str, dict[str, object]]:
    """``departure_tide`` and ``arrival_tide`` of one passage.

    Facts only: the height, its datum, the trend, the high and low water
    around it and the scale of the day. Whether that is water enough for a
    harbour is the harbour's soundings against the boat's draught, which
    the engine does not know.

    An end without a height gets no key, or ``{"unknown": reason}`` when
    ``with_unknown`` is set.
    """
    out: dict[str, dict[str, object]] = {}
    for key, curve, t in (
        ("departure_tide", curves[0], departure),
        ("arrival_tide", curves[1], arrival),
    ):
        if isinstance(curve, TideUnknown):
            if with_unknown:
                out[key] = {"unknown": curve.reason}
            continue
        local = t.astimezone(tz) if tz is not None else t
        coefficient = None
        if (
            curve.source.startswith("marc_")
            and isinstance(adapter, CompositeMarineAdapter)
            and adapter.shom is not None
            and adapter.shom.ref_ports
        ):
            coefficient = adapter.shom.tide_coefficient(t)
        reading = tide_reading(curve, local, coefficient=coefficient)
        if reading is not None:
            out[key] = reading
        elif with_unknown:
            out[key] = {"unknown": "no_healthy_cell"}
    return out
