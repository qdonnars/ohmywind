# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Two sources we trust, set against each other (``currents/agreement.py``)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from openwind_data.currents.agreement import _TIMES, Agreement, Sources, compare
from openwind_data.currents.confidence import Evaluations, confidence_at, sees_a_pass
from openwind_data.currents.marc_atlas import CurrentConstants, MarcAtlasRegistry
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

from .real_atlas import marc_dir, shom_dir

HOURS = np.arange(len(_TIMES)) / 2.0


def _stream(peak: float, late_h: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """An east-west tide of twelve hours."""
    return peak * np.cos(2 * np.pi * (HOURS - late_h) / 12.0), np.zeros_like(HOURS)


def test_the_ratio_is_ours_over_theirs() -> None:
    found = compare(_stream(2.0), _stream(4.0), "x")
    assert (found.ratio, found.wrong_way_pct, found.lag_min) == (pytest.approx(0.5), 0.0, 0.0)


def test_late_is_positive() -> None:
    assert compare(_stream(2.0, late_h=1.0), _stream(2.0), "x").lag_min == 60.0
    assert compare(_stream(2.0, late_h=-1.0), _stream(2.0), "x").lag_min == -60.0


def test_opposite_streams_point_apart() -> None:
    u, v = _stream(2.0)
    assert compare((-u, v), (u, v), "x").wrong_way_pct == 100.0


def test_two_weak_currents_agree_and_are_not_timed() -> None:
    found = compare(_stream(0.2), _stream(0.4), "x")
    assert (found.ratio, found.lag_min) == (1.0, None)


def _atlas(short: str, zone: str, pitch: int) -> SimpleNamespace:
    return SimpleNamespace(
        source_short=short, resolution_m=pitch, source_label=f"{short}_{zone}_{pitch}m"
    )


def _sources(shom_peak: float | None, **peaks: float) -> tuple[Sources, dict[str, SimpleNamespace]]:
    """A server where the SHOM and each atlas hold one M2 stream."""
    atlases = {
        "fine": _atlas("marc", "x", 250),
        "sister": _atlas("marc", "y", 700),
        "shelf": _atlas("cmems", "nws", 1500),
    }
    held = {k: a for k, a in atlases.items() if k in peaks}
    ms = 0.514444

    def current_of(atlas: SimpleNamespace, lat: float, lon: float) -> CurrentConstants:
        peak = next(peaks[k] for k, a in held.items() if a is atlas)
        return CurrentConstants(atlas, {"M2": (peak * ms, 0.0)}, {"M2": (0.0, 0.0)}, False)  # type: ignore[arg-type]

    marc = SimpleNamespace(
        atlases=tuple(held.values()),
        candidates=lambda lat, lon: list(held.values()),
        current_of=current_of,
    )
    t = np.array([(x - _TIMES[0]).total_seconds() / 3600 for x in _TIMES])
    wave = np.cos(2 * np.pi * t / 12.4206)
    shom = SimpleNamespace(
        locate=lambda lat, lon: None if shom_peak is None else 0,
        nearest_point=lambda lat, lon, km: None if shom_peak is None else (lat, lon),
        ref_port_keys=["BREST"],
        phases=lambda idx, times: (wave, wave),
        stream=lambda idx, phases: ((shom_peak or 0.0) * phases[0], np.zeros_like(wave)),
        source_label=lambda idx: "shom_c2d_1_a",
    )
    return Sources(marc, shom), atlases  # type: ignore[arg-type]


def test_marc_is_held_to_the_shom_first() -> None:
    on, atlases = _sources(4.0, fine=2.0, shelf=2.0)
    found = on.agreement(48.0, -5.0, atlases["fine"].source_label)
    assert found is not None and found.other == "shom_c2d_1_a"
    assert found.ratio == pytest.approx(0.5, abs=0.1)


def test_two_atlases_of_one_model_are_one_opinion() -> None:
    on, atlases = _sources(None, fine=2.0, sister=1.0)
    assert on.agreement(48.0, -5.0, atlases["fine"].source_label) is None


def test_a_cell_too_coarse_contradicts_nothing() -> None:
    on, atlases = _sources(None, fine=4.0, shelf=1.0)
    assert on.agreement(48.0, -5.0, atlases["fine"].source_label) is None
    # Between two shelf models, it does.
    on, atlases = _sources(None, sister=4.0, shelf=1.0)
    found = on.agreement(48.0, -5.0, atlases["sister"].source_label)
    assert found is not None and found.other == "cmems_nws_1500m"


class _Says:
    def __init__(self, ratio: float, wrong: float = 0.0) -> None:
        self.found = Agreement("other", ratio, wrong, 0.0)

    def agreement(self, lat: float, lon: float, source: str) -> Agreement:
        return self.found


def _level(ev: Evaluations, source: str, second: _Says | None) -> str | None:
    block = ev.at(48.0, -5.0, source, second)  # type: ignore[arg-type]
    return block and block["speed"]["level"]


def test_a_website_grades_only_what_cannot_see_the_pass() -> None:
    a_pass = {
        "name": "P",
        "lat": 48.0,
        "lon": -5.0,
        "ratio": {"marc_x_250m": 0.3, "c_y_1500m": 0.3},
    }
    ev = Evaluations.of({"passes": [a_pass], "zones": []})
    assert _level(ev, "c_y_1500m", _Says(1.0)) == "poor"
    assert _level(ev, "marc_x_250m", _Says(1.0)) == "good"
    assert _level(ev, "marc_x_250m", None) is None
    # An authority always counts.
    ev = Evaluations.of({"passes": [{**a_pass, "official": True}], "zones": []})
    assert _level(ev, "marc_x_250m", _Says(1.0)) == "poor"


def test_a_model_casts_a_doubt_on_the_shom_and_no_more() -> None:
    ev = Evaluations.of({"passes": [], "zones": []})
    assert _level(ev, "shom_c2d_1_a", None) == "good"
    assert _level(ev, "shom_c2d_1_a", _Says(3.0)) == "fair"
    assert _level(ev, "marc_x_250m", _Says(0.4)) == "poor"
    assert _level(ev, "marc_x_250m", _Says(1.0, wrong=50.0)) == "poor"


def test_the_bsh_is_held_to_its_own_forecast() -> None:
    ev = Evaluations.of(
        {"passes": [], "zones": [], "controls": {"bsh_x_90m": {"ratio": 0.86, "turn_min": 26}}}
    )
    assert ev.at(54.0, 8.5, "bsh_x_90m") == {
        "basis": "recomputed",
        "speed": {"level": "good", "error_pct": 20, "under": True},
        "timing": {"level": "good"},
    }


def test_what_sees_a_pass() -> None:
    assert sees_a_pass("shom_c2d_560_sein") and sees_a_pass("marc_finis_250m")
    assert not sees_a_pass("cmems_nws_1500m") and not sees_a_pass("openmeteo_smoc")


def test_the_map_agrees_with_the_atlases() -> None:
    """``passes.json`` where its confidence comes from two atlases."""
    on = Sources(
        MarcAtlasRegistry.from_directory(marc_dir("FINIS")),
        ShomC2dRegistry.from_directory(shom_dir()),
    )
    root = Path(__file__).resolve().parents[4]
    layer = json.loads((root / "packages/web/public/methodologie/tidal/passes.json").read_text())
    compared = [p for p in layer["passes"] if p.get("confidence", {}).get("basis") == "compared"]
    assert len(compared) > 5
    for p in compared:
        assert p["confidence"] == confidence_at(p["lat"], p["lon"], p["source"], on), p["name"]
