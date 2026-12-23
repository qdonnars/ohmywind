# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Tests for the tidal-gap lookup and the notice the engine raises from it."""

from __future__ import annotations

import hashlib
import json
import math
import os
from importlib import resources
from pathlib import Path

import numpy as np
import pytest

from openwind_data.currents import tidal_gaps
from openwind_data.currents.narrow_pass import confidence_for_leg
from openwind_data.currents.tidal_gaps import (
    _in_polygon,
    tidal_gap_at,
    too_weak_passes_along,
    underestimated_pass_along,
    unknown_pass_along,
)


def test_dataset_loads_with_passes_and_at_least_one_mask() -> None:
    gaps = tidal_gaps._load()
    assert len(gaps.passes) >= 20
    assert len(gaps.rings) >= 1
    assert all(p.name for p in gaps.passes)


def test_ray_casting_honours_holes() -> None:
    outer = np.array([[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]], dtype=float)
    hole = np.array([[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]], dtype=float)
    assert _in_polygon(0.5, 0.5, outer, (hole,))
    assert not _in_polygon(2.0, 2.0, outer, (hole,))
    assert not _in_polygon(5.0, 5.0, outer, (hole,))


def test_known_passes_are_hits_and_open_water_is_not() -> None:
    # Cuxhaven roads: the Elbe entry, a gap while no German atlas is served.
    hit = tidal_gap_at(53.87, 8.70)
    assert hit is not None and hit.kind == "pass"
    assert "Elbe" in hit.zone or "Cuxhaven" in hit.zone
    assert hit.distance_km < 15
    # Pentland Firth: a famous race, only a 2 km atlas at best.
    hit = tidal_gap_at(58.70, -3.15)
    assert hit is not None and "Pentland" in hit.zone
    # Mid Bay of Biscay: nothing.
    assert tidal_gap_at(46.0, -5.0) is None
    # Mediterranean open water: nothing.
    assert tidal_gap_at(42.5, 5.5) is None


def test_pass_radius_is_a_parameter() -> None:
    assert (
        tidal_gap_at(53.87, 8.70, pass_radius_km=0.1) is None
        or tidal_gap_at(53.87, 8.70, pass_radius_km=0.1).kind == "mask"
    )


def _with_passes(monkeypatch, passes: tuple[tidal_gaps._Pass, ...]) -> None:
    gaps = tidal_gaps._Gaps(
        rings=(),
        passes=passes,
        pass_lat=np.array([p.lat for p in passes], dtype=float),
        pass_lon=np.array([p.lon for p in passes], dtype=float),
    )
    monkeypatch.setattr(tidal_gaps, "_load", lambda: gaps)


def test_unresolved_pass_names_only_the_blind_source(monkeypatch) -> None:
    # Saltstraumen as the builder would list it once NorKyst is served: the
    # 800 m grid has no cell in the 150 m channel, a 160 m nest would.
    _with_passes(
        monkeypatch,
        (
            tidal_gaps._Pass(
                "Saltstraumen", 67.2281, 14.6164, 8.0, frozenset({"norkyst_lofoten_800m"})
            ),
        ),
    )
    hit = tidal_gaps.unresolved_pass_at(67.2303, 14.6164, "norkyst_lofoten_800m")
    assert hit is not None and hit.zone == "Saltstraumen" and hit.max_spring_kt == 8.0
    assert hit.distance_km < 0.5
    assert tidal_gaps.unresolved_pass_at(67.2303, 14.6164, "norkyst_lofoten_160m") is None
    assert tidal_gaps.unresolved_pass_at(67.2303, 14.6164, None) is None
    # 3 km is the blind spot; the approach 5 km out reads the atlas as it is.
    assert tidal_gaps.unresolved_pass_at(67.27, 14.6164, "norkyst_lofoten_800m") is None
    assert (
        tidal_gaps.unresolved_pass_at(67.27, 14.6164, "norkyst_lofoten_800m", radius_km=6)
        is not None
    )


def test_unresolved_pass_walks_past_a_resolved_nearer_pass(monkeypatch) -> None:
    # Two passes within the radius: the nearer one is fine for the source,
    # the farther one is not; the farther one still answers.
    _with_passes(
        monkeypatch,
        (
            tidal_gaps._Pass("Near, resolved", 50.0, 0.0, 3.0, frozenset()),
            tidal_gaps._Pass("Far, blind", 50.02, 0.0, 6.0, frozenset({"bsh_x_926m"})),
        ),
    )
    hit = tidal_gaps.unresolved_pass_at(50.001, 0.0, "bsh_x_926m")
    assert hit is not None and hit.zone == "Far, blind"


def test_snapshot_lists_the_blind_atlases_by_label() -> None:
    # Measured by the map builder against the built atlases: NorKyst 800 m
    # has no cell in Saltstraumen's 150 m channel; MARC MANGA 700 m reads
    # 0.15 kt at the Lundy race on the edge of its domain. The Fromveur and
    # the Chenal du Four, which FINIS 250 m sees at 7.8 and 3.7 kt, stay
    # out of the snapshot altogether (a fine source covers them).
    by_name = {p.name: p for p in tidal_gaps._load().passes}
    assert "norkyst_lofoten_800m" in by_name["Saltstraumen"].unresolved_by
    assert "marc_manga_700m" in by_name["Lundy race"].unresolved_by
    assert "Passage du Fromveur" not in by_name
    assert "Chenal du Four" not in by_name
    for p in by_name.values():
        for label in p.unresolved_by:
            assert label.endswith("m") and label.rsplit("_", 1)[-1][:-1].isdigit(), (p.name, label)


def test_unresolved_pass_along_a_leg_measures_the_closest_point(monkeypatch) -> None:
    _with_passes(
        monkeypatch,
        (
            tidal_gaps._Pass(
                "Saltstraumen", 67.2281, 14.6164, 8.0, frozenset({"norkyst_lofoten_800m"})
            ),
        ),
    )
    # A leg passing 1 km north of the channel, midpoint 12 km east of it.
    hit = tidal_gaps.unresolved_pass_along(67.237, 14.40, 67.237, 15.10, "norkyst_lofoten_800m")
    assert hit is not None and hit.distance_km < 1.5
    assert tidal_gaps.unresolved_pass_at(67.237, 14.75, "norkyst_lofoten_800m") is None
    # The same leg shifted 5 km north never comes close.
    assert (
        tidal_gaps.unresolved_pass_along(67.275, 14.40, 67.275, 15.10, "norkyst_lofoten_800m")
        is None
    )
    # A leg ending short of the pass is measured from its end, not its extension.
    assert (
        tidal_gaps.unresolved_pass_along(67.2281, 14.0, 67.2281, 14.50, "norkyst_lofoten_800m")
        is None
    )
    assert (
        tidal_gaps.unresolved_pass_along(67.2281, 14.0, 67.2281, 14.58, "norkyst_lofoten_800m")
        is not None
    )


def _in_mask_plain(lon: float, lat: float) -> bool:
    """The loop the box prefilter replaced: every ring, in file order."""
    return any(_in_polygon(lon, lat, o, h) for o, h in tidal_gaps._load().rings)


def test_box_prefilter_gives_the_plain_loop_answer() -> None:
    # Points on, just inside and just outside the vertices of the largest
    # ring (the German Bight, holes included), points on its box edges, and a
    # spread over the European target area: the prefilter must never change
    # a verdict, only skip rings that could not hold the point.
    gaps = tidal_gaps._load()
    widest = max(
        range(len(gaps.rings)), key=lambda i: len(gaps.rings[i][0]) + len(gaps.rings[i][1])
    )
    outer = gaps.rings[widest][0]
    rng = np.random.default_rng(20261104)
    points = [(float(x), float(y)) for x, y in outer[::8]]
    points += [
        (float(x) + dx, float(y) + dy)
        for x, y in outer[::16]
        for dx, dy in rng.normal(0, 0.02, (2, 2))
    ]
    min_lon, min_lat, max_lon, max_lat = gaps.ring_bbox[widest]
    points += [
        (min_lon, (min_lat + max_lat) / 2),
        (max_lon, min_lat),
        ((min_lon + max_lon) / 2, max_lat),
    ]
    points += [
        (float(x), float(y))
        for x, y in zip(rng.uniform(-12, 30, 60), rng.uniform(35, 72, 60), strict=True)
    ]
    hits = 0
    for lon, lat in points:
        expected = _in_mask_plain(lon, lat)
        assert tidal_gaps._in_mask(gaps, lon, lat) == expected, (lon, lat)
        hits += expected
    assert 0 < hits < len(points)


def test_answers_are_remembered_per_snapshot(monkeypatch) -> None:
    first = tidal_gap_at(53.15, 2.85)
    assert first is not None and first.kind == "mask"
    calls = 0
    real = tidal_gaps._tidal_gap

    def counting(*args, **kwargs):
        nonlocal calls
        calls += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(tidal_gaps, "_tidal_gap", counting)
    assert tidal_gap_at(53.15, 2.85) is first
    assert calls == 0
    # Another radius is another question.
    tidal_gap_at(53.15, 2.85, pass_radius_km=1.0)
    assert calls == 1
    # A swapped snapshot starts with an empty memo, so a test that patches
    # ``_load`` never reads the answers of the real one.
    _with_passes(monkeypatch, ())
    assert tidal_gap_at(53.15, 2.85) is None


async def test_a_week_long_sweep_ray_casts_each_leg_once(monkeypatch) -> None:
    # The 2026-11 audit: a 168 h sweep re-ran the point-in-polygon test of
    # every leg against the 567 mask rings for every departure window, 97 %
    # of the CPU of a sweep (Marseille to Porquerolles 6 s, the Iroise 14 s,
    # on the one event loop of the server). Lowestoft to IJmuiden runs in
    # the mask the whole way, with a current from the global model, so every
    # leg asks. With the box prefilter and the memo a leg is ray-cast against
    # the few rings whose box holds it, once per request; before, the count
    # was windows x legs x rings scanned (about 200 000 here).
    from datetime import UTC, datetime, timedelta

    from openwind_data.routing.geometry import Point
    from openwind_data.routing.passage import estimate_passage_windows
    from openwind_data.testing import DeterministicMarineAdapter

    calls = 0
    real = tidal_gaps._in_ring

    def counting(*args, **kwargs):
        nonlocal calls
        calls += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(tidal_gaps, "_in_ring", counting)
    # A fresh snapshot, so the memo of an earlier test does not hide the cost.
    tidal_gaps._load.cache_clear()
    try:
        start = datetime(2026, 5, 14, 0, 0, tzinfo=UTC)
        reports = await estimate_passage_windows(
            [Point(52.4, 2.1), Point(52.9, 4.1)],
            start,
            start + timedelta(hours=167),
            "cruiser_30ft",
            adapter=DeterministicMarineAdapter(),
        )
    finally:
        tidal_gaps._load.cache_clear()
    assert len(reports) == 168
    legs = len(reports[0].segments)
    assert all(
        any(
            n.code == "currents.tidal_gap" and "zone > 1,5 kt" in n.params["zones"]
            for n in r.notices
        )
        for r in reports
    )
    # A leg midpoint sits in at most a handful of ring boxes (outer + holes).
    assert calls <= 20 * legs, calls


def _snapshot() -> list[dict]:
    text = resources.files("openwind_data.currents").joinpath("tidal_gaps.geojson").read_text()
    return json.loads(text)["features"]


def test_the_passes_the_engine_withholds_change_on_purpose_only() -> None:
    """The engine reads ``mask`` and ``pass`` features and nothing else.

    A ``pass`` withdraws the current of every coarse source within 3 km but
    those it is ``served_by``. This digest proves that a rebuild of the
    snapshot changed none of it. Update it with the decision that does, and
    with its line in ``docs/tidal-world/zones-inconnues.md``.
    """
    read = [f for f in _snapshot() if f["properties"]["kind"] in ("mask", "pass")]
    # The published figure is only quoted: which value goes does not read it.
    for f in read:
        f["properties"].pop("max_spring_kt", None)
    digest = hashlib.sha256(json.dumps(read, sort_keys=True).encode()).hexdigest()
    assert len(read) == 77
    assert digest == "a0c5b9c0572e8f584ae9de73a4c29889b9f47d63d0ea67b50a01f33600340caa"


@pytest.mark.parametrize(
    ("lat", "lon", "source", "fine"),
    [
        # Coarse sources: no 3 km blind spot, only the 1 km of the measure.
        (56.125, -5.6083, "cmems_nws_1500m", False),  # Dorus Mor
        (60.6993, -0.9871, "cmems_nws_1500m", False),  # Bluemull Sound
        (47.2748, -1.8889, "openmeteo_smoc", False),  # Loire, Cordemais
        # Fine sources that miss the pass by far.
        (47.6401, -3.2142, "marc_sudbzh_250m", True),  # Barre d'Étel
        (43.5291, -1.5228, "marc_aqui_250m", True),  # Adour
    ],
)
def test_a_pass_that_warns_is_no_blind_spot(lat, lon, source, fine) -> None:
    leg = (lat - 0.01, lon - 0.01, lat + 0.01, lon + 0.01)
    assert underestimated_pass_along(*leg, source) is not None
    assert unknown_pass_along(*leg, source, fine=fine) is None
    assert confidence_for_leg(*leg, source) == ("high" if fine else "medium")


def test_underestimated_pass_carries_the_published_current_and_the_ratio() -> None:
    hit = underestimated_pass_along(47.62, -3.22, 47.65, -3.209, "marc_sudbzh_250m")
    assert hit is not None and hit.zone == "Barre d'Étel"
    assert hit.max_spring_kt == 6.0
    assert hit.ratio < 0.1
    assert hit.distance_km < 0.5
    # The Raz de Sein is well held by FINIS, and nobody measured SMOC at Étel.
    assert underestimated_pass_along(48.02, -4.77, 48.05, -4.77, "marc_finis_250m") is None
    assert underestimated_pass_along(47.62, -3.22, 47.65, -3.209, "openmeteo_smoc") is None
    assert underestimated_pass_along(47.62, -3.22, 47.65, -3.209, None) is None


@pytest.mark.parametrize(
    ("ratio", "goes"), [(0.0, True), (0.24, True), (0.25, False), (0.59, False)]
)
def test_a_quarter_of_the_current_is_the_last_value_shown(monkeypatch, ratio, goes) -> None:
    none = np.empty(0)
    low = tidal_gaps._Measured("Pass", 50.0, 0.0, 6.0, {"a_x_250m": ratio})
    gaps = tidal_gaps._Gaps((), (), none, none, measured=(low,))
    monkeypatch.setattr(tidal_gaps, "_load", lambda: gaps)
    here = (50.0, 0.013, 50.0, 0.013)  # 930 m off
    assert bool(too_weak_passes_along(*here, "a_x_250m")) is goes
    # Too weak or only low, the published figure is given either way.
    assert underestimated_pass_along(*here, "a_x_250m") is not None
    assert too_weak_passes_along(50.0, 0.0145, 50.0, 0.0145, "a_x_250m") == ()  # 1035 m
    assert too_weak_passes_along(*here, "b_x_250m") == ()
    # No source: a value already withheld, to be named.
    assert bool(too_weak_passes_along(*here, None)) is goes


def test_every_too_weak_pass_on_the_way_is_named_the_strongest_first(monkeypatch) -> None:
    none = np.empty(0)
    measured = (
        tidal_gaps._Measured("Weak", 50.0, 0.0, 3.0, {"a_x_250m": 0.1}),
        tidal_gaps._Measured("Low only", 50.0, 0.05, 9.0, {"a_x_250m": 0.4}),
        tidal_gaps._Measured("Strong", 50.0, 0.1, 6.0, {"a_x_250m": 0.2}),
    )
    gaps = tidal_gaps._Gaps((), (), none, none, measured=measured)
    monkeypatch.setattr(tidal_gaps, "_load", lambda: gaps)
    found = too_weak_passes_along(50.0, -0.1, 50.0, 0.2, "a_x_250m")
    assert [p.zone for p in found] == ["Strong", "Weak"]


def test_every_measured_ratio_is_under_the_threshold() -> None:
    measured = [
        f["properties"] for f in _snapshot() if f["properties"]["kind"] == "underestimated_pass"
    ]
    assert len(measured) >= 40
    for p in measured:
        assert p["max_spring_kt"] > 0
        assert p["underestimated_by"]
        assert all(0 <= r < 0.6 for r in p["underestimated_by"].values()), p["name"]


def test_underestimated_pass_picks_the_strongest_within_the_radius(monkeypatch) -> None:
    none = np.empty(0)
    gaps = tidal_gaps._Gaps(
        rings=(),
        passes=(),
        pass_lat=none,
        pass_lon=none,
        measured=(
            tidal_gaps._Measured("Weak, on the leg", 50.0, 0.0, 3.0, {"a_x_250m": 0.4}),
            tidal_gaps._Measured("Strong, 900 m off", 50.0081, 0.05, 8.0, {"a_x_250m": 0.2}),
            tidal_gaps._Measured("Strong, resolved by it", 50.0, 0.05, 9.0, {"b_x_250m": 0.1}),
        ),
    )
    monkeypatch.setattr(tidal_gaps, "_load", lambda: gaps)
    leg = (50.0, -0.1, 50.0, 0.1)
    hit = underestimated_pass_along(*leg, "a_x_250m")
    assert hit is not None
    assert (hit.zone, hit.max_spring_kt, hit.ratio) == ("Strong, 900 m off", 8.0, 0.2)
    assert hit.distance_km == pytest.approx(0.9, abs=0.01)
    near = underestimated_pass_along(*leg, "a_x_250m", radius_km=0.5)
    assert near is not None and near.zone == "Weak, on the leg"
    # The leg, not its line: the pass lies past the end.
    assert underestimated_pass_along(50.0, -0.1, 50.0, -0.05, "a_x_250m") is None


_POINTS = Path(__file__).with_name("underestimated_points.json")


def _points_to_compare() -> list[tuple[float, float, str]]:
    """Around every measured pass, its sources and one that is not listed.

    On the pass, inside the radius, and a few metres either side of 1 km: the
    edge is where two implementations disagree. Then halfway between passes
    close enough to compete.
    """
    out = []
    measured = tidal_gaps._load().measured
    for n, m in enumerate(measured):
        k = 111.0 * math.cos(math.radians(m.lat))
        for i, source in enumerate([*sorted(m.underestimated_by), "marc_finis_250m"]):
            for j, km in enumerate((0.0, 0.6, 0.995, 1.005)):
                a = math.radians(47 * (n + 5 * i + j))
                lat, lon = m.lat + km * math.cos(a) / 111.0, m.lon + km * math.sin(a) / k
                out.append((round(lat, 6), round(lon, 6), source))
        for o in measured[n + 1 :]:
            if math.hypot((o.lat - m.lat) * 111.0, (o.lon - m.lon) * k) < 2.0:
                lat, lon = (m.lat + o.lat) / 2, (m.lon + o.lon) / 2
                for source in sorted(m.underestimated_by.keys() & o.underestimated_by.keys()):
                    out.append((round(lat, 6), round(lon, 6), source))
    return out


def test_the_web_answers_the_same_pass() -> None:
    """``underestimated_points.json`` is read here and by ``tidalGaps.test.ts``.

    The web runs its own copy of the rule on its own copy of the snapshot;
    both must name the pass the file expects. After a new snapshot, re-record
    with ``OPENWIND_REGENERATE_GOLDENS=1`` and read the diff.
    """
    answers = []
    for lat, lon, source in _points_to_compare():
        hit = underestimated_pass_along(lat, lon, lat, lon, source)
        answers.append(
            [lat, lon, source, hit and {"zone": hit.zone, "kt": hit.max_spring_kt, "r": hit.ratio}]
        )
    if os.environ.get("OPENWIND_REGENERATE_GOLDENS") == "1":
        rows = ",\n".join(json.dumps(a, ensure_ascii=False) for a in answers)
        _POINTS.write_text(f"[\n{rows}\n]\n")
    assert answers == json.loads(_POINTS.read_text())
    named = {a[3]["zone"] for a in answers if a[3]}
    assert named == {m.name for m in tidal_gaps._load().measured}
    assert sum(a[3] is None for a in answers) > 100


def test_the_web_bundles_the_same_snapshot() -> None:
    web = Path(__file__).parents[3] / "web/src/domain/tidalGaps.json"
    ours = resources.files("openwind_data.currents").joinpath("tidal_gaps.geojson")
    assert web.read_bytes() == ours.read_bytes()


@pytest.mark.parametrize(
    ("lat", "lon", "source"),
    [
        (58.70, -3.20, "cmems_nws_1500m"),  # Pentland Skerries
        (52.785, -4.79, "marc_atlne_2000m"),  # Bardsey
        (51.393, -3.145, "marc_atlne_2000m"),  # Lavernock Point, off Cardiff
        (38.2458, 15.6325, "cmems_med_4200m"),  # Messina
        (35.95, -5.60, "openmeteo_smoc"),  # Gibraltar
    ],
)
def test_a_source_checked_to_run_the_right_way_is_kept(lat, lon, source) -> None:
    here = (lat, lon, lat, lon)
    assert unknown_pass_along(*here, source, fine=False) is None
    # That source and no other: nothing was checked for the rest.
    assert unknown_pass_along(*here, "somebody_5000m", fine=False) is not None


@pytest.mark.parametrize(
    ("name", "lat", "lon", "source"),
    [
        # The stream of the source sets the wrong way for hours every day.
        ("Jack Sound", 51.735, -5.259, "marc_atlne_2000m"),
        ("Gulf of Corryvreckan", 56.155, -5.7278, "cmems_nws_1500m"),
        ("Cuan Sound", 56.2682, -5.6293, "marc_atlne_2000m"),
        ("Dursey Sound", 51.6096, -10.1568, "marc_atlne_2000m"),
        # Turns more than an hour off the published time.
        ("Merry Men of Mey (Pentland Firth)", 58.65, -3.13, "cmems_nws_1500m"),
        ("Skerries / Holyhead race (Anglesey)", 53.42, -4.61, "cmems_nws_1500m"),
    ],
)
def test_a_source_that_runs_the_wrong_way_is_withheld(name, lat, lon, source) -> None:
    hit = unknown_pass_along(lat, lon, lat, lon, source, fine=False)
    assert hit is not None and hit.zone == name


def test_a_leg_already_unknown_is_named_after_the_pass_no_source_serves(monkeypatch) -> None:
    _with_passes(
        monkeypatch,
        (
            tidal_gaps._Pass("Served, near", 50.0, 0.0, 5.0, served_by=frozenset({"a_x_1500m"})),
            tidal_gaps._Pass("Withheld, further", 50.02, 0.0, 6.0),
        ),
    )
    here = (50.0, 0.0, 50.0, 0.0)
    for source in (None, "a_x_1500m"):
        hit = unknown_pass_along(*here, source, fine=False)
        assert hit is not None and hit.zone == "Withheld, further"
    hit = unknown_pass_along(*here, None, fine=False, radius_km=1.0)
    assert hit is not None and hit.zone == "Served, near"
