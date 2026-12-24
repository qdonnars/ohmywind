# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from openwind_data.adapters.base import (
    GLOBAL_CURRENT_SOURCE,
    ForecastBundle,
    ForecastHorizonError,
    RateLimitWindow,
    SeaPoint,
    SeaSeries,
    UpstreamRateLimitError,
    WindPoint,
    WindSeries,
)
from openwind_data.adapters.budget import UpstreamBudget, request_weight
from openwind_data.compute import at_home

# Every upstream call, at DEBUG. The line carries the host, the status and
# the duration, and never the query string: it holds the coordinates of a
# passage, which is where a boat is going, and that does not belong in a log
# file. Cache hits and misses are logged here too, because the ratio between
# them is the only way to tell a deployment that is warming its cache from one
# that is paying Open-Meteo for the same point over and over. Refusals (429)
# and timeouts are WARNING: they change what the user sees.
_logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"

DEFAULT_MODEL = "meteofrance_arome_france"

# Ordered fallback when caller passes model="auto": horizon-increasing, with
# the highest-resolution model at each tier. AROME 1.3 km captures Med thermals
# (~48 h); ICON-EU 7 km Europe (~5 d); ECMWF IFS 25 km global (~10 d); GFS 25 km
# global (~16 d, last resort — least skilful in the Med).
AUTO_MODEL = "auto"
AUTO_FALLBACK_CHAIN: tuple[str, ...] = (
    "meteofrance_arome_france",
    "icon_eu",
    "ecmwf_ifs025",
    "gfs_seamless",
)

# How far ahead each model of the chain reaches, in hours from now. Asking a
# model past its reach does not fail: it answers with nulls, and the
# per-segment fallback then walks the chain point by point, two requests per
# point per step. A passage on day 7 used to spend ~40 requests that way
# before landing on ECMWF. Starting the chain at the first model that reaches
# the date skips that walk. Approximate on purpose: a model asked slightly
# past its real reach still gets caught by the same fallback. ICON-EU runs to
# 120 h from its own start, and the freshest run is already six to nine hours
# old when it is served: a departure at 117 h found no ICON data and paid the
# fallback, so its reach counts from now with that age taken off.
AUTO_REACH_HOURS: dict[str, float] = {
    "meteofrance_arome_france": 48,
    "icon_eu": 108,
    "ecmwf_ifs025": 240,
    "gfs_seamless": 384,
}


def auto_chain_from(
    when: datetime,
    *,
    chain: tuple[str, ...] = AUTO_FALLBACK_CHAIN,
    now: datetime | None = None,
) -> tuple[str, ...]:
    """The ``auto`` chain, starting at the first model that reaches ``when``.

    A time in the past or within AROME's reach keeps the whole chain, so
    AROME stays first wherever it can answer. Past the last model's reach,
    the last model alone: the request then fails on the API's own horizon,
    with the error the caller already handles.
    """
    lead_h = (when - (now or datetime.now(UTC))).total_seconds() / 3600
    for i, model in enumerate(chain):
        if lead_h <= AUTO_REACH_HOURS.get(model, float("inf")):
            return chain[i:]
    return chain[-1:]


# Open-Meteo's forecast endpoint caps both ``start_date`` and ``end_date`` to
# roughly today + 16 d (model-agnostic — the cap is on the API, not the model).
# We cap one day below that to leave margin for clock skew and same-day TZ
# crossings. Beyond this, we surface ``ForecastHorizonError`` directly without
# burning an HTTP round-trip — no model in the chain can serve the request.
API_MAX_FUTURE_DAYS = 14

_WIND_VARS = "wind_speed_10m,wind_direction_10m,wind_gusts_10m"
_MARINE_VARS = (
    "wave_height,wave_period,wave_direction,wind_wave_height,swell_wave_height,"
    "ocean_current_velocity,ocean_current_direction,sea_level_height_msl"
)

# Open-Meteo Marine returns ocean_current_velocity in **km/h by default** (the
# ``length_unit`` parameter would switch to m/s on ``metric``, but we don't
# pass it). Convert at ingestion to keep the domain in knots — 1 nautical mile
# = 1852 m by definition, so 1 kn = 1.852 km/h.
_KMH_TO_KN = 1 / 1.852

# Open-Meteo declares the grid of its Météo-France marine models (currents, sea
# level and waves alike) half a cell too far north and east: Copernicus puts
# the nodes on multiples of 1/12°, Open-Meteo on multiples plus 1/24°
# (``MfWaveDomain.grid`` in open-meteo/open-meteo, since 2025-02-14; reported
# there as issue 2494). For three points in four the cell it picks is
# then not the nearest, up to 10 km off, 2 kt of difference near Ushant. Asking half a
# cell further north-east gives the nearest one. No value is changed: this only
# chooses the cell.
#
# The day the grid is corrected, the adapter sees it in the coordinates of the
# answer (``marine_grid_shift``), stops shifting and says so in the log. This
# constant and its users can then go.
MARINE_GRID_SHIFT_DEG = 1 / 24
_MARINE_CELLS_PER_DEG = 12

CACHE_TTL = timedelta(minutes=30)
# Past the TTL an answer is asked again. While Open-Meteo does not answer or
# refuses, the last one still serves up to this age, marked ``outdated``.
# AROME and ICON-EU put out a run every three hours and the global models every
# six: six hours is a run or two behind, far less than what separates two
# models. Beyond, an error is more honest.
OUTDATED_MAX = timedelta(hours=6)
# After a failure, how long the last answers serve without asking again. A
# passage reads a dozen points, and each would wait out its own timeout.
OUTAGE_PAUSE_S = 60.0
# Lat/lon rounding for cache key — 2dp ≈ 1.1 km, matches AROME native grid (~1.3 km).
# Two waypoints in the same AROME cell share a cache entry.
GRID_DECIMALS = 2
# When fetching uncached, prefetch this many days from the start so that subsequent
# calls with later `departure` windows in the same forecast issue still hit cache.
FETCH_HORIZON_DAYS = 7
# Cap entries per adapter instance — adapter may live across many MCP tool
# calls; without a cap, each new (lat, lon, models) tuple grows the dict.
# One entry is a point and a model over eight days: 0.11 MB, 0.17 MB once a
# twelve-day comparison has widened it (measured 2026-12). So 55 MB as a rule
# and 90 MB at worst, for some thirty routes of the last six hours. The 64 of
# before held four, and the fifth sailor's request emptied the first one's.
CACHE_MAX_ENTRIES = 512
# Minimum spacing between consecutive HTTP request *starts* on a single adapter.
# A passage routes 12+ sub-segments through `asyncio.gather`, each fetching wind
# + sea; without pacing, that's 24 simultaneous requests on the HF Space's
# shared egress IP, which Open-Meteo rate-limits. The lock serialises starts
# (cache hits stay free). Disable in tests with `http_min_interval_s=0`.
#
# 0.1 s is 10 req/s, which is not "well under" the free quota as an earlier
# version of this comment claimed — it is exactly it, since the free tier
# allows 600/min. The margin only exists while we are alone on the egress IP,
# and on a shared Space we are not: the quota is counted per IP, so a
# co-tenant's traffic eats into ours. Lower this if 429s become routine.
DEFAULT_HTTP_MIN_INTERVAL_S = 0.1

# One retry on an upstream 429, and only when the wait is short.
#
# Open-Meteo's per-IP counters run at three scales, and only the shortest is
# worth waiting out inline: a minutely bucket drains in seconds, while an
# hourly or daily one leaves the address unusable far longer than any request
# should block. So we honour Retry-After when it is small, guess briefly when
# the header is absent, and give up immediately when it says the wait is long.
# Sleeping through a daily quota would just turn a fast error into a timeout.
RATE_LIMIT_RETRY_DEFAULT_WAIT_S = 0.5
RATE_LIMIT_RETRY_MAX_WAIT_S = 2.0


@dataclass(frozen=True, slots=True)
class _CacheKey:
    lat_round: float
    lon_round: float
    models: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _CacheEntry:
    fetched_at: datetime
    bundle: ForecastBundle  # bundle.start / bundle.end define the cached window


@dataclass(frozen=True, slots=True)
class _Flight:
    """A fetch already in the air for one cache key.

    ``start``/``end`` are the *widened* window that request asked upstream
    for, not the caller's: a second caller joins only when the answer coming
    back will cover what it needs. One that needs more issues its own request
    rather than waiting for a result it would have to throw away.
    """

    start: datetime
    end: datetime
    future: asyncio.Future[ForecastBundle]


def _point_key(point: tuple[float, float], model: str) -> _CacheKey:
    return _CacheKey(round(point[0], GRID_DECIMALS), round(point[1], GRID_DECIMALS), (model,))


class OpenMeteoAdapter:
    """Fetches wind (multi-model) and sea state from Open-Meteo's keyless APIs.

    All inputs and outputs are in UTC. Caller is responsible for any local-timezone
    rendering downstream.

    Cache: 30 min in-memory keyed on rounded lat/lon (2 decimals, ~1.1 km, matches
    AROME native grid) and the sorted set of models. The cache stores the widest
    [start, end] ever requested for a given key and slices on read; subsequent
    requests that fall inside a cached window are served without an HTTP call,
    even if the requested time window differs from the original.

    Outage: when Open-Meteo times out, fails or refuses, the last answer serves
    up to ``OUTDATED_MAX``, marked ``outdated``; the error is raised only
    where there is none.

    Single-flight: concurrent identical fetches share one HTTP round-trip.
    The cache only helps callers that arrive *after* an answer landed, and a
    passage fans its segments out with ``asyncio.gather``, so several of them
    routinely ask for the same AROME cell at the same instant and every one of
    them used to pay for its own request. The first caller registers its
    flight, the others await it and slice the same bundle.

    Client lifecycle: an injected ``httpx.AsyncClient`` is borrowed, never
    closed — the process that opened it decides when it dies. Without one, a
    client is opened and closed around every call, which is what the local
    stdio runner and the tests get.

    Default model is AROME (Mediterranean focus, high-resolution capture of thermal
    and local winds).

    Budget: an optional ``UpstreamBudget`` is asked before every request
    actually sent, and refuses with ``UpstreamBudgetExhaustedError`` before
    Open-Meteo would (see ``budget.py``). Cache hits and single-flight joins
    never reach it. Without one, nothing is counted, which is what the tests
    and the local stdio runner get.
    """

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        timeout: float = 10.0,
        http_min_interval_s: float = DEFAULT_HTTP_MIN_INTERVAL_S,
        budget: UpstreamBudget | None = None,
    ) -> None:
        self._client = client
        self._budget = budget
        self._timeout = timeout
        self._cache: dict[_CacheKey, _CacheEntry] = {}
        self._inflight: dict[_CacheKey, _Flight] = {}
        self._http_min_interval_s = http_min_interval_s
        self._http_lock = asyncio.Lock()
        self._last_http_at: float = 0.0
        self._marine_shift: float = MARINE_GRID_SHIFT_DEG
        # No new request until then where an earlier answer serves.
        self._down_until: float = -math.inf

    async def _pace_http(self) -> None:
        """Block until ≥ ``http_min_interval_s`` has elapsed since the last
        HTTP start on this adapter. Cache hits never reach this — they stay
        free.
        """
        if self._http_min_interval_s <= 0:
            return
        async with self._http_lock:
            elapsed = time.monotonic() - self._last_http_at
            wait = self._http_min_interval_s - elapsed
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_http_at = time.monotonic()

    async def _get_paced(
        self, client: httpx.AsyncClient, url: str, params: dict[str, Any]
    ) -> httpx.Response:
        """Paced GET with a single bounded retry on an upstream 429.

        Returns the 429 response unretried when the advertised wait is long;
        the caller turns it into ``UpstreamRateLimitError`` so the reason
        reaches the user instead of being slept through.
        """
        resp = await self._get_logged(client, url, params)
        if resp.status_code != 429:
            return resp

        advertised = _retry_after_seconds(resp)
        reason = _error_reason(resp)
        wait = RATE_LIMIT_RETRY_DEFAULT_WAIT_S if advertised is None else advertised
        # A spent hourly or daily counter does not drain in two seconds
        # whatever the header says or omits; retrying is one more refusal.
        retrying = wait <= RATE_LIMIT_RETRY_MAX_WAIT_S and limit_window(reason) in (None, "minute")
        _logger.warning(
            "open-meteo refused a request: host=%s reason=%r retry_after=%s retrying=%s",
            httpx.URL(url).host,
            reason,
            "-" if advertised is None else f"{advertised:g}s",
            retrying,
        )
        if not retrying:
            return resp

        await asyncio.sleep(wait)
        return await self._get_logged(client, url, params)

    async def _get_logged(
        self, client: httpx.AsyncClient, url: str, params: dict[str, Any]
    ) -> httpx.Response:
        """One paced GET, timed and logged. Never logs the query string.

        The budget is spent here, after the pacing and right before the
        request leaves, so what it counts is what Open-Meteo receives: a
        retried 429 counts twice, as it does upstream.
        """
        await self._pace_http()
        if self._budget is not None:
            self._budget.spend(request_weight(params))
        started = time.perf_counter()
        host = httpx.URL(url).host
        try:
            resp = await client.get(url, params=params)
        except httpx.TimeoutException:
            _logger.warning(
                "open-meteo timed out: host=%s after=%.0fms",
                host,
                (time.perf_counter() - started) * 1000,
            )
            raise
        _logger.debug(
            "open-meteo call: host=%s status=%d dur_ms=%.0f",
            host,
            resp.status_code,
            (time.perf_counter() - started) * 1000,
        )
        return resp

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("start and end must be timezone-aware datetimes")
        start_utc = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)
        if end_utc <= start_utc:
            raise ValueError("end must be strictly after start")

        models = models or [DEFAULT_MODEL]
        key = _CacheKey(
            lat_round=round(lat, GRID_DECIMALS),
            lon_round=round(lon, GRID_DECIMALS),
            models=tuple(sorted(models)),
        )
        now = datetime.now(UTC)
        # Open-Meteo's start_date/end_date both must fall within ~today+15. If the
        # caller wants data past that cap, no model in the chain can help — fail
        # fast with ForecastHorizonError so the auto-fallback exhausts cleanly
        # and the API layer returns 422 instead of bubbling an httpx 400 → 500.
        if start_utc > now + timedelta(days=API_MAX_FUTURE_DAYS):
            raise ForecastHorizonError(models[0], start_utc)
        cached = self._cache.get(key)
        if (
            cached is not None
            and (now - cached.fetched_at) < CACHE_TTL
            and cached.bundle.start <= start_utc
            and cached.bundle.end >= end_utc
        ):
            _logger.debug("forecast cache hit: lat=%.2f lon=%.2f", key.lat_round, key.lon_round)
            return _bundle_for(cached.bundle, lat, lon, start_utc, end_utc)
        full = await at_home(
            lambda: self._fetch_shared(key, lat, lon, start_utc, end_utc, models, now)
        )
        return _bundle_for(full, lat, lon, start_utc, end_utc)

    async def _fetch_shared(
        self,
        key: _CacheKey,
        lat: float,
        lon: float,
        start_utc: datetime,
        end_utc: datetime,
        models: list[str],
        now: datetime,
    ) -> ForecastBundle:
        """What the cache does not hold fresh: asked once for all who want it.

        Open-Meteo down or refusing, its last answer (:meth:`_last_known`), and
        its error when there is none. Runs on the loop the connections belong
        to (``at_home``).
        """
        last = self._last_known(key, start_utc, end_utc, now)
        if last is not None and (not last.outdated or time.monotonic() < self._down_until):
            return last
        try:
            return await self._ask(key, lat, lon, start_utc, end_utc, models, now)
        except (httpx.HTTPError, UpstreamRateLimitError) as exc:
            if not _is_outage(exc):
                raise
            self._down_until = time.monotonic() + OUTAGE_PAUSE_S
            if last is None:
                raise
            _logger.warning(
                "open-meteo is not answering (%s): serving the forecast of %s",
                type(exc).__name__,
                last.requested_at,
            )
            return last

    def _last_known(
        self, key: _CacheKey, start_utc: datetime, end_utc: datetime, now: datetime
    ) -> ForecastBundle | None:
        """The last answer for this point if it covers the hours and is young enough."""
        entry = self._cache.get(key)
        if (
            entry is None
            or now - entry.fetched_at > OUTDATED_MAX
            or entry.bundle.start > start_utc
            or entry.bundle.end < end_utc
        ):
            return None
        return replace(entry.bundle, outdated=now - entry.fetched_at >= CACHE_TTL)

    async def _ask(
        self,
        key: _CacheKey,
        lat: float,
        lon: float,
        start_utc: datetime,
        end_utc: datetime,
        models: list[str],
        now: datetime,
    ) -> ForecastBundle:
        """One round-trip, or the one already in the air."""
        cached = self._cache.get(key)
        _logger.debug(
            "forecast cache miss: lat=%.2f lon=%.2f models=%d stale=%s",
            key.lat_round,
            key.lon_round,
            len(models),
            cached is not None,
        )

        # Fetch a wide window so future calls with later `departure` can be served
        # from cache. If a stale-but-narrower entry exists, widen to cover both.
        # Always cap at api_max_end so the prefetch never exceeds Open-Meteo's
        # date-range limit (the +7 d widening would otherwise trip the cap as
        # soon as start_utc is within 7 d of api_max_end).
        fetch_start = start_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        fetch_end = max(end_utc, start_utc + timedelta(days=FETCH_HORIZON_DAYS))
        if cached is not None:
            fetch_start = min(fetch_start, cached.bundle.start)
            fetch_end = max(fetch_end, cached.bundle.end)
        fetch_end = min(fetch_end, now + timedelta(days=API_MAX_FUTURE_DAYS))

        # Single-flight. A request already in the air for this key, over a
        # window that covers ours, answers us too: we wait for it instead of
        # opening a second identical round-trip. ``shield`` because the future
        # belongs to the caller that created it — a cancelled follower must
        # not cancel the fetch every other follower is waiting on.
        flight = self._inflight.get(key)
        if flight is not None and flight.start <= start_utc and flight.end >= end_utc:
            # Logged separately from the miss above: the cache really did not
            # answer, and what saved the round-trip was the join. Counting the
            # two together would make the cache look better than it is.
            _logger.debug(
                "forecast single-flight join: lat=%.2f lon=%.2f", key.lat_round, key.lon_round
            )
            try:
                return await asyncio.shield(flight.future)
            except asyncio.CancelledError:
                # The flight's owner was cancelled (its caller timed out or
                # went away), not us: that is no reason to fail this request.
                # Fetch for ourselves instead. Our own cancellation, if that
                # is what this is, still propagates.
                task = asyncio.current_task()
                if not flight.future.cancelled() or (task is not None and task.cancelling()):
                    raise

        return await self._fetch_and_cache(key, lat, lon, fetch_start, fetch_end, models, now)

    async def _fetch_and_cache(
        self,
        key: _CacheKey,
        lat: float,
        lon: float,
        fetch_start: datetime,
        fetch_end: datetime,
        models: list[str],
        now: datetime,
    ) -> ForecastBundle:
        """Run one upstream round-trip, publish it to the cache and to joiners.

        Registered as the in-flight request for ``key`` for its whole
        duration, including the failure path: a follower that joined inherits
        the same exception rather than firing a second doomed request at an
        upstream that just refused us.
        """
        future: asyncio.Future[ForecastBundle] = asyncio.get_running_loop().create_future()
        # Nobody may ever join, and an unretrieved exception on a discarded
        # future is logged by asyncio at shutdown as an unhandled error. The
        # callback reads it so the real one, raised below, is the only one.
        future.add_done_callback(lambda f: None if f.cancelled() else f.exception())
        self._inflight[key] = _Flight(fetch_start, fetch_end, future)
        try:
            owns_client = self._client is None
            client = self._client or httpx.AsyncClient(timeout=self._timeout)
            try:
                wind_tasks = [
                    self._fetch_wind(client, lat, lon, fetch_start, fetch_end, m) for m in models
                ]
                sea_task = self._fetch_sea(client, lat, lon, fetch_start, fetch_end)
                # Two gathers rather than one flat ``gather(*wind_tasks,
                # sea_task)``: everything still starts at once and waits
                # together, but the wind results come back as a list of
                # ``WindSeries`` and the sea one as a ``SeaSeries``, instead
                # of one ``list[WindSeries | SeaSeries]`` that only an
                # index convention told apart.
                wind_series_list, sea_series = await asyncio.gather(
                    asyncio.gather(*wind_tasks),
                    sea_task,
                )
            finally:
                if owns_client:
                    await client.aclose()

            full_bundle = ForecastBundle(
                lat=lat,
                lon=lon,
                start=fetch_start,
                end=fetch_end,
                wind_by_model={w.model: w for w in wind_series_list},
                sea=sea_series,
                requested_at=now,
            )
            self._cache_put(key, now, full_bundle)
            # Publish before deregistering, and with no await in between, so
            # a joiner either waits on a future that is about to resolve or
            # reads the cache entry that resolved it. Never neither.
            future.set_result(full_bundle)
            return full_bundle
        except asyncio.CancelledError:
            # Cancelled, not failed: joiners see a cancelled flight and fetch
            # for themselves rather than inheriting someone else's timeout.
            future.cancel()
            raise
        except BaseException as exc:
            if not future.done():
                future.set_exception(exc)
            raise
        finally:
            self._inflight.pop(key, None)

    async def _fetch_wind(
        self,
        client: httpx.AsyncClient,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        model: str,
    ) -> WindSeries:
        params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": _WIND_VARS,
            "wind_speed_unit": "kn",
            "models": model,
            "timezone": "UTC",
            "start_date": start.date().isoformat(),
            "end_date": end.date().isoformat(),
        }
        resp = await self._get_paced(client, FORECAST_URL, params)
        try:
            _raise_for_status_with_horizon(resp, model, start)
        except _OffCoverageError:
            # Geographic miss: return an empty series so the per-segment
            # fallback chain in ``estimate_passage`` can advance to the next
            # model without a 500.
            return WindSeries(model=model, points=())
        return _parse_wind(_json(resp), model, start, end)

    async def _fetch_sea(
        self,
        client: httpx.AsyncClient,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
    ) -> SeaSeries:
        return (await self._fetch_sea_batch(client, [(lat, lon)], start, end))[0]

    def stats(self) -> dict[str, int]:
        """The cache's size and the requests in the air, for a health check."""
        return {
            "entries": len(self._cache),
            "max_entries": CACHE_MAX_ENTRIES,
            "inflight": len(self._inflight),
            # 1 once Open-Meteo has corrected its grid: time to drop
            # MARINE_GRID_SHIFT_DEG, here and in the web app.
            "marine_grid_corrected": int(self._marine_shift == 0.0),
        }

    # ---- batched multi-coordinate prewarm --------------------------------
    # A passage samples one (lat, lon) per segment; the per-segment ``fetch``
    # path therefore issues ~2*N HTTP calls (wind + sea per point), paced by
    # the single-IP throttle. Open-Meteo accepts comma-separated coordinates
    # and returns an array aligned to the inputs, so ``prewarm_batch`` fetches
    # ALL points in ``len(models)+1`` calls and writes the per-point bundles
    # into the same cache the per-segment ``fetch`` reads — turning those N
    # fetches into cache hits. Pure optimization: it never changes results, and
    # on any upstream error it simply caches nothing so the per-point path runs
    # unchanged. Matters most on the MCP/server path (the one IP Open-Meteo
    # rate-limits); the web path already fetches client-side.

    def _fresh_cached(
        self, key: _CacheKey, start_utc: datetime, end_utc: datetime, now: datetime
    ) -> bool:
        cached = self._cache.get(key)
        return (
            cached is not None
            and (now - cached.fetched_at) < CACHE_TTL
            and cached.bundle.start <= start_utc
            and cached.bundle.end >= end_utc
        )

    def _cache_put(self, key: _CacheKey, now: datetime, bundle: ForecastBundle) -> None:
        """Keep an answer. The cache stays in order of age: the oldest go first."""
        self._cache.pop(key, None)
        self._cache[key] = _CacheEntry(fetched_at=now, bundle=bundle)
        while True:
            oldest = next(iter(self._cache))
            if (
                len(self._cache) <= CACHE_MAX_ENTRIES
                and now - self._cache[oldest].fetched_at <= OUTDATED_MAX
            ):
                return
            del self._cache[oldest]

    async def prewarm_batch(
        self,
        points: list[tuple[float, float]],
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> None:
        """Warm the cache for many ``(lat, lon)`` points in as few HTTP calls as
        possible (Open-Meteo multi-coordinate), so subsequent per-point
        ``fetch`` calls for ``[start, end]`` are served without HTTP.

        Best-effort and cache-aware: points already covered are skipped, and any
        horizon/HTTP error aborts silently (the per-point path then runs as
        before). Caches wind + sea together per point, exactly like ``fetch``.
        """
        if not points:
            return
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("start and end must be timezone-aware datetimes")
        start_utc = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)
        if end_utc <= start_utc:
            raise ValueError("end must be strictly after start")
        models = models or [DEFAULT_MODEL]
        now = datetime.now(UTC)
        api_max_end = now + timedelta(days=API_MAX_FUTURE_DAYS)
        if start_utc > api_max_end:
            return  # out of horizon — let per-point fetch raise the proper error

        # Only fetch points missing a covering entry for at least one model.
        todo = [
            pt
            for pt in points
            if any(
                not self._fresh_cached(_point_key(pt, m), start_utc, end_utc, now) for m in models
            )
        ]
        if todo:
            await at_home(lambda: self._prewarm(todo, start_utc, end_utc, models, now))

    async def _prewarm(
        self,
        todo: list[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
        models: list[str],
        now: datetime,
    ) -> None:
        """``prewarm_batch`` for the points the cache lacks, on the connections' loop."""
        # What each point asks for at the least. A comparison warms far past
        # what its departures end up reading.
        soon = start_utc + timedelta(hours=1)
        kept = all(
            self._last_known(_point_key(pt, m), start_utc, soon, now) is not None
            for pt in todo
            for m in models
        )
        if kept and time.monotonic() < self._down_until:
            return
        api_max_end = now + timedelta(days=API_MAX_FUTURE_DAYS)
        # Widen like fetch() so later calls with shifted windows still hit.
        fetch_start = start_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        fetch_end = min(max(end_utc, start_utc + timedelta(days=FETCH_HORIZON_DAYS)), api_max_end)

        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self._timeout)
        try:
            wind_per_model = await asyncio.gather(
                *[self._fetch_wind_batch(client, todo, fetch_start, fetch_end, m) for m in models]
            )
            sea_per_point = await self._fetch_sea_batch(client, todo, fetch_start, fetch_end)
        except ForecastHorizonError:
            return  # abort the optimization; per-point fetch path stays correct
        except (httpx.HTTPError, UpstreamRateLimitError) as exc:
            if _is_outage(exc):
                self._down_until = time.monotonic() + OUTAGE_PAUSE_S
            if isinstance(exc, UpstreamRateLimitError) and not kept:
                raise  # no use in asking a spent quota point by point
            return
        finally:
            if owns_client:
                await client.aclose()

        # Defensive: only cache when array shapes line up with the request.
        if len(sea_per_point) != len(todo) or any(len(w) != len(todo) for w in wind_per_model):
            return
        for mi, model in enumerate(models):
            winds = wind_per_model[mi]
            for pi, pt in enumerate(todo):
                bundle = ForecastBundle(
                    lat=pt[0],
                    lon=pt[1],
                    start=fetch_start,
                    end=fetch_end,
                    wind_by_model={model: winds[pi]},
                    sea=sea_per_point[pi],
                    requested_at=now,
                )
                self._cache_put(_point_key(pt, model), now, bundle)

    async def _fetch_wind_batch(
        self,
        client: httpx.AsyncClient,
        points: list[tuple[float, float]],
        start: datetime,
        end: datetime,
        model: str,
    ) -> list[WindSeries]:
        params = {
            "latitude": ",".join(str(p[0]) for p in points),
            "longitude": ",".join(str(p[1]) for p in points),
            "hourly": _WIND_VARS,
            "wind_speed_unit": "kn",
            "models": model,
            "timezone": "UTC",
            "start_date": start.date().isoformat(),
            "end_date": end.date().isoformat(),
        }
        resp = await self._get_paced(client, FORECAST_URL, params)
        try:
            _raise_for_status_with_horizon(resp, model, start)
        except _OffCoverageError:
            # Whole batch off-coverage: empty series per point → per-segment
            # fallback chain advances, same as the single-point path.
            return [WindSeries(model=model, points=()) for _ in points]
        elems = _as_coord_list(_json(resp), len(points))
        return [_parse_wind(el, model, start, end) for el in elems]

    async def _fetch_sea_batch(
        self,
        client: httpx.AsyncClient,
        points: list[tuple[float, float]],
        start: datetime,
        end: datetime,
    ) -> list[SeaSeries]:
        elems: list[dict[str, Any]] = []
        # Twice at most: the second time only when the first answer shows that
        # the grid is not the one the request was written for.
        for _ in range(2):
            shift = self._marine_shift
            asked = [_marine_query_point(lat, lon, shift) for lat, lon in points]
            params = {
                "latitude": ",".join(str(p[0]) for p in asked),
                "longitude": ",".join(str(p[1]) for p in asked),
                "hourly": _MARINE_VARS,
                "timezone": "UTC",
                "start_date": start.date().isoformat(),
                "end_date": end.date().isoformat(),
            }
            resp = await self._get_paced(client, MARINE_URL, params)
            try:
                _raise_for_status_with_horizon(resp, "open-meteo-marine", start)
            except _OffCoverageError:
                return [SeaSeries(points=()) for _ in points]
            elems = _as_coord_list(_json(resp), len(points))
            shown = marine_grid_shift(elems)
            if shown is None or shown == shift:
                break
            if shown != self._marine_shift:
                self._marine_shift = shown
                _logger.warning(
                    "open-meteo marine grid %s: MARINE_GRID_SHIFT_DEG %s",
                    "is corrected" if shown == 0.0 else "is half a cell off again",
                    "is no longer applied and can be removed" if shown == 0.0 else "applies again",
                )
        return [_parse_sea(el, start, end) for el in elems]


def _marine_query_point(lat: float, lon: float, shift: float) -> tuple[float, float]:
    """Where to ask so that the cell given back is the nearest to the point."""
    lon += shift
    return lat + shift, lon - 360.0 if lon > 180.0 else lon


def marine_grid_shift(elems: list[dict[str, Any]]) -> float | None:
    """How far off the grid of a marine answer is, None when it does not say.

    Each element names the cell it was read at: on a multiple of 1/12° when
    the grid is right, half a cell further when it is not. A multiple of 0.25°
    proves nothing: it may come from the ECMWF wave model that stands in when
    the Météo-France one is late.
    """
    for el in elems:
        lat, lon = el.get("latitude"), el.get("longitude")
        if lat is None or lon is None:
            continue
        cells = (float(lat) * _MARINE_CELLS_PER_DEG, float(lon) * _MARINE_CELLS_PER_DEG)
        off = [abs(c - round(c)) for c in cells]
        if min(off) > 0.4:
            return MARINE_GRID_SHIFT_DEG
        if max(off) < 0.1 and any(round(c) % 3 for c in cells):
            return 0.0
    return None


def _is_outage(exc: Exception) -> bool:
    """Whether Open-Meteo failed or refused, rather than disliked the request."""
    return not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code >= 500


def _error_reason(resp: httpx.Response) -> str:
    """Open-Meteo's ``reason`` field, or "" when the body is not its JSON.

    Worth extracting rather than discarding: on a 429 it names the counter
    that tripped ("Minutely API request limit exceeded", "Daily API request
    limit exceeded"), which is the difference between retrying in a moment and
    knowing the egress IP is spent for the day.
    """
    try:
        payload = _json(resp)
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("reason", "")).strip()


def _retry_after_seconds(resp: httpx.Response) -> float | None:
    """``Retry-After`` in seconds, or None when absent or not a delay.

    Only the delta-seconds form is honoured. The HTTP-date form is legal but
    Open-Meteo does not use it, and parsing it would mean trusting our clock
    against theirs to decide how long to sleep.
    """
    raw = (resp.headers.get("Retry-After") or "").strip()
    if not raw:
        return None
    try:
        seconds = float(raw)
    except ValueError:
        return None
    return seconds if seconds >= 0 else None


# Which counter tripped, read off Open-Meteo's own wording: "Minutely API
# request limit exceeded. Please try again in one minute.", "Hourly ... in the
# next hour.", "Daily ... tomorrow." (RateLimitError.reason in
# open-meteo/open-meteo, Sources/App/Helper/Vapor/RateLimiter.swift). A 429
# that names none of them ("Too many concurrent requests") is momentary.
_LIMIT_WINDOWS: tuple[tuple[str, RateLimitWindow], ...] = (
    ("minutely", "minute"),
    ("hourly", "hour"),
    ("daily", "day"),
)
_WINDOW_PERIOD_S: dict[RateLimitWindow, int] = {"minute": 60, "hour": 3600, "day": 86400}

# The same limiter clears its counters from a sweep that runs once a minute,
# on a fixed clock rather than a rolling window: the minutely counters on
# every sweep, the hourly ones on the first sweep of each hour, the daily ones
# on the first sweep of each UTC day. So a counter outlives its boundary by up
# to one sweep, and "tomorrow" at 21:00 UTC means 00:01 UTC, not 21:00.
RATE_LIMIT_SWEEP_S = 60


def limit_window(reason: str) -> RateLimitWindow | None:
    """The counter a 429 reason names, or None when it names none."""
    lowered = reason.lower()
    for needle, window in _LIMIT_WINDOWS:
        if needle in lowered:
            return window
    return None


def seconds_until_reset(window: RateLimitWindow, now: datetime | None = None) -> float:
    """Seconds until Open-Meteo clears the counter ``window`` names.

    Includes the sweep margin, so the number never runs out before the
    counter does: told to wait three hours, the reader must not come back to
    the same refusal. Open-Meteo sends no ``Retry-After``, so this is the only
    wait a client ever gets for a spent hourly or daily quota.
    """
    if window == "minute":
        # Cleared on every sweep, wherever the clock stands.
        return float(RATE_LIMIT_SWEEP_S)
    period = _WINDOW_PERIOD_S[window]
    elapsed = (now or datetime.now(UTC)).timestamp() % period
    return period - elapsed + RATE_LIMIT_SWEEP_S


def _raise_for_status_with_horizon(
    resp: httpx.Response, model: str, requested_time: datetime
) -> None:
    """Defense-in-depth: if Open-Meteo rejects the date range with a 400,
    translate to ``ForecastHorizonError`` so the auto-fallback chain reacts
    instead of surfacing a raw ``HTTPStatusError`` (which would 500 the API).
    Other 400s (malformed params, etc.) keep their native exception so real
    bugs stay visible.

    Two recognised 400 patterns:
      - ``"... out of allowed range ..."`` on start_date/end_date → horizon
        error (model's forecast horizon doesn't cover the requested time).
      - ``"No data is available for this location"`` → the point is outside
        the model's geographic coverage (typical: AROME France queried in
        the North Sea, ICON-D2 outside DE/CH/AT). Caller wants this to look
        like a non-fatal "empty series" so the per-segment fallback chain
        in ``estimate_passage`` can advance to the next model. We signal it
        by raising a sentinel; the caller converts to empty
        ``WindSeries(points=())``.

    A 429 becomes ``UpstreamRateLimitError``. Without this it reached callers
    as a raw ``HTTPStatusError`` carrying the full upstream URL: a 500 on the
    REST route and, over MCP, an unactionable wall of query string that told
    the model nothing about whether to wait or give up. The error carries the
    counter that tripped and the wait until it clears, derived from the
    counter's clock when no ``Retry-After`` says otherwise.
    """
    if resp.status_code == 429:
        reason = _error_reason(resp)
        window = limit_window(reason)
        retry_after = _retry_after_seconds(resp)
        if retry_after is None and window is not None:
            retry_after = seconds_until_reset(window)
        raise UpstreamRateLimitError(reason, retry_after, window)
    if resp.status_code == 400:
        try:
            payload = _json(resp)
        except ValueError:
            payload = {}
        reason = str(payload.get("reason", ""))
        if "out of allowed range" in reason and ("start_date" in reason or "end_date" in reason):
            raise ForecastHorizonError(model, requested_time)
        if "no data is available" in reason.lower():
            # Sentinel: caller catches this and returns an empty series so
            # null-data fallback kicks in.
            raise _OffCoverageError(model, str(payload.get("reason", "")))
    resp.raise_for_status()


class _OffCoverageError(RuntimeError):
    """Internal sentinel — Open-Meteo replied 400 with "No data is available
    for this location". Lets the wind/sea fetchers return an empty series
    instead of bubbling a raw HTTPStatusError, which lets the per-segment
    fallback chain advance.
    """

    def __init__(self, model: str, reason: str) -> None:
        self.model = model
        self.reason = reason
        super().__init__(f"open-meteo off-coverage for {model!r}: {reason}")


def _bundle_for(
    bundle: ForecastBundle, lat: float, lon: float, start: datetime, end: datetime
) -> ForecastBundle:
    """Return a view of ``bundle`` restricted to [start, end]."""
    sliced_winds = {
        model: WindSeries(
            model=series.model,
            points=tuple(p for p in series.points if start <= p.time <= end),
        )
        for model, series in bundle.wind_by_model.items()
    }
    sliced_sea = SeaSeries(points=tuple(p for p in bundle.sea.points if start <= p.time <= end))
    # The point of who asks: the cell was filled by somebody else a mile away.
    return replace(
        bundle,
        lat=lat,
        lon=lon,
        start=start,
        end=end,
        wind_by_model=sliced_winds,
        sea=sliced_sea,
    )


_BARE_NAN = re.compile(r"(?<=[:\[,])\s*nan(?=\s*[,\]}])")


def _json(resp: httpx.Response) -> Any:
    """``resp.json()`` that survives Open-Meteo's bare ``nan``.

    A multi-coordinate request for a regional model returns, for a point
    outside that model's domain, an element whose ``latitude`` and
    ``longitude`` are the bare token ``nan``, which no JSON parser accepts:
    the whole passage failed south of AROME's domain (Gibraltar, Lisbon,
    Messina) with a decode error read as an invalid request. The token
    becomes ``null``; such an element then parses to an empty series and the
    per-segment fallback chain moves on to the next model, as for a proper
    off-coverage answer.
    """
    try:
        return resp.json()
    except ValueError:
        return json.loads(_BARE_NAN.sub("null", resp.text))


def _as_coord_list(data: Any, n: int) -> list[dict[str, Any]]:
    """Normalize an Open-Meteo response to a list of ``n`` per-coordinate objects.

    Multi-coordinate requests return a JSON array (one object per input
    coordinate, order preserved); a single coordinate may come back as a bare
    object. Short arrays are padded with empty dicts so callers can index by
    position without bounds checks (a missing element parses to an empty series).
    """
    elems = data if isinstance(data, list) else [data]
    if len(elems) < n:
        elems = list(elems) + [{}] * (n - len(elems))
    return elems[:n]


def _parse_wind(data: dict[str, Any], model: str, start: datetime, end: datetime) -> WindSeries:
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    speeds = hourly.get("wind_speed_10m") or []
    dirs = hourly.get("wind_direction_10m") or []
    gusts = hourly.get("wind_gusts_10m") or []
    points: list[WindPoint] = []
    for t, s, d, g in zip(times, speeds, dirs, gusts, strict=True):
        ts = _parse_iso_utc(t)
        if not (start <= ts <= end):
            continue
        if s is None or d is None:
            continue
        points.append(
            WindPoint(
                time=ts,
                speed_kn=float(s),
                direction_deg=float(d),
                gust_kn=_opt_float(g),
            )
        )
    return WindSeries(model=model, points=tuple(points))


def _parse_sea(data: dict[str, Any], start: datetime, end: datetime) -> SeaSeries:
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    h = hourly.get("wave_height") or []
    p = hourly.get("wave_period") or []
    d = hourly.get("wave_direction") or []
    wwh = hourly.get("wind_wave_height") or []
    swh = hourly.get("swell_wave_height") or []
    cur_v = hourly.get("ocean_current_velocity") or []
    cur_d = hourly.get("ocean_current_direction") or []
    tide = hourly.get("sea_level_height_msl") or []
    n = len(times)
    cur_v = list(cur_v) + [None] * (n - len(cur_v))
    cur_d = list(cur_d) + [None] * (n - len(cur_d))
    tide = list(tide) + [None] * (n - len(tide))
    points: list[SeaPoint] = []
    for t, h_, p_, d_, wwh_, swh_, cv_, cd_, tide_ in zip(
        times, h, p, d, wwh, swh, cur_v, cur_d, tide, strict=True
    ):
        ts = _parse_iso_utc(t)
        if not (start <= ts <= end):
            continue
        cv_kn = None if cv_ is None else float(cv_) * _KMH_TO_KN
        # Tag SMOC currents with provenance so downstream code (router,
        # SegmentReport) can distinguish them from MARC PREVIMER overrides.
        smoc_source = GLOBAL_CURRENT_SOURCE if cv_kn is not None or tide_ is not None else None
        points.append(
            SeaPoint(
                time=ts,
                wave_height_m=_opt_float(h_),
                wave_period_s=_opt_float(p_),
                wave_direction_deg=_opt_float(d_),
                wind_wave_height_m=_opt_float(wwh_),
                swell_wave_height_m=_opt_float(swh_),
                current_speed_kn=cv_kn,
                current_direction_to_deg=_opt_float(cd_),
                tide_height_m=_opt_float(tide_),
                current_source=smoc_source,
            )
        )
    return SeaSeries(points=tuple(points))


def _parse_iso_utc(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


def _opt_float(v: Any) -> float | None:
    if v is None:
        return None
    return float(v)
