# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""How a route computes: in the process's gate, for as long as somebody waits.

The handler reads the request on the event loop and hands the rest here, the
writing of the JSON included: a comparison of departures is megabytes of it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from openwind_data.compute import ServerBusyError
from starlette.requests import Request
from starlette.responses import Response

from openwind_api.errors import error

_logger = logging.getLogger(__name__)

# What nginx logs for a caller that closed before its answer. Nobody reads it.
CLIENT_CLOSED = 499


async def offload(
    request: Request, work: Callable[[], Awaitable[Response] | Response], *, sweep: bool = False
) -> Response:
    """The response ``work()`` builds, computed off the event loop.

    Too many calculations waiting: 429 ``rate_limited`` with ``retry_after``,
    as our own limiter answers. A caller gone: the calculation is stopped.
    """
    computing = asyncio.ensure_future(request.app.state.services.compute.run(work, sweep=sweep))
    gone = asyncio.ensure_future(_disconnected(request))
    try:
        await asyncio.wait((computing, gone), return_when=asyncio.FIRST_COMPLETED)
        if not computing.done():
            return Response(status_code=CLIENT_CLOSED)
        return await computing
    except ServerBusyError as exc:
        _logger.warning("calculation refused: too many waiting")
        response = error(str(exc), "rate_limited", status=429, retry_after=exc.retry_after_s)
        response.headers["Retry-After"] = str(exc.retry_after_s)
        return response
    finally:
        computing.cancel()
        gone.cancel()


async def _disconnected(request: Request) -> None:
    while (await request.receive())["type"] != "http.disconnect":
        pass
