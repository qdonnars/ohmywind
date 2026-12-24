# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult
from openwind_data.adapters.base import (
    ForecastBundle,
    SeaPoint,
    SeaSeries,
    WindPoint,
    WindSeries,
)

from openwind_mcp_core import build_server
from openwind_mcp_core import server as server_module
from openwind_mcp_core.server import PASSAGE_DISCLAIMER


class StubAdapter:
    """Test adapter that records every fetch call.

    The fetch counter is the load-bearing assertion for the V1 surface: the
    point of merging estimate_passage + score_complexity into ``plan_passage``
    is to fetch Open-Meteo ONCE per A→B question, not twice.
    """

    def __init__(self) -> None:
        self.fetch_calls: int = 0

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        self.fetch_calls += 1
        models = models or ["meteofrance_arome_france"]
        points: list[WindPoint] = []
        t = start
        while t <= end:
            points.append(WindPoint(time=t, speed_kn=12.0, direction_deg=0.0, gust_kn=None))
            t = t + timedelta(hours=1)
        return ForecastBundle(
            lat=lat,
            lon=lon,
            start=start,
            end=end,
            wind_by_model={m: WindSeries(model=m, points=tuple(points)) for m in models},
            sea=SeaSeries(points=()),
            requested_at=start,
        )


async def _call(server: MCPServer, name: str, args: dict) -> object:
    result = await server.call_tool(name, args)
    assert isinstance(result, CallToolResult)
    return result.structured_content


_BASE_PLAN_ARGS: dict = {
    "waypoints": [{"lat": 43.30, "lon": 5.35}, {"lat": 43.00, "lon": 6.20}],
    "departure": datetime(2026, 5, 1, 6, 0, tzinfo=UTC).isoformat(),
    "archetype": "cruiser_40ft",
}


class TestBuildServer:
    def test_returns_an_mcp_server(self) -> None:
        server = build_server(adapter=StubAdapter())
        assert isinstance(server, MCPServer)

    async def test_lists_five_tools(self) -> None:
        # Four functional tools + read_me for methodology Q&A.
        # `feedback` was removed before publication: an unauthenticated,
        # unrate-limited write endpoint on a public server ingests whatever a
        # prompt injection decides to send, and we would be storing it.
        server = build_server(adapter=StubAdapter())
        tools = await server.list_tools()
        names = {t.name for t in tools}
        assert names == {
            "read_me",
            "check_passage",
            "list_boat_archetypes",
            "get_marine_forecast",
            "get_tidal_stream",
            "plan_passage",
        }


class TestReadMe:
    async def test_returns_methodology_string(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "read_me", {})
        text = out["result"] if isinstance(out, dict) and "result" in out else out
        assert isinstance(text, str)
        assert len(text) > 500  # substantive content
        # Mentions key methodology keywords
        for keyword in ["polar", "VMG", "efficiency", "AROME"]:
            assert keyword in text, f"missing keyword: {keyword}"


class TestListArchetypes:
    async def test_returns_archetypes_with_metadata(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "list_boat_archetypes", {})
        items = out["result"] if isinstance(out, dict) and "result" in out else out
        assert len(items) == 9
        names = {a["name"] for a in items}
        assert "cruiser_40ft" in names
        assert {"cruiser_20ft", "cruiser_25ft"} <= names
        for a in items:
            assert {"length_ft", "type", "category", "performance_class", "examples"} <= a.keys()


class TestPlanPassage:
    """The single workhorse tool. Replaces estimate_passage + score_complexity.
    Contract: ONE call returns timing + complexity + openwind_url, fetches
    Open-Meteo ONCE. Rich rendering moved to MCP Apps via _meta.ui resource."""

    async def test_returns_full_payload(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)

        assert {"passage", "complexity", "openwind_url"} <= out.keys()
        # html field is gone in the MCP Apps era.
        assert "html" not in out
        # Passage shape
        assert isinstance(out["passage"]["departure_time"], str)
        assert out["passage"]["archetype"] == "cruiser_40ft"
        assert len(out["passage"]["segments"]) >= 1
        # Complexity shape
        assert 1 <= out["complexity"]["level"] <= 5
        # URL always present
        assert out["openwind_url"].startswith("https://ohmywind.fr/plan?")

    async def test_no_double_fetch(self) -> None:
        # The whole point of the merge: estimate_passage fetches once per
        # sub-segment. The OLD two-tool flow (estimate_passage +
        # score_complexity) ran the whole pipeline twice → 2N fetches.
        # plan_passage scores from the same report → exactly N fetches.
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        n_segments = len(out["passage"]["segments"])
        assert adapter.fetch_calls == n_segments, (
            f"expected one fetch per segment ({n_segments}), got {adapter.fetch_calls} — "
            "score_complexity may be re-fetching"
        )

    async def test_openwind_url_uses_explicit_waypoints(self) -> None:
        # The URL encodes the user's original waypoints, not the (potentially
        # subdivided) segments — so partage SMS reproduit fidèlement la nav.
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        url = out["openwind_url"]
        assert "wpts=43.300,5.350;43.000,6.200" in url
        assert "archetype=cruiser_40ft" in url

    async def test_ui_resource_registered(self) -> None:
        # MCP Apps: the host needs to be able to fetch ui://openwind/plan-passage.
        from openwind_mcp_core.server import PLAN_UI_RESOURCE_URI

        server = build_server(adapter=StubAdapter())
        resources = await server.list_resources()
        uris = [str(r.uri) for r in resources]
        assert PLAN_UI_RESOURCE_URI in uris

    async def test_widget_loads_only_from_declared_origins(self) -> None:
        # The host enforces the resource's CSP and drops anything else without
        # a word: a script, stylesheet or tile from an undeclared origin is a
        # widget that renders without its map, or not at all.
        from openwind_mcp_core.server import PLAN_UI_RESOURCE_URI

        server = build_server(adapter=StubAdapter())
        resource = next(
            r for r in await server.list_resources() if str(r.uri) == PLAN_UI_RESOURCE_URI
        )
        declared = set(resource.meta["ui"]["csp"]["resourceDomains"])
        html = next(iter(await server.read_resource(PLAN_UI_RESOURCE_URI))).content
        loaded = set(
            re.findall(r'<script[^>]+src="(https://[^/"]+)', html)
            + re.findall(r'<link[^>]+href="(https://[^/"]+)', html)
            + re.findall(r'from "(https://[^/"]+)', html)
            + re.findall(r'"(https://[^/"]+)/\{z\}', html)
        )
        # The tile template is substituted at serve time; finding its origin
        # here is what says the substitution happened.
        assert "https://tile.openstreetmap.org" in loaded
        assert loaded <= declared

    async def test_widget_placeholders_are_all_substituted(self) -> None:
        # A placeholder left in the page is a widget loading tiles from
        # "__TILE_URL__", silently.
        from openwind_mcp_core.server import PLAN_UI_RESOURCE_URI

        server = build_server(adapter=StubAdapter())
        html = next(iter(await server.read_resource(PLAN_UI_RESOURCE_URI))).content
        assert re.search(r"__[A-Z_]+__", html) is None

    async def test_widget_says_when_the_plan_is_unavailable(self) -> None:
        # A failed call reaches the view as a result with isError and no
        # structuredContent, a cancelled one as tool-cancelled: both used to
        # leave "Chargement du plan…" on screen for ever.
        from openwind_mcp_core.server import PLAN_UI_RESOURCE_URI

        server = build_server(adapter=StubAdapter())
        html = next(iter(await server.read_resource(PLAN_UI_RESOURCE_URI))).content
        assert "Plan indisponible" in html
        assert "result.isError" in html
        assert "app.ontoolcancelled" in html

    async def test_still_declares_an_output_schema(self) -> None:
        # plan_passage returns a CallToolResult to carry its _meta; clients
        # must still get the schema they validate structuredContent against.
        server = build_server(adapter=StubAdapter())
        tool = next(t for t in await server.list_tools() if t.name == "plan_passage")
        assert tool.output_schema is not None

    async def test_text_block_is_the_payload_and_meta_the_card_facts(self) -> None:
        # The text block is the payload the model reads; what only the card
        # draws stays in _meta.
        from openwind_mcp_core.server import PLAN_UI_FACTS_META_KEY

        server = build_server(adapter=StubAdapter())
        for args in (_BASE_PLAN_ARGS, _SWEEP_ARGS):
            result = await server.call_tool("plan_passage", args)
            assert set(result.meta) == {PLAN_UI_FACTS_META_KEY}
            assert PLAN_UI_FACTS_META_KEY not in result.content[0].text
            assert json.loads(result.content[0].text) == result.structured_content
        result = await server.call_tool("plan_passage", _BASE_PLAN_ARGS)
        [route] = result.meta[PLAN_UI_FACTS_META_KEY]["routes"]
        departure = result.structured_content["passage"]["departure_time"]
        assert list(route["by_departure"]) == [departure]

    async def test_waypoints_echoed_for_the_map(self) -> None:
        # The widget's map marks the model's own waypoints, not the 10 nm
        # subdivisions the segments carry.
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert out["waypoints"] == [{"lat": 43.30, "lon": 5.35}, {"lat": 43.00, "lon": 6.20}]

    async def test_max_hs_factors_into_complexity(self) -> None:
        # max_hs_m used to be on its own tool (score_complexity); now it's
        # a kwarg on plan_passage. Confirm it still drives the score.
        server = build_server(adapter=StubAdapter())
        out_no_hs = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        out_with_hs = await _call(server, "plan_passage", {**_BASE_PLAN_ARGS, "max_hs_m": 2.5})
        assert out_no_hs["complexity"]["sea_level"] is None
        assert out_with_hs["complexity"]["sea_level"] == 4

    async def test_default_uses_auto_model(self) -> None:
        # No `model` arg → AUTO_MODEL → StubAdapter resolves on first try.
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert out["passage"]["model"] == "meteofrance_arome_france"

    async def test_min_upwind_override_changes_upwind_eta(self) -> None:
        # StubAdapter blows from the north; a due-north route is dead upwind,
        # so widening the minimum upwind angle must slow the passage (the VMG
        # optimum is pushed to a wider, slower-projecting angle).
        upwind_args = {
            **_BASE_PLAN_ARGS,
            "waypoints": [{"lat": 43.00, "lon": 5.35}, {"lat": 43.50, "lon": 5.35}],
        }
        server = build_server(adapter=StubAdapter())
        out_default = await _call(server, "plan_passage", upwind_args)
        out_wide = await _call(server, "plan_passage", {**upwind_args, "min_upwind_twa_deg": 65.0})
        assert out_wide["passage"]["duration_h"] > out_default["passage"]["duration_h"]


_SWEEP_ARGS: dict = {
    **_BASE_PLAN_ARGS,
    "latest_departure": datetime(2026, 5, 1, 9, 0, tzinfo=UTC).isoformat(),
    "sweep_interval_hours": 3,
}


class TestPlanPassageSweep:
    async def test_sweep_returns_multi_window_mode(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert out["mode"] == "multi_window"
        assert "sweep" in out
        assert "windows" in out

    async def test_sweep_window_count_matches_interval(self) -> None:
        # departure 06:00, latest 09:00, interval 3h → 2 windows: 06:00, 09:00
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert out["sweep"]["window_count"] == 2
        assert len(out["windows"]) == 2

    async def test_windows_speak_the_callers_clock(self) -> None:
        # A small model announced 22:00 UTC as a ten o'clock departure, and a
        # Monday as a Saturday: the windows carry the offset sent and the day.
        server = build_server(adapter=StubAdapter())
        out = await _call(
            server,
            "plan_passage",
            _SWEEP_ARGS
            | {
                "departure": "2026-05-01T08:00:00+02:00",
                "latest_departure": "2026-05-01T11:00:00+02:00",
            },
        )
        first = out["windows"][0]
        assert first["departure"] == "2026-05-01T08:00+02:00"
        assert first["weekday"] == "Fri"
        assert first["arrival"].endswith("+02:00")
        assert out["sweep"]["earliest"] == "2026-05-01T08:00+02:00"

    async def test_warnings_once_and_without_their_codes(self) -> None:
        # The coded notices repeat every warning line; the model reads the
        # line, the widget too.
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert "meta_notices" not in out
        assert all("notices" not in w for w in out["windows"])

    async def test_sweep_echoes_waypoints_once(self) -> None:
        # Every window sails the same line: the route travels once, at the top.
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert out["waypoints"] == [{"lat": 43.30, "lon": 5.35}, {"lat": 43.00, "lon": 6.20}]
        assert all("waypoints" not in w for w in out["windows"])

    async def test_sweep_window_shape(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        w = out["windows"][0]
        assert {
            "departure",
            "arrival",
            "duration_h",
            "distance_nm",
            "complexity",
            "conditions_summary",
            "warnings",
            "openwind_url",
        } <= w.keys()
        assert 1 <= w["complexity"]["level"] <= 5
        cs = w["conditions_summary"]
        assert {
            "tws_min_kn",
            "tws_max_kn",
            "predominant_sail_angle",
            "hs_min_m",
            "hs_max_m",
        } <= cs.keys()
        assert cs["predominant_sail_angle"] in ("pres", "travers", "largue", "portant")

    async def test_html_never_rendered_in_sweep(self) -> None:
        # html field is gone everywhere now (MCP Apps era).
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert "html" not in out
        for w in out["windows"]:
            assert "html" not in w

    async def test_each_window_has_openwind_url(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        for w in out["windows"]:
            assert w["openwind_url"].startswith("https://ohmywind.fr/plan?")
            assert "wpts=" in w["openwind_url"]

    async def test_sweep_departures_ordered_and_spaced(self) -> None:
        server = build_server(adapter=StubAdapter())
        args = {
            **_BASE_PLAN_ARGS,
            "latest_departure": datetime(2026, 5, 1, 8, 0, tzinfo=UTC).isoformat(),
            "sweep_interval_hours": 1,
        }
        out = await _call(server, "plan_passage", args)
        windows = out["windows"]
        assert len(windows) == 3  # 06:00, 07:00, 08:00
        deps = [datetime.fromisoformat(w["departure"]) for w in windows]
        for i in range(1, len(deps)):
            delta_h = (deps[i] - deps[i - 1]).total_seconds() / 3600
            assert abs(delta_h - 1.0) < 1e-9

    async def test_single_mode_backward_compatible(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert {"passage", "complexity", "openwind_url"} <= out.keys()
        assert "mode" not in out
        assert "html" not in out  # dropped in the MCP Apps migration

    async def test_target_eta_filters_windows(self) -> None:
        # With constant 12 kn from north, passage ~8h → arrival ~14:00 from 06:00
        # Requesting latest=12:00 at interval 3h → windows at 06:00, 09:00, 12:00
        # target_eta near 14:00 should keep 06:00 window (arrival closest to 14h)
        server = build_server(adapter=StubAdapter())
        args = {
            **_BASE_PLAN_ARGS,
            "latest_departure": datetime(2026, 5, 1, 12, 0, tzinfo=UTC).isoformat(),
            "sweep_interval_hours": 3,
            "target_eta": datetime(2026, 5, 1, 14, 0, tzinfo=UTC).isoformat(),
        }
        out = await _call(server, "plan_passage", args)
        assert "windows" in out
        # At least one window was evaluated
        assert len(out["windows"]) >= 1

    async def test_sweep_cap_exceeded_raises(self) -> None:

        server = build_server(adapter=StubAdapter())
        args = {
            **_BASE_PLAN_ARGS,
            "latest_departure": datetime(2026, 5, 20, 0, 0, tzinfo=UTC).isoformat(),
            "sweep_interval_hours": 1,
        }
        try:
            await _call(server, "plan_passage", args)
            raise AssertionError("expected an exception for oversized sweep")
        except Exception as exc:
            assert "at most 14 days" in str(exc)


_FORECAST_ARGS: dict = {
    "lat": 48.03,
    "lon": -4.74,
    "start": datetime(2026, 5, 1, 6, 0, tzinfo=UTC).isoformat(),
    "end": datetime(2026, 5, 1, 18, 0, tzinfo=UTC).isoformat(),
}


class SeaStubAdapter(StubAdapter):
    """The stub with a sea series carrying current and tide, as the
    composite adapter leaves it where an atlas covers the point."""

    def __init__(self, current_kn: float, tide_amplitude_m: float) -> None:
        super().__init__()
        self.current_kn = current_kn
        self.tide_amplitude_m = tide_amplitude_m

    async def fetch(self, lat, lon, start, end, models=None) -> ForecastBundle:
        bundle = await super().fetch(lat, lon, start, end, models)
        times = [p.time for p in next(iter(bundle.wind_by_model.values())).points]
        sea = tuple(
            SeaPoint(
                time=t,
                wave_height_m=0.8,
                wave_period_s=6.0,
                wave_direction_deg=270.0,
                wind_wave_height_m=None,
                swell_wave_height_m=None,
                current_speed_kn=self.current_kn,
                current_direction_to_deg=180.0,
                tide_height_m=self.tide_amplitude_m * (1 if i % 12 < 6 else -1),
                current_source="marc_finis_250m",
            )
            for i, t in enumerate(times)
        )
        return ForecastBundle(
            lat=lat,
            lon=lon,
            start=start,
            end=end,
            wind_by_model=bundle.wind_by_model,
            sea=SeaSeries(points=sea),
            requested_at=start,
        )


class TestGetMarineForecast:
    async def test_returns_serializable_bundle(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(
            server,
            "get_marine_forecast",
            {
                "lat": 43.30,
                "lon": 5.35,
                "start": datetime(2026, 5, 1, 6, 0, tzinfo=UTC).isoformat(),
                "end": datetime(2026, 5, 1, 18, 0, tzinfo=UTC).isoformat(),
            },
        )
        assert "wind" in out
        assert "meteofrance_arome_france" in out["wind"]
        table = out["wind"]["meteofrance_arome_france"]
        assert table["columns"] == ["time", "speed_kn", "direction_deg", "gust_kn"]
        assert isinstance(table["rows"][0][0], str)

    async def test_times_come_back_in_the_offset_sent(self) -> None:
        # Haiku read "09:00:00+00:00" as nine in the morning in France.
        server = build_server(adapter=StubAdapter())
        out = await _call(
            server,
            "get_marine_forecast",
            {
                "lat": 43.30,
                "lon": 5.35,
                "start": "2026-05-01T08:00:00+02:00",
                "end": "2026-05-01T20:00:00+02:00",
            },
        )
        assert out["start"] == "2026-05-01T08:00+02:00"
        assert out["wind"]["meteofrance_arome_france"]["rows"][0][0] == "2026-05-01T08:00+02:00"

    async def test_the_text_the_model_reads_is_compact(self) -> None:
        server = build_server(adapter=StubAdapter())
        result = await server.call_tool("get_marine_forecast", _FORECAST_ARGS)
        assert isinstance(result, CallToolResult)
        text = result.content[0].text
        assert "\n" not in text
        assert json.loads(text) == result.structured_content

    async def test_common_model_names_are_understood(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(
            server, "get_marine_forecast", _FORECAST_ARGS | {"models": ["arome", "gfs"]}
        )
        assert list(out["wind"]) == ["meteofrance_arome_france", "gfs_seamless"]

    async def test_an_unknown_model_fails_before_any_request(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter)
        with pytest.raises(Exception, match="use arome, icon_eu, ecmwf or gfs"):
            await server.call_tool("get_marine_forecast", _FORECAST_ARGS | {"models": ["harmonie"]})
        assert adapter.fetch_calls == 0

    async def test_auto_keeps_arome_and_adds_the_model_that_reaches_the_end(
        self, monkeypatch
    ) -> None:
        monkeypatch.setattr(server_module, "_now", lambda: datetime.now(UTC))
        # A window from now to day 4: AROME's detail for the first two days,
        # ICON-EU after, rather than two days of nulls.
        server = build_server(adapter=StubAdapter())
        now = datetime.now(UTC)
        out = await _call(
            server,
            "get_marine_forecast",
            {
                "lat": 43.30,
                "lon": 5.35,
                "start": now.isoformat(),
                "end": (now + timedelta(days=4)).isoformat(),
            },
        )
        assert list(out["wind"]) == ["meteofrance_arome_france", "icon_eu"]

    async def test_auto_skips_arome_for_a_window_it_does_not_reach(self, monkeypatch) -> None:
        monkeypatch.setattr(server_module, "_now", lambda: datetime.now(UTC))
        server = build_server(adapter=StubAdapter())
        start = datetime.now(UTC) + timedelta(days=6)
        out = await _call(
            server,
            "get_marine_forecast",
            {
                "lat": 43.30,
                "lon": 5.35,
                "start": start.isoformat(),
                "end": (start + timedelta(hours=12)).isoformat(),
            },
        )
        assert list(out["wind"]) == ["ecmwf_ifs025"]

    async def test_current_and_tide_only_where_they_matter(self) -> None:
        # The Raz de Sein runs at several knots on a 5 m range; the rade de
        # Marseille barely moves. Only the first is worth a line.
        strong = await _call(
            build_server(adapter=SeaStubAdapter(current_kn=3.2, tide_amplitude_m=2.5)),
            "get_marine_forecast",
            _FORECAST_ARGS,
        )
        assert strong["current"]["source"] == "marc_finis_250m"
        assert strong["current"]["columns"] == ["time", "speed_kn", "direction_to_deg"]
        assert strong["current"]["rows"][0][1] == 3.2
        assert strong["tide"]["rows"]
        weak = await _call(
            build_server(adapter=SeaStubAdapter(current_kn=0.1, tide_amplitude_m=0.1)),
            "get_marine_forecast",
            _FORECAST_ARGS,
        )
        assert "current" not in weak
        assert "tide" not in weak

    async def test_links_to_the_map_at_the_point(self) -> None:
        out = await _call(
            build_server(adapter=StubAdapter()), "get_marine_forecast", _FORECAST_ARGS
        )
        assert out["openwind_url"].endswith("/?center=48.0300,-4.7400&zoom=11")


_SOUTH_OF_THE_ISLAND = [
    {"lat": 43.30, "lon": 5.35},
    {"lat": 42.95, "lon": 5.80},
    {"lat": 43.00, "lon": 6.20},
]


class TestAlternatives:
    """Two ways to go, compared in one call (the Fromveur question)."""

    async def test_single_mode_compares_the_routes(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(
            server,
            "plan_passage",
            {
                **_BASE_PLAN_ARGS,
                "route_label": "Direct",
                "alternatives": [{"label": "Par le large", "waypoints": _SOUTH_OF_THE_ISLAND}],
            },
        )
        assert out["route_label"] == "Direct"
        [alt] = out["alternatives"]
        assert alt["label"] == "Par le large"
        assert alt["waypoints"] == _SOUTH_OF_THE_ISLAND
        assert alt["passage"]["distance_nm"] > out["passage"]["distance_nm"]
        assert alt["openwind_url"].startswith("https://ohmywind.fr/plan?wpts=43.300,5.350;42.950")
        assert list(out)[-2:] == ["disclaimer", "end_your_answer_with"]

    async def test_sweep_gives_each_route_the_same_departures(self) -> None:
        server = build_server(adapter=StubAdapter())
        result = await server.call_tool(
            "plan_passage",
            {**_SWEEP_ARGS, "alternatives": [{"waypoints": _SOUTH_OF_THE_ISLAND}]},
        )
        out = result.structured_content
        [alt] = out["alternatives"]
        assert alt["label"] == "Variante B"
        assert out["route_label"] == "Variante A"
        assert [w["departure"] for w in alt["windows"]] == [w["departure"] for w in out["windows"]]

    async def test_without_alternatives_nothing_changes(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert "alternatives" not in out
        assert "route_label" not in out

    async def test_at_most_two_alternatives(self) -> None:
        server = build_server(adapter=StubAdapter())
        alt = {"waypoints": _SOUTH_OF_THE_ISLAND}
        with pytest.raises(Exception, match="at most 2"):
            await server.call_tool(
                "plan_passage", {**_BASE_PLAN_ARGS, "alternatives": [alt, alt, alt]}
            )


class TestDisclaimer:
    """The usage warning ships with the numbers, in both modes.

    plan_passage hands back an ETA and a difficulty score a skipper may act on
    to decide whether to put to sea. The warning is part of the payload rather
    than documentation so it cannot be lost between the docs and the reply.
    """

    async def test_single_mode_carries_the_disclaimer(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert out["disclaimer"] == PASSAGE_DISCLAIMER

    async def test_sweep_mode_carries_the_disclaimer(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert out["disclaimer"] == PASSAGE_DISCLAIMER

    def test_disclaimer_says_the_three_things_that_matter(self) -> None:
        """Reword it freely, but keep what it is actually for: naming the tool
        as decision support, pointing at the official forecast and the charts
        it does not replace, and leaving responsibility with the skipper."""
        text = PASSAGE_DISCLAIMER.lower()
        assert "decision-support" in text
        assert "not a navigation instrument" in text
        assert "official marine forecast" in text
        assert "charts" in text
        assert "responsible" in text


class TestSweepBudget:
    """The engine widens the sweep interval when windows x segments would blow
    the simulation budget. What the payload advertises has to match what ran,
    or the client reads a spacing the departure times contradict.
    """

    async def test_reports_the_interval_actually_used(self) -> None:
        server = build_server(adapter=StubAdapter())
        # 30 waypoints -> 29 segments; 13 d at 1 h would be ~9100 simulations.
        route = [{"lat": 43.0 + i * 0.10, "lon": 5.0 + i * 0.10} for i in range(30)]
        dep = datetime(2026, 5, 1, 0, 0, tzinfo=UTC)
        out = await _call(
            server,
            "plan_passage",
            {
                "waypoints": route,
                "departure": dep.isoformat(),
                "latest_departure": (dep + timedelta(days=13)).isoformat(),
                "sweep_interval_hours": 1,
                "archetype": "cruiser_40ft",
            },
        )
        advertised = out["sweep"]["interval_hours"]
        assert advertised > 1, "expected the budget to widen the 1 h request"

        # The advertised spacing is the one between consecutive departures.
        first = datetime.fromisoformat(out["windows"][0]["departure"])
        second = datetime.fromisoformat(out["windows"][1]["departure"])
        assert (second - first) == timedelta(hours=advertised)

    async def test_says_so_in_meta_warnings(self) -> None:
        """A silently coarser sweep is a silently different answer."""
        server = build_server(adapter=StubAdapter())
        route = [{"lat": 43.0 + i * 0.10, "lon": 5.0 + i * 0.10} for i in range(30)]
        dep = datetime(2026, 5, 1, 0, 0, tzinfo=UTC)
        out = await _call(
            server,
            "plan_passage",
            {
                "waypoints": route,
                "departure": dep.isoformat(),
                "latest_departure": (dep + timedelta(days=13)).isoformat(),
                "sweep_interval_hours": 1,
                "archetype": "cruiser_40ft",
            },
        )
        assert any("élargi" in w for w in out["meta_warnings"])

    async def test_leaves_an_ordinary_sweep_alone(self) -> None:
        server = build_server(adapter=StubAdapter())
        out = await _call(server, "plan_passage", _SWEEP_ARGS)
        assert out["sweep"]["interval_hours"] == _SWEEP_ARGS["sweep_interval_hours"]
        assert not any("élargi" in w for w in out["meta_warnings"])


class _ShortForecastAdapter(StubAdapter):
    """A forecast that stops: no wind point after ``until``."""

    def __init__(self, until: datetime) -> None:
        super().__init__()
        self._until = until

    async def fetch(self, lat, lon, start, end, models=None) -> ForecastBundle:
        return await super().fetch(lat, lon, start, min(end, self._until), models)


class TestSkippedDepartures:
    """A departure past the end of the forecast has no row. Unsaid, the reader
    takes the last row for the last departure asked."""

    # 6 h apart from 06:00; the passage takes about 8 h, and the forecast
    # stops at noon the next day: the last two of seven are out of reach.
    _ARGS = {  # noqa: RUF012
        **_BASE_PLAN_ARGS,
        "latest_departure": datetime(2026, 5, 2, 18, 0, tzinfo=UTC).isoformat(),
        "sweep_interval_hours": 6,
    }

    @staticmethod
    def _server() -> MCPServer:
        return build_server(adapter=_ShortForecastAdapter(datetime(2026, 5, 2, 12, 0, tzinfo=UTC)))

    async def test_the_plan_says_how_many_and_how_many_are_left(self) -> None:
        out = await _call(self._server(), "plan_passage", self._ARGS)
        kept = out["sweep"]["window_count"]
        assert 0 < kept < 7
        [said] = [w for w in out["meta_warnings"] if "ignorée" in w]
        assert said.startswith(f"{7 - kept} fenêtre(s) ignorée(s)")
        assert f"{kept} restantes" in said

    async def test_a_target_arrival_does_not_count_as_skipped(self) -> None:
        # The rows a target arrival leaves out were computed.
        out = await _call(
            build_server(adapter=StubAdapter()),
            "plan_passage",
            self._ARGS | {"target_eta": datetime(2026, 5, 1, 14, 0, tzinfo=UTC).isoformat()},
        )
        assert out["sweep"]["window_count"] < 7
        assert not any("ignorée" in w for w in out["meta_warnings"])

    async def test_each_alternative_says_its_own(self) -> None:
        out = await _call(
            self._server(),
            "plan_passage",
            self._ARGS
            | {
                "alternatives": [
                    {
                        "label": "Par le large",
                        "waypoints": [
                            {"lat": 43.30, "lon": 5.35},
                            {"lat": 42.50, "lon": 5.70},
                            {"lat": 43.00, "lon": 6.20},
                        ],
                    }
                ]
            },
        )
        [other] = out["alternatives"]
        kept = len(other["windows"])
        assert kept < out["sweep"]["window_count"]
        [said] = other["meta_warnings"]
        assert said.startswith(f"{7 - kept} fenêtre(s) ignorée(s)")

    async def test_nothing_is_said_when_every_departure_is_there(self) -> None:
        out = await _call(build_server(adapter=StubAdapter()), "plan_passage", self._ARGS)
        assert out["sweep"]["window_count"] == 7
        assert not any("ignorée" in w for w in out["meta_warnings"])


class _WeatherServiceDown(StubAdapter):
    """The weather service does not answer: its last forecast, three hours old."""

    async def fetch(self, *args, **kwargs) -> ForecastBundle:
        return replace(
            await super().fetch(*args, **kwargs),
            outdated=True,
            requested_at=datetime(2026, 5, 1, 2, 40, tzinfo=UTC),
        )


class TestOutdatedForecast:
    """The figures look like any others: the model has to be told their age."""

    SAID = "la dernière prévision reçue, à 02:40 UTC"

    async def test_a_sweep_says_it_once(self) -> None:
        latest = datetime(2026, 5, 1, 12, 0, tzinfo=UTC).isoformat()
        out = await _call(
            build_server(adapter=_WeatherServiceDown()),
            "plan_passage",
            _BASE_PLAN_ARGS | {"latest_departure": latest},
        )
        assert sum(self.SAID in w for w in out["meta_warnings"]) == 1
        assert not any(self.SAID in x for w in out["windows"] for x in w["warnings"])

    async def test_one_passage(self) -> None:
        server = build_server(adapter=_WeatherServiceDown())
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert any(self.SAID in w for w in out["passage"]["warnings"])

    @pytest.mark.parametrize("down", [True, False])
    async def test_the_forecast_at_a_point(self, down: bool) -> None:
        out = await _call(
            build_server(adapter=_WeatherServiceDown() if down else StubAdapter()),
            "get_marine_forecast",
            {
                "lat": 43.3,
                "lon": 5.35,
                "start": "2026-05-01T08:00:00+02:00",
                "end": "2026-05-01T12:00:00+02:00",
            },
        )
        assert ("last forecast received" in out.get("warning", "")) is down
        if down:
            assert out["requested_at"] == "2026-05-01T04:40+02:00"


class _LightWindAdapter(_ShortForecastAdapter):
    """3 kn of wind, for a boat far slower than the hours were laid out for."""

    async def fetch(self, lat, lon, start, end, models=None) -> ForecastBundle:
        bundle = await super().fetch(lat, lon, start, end, models)
        return replace(
            bundle,
            wind_by_model={
                m: replace(s, points=tuple(replace(p, speed_kn=3.0) for p in s.points))
                for m, s in bundle.wind_by_model.items()
            },
        )


class TestWindPastTheForecast:
    """The boat outlasts the forecast: its last hours carry on, and it is said.

    11 h of passage, in a forecast that stops after seven.
    """

    SAID = "s'arrête avant la fin"

    async def test_one_passage(self) -> None:
        server = build_server(adapter=_LightWindAdapter(datetime(2026, 5, 1, 13, 0, tzinfo=UTC)))
        out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        assert any(self.SAID in w for w in out["passage"]["warnings"])

    async def test_only_the_departures_it_concerns(self) -> None:
        server = build_server(adapter=_LightWindAdapter(datetime(2026, 5, 2, 13, 0, tzinfo=UTC)))
        out = await _call(
            server,
            "plan_passage",
            _BASE_PLAN_ARGS
            | {
                "latest_departure": datetime(2026, 5, 2, 6, 0, tzinfo=UTC).isoformat(),
                "sweep_interval_hours": 24,
            },
        )
        said = [any(self.SAID in x for x in w["warnings"]) for w in out["windows"]]
        assert said == [False, True]


def _mask_with_a_cape() -> object:
    """Sea from 42.9 N to 43.4 N and 5.3 E to 6.3 E, a block of land from
    43.10 N to 43.20 N and 5.70 E to 5.80 E, right across the direct line of
    ``_BASE_PLAN_ARGS``."""
    import numpy as np
    from openwind_data.currents.land_mask import LandMask

    land = np.zeros((50, 100), dtype=bool)
    land[20:30, 40:50] = True
    return LandMask(
        bits=np.packbits(land, axis=1), n_lat=50, n_lon=100, lat0=42.9, lon0=5.3, pitch_deg=0.01
    )


_ROUND_THE_CAPE = [
    {"lat": 43.30, "lon": 5.35},
    {"lat": 43.30, "lon": 6.20},
    {"lat": 43.00, "lon": 6.20},
]


class TestLandCheck:
    """A route over land is refused before the first forecast request."""

    async def test_a_leg_over_land_is_refused_before_any_request(self) -> None:
        adapter = StubAdapter()
        server = build_server(adapter=adapter, land_mask=_mask_with_a_cape())
        with pytest.raises(Exception, match="no forecast was requested") as excinfo:
            await server.call_tool("plan_passage", _SWEEP_ARGS)
        assert "leg 1 (waypoint 1 to 2) runs about" in str(excinfo.value)
        assert "Redraw it at sea" in str(excinfo.value)
        # Haiku got past the refusal by moving Marseille out to sea off Cap
        # Sicié, and timed a passage twenty miles short.
        assert "never move the departure or the arrival" in str(excinfo.value)
        assert adapter.fetch_calls == 0

    async def test_the_same_trip_round_the_cape_is_planned(self) -> None:
        server = build_server(adapter=StubAdapter(), land_mask=_mask_with_a_cape())
        out = await _call(server, "plan_passage", _SWEEP_ARGS | {"waypoints": _ROUND_THE_CAPE})
        assert out["mode"] == "multi_window"

    async def test_the_check_gives_no_duration_straight_through_land(self) -> None:
        server = build_server(adapter=StubAdapter(), land_mask=_mask_with_a_cape())
        trip = {k: _BASE_PLAN_ARGS[k] for k in ("waypoints", "departure")}
        out = await _call(server, "check_passage", trip)
        assert "estimate_h" not in out and "crosses land" in out["estimate_notice"]
        out = await _call(server, "check_passage", trip | {"waypoints": _ROUND_THE_CAPE})
        assert out["estimate_h"] > 0 and "estimate_notice" not in out

    async def test_an_alternative_over_land_is_named(self) -> None:
        server = build_server(adapter=StubAdapter(), land_mask=_mask_with_a_cape())
        with pytest.raises(Exception, match='route "Au plus court": leg 1'):
            await server.call_tool(
                "plan_passage",
                _SWEEP_ARGS
                | {
                    "waypoints": _ROUND_THE_CAPE,
                    "route_label": "Par le large",
                    "alternatives": [
                        {"label": "Au plus court", "waypoints": _BASE_PLAN_ARGS["waypoints"]}
                    ],
                },
            )

    async def test_a_river_passage_can_turn_the_check_off(self) -> None:
        server = build_server(adapter=StubAdapter(), land_mask=_mask_with_a_cape())
        out = await _call(server, "plan_passage", _SWEEP_ARGS | {"inland_waterway": True})
        assert out["mode"] == "multi_window"

    async def test_without_a_mask_nothing_is_refused(self) -> None:
        out = await _call(build_server(adapter=StubAdapter()), "plan_passage", _SWEEP_ARGS)
        assert out["mode"] == "multi_window"


class TestRouteRepairDefault:
    """The route repair is off unless ``OPENWIND_ROUTE_REPAIR`` turns it on.

    ``_BASE_PLAN_ARGS`` lies in the Provence shoreline grid, so with the
    repair on its leg over the cape would be retraced at sea; without the
    variable it meets the coarse check, as it did before the repair existed.
    """

    async def test_without_the_variable_the_coarse_check_refuses(self, monkeypatch) -> None:
        from openwind_data.routing.auto_route.dispatch import RepairPool

        monkeypatch.delenv("OPENWIND_ROUTE_REPAIR", raising=False)
        adapter = StubAdapter()
        pool = RepairPool()
        server = build_server(adapter=adapter, land_mask=_mask_with_a_cape(), repair_pool=pool)
        with pytest.raises(Exception, match="no forecast was requested") as excinfo:
            await server.call_tool("plan_passage", _BASE_PLAN_ARGS)
        assert "leg 1 (waypoint 1 to 2) runs about" in str(excinfo.value)
        assert "Redraw it at sea" in str(excinfo.value)
        assert adapter.fetch_calls == 0
        # Off, a pool handed in is left alone: no grid read, no worker.
        assert pool._fine is None and pool._pool is None

    async def test_the_variable_turns_the_repair_on(self, monkeypatch) -> None:
        from openwind_data.routing.auto_route.dispatch import RepairPool

        monkeypatch.setenv("OPENWIND_ROUTE_REPAIR", "compute")
        pool = RepairPool()
        try:
            server = build_server(
                adapter=StubAdapter(), land_mask=_mask_with_a_cape(), repair_pool=pool
            )
            out = await _call(server, "plan_passage", _BASE_PLAN_ARGS)
        finally:
            pool.close()
        assert out["route_changes"]
        assert any(p.get("by_server") for p in out["waypoints"])
