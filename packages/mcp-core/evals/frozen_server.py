# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""One version of the MCP server on real tidal atlases and a frozen forecast.

    python frozen_server.py <port>

Run with the interpreter of the version under test. The weather is made up
once and for all, by region: the evaluation judges what an assistant does
with the tools, never the weather, and two versions compared have to answer
from the same figures. No request leaves for Open-Meteo.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

# When the questions are asked: ``questions.TODAY``.
ASKED_AT = datetime(2026, 12, 22, 18, 30, tzinfo=timezone(timedelta(hours=1)))


def _weather(lat: float, lon: float) -> tuple[float, ...]:
    """Wind kn, direction, gusts, sea in the morning and the evening, period, direction."""
    if lat > 48.4:  # north Brittany, Channel
        return (15.5, 215, 21, 0.72, 0.84, 6, 300)
    if lat > 45.5:  # south Brittany to La Rochelle
        return (12.3, 150, 17, 2.3, 1.9, 11, 290)
    if lon < 0:  # Bay of Biscay
        return (7.2, 200, 10, 2.88, 2.08, 10.8, 302)
    return (9, 320, 13, 0.4, 0.4, 4, 300)  # Mediterranean


def _answer(request: httpx.Request) -> httpx.Response:
    q = dict(request.url.params)
    start = datetime.fromisoformat(q["start_date"])
    n = ((datetime.fromisoformat(q["end_date"]) - start).days + 1) * 24
    times = [start + timedelta(hours=i) for i in range(n)]
    out = []
    for lat, lon in zip(q["latitude"].split(","), q["longitude"].split(","), strict=True):
        wind, wdir, gust, am, pm, period, sdir = _weather(float(lat), float(lon))
        sea = [round(am + (pm - am) * min(1, max(0, (t.hour - 5) / 12)), 2) for t in times]
        known = {
            "wind_speed_10m": [wind] * n,
            "wind_direction_10m": [wdir] * n,
            "wind_gusts_10m": [gust] * n,
            "wave_height": sea,
            "swell_wave_height": sea,
            "wind_wave_height": [0.3] * n,
            "wave_period": [period] * n,
            "wave_direction": [sdir] * n,
        }
        hourly = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in times]}
        hourly |= {c: known.get(c, [0.0] * n) for c in q["hourly"].split(",")}
        out.append(
            {"latitude": float(lat), "longitude": float(lon), "hourly": hourly, "hourly_units": {}}
        )
    return httpx.Response(200, json=out if len(out) > 1 else out[0])


def main() -> None:
    import uvicorn
    from openwind_data.adapters.openmeteo import OpenMeteoAdapter
    from openwind_data.currents.land_mask import load_land_mask
    from openwind_data.currents.marc_atlas import MarcAtlasRegistry
    from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

    from openwind_mcp_core import build_server
    from openwind_mcp_core import server as mcp_server
    from openwind_mcp_core.server import compose_marine_adapter

    marc = MarcAtlasRegistry.from_directory(os.environ["MARC_ATLAS_DIR"])
    shom = ShomC2dRegistry.from_directory(os.environ["SHOM_C2D_DIR"])
    # The questions are asked on a set day; a version that bounds a forecast to
    # the days ahead has to believe it is that day.
    if hasattr(mcp_server, "_now"):
        mcp_server._now = lambda: ASKED_AT
    client = httpx.AsyncClient(transport=httpx.MockTransport(_answer))
    weather = OpenMeteoAdapter(client, http_min_interval_s=0)
    # The general current and the wave drift, kept for the days asked about:
    # the version under test has them, the reference may not know of them.
    parts = {}
    if folder := os.environ.get("OPENWIND_GLOBAL_PARTS_DIR"):
        try:
            from openwind_data.currents.surface import GlobalParts

            parts = {"parts": GlobalParts(folder)}
        except ImportError:
            pass
    server = build_server(
        adapter=compose_marine_adapter(weather, marc, shom, **parts),
        land_mask=load_land_mask(
            os.environ.get("LAND_MASK_DIR") or os.environ["MARC_ATLAS_DIR"], marc=marc, shom=shom
        ),
    )
    if hasattr(server, "settings") and hasattr(server.settings, "stateless_http"):  # SDK 1
        server.settings.stateless_http = True
        server.settings.json_response = True
        app = server.streamable_http_app()
    else:
        app = server.streamable_http_app(stateless_http=True, json_response=True)
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")


# The worker that retraces routes imports this file again.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
