# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``POST /api/v1/currents/reports``: what a sailor saw, next to what we said.

Safe to repeat: the number the client drew is the key. The same report under
the same number is a success (200, against 201 the first time); another report
under a number already taken is a conflict, and the client draws again.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse

from openwind_api.errors import RequestError, error
from openwind_api.reports import parse_report
from openwind_api.security import DailyCap
from openwind_api.services import Services

PATH = "/api/v1/currents/reports"


async def api_current_report(request: Request) -> JSONResponse:
    services: Services = request.app.state.services
    desk = services.reports
    if desk is None:
        return error("this server keeps no reports", "reports_unavailable", status=503)
    try:
        number, report = parse_report(await request.body())
    except RequestError as exc:
        return exc.response()

    cap: DailyCap = request.app.state.report_cap
    retry_after = cap.check(request.scope)
    if retry_after is not None:
        return JSONResponse(
            {
                "error": "too many reports today",
                "code": "rate_limited",
                "retry_after": retry_after,
            },
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    outcome = await desk.submit(number, report)
    if outcome == "number_taken":
        return error("this number is already taken", "report_number_taken", status=409)
    if outcome == "failed":
        return error("the report could not be stored", "report_not_stored", status=503)
    return JSONResponse({"number": number}, status_code=201 if outcome == "stored" else 200)
