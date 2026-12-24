# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What is left of this package once the libraries were extracted.

``app.py`` is now about a hundred lines whose whole job is to hand the REST
app an MCP server and the location of the landing media. Both of those are
one-line mistakes away from a Space that boots and serves 404s, and neither
is covered by the API package's own tests, which deliberately run without an
MCP server at all.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import logging
import pathlib
import zipfile

import pytest
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

_HF_DIR = pathlib.Path(__file__).parents[1].resolve()

_MCP_BODY = "mounted mcp app"


def _load_app():
    """Load app.py by path: the Space runs it as a script, not as a module."""
    spec = importlib.util.spec_from_file_location("hf_app_wrapper", _HF_DIR / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _StubMcpApp:
    """Stands in for the MCP SDK's streamable-http app: a route and a lifespan."""

    class _Router:
        @staticmethod
        def lifespan_context(_app):
            @contextlib.asynccontextmanager
            async def _noop(_):
                yield

            return _noop(_app)

    router = _Router()

    async def __call__(self, scope, receive, send):
        await PlainTextResponse(_MCP_BODY)(scope, receive, send)


@pytest.fixture
def wrapper():
    return _load_app()


def test_the_mcp_app_is_mounted_under_the_rest_routes(wrapper) -> None:
    """The mount is the wrapper's reason to exist.

    ``create_app`` serves the REST surface with or without it, so nothing in
    the API package can notice this going missing. Here it is the difference
    between a working connector and a 404.
    """
    app = wrapper.create_app(wrapper.settings_from_env(), mcp_app=_StubMcpApp())
    with TestClient(app) as client:
        assert client.get("/api/v1/archetypes").status_code == 200
        assert client.get("/anything-the-mcp-app-owns").text == _MCP_BODY


def test_the_landing_media_ship_with_the_image(wrapper) -> None:
    """The Dockerfile COPYs a directory, the API package serves a name list.

    An asset can be committed, mirrored to the Space, and still be missing
    from the image, or renamed on one side only. Either way the landing page
    would show a broken player.
    """
    from openwind_api.routes.landing import STATIC_ASSETS

    for name in STATIC_ASSETS:
        assert (wrapper.STATIC_DIR / name).is_file(), name


def test_settings_point_at_the_shipped_media(wrapper) -> None:
    assert wrapper.settings_from_env().static_dir == wrapper.STATIC_DIR


def test_the_space_hostnames_are_allowed_through_the_rebinding_guard(wrapper) -> None:
    # The MCP SDK refuses any Host outside localhost by default; on HF that is a
    # 421 on every request, which is how this was found the first time.
    assert "mcp.ohmywind.fr" in wrapper.ALLOWED_HOSTS


def test_the_rest_api_and_the_mcp_server_share_one_marine_adapter(wrapper, monkeypatch) -> None:
    """The point of the wiring, and invisible from either library's own tests.

    ``openwind_api`` knows nothing about MCP and ``openwind_mcp_core`` knows
    nothing about the REST app, so neither can notice this coming apart. Here
    it is the difference between one HTTP connection pool, one 30 min
    forecast cache and one copy of the tidal atlases, and two of each in a
    container sized for one (audit M5) -- with the two halves answering
    different currents for the same waypoint (audit M2).
    """
    captured: dict = {}

    class _StubServer:
        @staticmethod
        def streamable_http_app(**_transport):
            return _StubMcpApp()

    def _fake_build_server(*, adapter=None, land_mask=None, repair_pool=None, compute=None):
        captured["adapter"] = adapter
        captured["land_mask"] = land_mask
        captured["repair_pool"] = repair_pool
        captured["compute"] = compute
        return _StubServer()

    monkeypatch.setattr(wrapper, "build_server", _fake_build_server)
    monkeypatch.setenv("OPENWIND_ROUTE_REPAIR", "compute")
    app = wrapper.build_app()

    assert captured["adapter"] is app.state.services.marine
    assert captured["adapter"] is not None
    # The mask plan_passage checks routes against is the overlay's own.
    assert captured["land_mask"] is app.state.services.land
    # One line for the calculations of both.
    assert captured["compute"] is app.state.services.compute
    # With the repair turned on, one route repair worker, its cache and its
    # queue, for both shells: the web app and the connector trace a route
    # with the same code.
    assert captured["repair_pool"] is app.state.services.repair
    assert captured["repair_pool"] is not None

    # Off by default: no pool built, none handed to the MCP server.
    monkeypatch.delenv("OPENWIND_ROUTE_REPAIR")
    app = wrapper.build_app()
    assert app.state.services.repair is None
    assert captured["repair_pool"] is None


def test_the_shared_client_is_closed_when_the_process_stops(wrapper, monkeypatch) -> None:
    """Nothing else can close it: it outlives every request by construction."""
    monkeypatch.setattr(wrapper, "build_mcp_app", lambda *_shared: _StubMcpApp())
    app = wrapper.build_app()
    with TestClient(app) as client:
        assert client.get("/api/v1/archetypes").status_code == 200
        assert not app.state.services.http.is_closed
    assert app.state.services.http.is_closed


def test_the_transport_library_never_logs_a_waypoint(wrapper, caplog) -> None:
    """httpx logs the whole URL at INFO, and an Open-Meteo URL is a waypoint.

    Nothing in the API or the adapter can prevent that: it is a third-party
    logger, and it becomes loud the moment anyone calls ``basicConfig``. The
    deployment is where the level is set, so the deployment is where it is
    muted.
    """
    # Same rule for the MCP SDK, which logs the message of a failed tool call
    # at INFO: a refused coordinate, an upstream URL.
    for name in ("httpx", "mcp.server.mcpserver.server"):
        logging.getLogger(name).setLevel(logging.NOTSET)
    wrapper.configure_logging()
    for name in ("httpx", "mcp.server.mcpserver.server"):
        assert logging.getLogger(name).getEffectiveLevel() == logging.WARNING, name


def test_the_log_level_is_a_space_variable(wrapper, monkeypatch) -> None:
    restore = logging.getLogger().level
    try:
        monkeypatch.setenv("OPENWIND_LOG_LEVEL", "debug")
        wrapper.configure_logging()
        assert logging.getLogger().getEffectiveLevel() == logging.DEBUG
        # A typo in a Space variable must not stop the Space from booting.
        monkeypatch.setenv("OPENWIND_LOG_LEVEL", "VERBOSE")
        wrapper.configure_logging()
        assert logging.getLogger().getEffectiveLevel() == logging.INFO
    finally:
        logging.getLogger().setLevel(restore)


def test_the_skill_downloads_from_the_assembled_app(wrapper) -> None:
    """The API serves whatever bytes it is handed; only this deployment has them."""
    with TestClient(wrapper.build_app()) as client:
        response = client.get("/skill/ohmywind-skipper.zip")
        page = client.get("/how-it-works?lang=fr")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["ohmywind-skipper/SKILL.md"]
    assert "/skill/ohmywind-skipper.zip" in page.text
