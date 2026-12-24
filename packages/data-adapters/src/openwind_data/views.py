# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""JSON-ready views of a passage, shared by the REST shell and the MCP shell.

Both shells answer the same question and both used to answer it with their own
serialiser: ``_to_json`` and an inline window loop in ``hf-space/app.py``,
``_passage_to_dict`` and ``_build_window_dict`` in ``mcp-core/server.py``. The
two had already drifted in small ways, which is what the 2026-09 audit filed
as M3, and drift here is invisible: nothing fails, the web app and the LLM
simply stop describing the same sailing.

The functions below are pure and produce plain dicts. **Key order is part of
the contract** and reproduced deliberately: the sweep table renders
``windows[]`` in the order it arrives, and the goldens in
``hf-space/tests/goldens`` and ``mcp-core/tests/goldens`` compare bytes.

Each shell keeps the fields only it has, and adds them *after* the shared ones
so the recorded order survives:

- REST adds ``forecast_updated_at`` to every envelope, ``passage`` and
  ``complexity_full`` to every sweep window, ``eta`` on the by-ETA route, and
  ``daylight_view`` to every passage and every window;
- MCP adds ``openwind_url`` and ``disclaimer``.

Nothing here knows about HTTP, about MCP, or about the clock.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from openwind_data.routing.notices import Notice, notice
from openwind_data.routing.passage import (
    PassageReport,
    build_conditions_summary,
    resolve_sweep_interval,
)
from openwind_data.sun import night_arrival, night_departure, sun_times

# How far a window's arrival may sit from a requested ``target_eta`` and still
# be kept. Two hours is generous on purpose: the caller is picking a departure
# slot, not catching a train, and a tighter filter on a single-pass timing
# estimate would advertise a precision the engine does not have.
TARGET_ETA_TOLERANCE = timedelta(hours=2)


def to_json(obj: Any) -> Any:
    """Recursively convert dataclasses and datetimes to JSON-serializable types.

    Preferred over ``dataclasses.asdict`` (which the MCP shell used) because it
    also resolves datetimes wherever they appear, rather than requiring the
    caller to know which fields hold one. Field order is declaration order in
    both cases, so the two produce the same document.
    """
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_json(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, (tuple, list)):
        return [to_json(v) for v in obj]
    return obj


def route_points_view(points: Any, added: Any = ()) -> list[dict[str, Any]]:
    """The route a plan was computed on, one ``{lat, lon}`` per waypoint.

    A waypoint the server added when it repaired the route over land
    carries ``"by_server": true``. The MCP shell's ``waypoints`` and the REST
    shell's ``repaired_route.waypoints`` are this list, so the connector and
    the web app draw the same points.
    """
    added_set = set(added)
    return [
        {"lat": p.lat, "lon": p.lon} | ({"by_server": True} if i in added_set else {})
        for i, p in enumerate(points)
    ]


def repaired_route_view(points: Any, added: Any, notices: Any) -> dict[str, Any]:
    """What the REST shell answers with when the server repaired the route.

    ``waypoints`` the route planned (see ``route_points_view``), ``changes``
    what changed as coded notices, one for one with the MCP shell's
    ``route_changes`` sentences.
    """
    return {
        "waypoints": route_points_view(points, added),
        "changes": [to_json(n) for n in notices],
    }


def passage_view(report: Any) -> dict[str, Any]:
    """The full per-segment timing report: distances, times, wind, sea, motor."""
    view = to_json(report)
    view.pop("outdated_since", None)
    return view


def complexity_view(score: Any) -> dict[str, Any]:
    """The full 1-5 score: wind and sea breakdown, rationale, warnings."""
    return to_json(score)


def passage_envelope(report: Any, score: Any) -> dict[str, Any]:
    """A single passage and its score, the two keys both shells start from."""
    return {
        "passage": passage_view(report),
        "complexity": complexity_view(score),
    }


def daylight_view(report: Any, tz: tzinfo) -> dict[str, Any]:
    """The sun at both ends of a passage, and which end is at night.

    ``sun`` gives sunrise and sunset at the departure point on the day of the
    departure and at the arrival point on the day of the arrival, ``null``
    for an end where the sun does not rise or does not set that day (then
    ``night`` tells the polar night from the midnight sun). ``tz`` is the zone
    whose calendar those days are read in and the times are written in: the
    caller's, since a sweep's report carries its times in UTC.

    Not part of ``window_view`` nor of ``passage_envelope``: both go as they
    are to an assistant, who pays for every key. A shell adds it if it wants.
    """
    start, end = report.segments[0].start, report.segments[-1].end
    departure, arrival = report.departure_time.astimezone(tz), report.arrival_time.astimezone(tz)
    return {
        "sun": {
            "departure": to_json(sun_times(start.lat, start.lon, departure.date(), tz)),
            "arrival": to_json(sun_times(end.lat, end.lon, arrival.date(), tz)),
        },
        "night": {
            "departure": night_departure(start.lat, start.lon, departure),
            "arrival": night_arrival(end.lat, end.lon, arrival),
        },
    }


def window_view(report: Any, score: Any) -> dict[str, Any]:
    """One row of a sweep: enough to render a comparison table, no more.

    The caller appends what only it can build. The compact ``complexity``
    summary here is deliberately not ``complexity_view``: a sweep of 336
    windows carrying a full score each is megabytes, and the table renders
    four fields.
    """
    return {
        "departure": report.departure_time.isoformat(),
        "arrival": report.arrival_time.isoformat(),
        "duration_h": round(report.duration_h, 2),
        "distance_nm": round(report.distance_nm, 1),
        "complexity": {
            "level": score.level,
            "label": score.label,
            "tws_max_kn": round(score.tws_max_kn, 1),
            "rationale": score.rationale,
        },
        "conditions_summary": build_conditions_summary(report),
        "warnings": list(report.warnings) + [w.message for w in score.warnings],
        "notices": [to_json(n) for n in report.notices]
        + [{"code": w.code, "params": w.params, "message": w.message} for w in score.warnings],
    }


def sweep_view(
    *,
    earliest: datetime,
    latest: datetime,
    interval_hours: int,
    windows: list[dict[str, Any]],
    meta_notices: list[Notice],
) -> dict[str, Any]:
    """The compare-windows envelope.

    ``window_count`` counts what is actually returned, so it reflects the
    ``target_eta`` filter: call this after filtering, never before.

    ``meta_warnings`` is the sentences of ``meta_notices``, kept as the list
    of strings every client has read since the sweep exists.
    """
    return {
        "mode": "multi_window",
        "sweep": {
            "earliest": earliest.isoformat(),
            "latest": latest.isoformat(),
            "interval_hours": interval_hours,
            "window_count": len(windows),
        },
        "windows": windows,
        "meta_warnings": [n.message for n in meta_notices],
        "meta_notices": [to_json(n) for n in meta_notices],
    }


def widened_interval_warning(
    effective_interval_h: int, requested_interval_h: int, n_segments: int
) -> Notice:
    """Say that the sweep ran coarser than asked, and why.

    The engine widens the spacing rather than refusing when windows times
    segments would blow the simulation budget. Silently returning half the
    windows would read as a forecast that ran out.
    """
    return notice(
        "sweep.widened_interval",
        effective_h=effective_interval_h,
        requested_h=requested_interval_h,
        segments=n_segments,
    )


def skipped_windows_warning(skipped_count: int, kept_count: int) -> Notice:
    """Say that some windows fell past the forecast horizon."""
    return notice("sweep.skipped_windows", skipped=skipped_count, kept=kept_count)


def sweep_outcome(
    reports: Sequence[PassageReport],
    earliest: datetime,
    latest: datetime,
    requested_interval_h: int,
) -> tuple[int, list[Notice]]:
    """The interval a sweep really ran at, and what to say of it.

    Counted on the reports, before any ``target_eta`` filter: a departure left
    out for its arrival was computed, it is not a skipped one. And counted
    against the interval the engine used, not the one asked for: against the
    request, the departures never meant to be run would read as lost to a short
    forecast.
    """
    span_h = (latest.astimezone(UTC) - earliest.astimezone(UTC)).total_seconds() / 3600
    interval_h, expected = requested_interval_h, int(span_h / requested_interval_h) + 1
    notices: list[Notice] = []
    if reports:
        n_segments = len(reports[0].segments)
        interval_h, expected = resolve_sweep_interval(span_h, requested_interval_h, n_segments)
        if interval_h != requested_interval_h:
            notices.append(widened_interval_warning(interval_h, requested_interval_h, n_segments))
    if expected > len(reports):
        notices.append(skipped_windows_warning(expected - len(reports), len(reports)))
    return interval_h, notices


def filter_windows_by_target_eta(
    windows: list[dict[str, Any]], target_eta: datetime, target_eta_label: str
) -> tuple[list[dict[str, Any]], Notice | None]:
    """Keep the windows arriving within tolerance of ``target_eta``.

    Returns the windows to serve and a warning to append, or ``None``. When
    nothing matches the whole set comes back rather than an empty answer: the
    caller asked to be home by a given hour and the useful reply is "not on
    this forecast, here is what there is", not silence.

    ``target_eta_label`` is echoed verbatim into that warning, so the user
    reads back the string they sent rather than a normalised rewrite of it.

    Raises:
        ValueError: when ``target_eta`` carries no offset. ``astimezone``
            would otherwise read a naive value in the *server's* local time,
            so the same request would filter differently depending on the
            container's clock, silently and only by a few hours. Every other
            timestamp on this request is already refused when naive
            (``departure``, ``latest_departure``, ``target_arrival``); this
            one used to slip through, which the 2026-09 audit filed as Mo5.
            The guard lives here rather than in each shell so a third one
            cannot reintroduce it.
    """
    if target_eta.tzinfo is None:
        raise ValueError("target_eta must be timezone-aware")
    target_utc = target_eta.astimezone(UTC)
    tolerance_s = TARGET_ETA_TOLERANCE.total_seconds()
    filtered = [
        w
        for w in windows
        if abs((datetime.fromisoformat(w["arrival"]) - target_utc).total_seconds()) <= tolerance_s
    ]
    if not filtered:
        return windows, notice(
            "sweep.no_window_near_eta", target_eta=target_eta_label, count=len(windows)
        )
    return filtered, None
