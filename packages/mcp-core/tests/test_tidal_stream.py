# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``get_tidal_stream``: the atlas prediction at a point, with no weather request.

The questions it answers are about a pass ("when do I carry the stream
through the Fromveur?"), and the atlases answer them without Open-Meteo.
These tests hold that promise: zero upstream calls, the same cascade as a
plan, and an honest "not covered" outside every atlas.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from mcp.types import CallToolResult
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.currents.surface import GlobalParts
from openwind_data.routing.notices import notice
from openwind_data.testing import DeterministicMarineAdapter

from openwind_mcp_core import build_server
from openwind_mcp_core.server import _COMPASS, _boat_speed_named, _model_windows, _stream_periods


class StubAdapter:
    """An upstream that must never be called: it only counts."""

    def __init__(self) -> None:
        self.fetch_calls = 0

    async def fetch(self, lat, lon, start, end, models=None):
        self.fetch_calls += 1
        raise AssertionError("get_tidal_stream asked the weather upstream")


START = datetime(2026, 5, 1, 0, 0, tzinfo=UTC).isoformat()
END = datetime(2026, 5, 2, 0, 0, tzinfo=UTC).isoformat()
IN_ATLAS = {"lat": 48.355, "lon": -4.795}  # the one FINIS-like cell below
IN_THE_MED = {"lat": 43.0, "lon": 5.0}


def _write_atlas(
    root: Path,
    name: str,
    resolution_m: int,
    square: list,
    cell: tuple[float, float],
    pass_cell: tuple[float, float] | None = None,
    m2_h_amp: float = 2.05,
    **meta: object,
) -> Path:
    """One atlas of a single cell with an M2 tide and stream, as in the router tests.

    ``pass_cell``: a second cell of the same tile, where the stream runs four
    times as hard.
    """
    d = root / name
    d.mkdir()
    (d / "metadata.json").write_text(
        json.dumps(
            {
                "atlas": name,
                "rank": 2,
                "resolution_m": resolution_m,
                "constituents_h": ["M2"],
                "constituents_u": ["M2"],
                "constituents_v": ["M2"],
                "schema_version": 2,
                **meta,
            }
        )
    )
    (d / "coverage.geojson").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {"type": "Polygon", "coordinates": [square]},
                    }
                ],
            }
        )
    )
    lat, lon = cell
    # Half-degree tiles, named by their south-west corner.
    tile = d / f"tile_lat={math.floor(lat * 2) / 2:.1f}" / f"tile_lon={math.floor(lon * 2) / 2:.1f}"
    tile.mkdir(parents=True)
    cells = [(lat, lon, 1.0)] + ([(*pass_cell, 4.0)] if pass_cell else [])
    pl.DataFrame(
        [
            {
                "lat": at_lat,
                "lon": at_lon,
                "z0_hydro_m": -3.85,
                "M2_h_amp": m2_h_amp,
                "M2_h_g": 108.0,
                "M2_u_amp": 0.5 * times,
                "M2_u_g": 80.0,
                "M2_v_amp": 0.3 * times,
                "M2_v_g": 120.0,
            }
            for at_lat, at_lon, times in cells
        ]
    ).write_parquet(tile / "data.parquet")
    return root


@pytest.fixture
def atlas_dir(tmp_path: Path) -> Path:
    """A single FINIS-like cell."""
    square = [[-5.5, 47.5], [-4.5, 47.5], [-4.5, 49.0], [-5.5, 49.0], [-5.5, 47.5]]
    return _write_atlas(tmp_path, "FINIS", 250, square, (48.35, -4.80))


def _rows(table: dict) -> list[dict]:
    """A table of the answer read back as one dict per row."""
    return [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]


async def _stream(server, **args) -> dict:
    result = await server.call_tool("get_tidal_stream", {"start": START, "end": END, **args})
    assert isinstance(result, CallToolResult)
    return result.structured_content


def _server_with_atlas(atlas_dir: Path) -> tuple[object, StubAdapter]:
    upstream = StubAdapter()
    adapter = CompositeMarineAdapter(
        upstream=upstream, marc=MarcAtlasRegistry.from_directory(atlas_dir)
    )
    return build_server(adapter=adapter), upstream


async def test_inside_an_atlas_without_a_weather_request(atlas_dir: Path) -> None:
    server, upstream = _server_with_atlas(atlas_dir)
    out = await _stream(server, **IN_ATLAS)
    assert out["covered"] is True
    assert out["source"] == "marc_finis_250m"
    assert upstream.fetch_calls == 0
    first = _rows(out["points"])[0]
    assert {"time", "speed_kn", "direction_to_deg", "height_m"} <= first.keys()
    # An M2 tide: two high waters, two low waters and a few slacks in 24 h.
    assert len(out["high_waters"]) == 2
    assert len(out["low_waters"]) == 2
    assert out["slack"]


async def test_a_heading_splits_the_day_into_carrying_and_stemming(atlas_dir: Path) -> None:
    server, _ = _server_with_atlas(atlas_dir)
    out = await _stream(server, **IN_ATLAS, heading_deg=60)
    assert out["heading_deg"] == 60
    assert all(p["along_kn"] is not None for p in _rows(out["points"]))
    assert out["stream_with_you"]
    assert out["stream_against_you"]
    assert all(w["peak_kn"] > 0 for w in out["stream_with_you"])
    assert all(w["peak_kn"] < 0 for w in out["stream_against_you"])


async def test_each_period_says_which_heading_it_carries_and_which_it_slows(
    atlas_dir: Path,
) -> None:
    """The direction is served in words, and agrees with the degrees of the table."""
    server, _ = _server_with_atlas(atlas_dir)
    out = await _stream(server, **IN_ATLAS)
    assert len(out["periods"]) >= 3
    rows = _rows(out["points"])
    for period in out["periods"]:
        assert period["flows_to"] == period["carries_boats_heading"]
        flows = _COMPASS.index(period["flows_to"]) * 22.5
        assert (flows + 180) % 360 == _COMPASS.index(period["slows_boats_heading"]) * 22.5
        inside = [r for r in rows if period["start"] <= r["time"] <= period["end"]]
        assert all(abs((r["direction_to_deg"] - flows + 180) % 360 - 180) < 90 for r in inside)
        assert period["peak_kn"] == max(r["speed_kn"] for r in inside)


async def test_without_a_heading_the_answer_asks_which_way(atlas_dir: Path) -> None:
    server, _ = _server_with_atlas(atlas_dir)
    assert "which way" in (await _stream(server, **IN_ATLAS))["which_way"]
    assert "which_way" not in await _stream(server, **IN_ATLAS, heading_deg=60)


def _periods(steps: list[tuple[float | None, float | None]]) -> list[tuple[str, int, int]]:
    start = datetime(2026, 12, 23, tzinfo=UTC)
    times = [start + timedelta(hours=i) for i in range(len(steps))]
    found = _stream_periods(times, [s for s, _ in steps], [d for _, d in steps])
    return [
        (
            p["flows_to"],
            datetime.fromisoformat(p["start"]).hour,
            datetime.fromisoformat(p["end"]).hour,
        )
        for p in found
    ]


def test_a_turn_between_two_steps_starts_a_new_period() -> None:
    """No slack falls on a step: the reversal alone must cut."""
    assert _periods([(2, 45), (2, 50), (2, 225), (2, 220)]) == [
        ("north-east", 0, 1),
        ("south-west", 2, 3),
    ]


def test_a_stream_that_rotates_without_stopping_is_cut() -> None:
    assert _periods([(2, 200), (2, 220), (2, 275), (2, 285), (2, 350), (2, 10)]) == [
        ("west-south-west", 0, 3),
        ("north", 4, 5),
    ]


def test_a_stream_too_weak_to_matter_or_unknown_makes_no_period() -> None:
    assert _periods([(0.1, 45), (0.2, 50), (None, None), (0.1, 225)]) == []


def test_north_is_not_averaged_to_south() -> None:
    assert _periods([(2, 350), (2, 10), (2, 355), (2, 5)]) == [("north", 0, 3)]


async def test_outside_every_atlas_says_so(atlas_dir: Path) -> None:
    server, upstream = _server_with_atlas(atlas_dir)
    out = await _stream(server, **IN_THE_MED)
    assert out["covered"] is False
    assert "get_marine_forecast" in out["reason"]
    assert upstream.fetch_calls == 0


async def test_a_server_without_atlases_says_so() -> None:
    out = await _stream(build_server(adapter=StubAdapter()), **IN_ATLAS)
    assert out["covered"] is False
    assert "no tidal atlas" in out["reason"]


async def test_a_pass_the_atlas_reads_too_low_carries_a_warning(tmp_path: Path) -> None:
    lat, lon = 56.1212, -5.6229
    square = [
        [lon - 1, lat - 1],
        [lon + 1, lat - 1],
        [lon + 1, lat + 1],
        [lon - 1, lat + 1],
        [lon - 1, lat - 1],
    ]
    label = {"source": {"short": "cmems"}, "zone": "nws"}
    root = _write_atlas(tmp_path, "CMEMS_NWS", 1500, square, (lat, lon), **label)
    server, _ = _server_with_atlas(root)
    out = await _stream(server, lat=lat, lon=lon)
    assert "Dorus Mor: the source here holds about 52%" in out["warning"]
    assert "8 kt" in out["warning"]
    assert "stronger than these values" in out["warning"]


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (55.30, -5.80),  # Mull of Kintyre: nine tenths of the published stream
        (52.98, 4.77),  # Marsdiep: 1.4 times it
        (55.28, -5.80),  # a mile and a half off the Mull: nothing was compared
        (53.415, 1.548),  # off Norfolk, the same, far from any pass
    ],
)
async def test_without_a_low_comparison_the_atlas_is_trusted(
    tmp_path: Path, lat: float, lon: float
) -> None:
    west, east, south, north = lon - 1, lon + 1, lat - 1, lat + 1
    square = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    label = {"source": {"short": "cmems"}, "zone": "nws"}
    root = _write_atlas(tmp_path, "CMEMS_NWS", 1500, square, (lat, lon), **label)
    server, _ = _server_with_atlas(root)
    out = await _stream(server, lat=lat, lon=lon)
    assert out["covered"] is True and "warning" not in out


async def test_a_pass_the_atlas_hardly_holds_has_no_stream_but_its_tide(tmp_path: Path) -> None:
    """The Étel bar: 0.1 kt in the atlas, 6 kt published. No value, the figure, the tide."""
    lat, lon = 47.6401, -3.2142
    square = [[-4.0, 47.0], [-2.5, 47.0], [-2.5, 48.0], [-4.0, 48.0], [-4.0, 47.0]]
    # The tide of Étel's port, or the check against the published ranges drops it.
    server, upstream = _server_with_atlas(
        _write_atlas(tmp_path, "SUDBZH", 250, square, (lat, lon), m2_h_amp=1.5)
    )
    out = await _stream(server, lat=lat, lon=lon)
    assert out["covered"] is False and "points" not in out and "slack" not in out
    assert out["reason"].startswith("Barre d'Étel: unknown current")
    assert "6 kt" in out["reason"]
    assert len(out["high_waters"]) == 2
    assert upstream.fetch_calls == 0


async def test_a_mile_off_that_pass_the_answer_still_names_it(tmp_path: Path) -> None:
    lat, lon = 47.6401, -3.2142
    square = [[-4.0, 47.0], [-2.5, 47.0], [-2.5, 48.0], [-4.0, 48.0], [-4.0, 47.0]]
    server, _ = _server_with_atlas(
        _write_atlas(tmp_path, "SUDBZH", 250, square, (lat, lon), m2_h_amp=1.5)
    )
    near = await _stream(server, lat=lat - 1.5 / 60, lon=lon)
    assert near["covered"] is True
    note = near["unknown_nearby"]
    assert (
        "1.5 nm to the north" in note and "Barre d'Étel: unknown current" in note and "6 kt" in note
    )
    far = await _stream(server, lat=lat - 2.9 / 60, lon=lon)
    assert "unknown_nearby" not in far


async def test_the_forecast_there_says_it_too_rather_than_nothing(tmp_path: Path) -> None:
    lat, lon = 47.6401, -3.2142
    square = [[-4.0, 47.0], [-2.5, 47.0], [-2.5, 48.0], [-4.0, 48.0], [-4.0, 47.0]]
    marc = MarcAtlasRegistry.from_directory(
        _write_atlas(tmp_path, "SUDBZH", 250, square, (lat, lon), m2_h_amp=1.5)
    )
    adapter = CompositeMarineAdapter(upstream=DeterministicMarineAdapter(), marc=marc)
    result = await build_server(adapter=adapter).call_tool(
        "get_marine_forecast", {"lat": lat, "lon": lon, "start": START, "end": END}
    )
    forecast = result.structured_content
    assert "current" not in forecast and forecast["tide"]
    assert "6 kt" in forecast["current_unknown"]


@pytest.mark.parametrize("lost", [False, True])
async def test_the_tide_alone_is_said_wherever_the_current_is_given(
    atlas_dir: Path, tmp_path: Path, lost: bool
) -> None:
    adapter = CompositeMarineAdapter(
        upstream=DeterministicMarineAdapter(),
        marc=MarcAtlasRegistry.from_directory(atlas_dir),
        parts=GlobalParts(tmp_path / "none") if lost else None,
    )
    server = build_server(adapter=adapter)
    assert ("The tide alone" in (await _stream(server, **IN_ATLAS)).get("note", "")) is lost
    result = await server.call_tool("get_marine_forecast", {**IN_ATLAS, "start": START, "end": END})
    current = result.structured_content["current"]
    assert ("The tide alone" in current.get("note", "")) is lost


def test_a_sweep_says_the_tide_alone_once_unless_it_is_that_of_a_departure() -> None:
    def window(hour: int, *codes: str) -> dict:
        return {
            "departure": f"2026-05-01T{hour:02}:00:00+00:00",
            "warnings": list(codes),
            "notices": [{"code": c, "message": c} for c in codes],
            "complexity": {"rationale": ""},
        }

    said = "currents.tide_only"
    notes: list[str] = []
    out = _model_windows([window(8, said), window(9, said)], notes, None)
    assert notes == [said] and [w["warnings"] for w in out] == [[], []]
    notes = []
    out = _model_windows([window(8), window(9, said)], notes, None)
    assert notes == [] and [w["warnings"] for w in out] == [[], [said]]
    assert _model_windows([], notes, None) == []


async def test_the_global_model_is_no_better_at_cordemais(tmp_path: Path) -> None:
    server, _ = _server_with_atlas(tmp_path)
    out = await _stream(server, lat=47.2748, lon=-1.8889)
    assert out["covered"] is False
    assert "3 kt" in out["reason"] and "get_marine_forecast" not in out["reason"]


async def test_a_weak_tidal_stream_still_gives_the_high_waters(tmp_path: Path) -> None:
    """St Ives: the current is left to the global model, which costs a weather
    request this tool does not make. The tide of the atlas is still an answer."""
    lat, lon = 50.23, -5.5
    square = [[-6.5, 49.2], [-4.5, 49.2], [-4.5, 51.2], [-6.5, 51.2], [-6.5, 49.2]]
    server, upstream = _server_with_atlas(
        _write_atlas(tmp_path, "ATLNE", 2000, square, (lat, lon), rank=1)
    )
    out = await _stream(server, lat=lat, lon=lon)
    assert out["covered"] is False and "get_marine_forecast" in out["reason"]
    assert "points" not in out and "source" not in out
    assert out["high_waters"] and out["low_waters"]
    assert upstream.fetch_calls == 0


async def test_a_box_the_global_model_reads_better_is_not_called_uncovered(
    tmp_path: Path,
) -> None:
    """Tarifa: 4 kt of current. "No atlas covers this point" reads as no current."""
    lat, lon = 36.0, -5.6
    square = [[-6.6, 35.0], [-4.6, 35.0], [-4.6, 37.0], [-6.6, 37.0], [-6.6, 35.0]]
    server, _ = _server_with_atlas(
        _write_atlas(tmp_path, "CMEMS_IBI", 3000, square, (lat, lon), rank=0)
    )
    out = await _stream(server, lat=lat, lon=lon)
    assert out["covered"] is False
    assert "global model reads the current better" in out["reason"]


async def test_window_is_capped(atlas_dir: Path) -> None:
    server, _ = _server_with_atlas(atlas_dir)
    with pytest.raises(Exception, match="400"):
        await server.call_tool(
            "get_tidal_stream",
            {
                **IN_ATLAS,
                "start": START,
                "end": datetime(2026, 5, 20, tzinfo=UTC).isoformat(),
                "step_minutes": 5,
            },
        )


def test_a_window_of_a_single_step_is_dropped() -> None:
    # The tail of a stream that turned before the window began is no window.
    from datetime import timedelta

    from openwind_mcp_core.server import _runs

    times = [datetime(2026, 5, 1, tzinfo=UTC) + timedelta(minutes=30 * i) for i in range(6)]
    runs = _runs(times, [1.0, -0.5, -0.5, 0.8, 0.9, -0.2], lambda v: v >= 0.3)
    assert [(r["start"][11:16], r["end"][11:16]) for r in runs] == [("01:30", "02:00")]


async def test_slack_is_only_where_the_stream_nearly_stops(atlas_dir: Path) -> None:
    server, _ = _server_with_atlas(atlas_dir)
    out = await _stream(server, **IN_ATLAS)
    strongest = max(p["speed_kn"] for p in _rows(out["points"]))
    assert out["slack"]
    assert all(s["speed_kn"] <= max(0.5, 0.25 * strongest) for s in out["slack"])


async def test_a_coarse_atlas_beside_a_listed_pass_gives_no_value(tmp_path: Path) -> None:
    # Messina under a 4.2 km grid nobody compared: the cell averages a 5 kt
    # race down to 1 kt. A plan withholds that value, and so does this tool.
    square = [[15.0, 37.5], [16.0, 37.5], [16.0, 38.5], [15.0, 38.5], [15.0, 37.5]]
    server, _ = _server_with_atlas(_write_atlas(tmp_path, "MED", 4200, square, (38.25, 15.63)))
    out = await _stream(server, lat=38.255, lon=15.635)
    assert out["covered"] is False and "points" not in out
    assert "Messina" in out["reason"] and "get_marine_forecast" not in out["reason"]
    assert out["high_waters"]


async def test_a_fine_atlas_away_from_any_pass_does_not_warn(atlas_dir: Path) -> None:
    server, _ = _server_with_atlas(atlas_dir)
    out = await _stream(server, **IN_ATLAS)
    assert "warning" not in out


async def test_a_point_beside_the_pass_says_where_the_stream_is_stronger(tmp_path: Path) -> None:
    square = [[-5.5, 47.5], [-4.5, 47.5], [-4.5, 49.0], [-5.5, 49.0], [-5.5, 47.5]]
    alone, both = tmp_path / "alone", tmp_path / "both"
    alone.mkdir()
    both.mkdir()
    beside = (48.35, -4.80)
    heart = (48.375, -4.80)  # 1.5 nm north
    _write_atlas(alone, "FINIS", 250, square, beside)
    _write_atlas(both, "FINIS", 250, square, beside, pass_cell=heart)
    at = {"lat": beside[0], "lon": beside[1]}
    plain = await _stream(_server_with_atlas(alone)[0], **at)
    noted = await _stream(_server_with_atlas(both)[0], **at)
    assert "stronger_nearby" not in plain
    note = noted.pop("stronger_nearby")
    assert "to the north" in note
    # A note, nothing else: the values served are those of the point.
    assert noted == plain
    # From the heart of the pass, nothing to add.
    at_heart = await _stream(_server_with_atlas(both)[0], lat=heart[0], lon=heart[1])
    assert "stronger_nearby" not in at_heart


async def test_the_note_holds_when_the_window_asked_for_is_slack_water(tmp_path: Path) -> None:
    square = [[-5.5, 47.5], [-4.5, 47.5], [-4.5, 49.0], [-5.5, 49.0], [-5.5, 47.5]]
    root = _write_atlas(tmp_path, "FINIS", 250, square, (48.35, -4.8), pass_cell=(48.375, -4.8))
    server, _ = _server_with_atlas(root)
    slack = datetime.fromisoformat((await _stream(server, lat=48.35, lon=-4.8))["slack"][0]["time"])
    short = await _stream(
        server,
        lat=48.35,
        lon=-4.8,
        start=slack.isoformat(),
        end=(slack + timedelta(minutes=30)).isoformat(),
    )
    assert "stronger_nearby" in short


def test_the_slowest_speed_is_said_to_be_the_boats() -> None:
    line = notice("passage.light_wind", min_speed_kn="2.8").message
    assert _boat_speed_named([line, "autre"]) == [
        "vent faible : le bateau avance à 2.8 kn au plus lent, passage très lent",
        "autre",
    ]
