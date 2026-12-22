# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The tide at a passage's two ends, over REST, and the marine route without a height.

The figures are the engine's (``test_tide_height`` in data-adapters). Here:
that every mode carries both ends, that an end without a height says why, and
that the overlay keeps a known current when the height beside it is not.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from atlas_fixtures import FINIS_CELL, write_finis_atlas
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import compose_marine_adapter
from openwind_data.testing import DeterministicMarineAdapter
from starlette.testclient import TestClient

from openwind_api.app import create_app
from openwind_api.settings import Settings

DEPARTURE = datetime(2026, 5, 1, 6, tzinfo=UTC)
IROISE = {"lat": FINIS_CELL[0], "lon": FINIS_CELL[1]}
FAR_WEST = {"lat": 48.10, "lon": -5.40}


@pytest.fixture
def client(tmp_path):
    write_finis_atlas(tmp_path)
    app = create_app(Settings(marc_atlas_dir=str(tmp_path), route_repair="off"))
    marc = MarcAtlasRegistry.from_directory(tmp_path)
    app.state.services = replace(
        app.state.services,
        marine=compose_marine_adapter(DeterministicMarineAdapter(), marc, None),
    )
    return TestClient(app)


def _body(**extra) -> dict:
    return {"waypoints": [IROISE, FAR_WEST], "archetype": "cruiser_30ft"} | extra


def _check(item: dict) -> None:
    departure = item["departure_tide"]
    assert departure["datum"] == "ZH"
    assert departure["trend"] in ("rising", "falling")
    assert departure["height_m"] >= 0
    assert item["arrival_tide"] == {"unknown": "no_atlas"}


def test_single_mode(client) -> None:
    resp = client.post("/api/v1/passage", json=_body(departure=DEPARTURE.isoformat()))
    assert resp.status_code == 200
    _check(resp.json())


def test_every_window_of_a_sweep(client) -> None:
    resp = client.post(
        "/api/v1/passage",
        json=_body(
            departure=DEPARTURE.isoformat(),
            latest_departure=(DEPARTURE + timedelta(hours=6)).isoformat(),
            sweep_interval_hours=3,
        ),
    )
    assert resp.status_code == 200
    windows = resp.json()["windows"]
    assert len(windows) == 3
    for w in windows:
        _check(w)
    assert len({w["departure_tide"]["height_m"] for w in windows}) > 1


def test_by_eta(client) -> None:
    resp = client.post(
        "/api/v1/passage-by-eta",
        json=_body(target_arrival=(DEPARTURE + timedelta(hours=12)).isoformat()),
    )
    assert resp.status_code == 200
    _check(resp.json())


def test_the_overlay_keeps_the_current_when_the_height_is_cut(client, monkeypatch) -> None:
    cut = MarcAtlasRegistry.cell_at

    def without_height(self, lat, lon):
        cell = cut(self, lat, lon)
        return cell and replace(cell, h_constants={}, z0_hydro_m=None, height_dead=True)

    monkeypatch.setattr(MarcAtlasRegistry, "cell_at", without_height)
    resp = client.get(
        "/api/v1/marine/marc",
        params={
            **IROISE,
            "start": DEPARTURE.isoformat(),
            "end": (DEPARTURE + timedelta(hours=6)).isoformat(),
        },
    )
    payload = resp.json()
    assert payload["covered"] is True
    assert payload["current_speed_kn"]
    assert "tide_height_m" not in payload
    assert payload["z0_hydro_m"] is None
    assert payload["unknown"] == {"zone": None, "reason": "no_healthy_cell", "fields": ["tide"]}
