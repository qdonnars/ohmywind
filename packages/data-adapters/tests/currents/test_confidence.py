# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The verdict on a current: one function, and the files written from it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from openwind_data.currents.confidence import (
    Evaluations,
    confidence_at,
    evaluations,
    unknown_current_at,
)
from openwind_data.currents.levels import LEVELS
from openwind_data.currents.tidal_gaps import underestimated_pass_along

ROOT = Path(__file__).parents[4]
TIDAL = ROOT / "packages/web/public/methodologie/tidal"
EVALUATION = ROOT / "docs/tidal-world/evaluation.json"

RAZ_DE_SEIN = (48.0384, -4.7717)
ETEL = (47.6401, -3.2142)


def _passes() -> list[dict]:
    return json.loads((TIDAL / "passes.json").read_text())["passes"]


def _pass(name: str) -> dict:
    return next(p for p in _passes() if p["name"] == name)


def test_the_shom_is_the_reference_and_is_not_graded() -> None:
    p = _pass("Raz de Sein")
    assert confidence_at(p["lat"], p["lon"], "shom_c2d_560_sein") == {
        "place": "Raz de Sein",
        "basis": "official",
        "speed": {"level": "good"},
    }
    # Where nothing was ever compared, the same.
    assert confidence_at(49.75, -1.0, "shom_c2d_561_cotentin") == {
        "basis": "official",
        "speed": {"level": "good"},
    }
    # Its hours were measured in the Fromveur, and stay said.
    f = _pass("Passage du Fromveur")
    assert confidence_at(f["lat"], f["lon"], f["source"])["timing"] == {"level": "good"}


def test_no_shom_value_is_warned_against() -> None:
    """Auray: 1.6 kt in the SHOM tables, 4 in an encyclopedia. The SHOM stands."""
    p = _pass("Rivière d'Auray (pointe du Blair)")
    at = (p["lat"], p["lon"])
    assert p["source"].startswith("shom_c2d_")
    assert underestimated_pass_along(*at, *at, p["source"]) is None
    assert underestimated_pass_along(*at, *at, "marc_atlne_2000m") is not None


def test_a_current_too_weak_to_mean_anything_has_no_confidence() -> None:
    unknown = unknown_current_at(*ETEL, "marc_sudbzh_250m")
    assert unknown is not None
    assert unknown.as_json() == {
        "zone": "Barre d'Étel",
        "reason": "too_weak",
        "fields": ["current"],
        "source": "marc_sudbzh_250m",
        "max_spring_kt": 6.0,
    }
    assert confidence_at(*ETEL, "marc_sudbzh_250m") is None


def test_a_pass_the_source_cannot_see_is_unresolved() -> None:
    p = _pass("Gulf of Corryvreckan")
    unknown = unknown_current_at(p["lat"], p["lon"], "cmems_nws_1500m")
    assert unknown is not None and unknown.reason == "unresolved"
    assert confidence_at(p["lat"], p["lon"], "cmems_nws_1500m") is None


def test_nothing_is_said_where_nothing_was_compared() -> None:
    # Off Norfolk: a strong tide on a 1.5 km grid, and nobody measured it.
    assert unknown_current_at(53.415, 1.548, "cmems_nws_1500m") is None
    assert confidence_at(53.415, 1.548, "cmems_nws_1500m") is None


def test_the_water_a_radar_saw_carries_a_confidence_and_its_hours() -> None:
    """Off Cornwall the global model answers, and the tide is regular enough to judge."""
    found = confidence_at(50.35, -5.6, "openmeteo_smoc")
    assert found == {
        "place": "Nord de la Cornouaille",
        "basis": "measured",
        "speed": {"level": "good", "error_pct": 10, "under": True},
        "timing": {"level": "good"},
    }
    # The same water, another source: nobody scored it as served.
    assert confidence_at(50.35, -5.6, "cmems_nws_1500m") is None


def _square(west: float, south: float, east: float, north: float) -> list[list[float]]:
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


@pytest.fixture
def made_up() -> Evaluations:
    return Evaluations.of(
        {
            "passes": [
                {"name": "Pass", "lat": 0.5, "lon": 0.5, "ratio": {"bsh_1_a": 0.7}},
                {
                    "name": "Timed",
                    "lat": 0.8,
                    "lon": 0.8,
                    "ratio": {"x": 1.0},
                    "late_min": {"x": 40},
                },
            ],
            "zones": [
                {
                    "place": "Zone",
                    "source": "bsh_1_a",
                    "ratio": 0.9,
                    "wrong_way_pct": 40.0,
                    "area": [_square(0, 0, 1, 1), _square(0.2, 0.2, 0.3, 0.3)],
                },
            ],
        }
    )


def test_a_pass_wins_over_the_measured_zone_around_it(made_up: Evaluations) -> None:
    at = made_up.at
    assert at(0.5, 0.5, "bsh_1_a")["basis"] == "published"
    # A kilometre and a half away.
    assert at(0.5, 0.5135, "bsh_1_a")["basis"] == "measured"
    assert at(0.8, 0.8, "x")["timing"] == {"level": "fair"}


def test_a_zone_stops_where_the_measurements_do(made_up: Evaluations) -> None:
    assert made_up.at(0.1, 0.1, "bsh_1_a") is not None
    assert made_up.at(0.25, 0.25, "bsh_1_a") is None  # a hole nobody measured
    assert made_up.at(1.1, 0.5, "bsh_1_a") is None
    assert made_up.at(0.1, 0.1, "marc_finis_250m") is None


def test_a_zone_running_the_wrong_way_is_poor(made_up: Evaluations) -> None:
    assert made_up.at(0.1, 0.1, "bsh_1_a")["speed"] == {
        "level": "poor",
        "error_pct": 10,
        "under": True,
    }


def test_a_measured_zone_is_not_its_box() -> None:
    """Five current meters do not measure the whole Bay of Biscay."""
    zone = next(
        z
        for z in evaluations().zones
        if (z.place, z.source) == ("Golfe de Gascogne", "openmeteo_smoc")
    )
    west, south, east, north = zone.bbox
    assert not zone.holds((south + north) / 2, (west + east) / 2)
    assert zone.block() is not None


def test_the_snapshot_says_what_the_published_scores_say() -> None:
    scored = json.loads(EVALUATION.read_text())["zones"]
    ours = evaluations().zones
    assert [(z["place"], z["served"]) for z in scored] == [(z.place, z.source) for z in ours]
    for s, z in zip(scored, ours, strict=True):
        served = s["sources"][s["served"]]
        assert z.ratio == pytest.approx(served["peak_pct"] / 100)
        assert z.wrong_way_pct == served["wrong_way_pct"]
        assert z.late_min == (s["timing"]["late_min"] if s["timing"]["conclusive"] else None)
        block = z.block()
        assert block is not None
        if served["wrong_way_pct"] > LEVELS.wrong_way_pct:
            assert block["speed"]["level"] == "poor"
    assert sum(z.late_min is not None for z in ours) >= 1


def test_the_map_shows_the_verdict_of_the_server() -> None:
    """``passes.json`` is written from these functions; a hand edit, or a rule
    changed without running the builder again, fails here."""
    passes = _passes()
    assert len({p["name"] for p in passes}) == len(passes) > 100
    for p in passes:
        unknown = unknown_current_at(p["lat"], p["lon"], p["source"])
        assert p.get("unknown") == (unknown and {"reason": unknown.reason}), p["name"]
        # What two atlases say of each other needs the atlases: see below.
        if p.get("confidence", {}).get("basis") != "compared":
            assert p.get("confidence") == confidence_at(p["lat"], p["lon"], p["source"]), p["name"]
        if unknown:
            assert "peak_kt" not in p


def test_the_peak_on_the_map_is_the_one_the_level_comes_from() -> None:
    gazetteer = json.loads((ROOT / "docs/tidal-world/map/gazetteer.geojson").read_text())
    high = {
        f["properties"]["name"]: f["properties"]["max_spring_high_kt"]
        for f in gazetteer["features"]
    }
    ratio = {p.name: p.ratio for p in evaluations().passes}
    for p in _passes():
        if "peak_kt" in p and "confidence" in p:
            share = ratio[p["name"]][p["source"]]
            assert p["peak_kt"] == pytest.approx(share * high[p["name"]], abs=0.11), p["name"]


def test_the_served_sources_are_sorted_by_the_water_they_serve() -> None:
    sources = json.loads((TIDAL / "served_sources.json").read_text())["sources"]
    areas = [s["area_km2"] for s in sources]
    assert areas == sorted(areas, reverse=True) and min(areas) > 0
    assert {s["id"] for s in sources if s["origin"] == "direct"} == {"smoc"}
    labels = [label for s in sources for label in s["labels"]]
    # Every source that answers at a pass has its line, and only one.
    for source in {p["source"] for p in _passes() if p["source"]}:
        assert sum(source.startswith(label) for label in labels) == 1, source
