# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Shared test setup for the MCP server."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

import openwind_mcp_core.server as server_module


@pytest.fixture(autouse=True)
def route_repair_off(monkeypatch):
    """Plan routes as drawn unless a test asks for the repair.

    The repair is off by default; this pins it off whatever the shell
    exports, because most tests here plan Marseille to Porquerolles, whose
    straight line cuts the coast: left on, every one of them would spawn a
    repair worker and test the repair instead of what it is about. The tests
    of the repair set ``OPENWIND_ROUTE_REPAIR`` themselves (the repaired
    goldens, ``TestRouteRepairDefault``, the guidance tests).
    """
    monkeypatch.setenv("OPENWIND_ROUTE_REPAIR", "off")


@pytest.fixture(autouse=True)
def coarse_land_check(monkeypatch):
    """Check routes on the mask a test hands in, for the same reason.

    The fine shoreline refuses that straight line, as it should. Its own
    tests (``test_fine_land_check.py``) turn it back on.
    """
    monkeypatch.setenv("OPENWIND_LAND_CHECK", "coarse")


@pytest.fixture(autouse=True)
def forecast_clock(monkeypatch):
    """The dates most tests ask about are those of the first of May 2026.

    ``get_marine_forecast`` refuses a window no model covers, so its clock is
    set to that day. A test that asks for "tomorrow" sets it back.
    """
    monkeypatch.setattr(server_module, "_now", lambda: datetime(2026, 5, 1, tzinfo=UTC))
