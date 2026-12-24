# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Marine forecast types and adapter Protocol.

Direction conventions (mixed by physical phenomenon — mirrors meteorological and
oceanographic standards, do not normalise):

- Wind direction (``WindPoint.direction_deg``): "from" — meteo standard (TWD).
  0° = wind blowing from the north.
- Wave direction (``SeaPoint.wave_direction_deg``): "from" — same as wind.
- Ocean current direction (``SeaPoint.current_direction_to_deg``): "to" —
  oceanographic / nautical standard. 0° = current setting toward the north.

Any code comparing wind vs current bearings (e.g. wind-against-current scoring)
must explicitly normalise via ``(wind_from + 180) % 360`` to compare like with
like. Mixing them silently is a bug.

Speeds are in knots throughout the domain. Adapters convert at ingestion.

Relevance thresholds (``CURRENT_*``, ``TIDE_*``) match the user-visible filter:
currents and tide range only surface in the UI / MCP output when they exceed
these values per leg. Tuned for the French coast (Med < threshold typically;
Atlantic above on most legs).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

# The label of the currents of the global model, the only ones with no atlas.
GLOBAL_CURRENT_SOURCE = "openmeteo_smoc"

CURRENT_RELEVANCE_THRESHOLD_KN = 0.3
TIDE_RANGE_RELEVANCE_THRESHOLD_M = 0.5
WIND_AGAINST_CURRENT_WARNING_THRESHOLD_KN = 1.5
WIND_AGAINST_CURRENT_OPPOSITION_DEG = 120.0

# Chop detection: short-period steep wind sea ("clapot"). Index = Hs / Tp^2
# (proxy for wave steepness). > 0.05 flags genuinely uncomfortable chop —
# Hs 1.2 m at Tp 5 s, Hs 0.8 m at Tp 4 s. CHOP_HS_FLOOR_M guards against
# absurd flags on ripples (Hs 0.3 m at Tp 2 s mathematically scores 0.075).
CHOP_INDEX_THRESHOLD = 0.05
CHOP_HS_FLOOR_M = 0.8
# |TWA| >= 120° = sea coming from behind the boat (running / broad reach).
# Chop on this angle is uncomfortable but not equivalent to taking it on the
# bow: the boat moves with the wave, slamming is rare, and surfing is often
# a gain. We still emit a warning (broaching / accidental gybe risks remain)
# but skip the complexity bump when *all* chop segments are on this angle.
CHOP_FOLLOWING_TWA_DEG = 120.0


class ForecastHorizonError(RuntimeError):
    """Raised when a forecast model's horizon does not cover the requested time.

    Carries the failing model, the requested timestamp, and a human-actionable
    message suggesting longer-horizon fallbacks. Open-Meteo silently returns
    empty rows past horizon, so detection happens after the fetch.
    """

    def __init__(self, model: str, requested_time: datetime) -> None:
        self.model = model
        self.requested_time = requested_time
        super().__init__(
            f"forecast horizon exceeded for model {model!r} at "
            f"{requested_time.isoformat()}; AROME ~48h, ICON-EU ~5d, "
            f"ECMWF ~10d, GFS ~16d. Try a longer-range model "
            f"or pass model='auto' to fall back automatically"
        )


# The counter Open-Meteo's free tier refused on. Three per IP, on fixed
# clocks: 600 requests a minute, 5 000 an hour, 10 000 a day.
RateLimitWindow = Literal["minute", "hour", "day"]


def _humanize_wait(seconds: float) -> str:
    """``3 h``, ``12 min`` or ``45 s``, rounded up so the wait never runs short."""
    if seconds >= 3600:
        return f"{math.ceil(seconds / 3600)} h"
    if seconds >= 60:
        return f"{math.ceil(seconds / 60)} min"
    return f"{math.ceil(seconds)} s"


class UpstreamRateLimitError(RuntimeError):
    """Raised when Open-Meteo answers 429.

    Distinct from *our own* rate limiter, which protects this service from its
    callers. This one means the weather API is refusing *us*, and the caller
    can do nothing beyond waiting. Conflating the two produces the worst
    possible message: telling users to slow down when the bottleneck is
    upstream and unrelated to anything they did.

    Open-Meteo counts against the caller's IP rather than an account, so on
    shared egress (Hugging Face Spaces, cloud NAT) the quota can be consumed
    by an unrelated tenant. That is why ``reason`` is surfaced verbatim: it
    names which counter tripped, which is the only way to tell "wait a moment"
    apart from "this address is done for the day".

    ``window`` is that counter, read off the reason, and ``retry_after_s`` the
    wait until it clears: the advertised ``Retry-After`` when the upstream
    sends one, otherwise derived from the counter's fixed clock (see
    ``openmeteo.seconds_until_reset``). Both travel to the client, and the
    wait is spelled out in the message too, because over MCP the message is
    all the model gets: "resets in about 3 h" is something it can relay,
    "try again tomorrow" at 21:00 UTC is not.
    """

    def __init__(
        self,
        reason: str = "",
        retry_after_s: float | None = None,
        window: RateLimitWindow | None = None,
    ) -> None:
        self.reason = reason
        self.retry_after_s = retry_after_s
        self.window = window
        detail = f" ({reason})" if reason else ""
        wait = f"; resets in about {_humanize_wait(retry_after_s)}" if retry_after_s else ""
        super().__init__(f"upstream weather service rate limit reached{detail}{wait}")


_BUDGET_WINDOW_WORD: dict[RateLimitWindow, str] = {
    "minute": "per-minute",
    "hour": "hourly",
    "day": "daily",
}


class UpstreamBudgetExhaustedError(UpstreamRateLimitError):
    """Raised by *our own* Open-Meteo budget, before the request is sent.

    The free tier counts per IP, and the deployment's egress IP is shared by
    every user of the service and by unrelated tenants of the same host.
    Letting Open-Meteo refuse us is letting it refuse everyone, for up to a
    day; refusing a little earlier ourselves keeps the address in good
    standing. See ``openwind_data.adapters.budget``.

    A subclass of ``UpstreamRateLimitError`` on purpose: everything that
    already knows what to do with "the weather service will not answer, wait
    this long" keeps doing it, and only the layers that want to say which of
    the two happened (the REST ``code``) look closer. The message still opens
    on the parent's words, which is what an older web client matches when it
    does not know the new code, and it ends on what still works, which is
    what a model reading it over MCP can offer the user instead.
    """

    def __init__(self, window: RateLimitWindow, retry_after_s: float) -> None:
        super().__init__(
            f"OhMyWind's own {_BUDGET_WINDOW_WORD[window]} share of the Open-Meteo free "
            "quota is spent, kept below the limit so the service is never blocked for everyone",
            retry_after_s,
            window,
        )
        self.args = (
            f"{self.args[0]}. Tidal streams (get_tidal_stream) still answer: "
            "they make no weather request.",
        )


@dataclass(frozen=True, slots=True)
class WindPoint:
    time: datetime
    speed_kn: float
    direction_deg: float
    gust_kn: float | None


@dataclass(frozen=True, slots=True)
class SeaPoint:
    time: datetime
    wave_height_m: float | None
    wave_period_s: float | None
    wave_direction_deg: float | None
    wind_wave_height_m: float | None
    swell_wave_height_m: float | None
    current_speed_kn: float | None = None
    current_direction_to_deg: float | None = None
    tide_height_m: float | None = None
    # Provenance label for currents and tide_height: e.g. "openmeteo_smoc"
    # for the global Mercator product, "marc_finis_250m" / "marc_atlne_2km"
    # for the PREVIMER atlases. ``None`` when no current/tide data populated.
    current_source: str | None = None


@dataclass(frozen=True, slots=True)
class WindSeries:
    model: str
    points: tuple[WindPoint, ...]


@dataclass(frozen=True, slots=True)
class SeaSeries:
    points: tuple[SeaPoint, ...]


@dataclass(frozen=True, slots=True)
class ForecastBundle:
    lat: float
    lon: float
    start: datetime
    end: datetime
    wind_by_model: dict[str, WindSeries] = field(default_factory=dict)
    sea: SeaSeries = field(default_factory=lambda: SeaSeries(points=()))
    requested_at: datetime | None = None
    # True when the weather service did not answer and this is its last answer,
    # got at ``requested_at``. Whoever shows it says so.
    outdated: bool = False
    # The sea series as the weather service gave it, where a tidal atlas has
    # since replaced its currents: what holds a mile away, once out of the
    # atlas. ``None`` when nothing was replaced.
    open_sea: SeaSeries | None = None


class MarineDataAdapter(Protocol):
    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle: ...


@runtime_checkable
class PrewarmingAdapter(MarineDataAdapter, Protocol):
    """A ``MarineDataAdapter`` that can warm a whole corridor in one go.

    Open-Meteo answers a multi-coordinate request, so the engine can pay one
    HTTP call for a route instead of one per sampled point. Not every adapter
    can: a browser-cache adapter has nothing to warm, and a stub has nothing
    to call. So the capability is optional, and the engine asks before using
    it.

    It asks with ``isinstance``, which is why this is ``runtime_checkable``.
    That is the same test the engine ran with ``hasattr`` before, on exactly
    the same attribute, but a type checker can read this one: the audit filed
    the untyped probe as Mo6, and the point of writing the capability down is
    that a wrong argument list here becomes an error rather than an
    ``AttributeError`` in production.
    """

    async def prewarm_batch(
        self,
        points: list[tuple[float, float]],
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> None: ...


@runtime_checkable
class SweepableAdapter(MarineDataAdapter, Protocol):
    """A ``MarineDataAdapter`` that can spare itself repeated work during a sweep.

    A sweep fetches the same points once per departure. ``for_sweep`` returns
    an adapter that gives the same answers and may keep, for that one sweep,
    whatever does not depend on the departure. Optional, and asked for with
    ``isinstance``, like ``PrewarmingAdapter``.
    """

    def for_sweep(self) -> MarineDataAdapter: ...


class StreamPoint(Protocol):
    """The current at one place of the route: see ``StreamingAdapter``."""

    @property
    def lat(self) -> float: ...

    @property
    def lon(self) -> float: ...

    # ``None`` where no atlas answers: the current of the weather stands there.
    @property
    def source(self) -> str | None: ...

    def known_from(self, source: str | None) -> bool:
        """Whether a current from ``source`` can be believed at this place."""
        ...

    def at(self, when: datetime) -> tuple[float, float] | None:
        """Speed in knots and true direction it sets to, where ``source`` is set.

        ``None`` at an hour the source does not hold: the current of the
        weather stands then.
        """
        ...

    def tide_only(self, when: datetime) -> bool:
        """Whether that current lacks the general circulation and the wave drift."""
        ...


class StreamReader(Protocol):
    def along(
        self, lat1: float, lon1: float, lat2: float, lon2: float, count: int
    ) -> tuple[StreamPoint, ...]:
        """The leg cut into ``count`` equal steps, the current at the middle of each."""
        ...


@runtime_checkable
class StreamingAdapter(MarineDataAdapter, Protocol):
    """A ``MarineDataAdapter`` that can read the current anywhere on the route.

    ``fetch`` answers at the middle of a segment, for the price of a weather
    request. Tidal atlases are local: they can say what the stream is where
    the boat is, all along. Optional, and asked for with ``isinstance``, like
    ``PrewarmingAdapter``; without it the current of the middle holds for the
    whole segment.
    """

    def streams(self) -> StreamReader: ...
