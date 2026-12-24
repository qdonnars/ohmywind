# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The marine cell read is the one nearest the point.

Open-Meteo declares the grid of its Météo-France marine models half a cell
too far north and east, so the cell it hands out for a point is not the
nearest. The fake API below follows its rule (nearest cell of the declared
grid) and returns, as the wave height, which node the values really come from.
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime

import httpx
import pytest
import respx

from openwind_data.adapters.openmeteo import (
    DEFAULT_MODEL,
    FORECAST_URL,
    MARINE_URL,
    OpenMeteoAdapter,
)

START = datetime(2026, 4, 26, 0, 0, tzinfo=UTC)
END = datetime(2026, 4, 26, 23, 0, tzinfo=UTC)
HALF_CELL = 1 / 24

# Point, nearest node: south of Ushant, the Needles, Marseille, Fiji. None of
# them falls on a multiple of 0.25° once shifted, where the answer cannot tell.
CASES = [
    ((48.43, -5.10), (48 + 5 / 12, -5 - 1 / 12)),
    ((50.66, -1.62), (50 + 8 / 12, -1 - 7 / 12)),
    ((43.21, 5.30), (43 + 3 / 12, 5 + 4 / 12)),
    ((-16.88, 179.97), (-16 - 11 / 12, 180.0)),
]


def _code(lat: float, lon: float) -> float:
    """A node as one number, so a value says which node it was read at."""
    return round(lat * 12) * 10_000 + round(lon * 12) % 4320


def _marine_api(declared_shift: float, *, step: float = 1 / 12):
    """The marine API with a grid declared ``declared_shift`` degrees off."""

    def answer(request: httpx.Request) -> httpx.Response:
        q = request.url.params
        body = []
        for lat, lon in zip(q["latitude"].split(","), q["longitude"].split(","), strict=True):
            assert -180 <= float(lon) <= 180
            row = math.floor((float(lat) - declared_shift) / step + 0.5)
            col = math.floor((float(lon) - declared_shift) / step + 0.5)
            body.append(
                {
                    "latitude": row * step + declared_shift,
                    "longitude": col * step + declared_shift,
                    "hourly": {
                        "time": ["2026-04-26T00:00"],
                        "wave_height": [_code(row * step, col * step)],
                        "wave_period": [5.0],
                        "wave_direction": [270],
                        "wind_wave_height": [None],
                        "swell_wave_height": [None],
                    },
                }
            )
        return httpx.Response(200, json=body if len(body) > 1 else body[0])

    return answer


def _node_read(bundle) -> float:
    return bundle.sea.points[0].wave_height_m


@pytest.fixture
def adapter(forecast_marseille_arome):
    with respx.mock:
        respx.get(FORECAST_URL).mock(
            side_effect=lambda r: httpx.Response(
                200,
                json=[forecast_marseille_arome] * n
                if (n := r.url.params["latitude"].count(",") + 1) > 1
                else forecast_marseille_arome,
            )
        )
        yield OpenMeteoAdapter(http_min_interval_s=0)


@pytest.mark.parametrize("declared_shift", [HALF_CELL, 0.0], ids=["today", "once_corrected"])
@pytest.mark.parametrize(("point", "node"), CASES)
async def test_a_point_reads_its_nearest_node(adapter, point, node, declared_shift):
    respx.get(MARINE_URL).mock(side_effect=_marine_api(declared_shift))
    bundle = await adapter.fetch(*point, START, END, models=[DEFAULT_MODEL])
    assert _node_read(bundle) == _code(*node)


@pytest.mark.parametrize("declared_shift", [HALF_CELL, 0.0], ids=["today", "once_corrected"])
async def test_a_batch_reads_the_same_nodes(adapter, declared_shift):
    marine = respx.get(MARINE_URL).mock(side_effect=_marine_api(declared_shift))
    await adapter.prewarm_batch([p for p, _ in CASES], START, END, [DEFAULT_MODEL])
    sent = marine.call_count
    for point, node in CASES:
        bundle = await adapter.fetch(*point, START, END, models=[DEFAULT_MODEL])
        assert _node_read(bundle) == _code(*node)
    assert marine.call_count == sent


async def test_the_shifted_grid_costs_no_extra_request(adapter):
    marine = respx.get(MARINE_URL).mock(side_effect=_marine_api(HALF_CELL))
    for point, _ in CASES:
        await adapter.fetch(*point, START, END, models=[DEFAULT_MODEL])
    assert marine.call_count == len(CASES)
    assert adapter.stats()["marine_grid_corrected"] == 0


async def test_a_corrected_grid_is_noticed_once_and_said(adapter, caplog):
    """The day Open-Meteo corrects its grid: one request asked again, then none."""
    marine = respx.get(MARINE_URL).mock(side_effect=_marine_api(0.0))
    with caplog.at_level(logging.WARNING, logger="openwind_data.adapters.openmeteo"):
        for point, _ in CASES:
            await adapter.fetch(*point, START, END, models=[DEFAULT_MODEL])
    assert marine.call_count == len(CASES) + 1
    assert adapter.stats()["marine_grid_corrected"] == 1
    said = [r.getMessage() for r in caplog.records if "MARINE_GRID_SHIFT_DEG" in r.getMessage()]
    assert len(said) == 1
    assert "48." not in said[0]  # never where a boat is going


async def test_a_grid_put_back_is_followed(adapter):
    route = respx.get(MARINE_URL)
    for declared in (0.0, HALF_CELL):
        route.mock(side_effect=_marine_api(declared))
        point, node = CASES[0] if declared == 0.0 else CASES[1]
        bundle = await adapter.fetch(*point, START, END, models=[DEFAULT_MODEL])
        assert _node_read(bundle) == _code(*node)
    assert adapter.stats()["marine_grid_corrected"] == 0


async def test_the_quarter_degree_fallback_model_proves_nothing(adapter):
    """When the wave model is late, Open-Meteo names the cell of ECMWF's 0.25°
    grid, whose nodes are nodes of the corrected grid too."""
    marine = respx.get(MARINE_URL).mock(side_effect=_marine_api(0.0, step=0.25))
    await adapter.fetch(48.44, -5.03, START, END, models=[DEFAULT_MODEL])
    assert marine.call_count == 1
    assert adapter.stats()["marine_grid_corrected"] == 0
