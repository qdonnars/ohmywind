# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Boundary validation on the MCP surface.

Mirror of the REST checks in ``hf-space/tests``: the same bad input must be
refused with the same wording on both shells, and must be refused *before*
any upstream weather call. The StubAdapter's fetch counter is what proves the
second half.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from openwind_data.routing import MAX_WAYPOINTS
from test_server import _BASE_PLAN_ARGS, StubAdapter

from openwind_mcp_core import build_server


def _args(**overrides) -> dict:
    return {**_BASE_PLAN_ARGS, **overrides}


async def _expect_error(server, name: str, args: dict) -> str:
    """Call a tool expecting failure, and return the message the host sees."""
    with pytest.raises(Exception) as excinfo:
        await server.call_tool(name, args)
    return str(excinfo.value)


class TestPlanPassageBounds:
    async def test_out_of_range_lat_refused(self) -> None:
        server = build_server(adapter=StubAdapter())
        message = await _expect_error(
            server,
            "plan_passage",
            _args(waypoints=[{"lat": 999, "lon": 5.35}, {"lat": 43.0, "lon": 6.2}]),
        )
        assert "out of range [-90, 90]" in message

    async def test_out_of_range_lon_refused(self) -> None:
        server = build_server(adapter=StubAdapter())
        message = await _expect_error(
            server,
            "plan_passage",
            _args(waypoints=[{"lat": 43.3, "lon": 5.35}, {"lat": 43.0, "lon": 999}]),
        )
        assert "out of range [-180, 180]" in message

    async def test_refused_before_any_upstream_fetch(self) -> None:
        # Today an out-of-range point reaches Open-Meteo and comes back as a
        # misleading "forecast horizon exceeded". Nothing should leave the
        # process for a request we already know is invalid.
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        await _expect_error(
            server,
            "plan_passage",
            _args(waypoints=[{"lat": 999, "lon": 5.35}, {"lat": 43.0, "lon": 6.2}]),
        )
        assert adapter.fetch_calls == 0

    async def test_single_waypoint_refused_with_rest_wording(self) -> None:
        server = build_server(adapter=StubAdapter())
        message = await _expect_error(
            server, "plan_passage", _args(waypoints=[{"lat": 43.3, "lon": 5.35}])
        )
        assert "at least 2 waypoints required" in message

    async def test_too_many_waypoints_refused(self) -> None:
        server = build_server(adapter=StubAdapter())
        route = [{"lat": 43.0 + i * 0.001, "lon": 5.0} for i in range(MAX_WAYPOINTS + 1)]
        message = await _expect_error(server, "plan_passage", _args(waypoints=route))
        assert "too many waypoints" in message

    async def test_route_too_long_refused_before_any_fetch(self) -> None:
        # The audit's zigzag: 50 waypoints between 0 E and 179 E. Refused by
        # the shared validation, with the length and the way out in the
        # message, before the land check walks it and before any forecast.
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        route = [{"lat": 45.0, "lon": 0.0 if i % 2 == 0 else 179.0} for i in range(MAX_WAYPOINTS)]
        message = await _expect_error(server, "plan_passage", _args(waypoints=route))
        assert "route too long" in message and "(max 1500 nm)" in message
        assert "split a longer trip into legs" in message
        assert adapter.fetch_calls == 0

    async def test_an_alternative_too_long_is_refused_too(self) -> None:
        server = build_server(adapter=StubAdapter())
        message = await _expect_error(
            server,
            "plan_passage",
            _args(
                alternatives=[
                    {
                        "label": "Par New York",
                        "waypoints": [{"lat": 43.0, "lon": 6.2}, {"lat": 40.7, "lon": -74.0}],
                    }
                ]
            ),
        )
        assert "route too long" in message

    async def test_malformed_waypoint_refused(self) -> None:
        server = build_server(adapter=StubAdapter())
        message = await _expect_error(
            server,
            "plan_passage",
            _args(waypoints=[{"lat": 43.3}, {"lat": 43.0, "lon": 6.2}]),
        )
        assert "invalid waypoints" in message

    async def test_valid_route_still_plans(self) -> None:
        # Guard against the validation being too strict for real input.
        server = build_server(adapter=StubAdapter())
        out = await server.call_tool("plan_passage", _BASE_PLAN_ARGS)
        payload = out.structured_content
        assert "passage" in payload


class TestUnknownArchetype:
    async def test_message_matches_rest_wording(self) -> None:
        # REST returns "unknown archetype: 'nope'"; MCP used to surface the
        # bare KeyError string "'nope'" from deep inside the engine.
        server = build_server(adapter=StubAdapter())
        message = await _expect_error(server, "plan_passage", _args(archetype="nope"))
        assert "unknown archetype" in message
        assert "'nope'" in message

    async def test_refused_before_any_upstream_fetch(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        await _expect_error(server, "plan_passage", _args(archetype="nope"))
        assert adapter.fetch_calls == 0


class TestForecastBounds:
    async def test_get_marine_forecast_rejects_out_of_range_point(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        message = await _expect_error(
            server,
            "get_marine_forecast",
            {
                "lat": 999,
                "lon": 5.35,
                "start": datetime(2026, 5, 1, 6, 0, tzinfo=UTC).isoformat(),
                "end": datetime(2026, 5, 1, 12, 0, tzinfo=UTC).isoformat(),
            },
        )
        assert "lat=999" in message
        assert "out of range" in message
        assert adapter.fetch_calls == 0

    async def test_get_marine_forecast_accepts_valid_point(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        await server.call_tool(
            "get_marine_forecast",
            {
                "lat": 43.30,
                "lon": 5.35,
                "start": datetime(2026, 5, 1, 6, 0, tzinfo=UTC).isoformat(),
                "end": datetime(2026, 5, 1, 12, 0, tzinfo=UTC).isoformat(),
            },
        )
        assert adapter.fetch_calls == 1

    async def test_min_upwind_out_of_range_refused(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        message = await _expect_error(server, "plan_passage", _args(min_upwind_twa_deg=10.0))
        assert "min_upwind_twa_deg" in message
        assert "[25, 70]" in message
        assert adapter.fetch_calls == 0


class TestDateBounds:
    """A window of dates is checked before anything is computed or requested."""

    _SEA = _BASE_PLAN_ARGS["waypoints"]
    _MAY = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)

    async def _refused(self, tool: str, **args) -> str:
        adapter = StubAdapter()
        message = await _expect_error(build_server(adapter=adapter), tool, args)
        assert adapter.fetch_calls == 0
        return message

    @pytest.mark.parametrize(
        ("start", "end", "needles"),
        [
            ("2026-05-01T18:00Z", "2026-05-01T06:00Z", ["end must be after start"]),
            ("2026-05-01T18:00Z", "2026-05-01T18:00Z", ["end must be after start"]),
            ("2026-05-01T06:00", "2026-05-01T18:00Z", ["start must be timezone-aware"]),
            ("2026-05-01T06:00Z", "2026-05-01", ["end must be timezone-aware", "+02:00"]),
            ("tomorrow", "2026-05-01T18:00Z", ["start", "'tomorrow'", "ISO-8601"]),
            # The clock of the tests stands at 2026-05-01T00:00Z.
            ("2024-05-01T06:00Z", "2026-05-01T18:00Z", ["start is in the past", "2026-05-01"]),
            ("2026-05-01T06:00Z", "2026-07-01T06:00Z", ["end is too far", "2026-05-17"]),
            ("2026-08-01T06:00Z", "2026-08-02T06:00Z", ["start is too far", "seasonal"]),
        ],
    )
    async def test_a_forecast_window_no_model_covers(self, start, end, needles) -> None:
        message = await self._refused(
            "get_marine_forecast", lat=43.3, lon=5.35, start=start, end=end
        )
        assert all(needle in message for needle in needles), message

    @pytest.mark.parametrize(
        ("start", "end"),
        [
            # The start of today for a user behind the server's clock.
            ("2026-04-30T00:00-05:00", "2026-05-01T12:00-05:00"),
            # "The next sixteen days", to the last evening.
            ("2026-05-01T00:00+02:00", "2026-05-17T23:00+02:00"),
        ],
    )
    async def test_a_forecast_window_with_room_for_the_offsets(self, start, end) -> None:
        adapter = StubAdapter()
        await build_server(adapter=adapter).call_tool(
            "get_marine_forecast", {"lat": 43.3, "lon": 5.35, "start": start, "end": end}
        )
        assert adapter.fetch_calls == 1

    async def test_check_passage_holds_to_the_range_a_comparison_can_answer(self) -> None:
        args = {"waypoints": self._SEA, "departure": self._MAY.isoformat()}
        message = await self._refused(
            "check_passage", **args, latest_departure=(self._MAY + timedelta(days=15)).isoformat()
        )
        assert "latest_departure" in message and "14 days" in message
        # Fourteen days is what plan_passage compares: still answered.
        await build_server(adapter=StubAdapter()).call_tool(
            "check_passage",
            args | {"latest_departure": (self._MAY + timedelta(days=14)).isoformat()},
        )

    async def test_a_wider_step_does_not_stretch_the_range(self) -> None:
        message = await self._refused(
            "plan_passage",
            **_args(
                latest_departure=(self._MAY + timedelta(days=60)).isoformat(),
                sweep_interval_hours=24,
            ),
        )
        assert "latest_departure" in message and "14 days" in message

    @pytest.mark.parametrize(
        ("target_eta", "needle"),
        [
            ("2026-05-01T18:00", "target_eta must be timezone-aware"),
            ("ce soir", "target_eta"),
            ("2026-04-20T18:00Z", "target_eta is before the first departure"),
        ],
    )
    async def test_target_eta_is_read_before_the_sweep(self, target_eta, needle) -> None:
        message = await self._refused(
            "plan_passage",
            **_args(
                latest_departure=(self._MAY + timedelta(hours=6)).isoformat(),
                target_eta=target_eta,
            ),
        )
        assert needle in message

    @pytest.mark.parametrize("tool", ["check_passage", "plan_passage"])
    async def test_the_field_to_correct_is_named(self, tool) -> None:
        base = {"waypoints": self._SEA, "archetype": "cruiser_40ft"}
        naive = await self._refused(tool, **base, departure="2026-05-01T06:00")
        assert "departure must be timezone-aware" in naive
        backwards = await self._refused(
            tool,
            **base,
            departure=self._MAY.isoformat(),
            latest_departure=(self._MAY - timedelta(hours=1)).isoformat(),
        )
        assert "latest_departure must not be before departure" in backwards


class TestMotorBounds:
    """The motor knobs, refused by the domain rule before any fetch.

    Measured before the rule: motor_speed_kn=-5 gave duration_h=-6.37, 0
    raised "float division by zero", 1e-6 gave 31 861 827 h.
    """

    @pytest.mark.parametrize(
        ("threshold", "speed", "needle"),
        [
            (4.0, -5.0, "motor_speed_kn must be in [0.5, 30] kn, got -5.0"),
            (4.0, 0.0, "motor_speed_kn must be in [0.5, 30] kn, got 0.0"),
            (4.0, 1e-6, "motor_speed_kn must be in [0.5, 30] kn, got 1e-06"),
            (4.0, 50.0, "motor_speed_kn must be in [0.5, 30] kn, got 50.0"),
            (0.0, 5.5, "motor_threshold_kn must be in (0, 30] kn, got 0.0"),
            (-1.0, 5.5, "motor_threshold_kn must be in (0, 30] kn, got -1.0"),
            (30.5, 5.5, "motor_threshold_kn must be in (0, 30] kn, got 30.5"),
            # Alone, a knob is ignored by the engine, but a bad one is still
            # a mistake worth telling the model about.
            (None, 0.0, "motor_speed_kn must be in [0.5, 30] kn"),
        ],
    )
    async def test_out_of_range_refused_before_any_fetch(self, threshold, speed, needle) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        args = _args(motor_speed_kn=speed)
        if threshold is not None:
            args["motor_threshold_kn"] = threshold
        message = await _expect_error(server, "plan_passage", args)
        assert needle in message
        assert adapter.fetch_calls == 0

    async def test_the_bounds_themselves_plan(self) -> None:
        server = build_server(adapter=StubAdapter())
        for threshold, speed in ((30.0, 30.0), (15.0, 25.0), (0.1, 0.5), (4.0, 5.5)):
            await server.call_tool(
                "plan_passage", _args(motor_threshold_kn=threshold, motor_speed_kn=speed)
            )

    async def test_the_description_quotes_the_domain_bounds(self) -> None:
        # One source of truth: the ranges the model reads are the ones the
        # domain enforces.
        from openwind_data.routing import (
            MOTOR_SPEED_MAX_KN,
            MOTOR_SPEED_MIN_KN,
            MOTOR_THRESHOLD_MAX_KN,
        )

        tools = await build_server(adapter=StubAdapter()).list_tools()
        description = next(t for t in tools if t.name == "plan_passage").description or ""
        assert f"Range (0, {MOTOR_THRESHOLD_MAX_KN:g}]." in description
        assert f"Range [{MOTOR_SPEED_MIN_KN:g}, {MOTOR_SPEED_MAX_KN:g}]." in description
