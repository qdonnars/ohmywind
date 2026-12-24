# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The dates a tool is given: read once, bounded once, refused in words a model can act on.

Pure: the caller says what time it is.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from openwind_data.adapters.openmeteo import AUTO_REACH_HOURS
from openwind_data.routing.passage import check_departure_span

# How far the longest model of the automatic chain reaches.
FORECAST_REACH = timedelta(hours=max(AUTO_REACH_HOURS.values()))
# Room on both sides of the forecast. "Today" starts up to a day before now,
# and an assistant may write it in UTC for a user half a day away from it.
OFFSET_MARGIN = timedelta(hours=36)


def read_instant(value: str, field: str) -> datetime:
    """``value`` as an instant, or a ``ValueError`` naming ``field`` and the format."""
    expected = 'with the user\'s UTC offset, like "2026-05-01T08:00:00+02:00"'
    try:
        instant = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"{field} is not a date we can read: {value!r}. Send an ISO-8601 datetime {expected}"
        ) from None
    if instant.tzinfo is None:
        raise ValueError(f"{field} must be timezone-aware: send it {expected}, got {value!r}")
    return instant


def read_window(start: str, end: str) -> tuple[datetime, datetime]:
    """The two ends of a window, in order."""
    first, last = read_instant(start, "start"), read_instant(end, "end")
    if last <= first:
        raise ValueError(f"end must be after start, got {start} to {end}")
    return first, last


def check_forecast_window(start: datetime, end: datetime, now: datetime) -> None:
    """Refuse a window the weather models do not cover, before a request is spent on it."""
    today = f"{now.astimezone(start.tzinfo):%Y-%m-%d}"
    if start < now - OFFSET_MARGIN:
        raise ValueError(
            f"start is in the past: a forecast begins today, {today}. Send a start from today on"
        )
    reach = now + FORECAST_REACH
    for field, at in (("start", start), ("end", end)):
        if at > reach + OFFSET_MARGIN:
            raise ValueError(
                f"{field} is too far: no forecast reaches past "
                f"{reach.astimezone(at.tzinfo):%Y-%m-%d}, {FORECAST_REACH.days} days from today, "
                f"{today}. Bring it back within that, and answer a question about typical "
                "seasonal weather without this tool"
            )


def read_departures(
    departure: str, latest_departure: str | None
) -> tuple[datetime, datetime | None]:
    """The earliest departure and the latest one, in order and within one comparison."""
    first = read_instant(departure, "departure")
    if latest_departure is None:
        return first, None
    latest = read_instant(latest_departure, "latest_departure")
    if latest < first:
        raise ValueError(
            f"latest_departure must not be before departure, got {departure} to {latest_departure}"
        )
    check_departure_span(first, latest)
    return first, latest


def check_target_eta(target_eta: str, departure: datetime) -> None:
    """Refuse an arrival no departure can make, rather than after computing them all."""
    if read_instant(target_eta, "target_eta") <= departure:
        raise ValueError(
            f"target_eta is before the first departure: {target_eta} for a departure from "
            f"{departure.isoformat()}. Correct one of the two"
        )
