# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""One place that turns a failure into a response.

Before this module the same six ``except`` clauses appeared three times in the
REST entry point, and the web client told the user what went wrong by matching
regular expressions against English sentences written for a different audience
(``"forecast horizon exceeded for model ..."``). Any rewording of an engine
message silently broke a French error screen.

So every body now carries a stable ``code`` **in addition to** ``error``
(GO 3). ``error`` is unchanged, byte for byte, for every existing case: it is
still what an operator reads in a log and what an older client displays. Codes
are the contract for anything that branches.

The codes:

===========================  ======  ===========================================
code                         status  meaning
===========================  ======  ===========================================
``invalid_json``             422     the body did not parse
``missing_fields``           422     a required field was absent
``invalid_datetime``         422     a timestamp did not parse
``naive_datetime``           422     a timestamp parsed but carries no offset
``invalid_waypoints``        422     the route did not parse
``too_few_waypoints``        422     fewer than 2 points
``too_many_waypoints``       422     more than ``MAX_WAYPOINTS``
``route_too_long``           422     longer than ``MAX_ROUTE_NM`` along its legs
``too_many_points``          422     more points than one batch call may carry
``batch_too_large``          422     a batch's points x steps exceeds the cap
``waypoint_out_of_range``    422     a coordinate is not on Earth
``unknown_archetype``        422     no such boat
``invalid_efficiency``       422     outside (0, 1]
``invalid_polar``            422     the custom polar is malformed
``invalid_forecast_cache``   422     the browser cache payload is malformed
``invalid_sweep_interval``   422     the sweep step did not parse, or is < 1
``sweep_too_large``          422     the sweep exceeds the window cap
``forecast_horizon``         422     no model reaches that far ahead
``no_model_covered``         422     no model has data over that route
``invalid_query_params``     422     a query parameter is missing or unreadable
``invalid_time_window``      422     start/end pair refused
``too_many_steps``           422     the series would be longer than allowed
``invalid_request``          422     anything else the domain refused
``invalid_body_encoding``    422     the body does not decode as it claims to
``body_too_large``           413     the request body exceeds the ceiling,
                                     before or after decompression
``unsupported_encoding``     415     ``Content-Encoding`` we cannot decode
``rate_limited``             429     our own limiter, or too many calculations
                                     waiting already, with ``retry_after``
``upstream_timeout``         503     Open-Meteo did not answer in time
``upstream_rate_limited``    503     Open-Meteo is refusing us; ``retry_after``
                                     and ``window`` (``minute``, ``hour`` or
                                     ``day``) when its reason named the
                                     counter that tripped
``upstream_budget_exhausted`` 503    we stopped calling Open-Meteo ourselves,
                                     before its free quota would refuse the
                                     shared IP; ``retry_after`` and ``window``
                                     always present
``invalid_report``           422     a current report breaks its schema
``report_number_taken``      409     another report already has that number:
                                     draw a new one
``reports_unavailable``      503     this deployment keeps no reports
``report_not_stored``        503     the store did not take it, send it again
===========================  ======  ===========================================

A caller that does not recognise a code must fall back on the status: the list
grows, and a client pinned to an exhaustive match would break on the next
addition.

The transport-level ones (``body_too_large``, ``unsupported_encoding``,
``invalid_body_encoding``, ``rate_limited``) are raised in ``security.py``,
which builds its own responses: it is deployment hardening and deliberately
knows nothing about the domain (``offload.py`` answers ``rate_limited`` too,
when the calculations queue up). They are listed here because the table is the
contract, and a caller does not care which module answered.
"""

from __future__ import annotations

import math

import httpx
from openwind_data.adapters.base import (
    ForecastHorizonError,
    UpstreamBudgetExhaustedError,
    UpstreamRateLimitError,
)
from openwind_data.routing.passage import NoModelCoveredError
from starlette.responses import JSONResponse

# Codes that a ``ValueError`` earns from the wording the domain raised it with.
# Matching on text is unpleasant exactly once, here, at the boundary, instead
# of in every client that ever displays an error. The alternative is a typed
# exception per rule across the engine, which is the right long-term shape and
# a much larger change than adding a field.
_VALUE_ERROR_CODES: tuple[tuple[str, str], ...] = (
    ("at least 2 waypoints required", "too_few_waypoints"),
    ("too many waypoints", "too_many_waypoints"),
    ("route too long", "route_too_long"),
    ("out of range", "waypoint_out_of_range"),
    ("invalid waypoints", "invalid_waypoints"),
    ("must be timezone-aware", "naive_datetime"),
    ("efficiency must be", "invalid_efficiency"),
    ("sweep would produce", "sweep_too_large"),
    ("departure range too long", "sweep_too_large"),
    ("sweep_interval_hours must be", "invalid_sweep_interval"),
    ("must be <=", "invalid_datetime"),
)

DEFAULT_VALUE_ERROR_CODE = "invalid_request"


class RequestError(Exception):
    """A refusal decided before the engine runs, carrying its own status.

    Lets the parsing layer fail where the problem is, rather than returning a
    sentinel that every caller has to remember to check. Routes turn it into a
    response with one ``except``.
    """

    def __init__(self, message: str, code: str, *, status: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status

    def response(self) -> JSONResponse:
        return error(self.message, self.code, status=self.status)


def error(message: str, code: str, *, status: int = 422, **extra: object) -> JSONResponse:
    """Build an error body.

    ``error`` first, then ``code``, then anything else: the key order is
    recorded in the goldens, and appending rather than inserting is what let
    ``code`` be added without rewriting the shape of every existing answer.
    """
    return JSONResponse({"error": message, "code": code, **extra}, status_code=status)


def code_for_value_error(exc: ValueError) -> str:
    """Classify a domain refusal by the sentence it was raised with."""
    text = str(exc)
    for needle, code in _VALUE_ERROR_CODES:
        if needle in text:
            return code
    return DEFAULT_VALUE_ERROR_CODE


def engine_error_response(exc: Exception) -> JSONResponse | None:
    """Map an exception raised by the passage engine, or return ``None``.

    ``None`` means "not mine": the caller re-raises and the failure surfaces
    as a 500, which is the correct answer for a bug. Only the failures the
    engine raises deliberately are translated here.

    The order of the branches is the order of the ``except`` clauses it
    replaces, which matters for ``ForecastHorizonError`` and
    ``NoModelCoveredError``: both are ``RuntimeError`` subclasses, neither is
    a ``ValueError``, and putting ``ValueError`` first would still have been
    wrong if they ever changed base class.
    """
    if isinstance(exc, KeyError):
        return error(f"unknown archetype: {exc}", "unknown_archetype")
    if isinstance(exc, ForecastHorizonError):
        return error(str(exc), "forecast_horizon")
    if isinstance(exc, NoModelCoveredError):
        return error(str(exc), "no_model_covered")
    if isinstance(exc, ValueError):
        return error(str(exc), code_for_value_error(exc))
    if isinstance(exc, httpx.TimeoutException):
        return error(
            "upstream weather service did not respond in time",
            "upstream_timeout",
            status=503,
        )
    if isinstance(exc, UpstreamBudgetExhaustedError):
        return upstream_rate_limited_response(exc, code="upstream_budget_exhausted")
    if isinstance(exc, UpstreamRateLimitError):
        return upstream_rate_limited_response(exc)
    return None


def upstream_rate_limited_response(
    exc: UpstreamRateLimitError, *, code: str = "upstream_rate_limited"
) -> JSONResponse:
    """The 503 for a weather API that is refusing us, with the wait spelled out.

    Open-Meteo's free tier counts per IP on fixed clocks and sends no
    ``Retry-After``; the adapter derives the wait from the counter its reason
    named (see ``openmeteo.seconds_until_reset``). ``retry_after`` follows the
    shape of our own limiter's 429 so a client reads one field for both, and
    ``window`` is what lets it say "the daily quota, back in three hours"
    rather than "try again in a few minutes" at 21:00 UTC. Both are absent
    when the refusal named no counter, and the client falls back on its
    vaguer sentence. The header duplicates the body for the same reason the
    limiter's does: a cross-origin fetch cannot always read it.

    Our own budget (``upstream_budget_exhausted``) answers in the same shape
    under its own code: the wait and the window are the same kind of fact,
    and a client that only knows the older code still finds the fields it
    reads.
    """
    extra: dict[str, object] = {}
    if exc.retry_after_s is not None:
        extra["retry_after"] = max(1, math.ceil(exc.retry_after_s))
    if exc.window is not None:
        extra["window"] = exc.window
    response = error(str(exc), code, status=503, **extra)
    if "retry_after" in extra:
        response.headers["Retry-After"] = str(extra["retry_after"])
    return response
