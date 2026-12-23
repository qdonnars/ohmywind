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
    doubtful_gap_at,
    evaluations,
    unknown_current_at,
)
from openwind_data.currents.levels import LEVELS

ROOT = Path(__file__).parents[4]
TIDAL = ROOT / "packages/web/public/methodologie/tidal"
EVALUATION = ROOT / "docs/tidal-world/evaluation.json"

RAZ_DE_SEIN = (48.0384, -4.7717)
ETEL = (47.6401, -3.2142)


def _passes() -> list[dict]:
    return json.loads((TIDAL / "passes.json").read_text())["passes"]


def _pass(name: str) -> dict:
    return next(p for p in _passes() if p["name"] == name)


def test_a_pass_says_how_much_of_the_published_current_its_source_holds() -> None:
    p = _pass("Raz de Sein")
    assert confidence_at(p["lat"], p["lon"], "shom_c2d_560_sein") == {
        "place": "Raz de Sein",
        "basis": "published",
        "speed": {"level": "good", "error_pct": 20, "under": True},
    }
    # Two kilometres off, the race says nothing any more.
    assert confidence_at(p["lat"] + 0.018, p["lon"], "shom_c2d_560_sein") != confidence_at(
        p["lat"], p["lon"], "shom_c2d_560_sein"
    )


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


def test_a_gap_is_supposed_unless_the_comparison_says_otherwise() -> None:
    kintyre, nws = (55.30, -5.80), "cmems_nws_1500m"
    assert doubtful_gap_at(*kintyre, nws) is None  # good
    # Fair, and 1.4 times the published stream: "too weak" would be untrue.
    marsdiep = _pass("Marsdiep (Texel)")
    assert marsdiep["confidence"]["speed"] == {"level": "fair", "error_pct": 30}
    assert doubtful_gap_at(marsdiep["lat"], marsdiep["lon"], marsdiep["source"]) is None
    # Fair too, but under it: the warning stays.
    ramsey = _pass("Ramsey Sound / The Bitches")
    hit = doubtful_gap_at(ramsey["lat"], ramsey["lon"], ramsey["source"])
    assert hit is not None and hit.zone == ramsey["name"]
    hit = doubtful_gap_at(*kintyre, None)
    assert hit is not None and hit.zone == "Mull of Kintyre"
    assert doubtful_gap_at(46.0, -5.0, nws) is None  # no strong tide there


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
                {"name": "Pass", "lat": 0.5, "lon": 0.5, "ratio": {"shom_c2d_1_a": 0.7}},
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
                    "source": "shom",
                    "ratio": 0.9,
                    "wrong_way_pct": 40.0,
                    "area": [_square(0, 0, 1, 1), _square(0.2, 0.2, 0.3, 0.3)],
                },
            ],
        }
    )


def test_a_pass_wins_over_the_measured_zone_around_it(made_up: Evaluations) -> None:
    at = made_up.at
    assert at(0.5, 0.5, "shom_c2d_1_a")["basis"] == "published"
    # A sheet the pass was not judged on, or a kilometre and a half away.
    assert at(0.5, 0.5, "shom_c2d_2_b")["basis"] == "measured"
    assert at(0.5, 0.5135, "shom_c2d_1_a")["basis"] == "measured"
    assert at(0.8, 0.8, "x")["timing"] == {"level": "fair"}


def test_a_zone_stops_where_the_measurements_do(made_up: Evaluations) -> None:
    assert made_up.at(0.1, 0.1, "shom_c2d_1_a") is not None
    assert made_up.at(0.25, 0.25, "shom_c2d_1_a") is None  # a hole nobody measured
    assert made_up.at(1.1, 0.5, "shom_c2d_1_a") is None
    assert made_up.at(0.1, 0.1, "marc_finis_250m") is None


def test_a_zone_running_the_wrong_way_is_poor(made_up: Evaluations) -> None:
    assert made_up.at(0.1, 0.1, "shom_c2d_1_a")["speed"] == {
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
