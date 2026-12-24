# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What a passage estimate is made of: the report types and the one error.

Data only. Nothing here computes anything, which is what lets the REST and
MCP shells serialise these straight through ``openwind_data.views`` and lets
the field order of the dataclasses be the field order of the JSON.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from openwind_data.routing.geometry import Point
from openwind_data.routing.notices import Notice


@dataclass(frozen=True, slots=True)
class SegmentReport:
    start: Point
    end: Point
    distance_nm: float
    bearing_deg: float
    start_time: datetime
    end_time: datetime
    tws_kn: float
    twd_deg: float
    twa_deg: float
    polar_speed_kn: float
    boat_speed_kn: float  # STW post-derate post-efficiency, through water
    duration_h: float  # actual duration over ground (uses sog_kn when current is modelled)
    hs_m: float | None = None
    wave_derate_factor: float = 1.0
    current_speed_kn: float | None = None
    current_direction_to_deg: float | None = None
    # Mean speed over ground of the segment; None when no current data. The
    # current reported above is that of the middle of the crossing, so the
    # two do not add up exactly on a segment where the stream turns, or that
    # crosses a race: ``current_max_kn`` below is the strongest one met.
    sog_kn: float | None = None
    # Provenance of current/tide data: ``"openmeteo_smoc"`` for the global
    # 8 km Mercator product, the atlas's own label (``"marc_finis_250m"``,
    # ``"shom_c2d_558_morbihan"``, ``"cmems_nws_1500m"``) where an atlas
    # overrides Open-Meteo, ``"unknown"`` where the current was withheld
    # (documented zone, or a pass the source cannot see: see
    # ``currents.unknown_zones``), ``None`` when no current data is available.
    current_source: str | None = None
    # Qualitative confidence in the current value: ``"high"`` (SHOM C2D, any
    # atlas at 1 km or finer), ``"medium"`` (coarser atlases, Open-Meteo SMOC
    # 8 km). ``None`` when no current is given, withheld included.
    current_confidence: str | None = None
    gust_kn: float | None = None
    wave_period_s: float | None = None
    # Wind-model actually used for this segment. Usually equals
    # ``PassageReport.model`` (the primary model from the chain), but the
    # null-data fallback (border / off-coverage waypoints, e.g. AROME outside
    # France) walks the chain per-segment and may resolve to a longer-horizon
    # / wider-coverage model for individual points. ``None`` when the field
    # is not populated (kept optional for backward compatibility).
    model_used: str | None = None
    # True when the segment used the polar's motor configuration (polar speed
    # fell below ``BoatPolar.motor_threshold_kn`` and ``motor_speed_kn`` was
    # set). ``polar_speed_kn`` keeps the original sail estimate for debug /
    # display; ``boat_speed_kn`` reflects the motor speed (no efficiency or
    # wave derate applied — under power, those don't apply).
    motor_used: bool = False
    # The state of the sea on this segment, decided once by
    # ``routing.sea_state`` so that no client decides it again: the level 1
    # to 5 of ``hs_m`` (3 and above is worth a warning; ``None`` without sea
    # data) and what makes it worse than its height says
    # (``"wind_against_current"``, ``"chop_short"``, ``"chop_following"``,
    # else ``None``). Last, so the recorded field order of older payloads
    # survives.
    sea_level: int | None = None
    sea_flag: str | None = None
    # The strongest current the boat meets on the segment, and the true
    # direction it sets to, where a tidal atlas follows it along the route.
    # ``None`` elsewhere: the global model has one value for the segment, the
    # one above.
    current_max_kn: float | None = None
    current_max_direction_to_deg: float | None = None
    # True when the current met on the segment was at some point stronger than
    # the boat: the drawn route cannot be held there, and its duration is the
    # floor's speed. The notice ``currents.overpowered`` counts these.
    overpowered: bool = False


@dataclass(frozen=True, slots=True)
class PassageReport:
    archetype: str
    departure_time: datetime
    arrival_time: datetime
    duration_h: float
    distance_nm: float
    efficiency: float
    model: str  # The model actually used (resolved from "auto" if applicable).
    segments: tuple[SegmentReport, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)
    # Largest gap (hours) between the wind a segment was sailed in and its
    # actual mid-passage time. Debug/telemetry: 0 when every segment was
    # sailed in the closest hour of the forecast. Beyond an hour, the boat
    # outlasts the wind model and its last hours were kept for the end of the
    # route; beyond ``STALE_WIND_LIMIT`` the notice ``passage.stale_wind`` says
    # it.
    max_sampling_drift_h: float | None = None
    # When the oldest forecast in use was received, None unless the weather
    # service was not answering (``passage.outdated_forecast``). Left out of the
    # JSON: the REST shell gives it as ``forecast_updated_at``.
    outdated_since: datetime | None = None
    # The same warnings as ``warnings``, one for one, with the code and the
    # values a client needs to say them in its own language (#411). Declared
    # last so the JSON keeps its recorded order.
    notices: tuple[Notice, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class EtaPassagePlan:
    """Result of an ETA-driven passage solve.

    Backward-resolved: each segment's end_time is fixed (the next segment's
    start, or `target_arrival` for the last segment), and its duration is
    computed from the conditions of the hours it is crossed. So
    `report.arrival_time == target_arrival` exactly by construction (modulo
    timedelta microsecond drift).
    """

    report: PassageReport
    target_arrival: datetime


class NoModelCoveredError(RuntimeError):
    """Every model in the per-segment fallback chain returned null
    wind data for a given waypoint. Surfaces a user-actionable message; the
    caller (``estimate_passage``) re-raises as-is so the MCP layer turns it
    into a 422 instead of a 500.

    Distinct from ``ForecastHorizonError`` (which means *the time* is past
    the model's horizon): this fires when the time is in-range but the model
    grid does not cover the *point* (typical: AROME France queried in the
    North Sea, ICON-D2 outside DE/CH/AT). The fallback chain is exhausted
    one model at a time before raising.
    """
