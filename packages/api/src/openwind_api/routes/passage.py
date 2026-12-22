# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The two passage routes: pin a departure, or pin an arrival.

Both are thin by design. Reading the request is ``parsing``, turning a report
into JSON is ``openwind_data.views`` (shared with the MCP shell), turning a
failure into a body is ``errors``. What is left here is the sequencing, which
is the only part that differs between the two.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from openwind_data.adapters.base import MarineDataAdapter
from openwind_data.currents.router import with_streams
from openwind_data.currents.tide_curve import tide_ends, tide_fields
from openwind_data.routing.complexity import score_complexity
from openwind_data.routing.notices import Notice
from openwind_data.routing.passage import (
    PassageReport,
    estimate_passage,
    estimate_passage_for_arrival,
    estimate_passage_windows,
    resolve_sweep_interval,
)
from openwind_data.views import (
    complexity_view,
    daylight_view,
    filter_windows_by_target_eta,
    passage_envelope,
    passage_view,
    repaired_route_view,
    skipped_windows_warning,
    sweep_view,
    widened_interval_warning,
    window_view,
)
from starlette.requests import Request
from starlette.responses import JSONResponse

from openwind_api.errors import RequestError, engine_error_response
from openwind_api.parsing import (
    PassageRequest,
    parse_optional_timestamp,
    parse_passage_request,
    parse_sweep_interval,
    parse_timestamp,
)


async def _json_body(request: Request) -> Any:
    try:
        return await request.json()
    except Exception as exc:
        raise RequestError("invalid JSON body", "invalid_json") from exc


def _adapter(request: Request, parsed: PassageRequest) -> MarineDataAdapter:
    """Where the weather for this request comes from.

    Two doors, and the request picks which one. A ``forecast_cache`` in the
    body means the browser already sampled the corridor from its own IP, and
    reading it back costs no upstream call at all. Without one, the passage is
    planned live, and it goes through the process-wide adapter: the same
    connection pool, the same 30 min cache, and the same SHOM > MARC > SMOC
    cascade the MCP tools use. Until PR 2.3 this branch let the engine build
    itself a bare ``OpenMeteoAdapter`` instead, so a live REST plan through
    the Raz de Sein read its currents off an 8 km global model while the
    identical plan asked over MCP read them off the SHOM atlas (audit M2).

    The atlases follow the boat along the route through both doors: the
    browser samples a corridor every few miles, and a race is one mile wide.
    """
    marine = request.app.state.services.marine
    return marine if parsed.adapter is None else with_streams(parsed.adapter, marine)


def _note_forecast_cache(request: Request, parsed: PassageRequest) -> None:
    """Record which of those two doors this one came through, for the log.

    From outside they are the same POST to the same path, and the ratio
    between them is what says whether the web app's client-side sampling is
    working in the field: one costs us CPU only, the other fans out to
    Open-Meteo.
    """
    request.scope.setdefault("state", {})["forecast_cache"] = parsed.adapter is not None


def _tides(
    request: Request, parsed: PassageRequest, reports: list[PassageReport]
) -> list[dict[str, Any]]:
    """``departure_tide`` and ``arrival_tide`` of each report, in order.

    The same reading as the MCP server's, off the process-wide atlases: a
    ``forecast_cache`` carries the weather of the corridor, never a tide at
    its two ends. An end without a height says why (``{"unknown": reason}``)
    rather than go missing. No weather request.
    """
    if not reports:
        return []
    marine = request.app.state.services.marine
    curves = tide_ends(
        marine,
        parsed.waypoints,
        min(r.departure_time for r in reports),
        max(r.arrival_time for r in reports),
    )
    return [
        tide_fields(
            marine,
            curves,
            r.departure_time,
            r.arrival_time,
            r.departure_time.tzinfo,
            with_unknown=True,
        )
        for r in reports
    ]


async def _repair(
    request: Request, parsed: PassageRequest
) -> tuple[PassageRequest, dict[str, Any]]:
    """The request to plan, and the ``repaired_route`` key when the server repaired the route.

    The same repair as the MCP server's ``plan_passage``, through the same
    process-wide ``RepairPool`` (one worker, its cache and its load guards):
    a departure or an arrival ashore near the sea is moved to open water,
    a leg over land is retraced at sea, where a shoreline grid holds the
    whole route. Everywhere else, and when the repair is refused (a waypoint
    between the ends ashore, an end far inland, no passage at sea), turned
    off (``repair_route: false``, ``OPENWIND_ROUTE_REPAIR=off``) or shed by
    the pool under load, the route is planned as drawn, as it always was.

    A repaired route is planned live, off the process-wide adapter: the
    ``forecast_cache`` the caller sampled follows the route it drew, not
    this one.

    The web app does not come through here: it repairs the route in the
    browser, on the land tiles this server hands it (``routes.land_tiles``),
    and always sends ``repair_route: false``. This is for a REST caller
    that draws a route and has no repair of its own, and for the web app's
    builds from before it had one.
    """
    pool = getattr(request.app.state.services, "repair", None)
    if pool is None or not parsed.repair:
        return parsed, {}
    rep = await pool.repair(parsed.waypoints)
    if rep is None or rep.refusal or not rep.changes:
        return parsed, {}
    repaired = replace(
        parsed,
        waypoints=rep.points,
        adapter=None,
        model_chain=parsed.requested_model_chain,
    )
    return repaired, {"repaired_route": repaired_route_view(rep.points, rep.added, rep.notices)}


async def api_passage(request: Request) -> JSONResponse:
    """Plan a passage from a departure time, or sweep a range of them.

    Sweep mode is triggered by ``latest_departure``: the same route, the same
    boat, every departure in the range, so a caller can compare windows
    without asking N times.
    """
    try:
        body = await _json_body(request)
        departure, parsed = parse_passage_request(body, timestamp_field="departure")
        parsed, repaired = await _repair(request, parsed)
        adapter = _adapter(request, parsed)
        _note_forecast_cache(request, parsed)
        latest_raw = body.get("latest_departure")
        if latest_raw is not None:
            return await _sweep(request, body, departure, parsed, latest_raw, adapter, repaired)
        return await _single(request, departure, parsed, adapter, repaired)
    except RequestError as exc:
        return exc.response()


async def api_passage_by_eta(request: Request) -> JSONResponse:
    """ETA-driven passage planner: caller pins arrival, solver finds departure.

    Body matches ``api_passage`` minus ``departure`` and plus
    ``target_arrival`` (ISO-8601, timezone-aware).

    Response shape mirrors ``api_passage`` single mode and adds an ``eta``
    block: ``{target_arrival}``.
    """
    try:
        body = await _json_body(request)
        target_arrival, parsed = parse_passage_request(body, timestamp_field="target_arrival")
        parsed, repaired = await _repair(request, parsed)
        adapter = _adapter(request, parsed)
        _note_forecast_cache(request, parsed)
    except RequestError as exc:
        return exc.response()

    try:
        plan = await estimate_passage_for_arrival(
            parsed.waypoints,
            target_arrival,
            parsed.archetype,
            efficiency=parsed.efficiency,
            model="auto",
            polar_override=parsed.polar_override,
            model_chain=parsed.model_chain,
            adapter=adapter,
        )
    except Exception as exc:
        response = engine_error_response(exc)
        if response is None:
            raise
        return response

    complexity = score_complexity(plan.report)
    return JSONResponse(
        passage_envelope(plan.report, complexity)
        | daylight_view(plan.report, target_arrival.tzinfo or UTC)
        | {
            "eta": {"target_arrival": plan.target_arrival.isoformat()},
            "forecast_updated_at": datetime.now(UTC).isoformat(),
        }
        | _tides(request, parsed, [plan.report])[0]
        | repaired
    )


async def _single(
    request: Request,
    departure: datetime,
    parsed: PassageRequest,
    adapter: MarineDataAdapter,
    repaired: dict[str, Any],
) -> JSONResponse:
    try:
        passage = await estimate_passage(
            parsed.waypoints,
            departure,
            parsed.archetype,
            efficiency=parsed.efficiency,
            model="auto",
            polar_override=parsed.polar_override,
            model_chain=parsed.model_chain,
            adapter=adapter,
        )
    except Exception as exc:
        response = engine_error_response(exc)
        if response is None:
            raise
        return response

    complexity = score_complexity(passage)
    return JSONResponse(
        passage_envelope(passage, complexity)
        | daylight_view(passage, departure.tzinfo or UTC)
        | {"forecast_updated_at": datetime.now(UTC).isoformat()}
        | _tides(request, parsed, [passage])[0]
        | repaired
    )


async def _sweep(
    request: Request,
    body: Any,
    departure: datetime,
    parsed: PassageRequest,
    latest_raw: Any,
    adapter: MarineDataAdapter,
    repaired: dict[str, Any],
) -> JSONResponse:
    latest_departure = parse_timestamp(latest_raw, "latest_departure")
    sweep_interval = parse_sweep_interval(body.get("sweep_interval_hours"))
    target_eta_raw = body.get("target_eta")
    target_eta_dt = parse_optional_timestamp(target_eta_raw, "target_eta", require_aware=True)

    try:
        reports = await estimate_passage_windows(
            parsed.waypoints,
            departure,
            latest_departure,
            parsed.archetype,
            sweep_interval_hours=sweep_interval,
            efficiency=parsed.efficiency,
            model="auto",
            polar_override=parsed.polar_override,
            model_chain=parsed.model_chain,
            adapter=adapter,
        )
    except Exception as exc:
        response = engine_error_response(exc)
        if response is None:
            raise
        return response

    # Sweep is partial-tolerant: estimate_passage_windows skips windows that
    # hit ForecastHorizonError. Compute the expected count to surface a
    # meta-warning if some were dropped.
    #
    # Count against the interval the engine actually used, not the one
    # requested: it widens the spacing when windows x segments would blow the
    # simulation budget, and counting against the request would report the
    # windows we never intended to run as lost to a short forecast horizon.
    span_hours = (latest_departure - departure).total_seconds() / 3600
    effective_interval, expected_windows = (
        resolve_sweep_interval(span_hours, sweep_interval, len(reports[0].segments))
        if reports
        else (sweep_interval, int(span_hours / sweep_interval) + 1)
    )
    skipped_count = max(0, expected_windows - len(reports))

    windows: list[dict[str, Any]] = []
    for report, tides in zip(reports, _tides(request, parsed, reports), strict=True):
        score = score_complexity(report)
        window = window_view(report, score)
        # The full passage + complexity per window, so a frontend drill-down
        # ("click a row -> see detail") needs zero re-fetch. Appended after
        # the shared fields: the order is the contract.
        window["passage"] = passage_view(report)
        window["complexity_full"] = complexity_view(score)
        window.update(tides)
        window |= daylight_view(report, departure.tzinfo or UTC)
        windows.append(window)

    meta_notices: list[Notice] = []
    if effective_interval != sweep_interval:
        meta_notices.append(
            widened_interval_warning(effective_interval, sweep_interval, len(reports[0].segments))
        )
    if skipped_count > 0:
        meta_notices.append(skipped_windows_warning(skipped_count, len(windows)))
    if target_eta_dt is not None:
        windows, unmatched = filter_windows_by_target_eta(windows, target_eta_dt, target_eta_raw)
        if unmatched is not None:
            meta_notices.append(unmatched)

    return JSONResponse(
        sweep_view(
            earliest=departure,
            latest=latest_departure,
            interval_hours=effective_interval,
            windows=windows,
            meta_notices=meta_notices,
        )
        | {"forecast_updated_at": datetime.now(UTC).isoformat()}
        | repaired
    )
