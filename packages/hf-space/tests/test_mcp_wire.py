# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The MCP endpoint as a client meets it: raw JSON-RPC over HTTP.

The tests of mcp-core call the server object, so none of them goes through
the transport this deployment configures: no session, one JSON envelope per
answer, the Space's own hosts and no other. Those are arguments of one call in
``app.py``, and an upgrade of the SDK is free to rename or re-default each of
them. All of it but the 2026-07-28 protocol passed on ``mcp`` 1.27 as well,
before the move to version 2.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from starlette.testclient import TestClient

_HF_DIR = pathlib.Path(__file__).parents[1].resolve()

# The handshake every client in the field uses, and the version that drops it.
HANDSHAKE_VERSIONS = ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"]
MODERN_VERSION = "2026-07-28"


@pytest.fixture(scope="module")
def client():
    spec = importlib.util.spec_from_file_location("hf_app_wire", _HF_DIR / "app.py")
    wrapper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wrapper)
    with TestClient(wrapper.build_app(), base_url="https://mcp.ohmywind.fr") as test_client:
        yield test_client


def _post(client, method: str, params: dict | None = None, **headers: str):
    body = {"jsonrpc": "2.0", "id": 7, "method": method}
    if params is not None:
        body["params"] = params
    accept = {"Accept": "application/json, text/event-stream"}
    return client.post("/mcp", json=body, headers=accept | headers)


def _result(response) -> dict:
    assert response.status_code == 200, response.text
    # A JSON envelope, never an SSE stream.
    assert response.headers["content-type"] == "application/json"
    return response.json()["result"]


@pytest.mark.parametrize("version", HANDSHAKE_VERSIONS)
def test_a_client_of_any_handshake_version_connects(client, version: str) -> None:
    response = _post(
        client,
        "initialize",
        {
            "protocolVersion": version,
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    )
    result = _result(response)
    assert result["protocolVersion"] == version
    assert result["serverInfo"]["name"] == "ohmywind"
    assert result["serverInfo"]["version"]
    assert "get_tidal_stream" in result["instructions"]
    # No session: a restart of the Space has nothing to forget.
    assert "mcp-session-id" not in response.headers


def test_a_call_needs_no_handshake_and_ignores_a_session_of_a_past_life(client) -> None:
    result = _result(_post(client, "tools/list", **{"Mcp-Session-Id": "from-before-the-restart"}))
    assert len(result["tools"]) >= 5


def test_the_plan_tool_keeps_its_widget_and_a_flat_schema(client) -> None:
    tools = {t["name"]: t for t in _result(_post(client, "tools/list"))["tools"]}
    plan = tools["plan_passage"]
    uri = plan["_meta"]["ui"]["resourceUri"]
    assert "$ref" not in json.dumps(plan["inputSchema"])
    assert plan["outputSchema"]["type"] == "object"

    (listed,) = [
        r for r in _result(_post(client, "resources/list"))["resources"] if r["uri"] == uri
    ]
    (read,) = _result(_post(client, "resources/read", {"uri": uri}))["contents"]
    for resource in (listed, read):
        assert resource["mimeType"] == "text/html;profile=mcp-app"
        assert resource["_meta"]["ui"]["csp"]["resourceDomains"]


def test_a_refused_argument_reaches_the_model_in_words(client) -> None:
    result = _result(
        _post(
            client,
            "tools/call",
            {
                "name": "plan_passage",
                "arguments": {
                    "waypoints": [{"lat": 43.3, "lon": 5.35}, {"lat": 43.0, "lon": 6.2}],
                    "departure": "2026-05-01T06:00:00+02:00",
                    "archetype": "titanic",
                },
            },
        )
    )
    assert result["isError"] is True
    text = result["content"][0]["text"]
    assert text.startswith("Error executing tool plan_passage: unknown archetype: ")
    assert "titanic" in text


def test_a_list_result_stays_wrapped_for_handshake_clients(client) -> None:
    result = _result(_post(client, "tools/call", {"name": "list_boat_archetypes", "arguments": {}}))
    assert {"name", "examples"} <= result["structuredContent"]["result"][0].keys()


def test_a_client_of_the_handshake_free_protocol_is_served_too(client) -> None:
    meta = {
        "io.modelcontextprotocol/protocolVersion": MODERN_VERSION,
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    result = _result(
        _post(
            client,
            "server/discover",
            {"_meta": meta},
            **{"MCP-Protocol-Version": MODERN_VERSION, "Mcp-Method": "server/discover"},
        )
    )
    assert MODERN_VERSION in result["supportedVersions"]
    # Nothing it could announce, so nothing to keep a stream open for.
    assert not result["capabilities"]["tools"].get("listChanged")
    assert not result["capabilities"]["resources"].get("subscribe")


def test_the_skill_is_announced_and_listed(client) -> None:
    params = {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    }
    capabilities = _result(_post(client, "initialize", params))["capabilities"]
    assert "io.modelcontextprotocol/skills" in capabilities["extensions"]
    (skill,) = _result(_post(client, "skills/list", {}))["skills"]
    assert skill["uri"] == "skill://ohmywind-skipper/SKILL.md"


@pytest.mark.parametrize("host", ["evil.example", "mcp.ohmywind.fr:8443"])
def test_an_unknown_host_is_refused(client, host: str) -> None:
    assert _post(client, "ping", Host=host).status_code == 421


def test_a_web_page_of_another_origin_is_refused(client) -> None:
    assert _post(client, "ping", Origin="https://evil.example").status_code == 403
