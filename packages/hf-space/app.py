# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""HF Space entry point: the REST API with the MCP server mounted behind it.

Everything this file used to hold now lives in two libraries. The REST surface
is ``openwind_api`` (``create_app``), the MCP tools are ``openwind_mcp_core``
(``build_server``), and neither knows about Hugging Face. What is left here is
what is genuinely specific to this deployment: reading the environment,
allowing the Space's own Host header through the MCP SDK's DNS-rebinding guard,
and running uvicorn with the proxy flags HF's TLS edge requires.

Re-deploying on Fly, Modal or a VPS is a different file of about this size.
Freezing the MCP surface is dropping the ``mcp_app`` argument.

Transport: ``streamable-http`` on port 7860 (HF Spaces default). Clients
connect through ``mcp.ohmywind.fr``.

Trade-off explicitly accepted: HF Docker SDK Spaces do not get the ``MCP``
badge or the one-click connector flow that Gradio ``mcp_server=True`` Spaces
get. Discoverability is via the project website, not via the HF catalog.
Re-evaluate if traffic plateaus.
"""

from __future__ import annotations

import logging
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from openwind_api import Services, Settings, create_app
from openwind_api.security import warn_if_edge_secret_missing
from openwind_mcp_core import build_server
from openwind_mcp_core.skill import skill_zip_bytes

from bucket_reports import report_store_from_env
from fetch_global_parts import CURRENT_LINK, GlobalPartsRefresher

PORT = 7860

# The SDK's streamable-http transport ships DNS-rebinding protection that
# rejects any Host header outside ``localhost`` by default. On HF that
# manifests as 421 "Invalid Host header" with the Space hostname. The Space
# is fronted by HF's TLS proxy which we already authorize via
# ``proxy_headers``, so we extend the allowed-hosts list to include the
# Space hostname (overridable via env for future custom domains / migrations).
DEFAULT_ALLOWED_HOSTS = [
    # The Host the Worker presents upstream, and the public one a direct
    # caller sends. Both must pass or one of the two paths 421s.
    "qdonnars-openwind-mcp.hf.space",
    "mcp.ohmywind.fr",
]
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("OPENWIND_ALLOWED_HOSTS", ",".join(DEFAULT_ALLOWED_HOSTS)).split(",")
    if h.strip()
]

# The landing page's video poster, copied into the image by the Dockerfile.
# It stays with the deployment rather than inside the API package: binary
# belongs to what ships, not to what is imported.
STATIC_DIR = Path(__file__).resolve().parent / "static"
# Where the global model's current is kept between two refreshes. Not in the
# image: it is a forecast, a new one every day.
GLOBAL_PARTS_ROOT = Path(os.environ.get("GLOBAL_PARTS_ROOT", "/tmp/global-parts"))


def settings_from_env() -> Settings:
    """Read this deployment's configuration, once, at startup.

    The API's own reading of the environment, with the landing media pointed
    at this image's copy: the atlas directories and the Open-Meteo budget are
    read the same way here as anywhere else.
    """
    return replace(
        Settings.from_env(),
        static_dir=STATIC_DIR,
        global_parts_dir=str(GLOBAL_PARTS_ROOT / CURRENT_LINK),
    )


def build_mcp_app(
    adapter: Any, land_mask: Any = None, repair_pool: Any = None, compute: Any = None
) -> Any:
    """The MCP streamable-http app, stateless, with the Space's hosts allowed.

    The adapter is the API's ``MarineDataAdapter``, handed in rather than
    built here. Passing it is what makes this one process hold one HTTP
    connection pool, one forecast cache and one copy of the tidal atlases
    instead of two of each, and what makes a passage planned over REST and
    the same passage planned over MCP read their currents off one source.
    The land mask travels the same way: the one the tidal overlay answers
    with is the one ``plan_passage`` checks routes against. So does the
    route repair worker, when ``OPENWIND_ROUTE_REPAIR`` turns it on (None
    otherwise): the web app and the connector repair a route with one pool,
    one cache and one queue. And so does the gate the calculations go
    through, which counts those of both shells.

    ``stateless_http=True`` keeps no session table. All OhMyWind tools are
    idempotent point-in-time fetches with no cross-call state, so stateless
    is strictly correct AND removes a whole class of intermittent failures:
    any restart of the Space process (cold start after sleep, sync redeploy,
    OOM) would wipe that table, and clients still holding a session id from
    the previous process would get ``-32600 "Session not found"``.

    ``json_response=True`` answers with a single JSON envelope rather than
    SSE chunks. We emit no progress notification, so SSE buys nothing here,
    and JSON plays nicer with intermediaries (HF's edge proxy, browser fetch,
    Postman).
    """
    server = build_server(
        adapter=adapter, land_mask=land_mask, repair_pool=repair_pool, compute=compute
    )
    return server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=ALLOWED_HOSTS,
        ),
    )


# The build's escape hatch (see fetch_atlases.py and the Dockerfile), kept in
# the runtime environment by the image.
ALLOW_MISSING_ATLASES_ENV = "ALLOW_MISSING_ATLASES"

_logger = logging.getLogger(__name__)


def report_atlases(services: Services, environ: Any = None) -> bool:
    """Say, once at startup, whether the tidal atlases are loaded. True when they are.

    The build refuses to ship without them unless told to, so a process that
    finds none here either was built with ``ALLOW_MISSING_ATLASES=1`` (said at
    WARNING) or lost its data some other way (said at ERROR: the deployment
    plans every pass on Open-Meteo's 8 km current and no request can tell).
    """
    env = os.environ if environ is None else environ
    missing = []
    if not services.marc.atlases:
        missing.append("harmonic atlases (MARC_ATLAS_DIR)")
    if services.shom.lats.size == 0:
        missing.append("SHOM Atlas C2D (SHOM_C2D_DIR)")
    if not services.land.loaded:
        missing.append("land mask")
    if not missing:
        _logger.info(
            "tidal atlases loaded: %d harmonic atlas(es), %d SHOM C2D point(s), land mask",
            len(services.marc.atlases),
            services.shom.lats.size,
        )
        return True
    allowed = str(env.get(ALLOW_MISSING_ATLASES_ENV, "")).strip().lower() in {"1", "true", "yes"}
    _logger.log(
        logging.WARNING if allowed else logging.ERROR,
        "starting WITHOUT %s%s: currents fall back to Open-Meteo SMOC (8 km), which does "
        "not resolve the narrow passes",
        ", ".join(missing),
        f" ({ALLOW_MISSING_ATLASES_ENV}=1)" if allowed else "",
    )
    return False


def build_app() -> Any:
    """The whole deployment, assembled: REST in front, MCP mounted behind.

    The atlases, the HTTP connection pool and the forecast cache are built
    once here and handed to both shells. Freezing the MCP surface is dropping
    the ``mcp_app`` argument; nothing else in this function would change.
    """
    settings = settings_from_env()
    services = Services.from_settings(settings, reports=report_store_from_env())
    report_atlases(services)
    return create_app(
        settings,
        mcp_app=build_mcp_app(services.marine, services.land, services.repair, services.compute),
        services=services,
        skill_zip=skill_zip_bytes(),
    )


def configure_logging() -> None:
    """Set the level, and silence the two libraries that log too much.

    INFO carries the API's own access line and the atlas warm-up. DEBUG adds
    every upstream Open-Meteo call with its status, its duration and whether
    the cache answered instead: worth turning on from the Space's variables
    when a slow plan needs explaining, and too chatty to leave on.

    httpx logs every request at INFO **with the full URL**, and an Open-Meteo
    URL carries the latitude and longitude of a waypoint at full precision.
    That is where a boat is going, written into a log this deployment
    promises not to keep. Muted to WARNING, which still surfaces the transport
    failures worth seeing.

    The MCP SDK logs the message of every failed tool call at INFO, and those
    messages are written for the caller: they quote the coordinates that were
    refused, or an upstream URL. Same rule, same level.
    """
    requested = os.environ.get("OPENWIND_LOG_LEVEL", "INFO").upper()
    # An unreadable value must not be the reason a deployment fails to boot.
    level = getattr(logging, requested, None)
    if not isinstance(level, int):
        level = logging.INFO
    logging.basicConfig(level=level)
    # ``basicConfig`` is a no-op once anything has installed a handler, which
    # uvicorn does, so the level is also set outright.
    logging.getLogger().setLevel(level)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("mcp.server.mcpserver").setLevel(logging.WARNING)


def main() -> None:
    configure_logging()
    warn_if_edge_secret_missing()
    refresher = GlobalPartsRefresher.from_env(GLOBAL_PARTS_ROOT)
    if refresher is not None:
        refresher.start()
    app = build_app()
    # Run uvicorn explicitly (rather than ``server.run(transport=...)``) so we
    # can enable ``proxy_headers``/``forwarded_allow_ips``. HF terminates TLS
    # at the edge; without these flags ASGI sees ``http`` + the internal Host
    # and emits broken redirects.
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=PORT,
        proxy_headers=True,
        forwarded_allow_ips="*",
        # One access line per request, not two. uvicorn's own says method,
        # path and status; ``openwind_api.access`` says those plus a request
        # id, a duration, a response size, whether the browser supplied the
        # forecast and which rate-limit bucket the caller is in. Keeping both
        # would double the volume to add nothing, and uvicorn's logs the
        # client address, which this deployment deliberately does not keep.
        access_log=False,
    )


if __name__ == "__main__":
    main()
