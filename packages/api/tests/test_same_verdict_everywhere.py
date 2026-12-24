# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The overlay says of every pass of the map what the engine and the MCP tools say.

Same list, ``passes.json``, as the tests of that name in ``mcp-core`` and
``data-adapters/tests/currents/test_pass_verdict.py``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from openwind_data.currents.pass_verdict import passes_at

from openwind_api.routes import marine as marine_routes

PASSES = json.loads(
    (Path(__file__).parents[2] / "web/public/methodologie/tidal/passes.json").read_text()
)["passes"]
START = datetime(2026, 5, 1, 6, tzinfo=UTC)
SERVICES = SimpleNamespace(
    atlas_version="x",
    parts=None,
    sources=SimpleNamespace(agreement=lambda lat, lon, source: None),
)


@pytest.mark.parametrize("p", PASSES, ids=lambda p: p["name"])
def test_the_overlay_says_what_the_map_says(p, monkeypatch) -> None:
    served = {
        "covered": True,
        "current_speed_kn": [2.0],
        "current_direction_to_deg": [90.0],
        "current_source": p["source"],
        "tide_height_m": [1.0],
    }
    monkeypatch.setattr(marine_routes, "_atlas_overlay", lambda *_: (dict(served), 60))
    window = marine_routes._Window(START, 60, [START])
    payload, _ = marine_routes.overlay_for_point(SERVICES, p["lat"], p["lon"], window, None)

    low = passes_at(p["lat"], p["lon"], p["source"]).underestimated
    assert payload["tide_height_m"] == [1.0]
    assert payload.get("underestimated") == (
        low and {"zone": low.zone, "max_spring_kt": low.max_spring_kt, "ratio": low.ratio}
    )
    if "unknown" in p:
        assert payload["unknown"]["reason"] == p["unknown"]["reason"]
        assert "current_speed_kn" not in payload and "confidence" not in payload
    else:
        assert "unknown" not in payload
        assert payload["current_speed_kn"] == [2.0]
