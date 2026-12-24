# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The overlay with the general circulation and the wave drift in it."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest
from openwind_data.currents.surface import Weights
from starlette.testclient import TestClient

from openwind_api import Services, Settings, create_app


class _Parts:
    """The global model over the Atlantic, one knot to the north of tide."""

    bounds = (40.0, -20.0, 60.0, 0.0)

    @property
    def status(self) -> dict[str, object]:
        return {"loaded": True}

    def sees(self, lat: float, lon: float) -> bool:
        return True

    def weights_at(self, lat: float, lon: float, *, atlas: bool) -> Weights | None:
        return Weights(general=0.3, waves=0.5) if lat > 40 else None

    def added(self, lat, lon, times, tide):
        return np.zeros(len(times)), np.full(len(times), 0.2)

    def shares(self, lat, lon, times, tide):
        return np.tile([0.0, 0.5, -0.3, 0.0], (len(times), 1))

    def total(self, lat, lon, times):
        north = np.full(len(times), 1.2)
        north[-1] = np.nan
        return np.where(np.isnan(north), np.nan, 0.0), north


MIX = {"tide": 1.0, "general": 0.3, "waves": 0.5, "general_source": "smoc"}


@pytest.fixture
def client() -> TestClient:
    settings = Settings()
    services = Services.from_settings(settings)
    object.__setattr__(services, "parts", _Parts())
    return TestClient(create_app(settings, services=services))


def _marc(client: TestClient, lat: float, lon: float, **more: str):
    start = datetime(2026, 12, 24, tzinfo=UTC).isoformat()
    end = datetime(2026, 12, 24, 3, tzinfo=UTC).isoformat()
    return client.get(
        "/api/v1/marine/marc", params={"lat": lat, "lon": lon, "start": start, "end": end, **more}
    )


def test_open_water_is_answered_by_the_equation(client: TestClient) -> None:
    r = _marc(client, 47.0, -10.0)
    body = r.json()
    assert body["covered"] is True
    assert body["current_source"] == "openmeteo_smoc"
    assert body["current_speed_kn"] == [1.2, 1.2, 1.2, None]
    assert body["current_direction_to_deg"] == [0.0, 0.0, 0.0, None]
    assert body["mix"] == MIX
    # A forecast, not a harmonic prediction: not good for a day.
    assert (
        "max-age=3600" in r.headers["cache-control"] or "max-age=300" in r.headers["cache-control"]
    )


def test_the_parts_are_given_apart_when_asked_and_add_up(client: TestClient) -> None:
    assert "parts" not in _marc(client, 47.0, -10.0).json()
    body = _marc(client, 47.0, -10.0, parts="1").json()
    parts = body["parts"]
    assert list(parts) == ["tide", "general", "waves"]
    assert parts["general"] == {
        "speed_kn": [0.5, 0.5, 0.5, None],
        "direction_to_deg": [0.0, 0.0, 0.0, None],
    }
    assert parts["waves"]["direction_to_deg"][0] == 270.0
    east, north = 0.0, 0.0
    for part in parts.values():
        to = np.radians(part["direction_to_deg"][0])
        east += part["speed_kn"][0] * np.sin(to)
        north += part["speed_kn"][0] * np.cos(to)
    assert (east, north) == pytest.approx((0.0, 1.2), abs=1e-3)


def test_outside_the_area_nothing_changes(client: TestClient) -> None:
    body = _marc(client, 30.0, -10.0).json()
    assert body["covered"] is False and "mix" not in body


def test_explain_says_what_each_part_counts_for(client: TestClient) -> None:
    body = client.get("/api/v1/marine/marc/explain", params={"lat": 47.0, "lon": -10.0}).json()
    assert body["mix"] == MIX


def test_the_coverage_tells_the_client_to_ask_here(client: TestClient) -> None:
    atlases = client.get("/api/v1/marine/marc/coverage").json()["atlases"]
    assert {
        "name": "SMOC",
        "source": "smoc",
        "bbox": [40, -20, 60, 0],
        "cells": [[40, -20, 60, 0]],
    } in atlases
