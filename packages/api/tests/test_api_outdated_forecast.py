# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""A plan on an old forecast gives that forecast's time, not the time of the answer."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fake_requests import FakeRequest
from openwind_data.testing import DeterministicMarineAdapter

from openwind_api.routes.passage import api_passage, api_passage_by_eta

DEPARTURE = datetime(2026, 5, 1, 6, tzinfo=UTC)
RECEIVED = datetime(2026, 5, 1, 2, 40, tzinfo=UTC)
ROUTE = {"waypoints": [[43.30, 5.35], [43.00, 6.20]], "archetype": "cruiser_40ft"}
BODIES = {
    "single": {"departure": DEPARTURE.isoformat()},
    "sweep": {
        "departure": DEPARTURE.isoformat(),
        "latest_departure": (DEPARTURE + timedelta(hours=2)).isoformat(),
    },
    "eta": {"target_arrival": (DEPARTURE + timedelta(hours=12)).isoformat()},
}


class _Down(DeterministicMarineAdapter):
    async def fetch(self, *args, **kwargs):
        return replace(await super().fetch(*args, **kwargs), outdated=True, requested_at=RECEIVED)


@pytest.mark.parametrize("mode", BODIES)
@pytest.mark.parametrize("down", [True, False], ids=["down", "up"])
async def test_the_time_of_the_forecast(mode: str, down: bool) -> None:
    route = api_passage_by_eta if mode == "eta" else api_passage
    marine = _Down() if down else DeterministicMarineAdapter()
    response = await route(FakeRequest(ROUTE | BODIES[mode], marine=marine))
    body = json.loads(bytes(response.body))
    passages = [w["passage"] for w in body["windows"]] if mode == "sweep" else [body["passage"]]
    for passage in passages:
        said = [n for n in passage["notices"] if n["code"] == "passage.outdated_forecast"]
        assert [n["params"] for n in said] == ([{"time": "02:40"}] if down else [])
        assert "outdated_since" not in passage
    updated = datetime.fromisoformat(body["forecast_updated_at"])
    if down:
        assert updated == RECEIVED
    else:
        assert datetime.now(UTC) - updated < timedelta(minutes=1)
