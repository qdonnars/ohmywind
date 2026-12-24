# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Characterisation of ``GET /api/v1/marine/marc`` and of the landing page.

The overlay endpoint had no test. It is unusual enough to deserve one: it
answers 200 even when it has nothing to give, because the web client calls it
in parallel with Open-Meteo and a 404 would only add console noise. That
"always 200, `covered` tells you the truth" contract is easy to break by
accident during a refactor, so it is pinned here.

The registries are module-level and empty in CI, which is exactly the Space's
own state when the tidal atlas dataset was not pulled. That uncovered path is
therefore the one that runs in production more often than not.
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from openwind_data.compute import ComputeGate
from openwind_data.currents.agreement import Sources
from openwind_data.currents.land_mask import LandMask as _LandMask
from openwind_data.currents.marc_atlas import MarcAtlasRegistry as _MarcAtlasRegistry
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry as _ShomC2dRegistry
from starlette.requests import Request

from openwind_api.routes import landing as landing_routes
from openwind_api.routes import marine as marine_routes

# What a request sees on ``app.state.services``. Empty by default, which is
# the state of any deployment built without the atlas dataset and the branch
# that runs in CI; the fixtures below swap a registry in. A namespace rather
# than a real ``Services`` because that one is frozen, and swapping half of it
# is exactly what these tests do.
SERVICES = SimpleNamespace(
    marc=_MarcAtlasRegistry.from_directory(""),
    shom=_ShomC2dRegistry.from_directory(""),
    land=_LandMask.empty(),
    atlas_version="d4083d02591b",
    # Nothing to compare with: what atlases say of each other is tested in the engine.
    sources=SimpleNamespace(agreement=lambda lat, lon, source: None),
    parts=None,
    compute=ComputeGate(),
)

_TIDAL = Path(__file__).parents[2] / "web/public/methodologie/tidal"

START = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
BREST = (48.39, -4.49)


class _FakeRequest:
    """What the marine handlers touch."""

    def __init__(self, params: dict[str, str] | None = None) -> None:
        self.query_params = params or {}
        self.app = SimpleNamespace(state=SimpleNamespace(services=SERVICES))

    async def receive(self) -> dict:
        return await asyncio.Future()


class _FakeAssetRequest:
    def __init__(self, asset: str) -> None:
        self.path_params = {"asset": asset}


def _params(**extra) -> dict[str, str]:
    params = {
        "lat": str(BREST[0]),
        "lon": str(BREST[1]),
        "start": START.isoformat(),
        "end": (START + timedelta(hours=6)).isoformat(),
    }
    params.update(extra)
    return params


def _payload(resp) -> dict:
    return json.loads(bytes(resp.body))


class TestLand:
    async def test_inland_point_is_refused_before_any_atlas(self, monkeypatch) -> None:
        """A field 5 km from the Elorn used to get a 700 m atlas and 0.3 kt:
        the land mask answers first, whatever the registries hold."""
        import numpy as np
        from openwind_data.currents.land_mask import pack

        # One cell of 1 degree around Brest, marked land.
        bits = pack(np.ones((1, 1), dtype=bool), lat0=48.0, lon0=-5.0, pitch_deg=1.0, source="test")
        mask = _LandMask(
            bits=bits["bits"], n_lat=1, n_lon=1, lat0=48.0, lon0=-5.0, pitch_deg=1.0, source="test"
        )
        monkeypatch.setattr(SERVICES, "land", mask)
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params()))
        assert resp.status_code == 200
        assert _payload(resp) == {
            "covered": False,
            "land": True,
            "atlas_version": "d4083d02591b",
        }
        assert resp.headers["cache-control"] == "public, max-age=86400"
        # Outside the bitmap the mask says nothing and the usual path runs.
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="43.3", lon="5.4")))
        assert "land" not in _payload(resp)


class TestLandRoute:
    """``/api/v1/marine/land``: the mask alone, for the web's spot card."""

    async def test_land_inside_the_mask_and_sea_everywhere_else(self, monkeypatch) -> None:
        import numpy as np
        from openwind_data.currents.land_mask import pack

        bits = pack(np.ones((1, 1), dtype=bool), lat0=48.0, lon0=-5.0, pitch_deg=1.0, source="test")
        mask = _LandMask(
            bits=bits["bits"], n_lat=1, n_lon=1, lat0=48.0, lon0=-5.0, pitch_deg=1.0, source="test"
        )
        monkeypatch.setattr(SERVICES, "land", mask)
        resp = await marine_routes.api_land(_FakeRequest({"lat": "48.5", "lon": "-4.4"}))
        assert resp.status_code == 200
        assert _payload(resp) == {"land": True}
        assert resp.headers["cache-control"] == "public, max-age=86400"
        # Outside the bitmap the mask never says land.
        resp = await marine_routes.api_land(_FakeRequest({"lat": "43.3", "lon": "5.4"}))
        assert _payload(resp) == {"land": False}

    async def test_a_bad_point_is_refused(self) -> None:
        resp = await marine_routes.api_land(_FakeRequest({"lat": "abc", "lon": "1"}))
        assert _payload(resp)["code"] == "invalid_query_params"
        resp = await marine_routes.api_land(_FakeRequest({"lat": "95", "lon": "1"}))
        assert _payload(resp)["code"] == "waypoint_out_of_range"


class TestUnknownZone:
    async def test_the_rance_basin_answers_unknown_whatever_the_atlases_hold(self) -> None:
        """Above the Rance tidal power plant MARC holds a dead basin (MANW) or
        a free tide (MANGA); neither is the stream EDF's orders set. The
        overlay says "unknown" so the client drops its SMOC baseline too."""
        resp = await marine_routes.api_marc_overlay(
            _FakeRequest(_params(lat="48.567", lon="-1.975"))
        )
        assert resp.status_code == 200
        body = _payload(resp)
        assert body["covered"] is False
        assert "Rance" in body["unknown"]["zone"]
        assert body["unknown"]["reason"] == "managed"
        assert body["unknown"]["fields"] == ["current", "tide"]
        # Dinard roads, seaward of the plant: the usual path.
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="48.64", lon="-2.06")))
        assert "unknown" not in _payload(resp)


class TestDeclined:
    async def test_a_weak_coarse_atlas_says_why_the_global_model_answers(
        self, tmp_path, monkeypatch
    ) -> None:
        """ATLNE off Brittany holds a 0.08 kt tide: the 2 km atlas passes, the
        global model answers with the general current, and the overlay names
        the atlas and its tide so the map can say so. The tide height is still
        the atlas's: only the current passed."""
        import polars as pl
        from openwind_data.currents.marc_atlas import MarcAtlasRegistry

        atlas = tmp_path / "ATLNE"
        tile = atlas / "tile_lat=47.0" / "tile_lon=-12.0"
        tile.mkdir(parents=True)
        (atlas / "metadata.json").write_text(
            json.dumps({"atlas": "ATLNE", "rank": 1, "resolution_m": 2000, "schema_version": 3})
        )
        ring = [[-13.0, 46.0], [-11.0, 46.0], [-11.0, 48.0], [-13.0, 48.0], [-13.0, 46.0]]
        (atlas / "coverage.geojson").write_text(
            json.dumps({"features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]})
        )
        pl.DataFrame(
            {
                "lat": [47.0],
                "lon": [-12.0],
                "M2_h_amp": [1.2],
                "M2_h_g": [100.0],
                "M2_u_amp": [0.03],
                "M2_u_g": [100.0],
                "M2_v_amp": [0.01],
                "M2_v_g": [190.0],
            }
        ).write_parquet(tile / "data.parquet")
        monkeypatch.setattr(SERVICES, "marc", MarcAtlasRegistry.from_directory(tmp_path))
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="47.0", lon="-12.0")))
        body = _payload(resp)
        assert "current_speed_kn" not in body and "current_source" not in body
        assert max(abs(h) for h in body["tide_height_m"]) > 0.8
        [declined] = body["declined"]
        assert declined["atlas"] == "ATLNE" and declined["label"] == "marc_atlne_2000m"
        assert declined["reason"] == "weak_tide" and declined["max_tide_kt"] < 0.2


class TestDeadWater:
    async def test_dead_water_of_a_coastal_atlas_answers_unknown(
        self, tmp_path, monkeypatch
    ) -> None:
        """A river beyond the model, as Rouen in MARC MANE, placed outside every
        documented zone: zero current, zero range. The overlay says
        unknown, it does not serve a zero and does not leave the client to
        its SMOC baseline."""
        import polars as pl
        from openwind_data.currents.marc_atlas import MarcAtlasRegistry

        atlas = tmp_path / "MANE"
        tile = atlas / "tile_lat=47.0" / "tile_lon=-2.5"
        tile.mkdir(parents=True)
        (atlas / "metadata.json").write_text(
            json.dumps(
                {
                    "atlas": "MANE",
                    "rank": 2,
                    "resolution_m": 250,
                    "constituents_u": ["M2"],
                    "constituents_v": ["M2"],
                    "schema_version": 3,
                }
            )
        )
        ring = [[-2.5, 47.0], [-2.0, 47.0], [-2.0, 47.5], [-2.5, 47.5], [-2.5, 47.0]]
        (atlas / "coverage.geojson").write_text(
            json.dumps({"features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]})
        )
        pl.DataFrame(
            {
                # The open sea, the river, and a harbour basin: a full tide in
                # height, no current.
                "lat": [47.30, 47.44, 47.15],
                "lon": [-2.30, -2.40, -2.15],
                "M2_h_amp": [2.5, 0.0, 2.4],
                "M2_h_g": [100.0, 0.0, 101.0],
                "M2_u_amp": [0.6, 0.0, 0.0],
                "M2_u_g": [100.0, 0.0, 0.0],
                "M2_v_amp": [0.2, 0.0, 0.0],
                "M2_v_g": [190.0, 0.0, 0.0],
                "z0_hydro_m": [-3.0, None, -2.9],
            }
        ).write_parquet(tile / "data.parquet")
        monkeypatch.setattr(SERVICES, "marc", MarcAtlasRegistry.from_directory(tmp_path))
        body = _payload(
            await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="47.44", lon="-2.40")))
        )
        assert body == {
            "covered": False,
            "unknown": {"zone": None, "reason": "model_edge", "fields": ["current", "tide"]},
            "atlas_version": "d4083d02591b",
        }
        alive = _payload(
            await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="47.30", lon="-2.30")))
        )
        assert alive["covered"] is True and alive["current_source"] == "marc_mane_250m"
        basin = _payload(
            await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="47.15", lon="-2.15")))
        )
        assert basin["covered"] is True
        assert basin["unknown"] == {"zone": None, "reason": "model_edge", "fields": ["current"]}
        assert max(abs(h) for h in basin["tide_height_m"]) > 1.0
        assert basin["z0_hydro_m"] is not None
        assert "current_speed_kn" not in basin and "current_source" not in basin


class TestExplain:
    """``/api/v1/marine/marc/explain``: the card's audit, from the cascade itself."""

    def _get(self, lat: str, lon: str):
        return marine_routes.api_marc_explain(_FakeRequest({"lat": lat, "lon": lon}))

    async def test_open_water_without_atlases_is_the_global_model(self) -> None:
        body = _payload(await self._get("46.0", "-12.0"))
        assert body["answer"] == {
            "kind": "global",
            "source": "openmeteo_smoc",
            "confidence": "medium",
        }
        assert body["atlases"] == [] and body["plan"] == {}

    async def test_the_rance_is_unknown_with_its_zone(self) -> None:
        body = _payload(await self._get("48.567", "-1.975"))
        assert body["answer"]["kind"] == "unknown" and "Rance" in body["answer"]["zone"]
        assert body["answer"]["reason"] == "managed"
        assert all(a["decision"] not in ("used", "dead_water") for a in body["atlases"])

    async def test_a_coarse_source_beside_a_listed_pass_reads_unknown_on_a_plan(self) -> None:
        # Messina, global model answering: a leg here gets "unknown".
        body = _payload(await self._get("38.2458", "15.6325"))
        assert body["answer"]["kind"] == "global"
        assert "Messina" in body["plan"]["blind_pass"]["name"]

    async def test_a_weak_coarse_atlas_is_listed_with_its_decision(
        self, tmp_path, monkeypatch
    ) -> None:
        import polars as pl
        from openwind_data.currents.marc_atlas import MarcAtlasRegistry

        atlas = tmp_path / "ATLNE"
        tile = atlas / "tile_lat=47.0" / "tile_lon=-12.0"
        tile.mkdir(parents=True)
        (atlas / "metadata.json").write_text(
            json.dumps({"atlas": "ATLNE", "rank": 1, "resolution_m": 2000, "schema_version": 3})
        )
        ring = [[-13.0, 46.0], [-11.0, 46.0], [-11.0, 48.0], [-13.0, 48.0], [-13.0, 46.0]]
        (atlas / "coverage.geojson").write_text(
            json.dumps({"features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]})
        )
        pl.DataFrame(
            {
                "lat": [47.0],
                "lon": [-12.0],
                "M2_h_amp": [1.2],
                "M2_h_g": [100.0],
                "M2_u_amp": [0.03],
                "M2_u_g": [100.0],
                "M2_v_amp": [0.01],
                "M2_v_g": [190.0],
            }
        ).write_parquet(tile / "data.parquet")
        monkeypatch.setattr(SERVICES, "marc", MarcAtlasRegistry.from_directory(tmp_path))
        resp = await self._get("47.0", "-12.0")
        body = _payload(resp)
        assert body["answer"]["kind"] == "global"
        [atlne] = body["atlases"]
        assert (atlne["atlas"], atlne["decision"]) == ("ATLNE", "weak_tide")
        assert atlne["max_tide_kt"] < 0.2
        assert resp.headers["cache-control"] == "public, max-age=86400"

    async def test_a_bad_point_is_refused(self) -> None:
        resp = await self._get("95", "0")
        assert resp.status_code == 422  # waypoint_out_of_range, as the overlay


ETEL_BAR = (47.6395, -3.2105)
GIRONDE_BAR = (45.6026, -1.2247)


def _write_one_cell_atlas(
    root, name: str, rank: int, resolution_m: int, lat: float, lon: float, u_ms: float = 0.2
):
    """An atlas whose one cell, at (lat, lon), holds 0.4 kt of M2 by default."""
    import math

    import polars as pl

    atlas = root / name
    tile = (
        atlas
        / f"tile_lat={math.floor(lat * 2) / 2:.1f}"
        / f"tile_lon={math.floor(lon * 2) / 2:.1f}"
    )
    tile.mkdir(parents=True)
    (atlas / "metadata.json").write_text(
        json.dumps({"atlas": name, "rank": rank, "resolution_m": resolution_m, "schema_version": 3})
    )
    w, s, e, n = lon - 1, lat - 1, lon + 1, lat + 1
    ring = [[w, s], [e, s], [e, n], [w, n], [w, s]]
    (atlas / "coverage.geojson").write_text(
        json.dumps({"features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]})
    )
    row = {"lat": lat, "lon": lon, "M2_h_amp": 1.5, "M2_h_g": 100.0}
    row |= {"M2_u_amp": u_ms, "M2_u_g": 100.0, "M2_v_amp": 0.05, "M2_v_g": 190.0}
    pl.DataFrame({k: [v] for k, v in row.items()}).write_parquet(tile / "data.parquet")
    return _MarcAtlasRegistry.from_directory(root)


class TestUnderestimated:
    """A pass the source reads far too low: the values stand, the field says so."""

    async def _both(self, lat: float, lon: float) -> tuple[dict, dict]:
        params = _params(lat=str(lat), lon=str(lon))
        overlay = _payload(await marine_routes.api_marc_overlay(_FakeRequest(params)))
        explain = _payload(await marine_routes.api_marc_explain(_FakeRequest(params)))
        return overlay, explain

    async def test_the_etel_bar_under_sudbzh(self, tmp_path, monkeypatch) -> None:
        """2 % of the published current: the value goes, the height and the figure stay."""
        lat, lon = ETEL_BAR
        registry = _write_one_cell_atlas(tmp_path, "SUDBZH", 2, 250, lat, lon)
        monkeypatch.setattr(SERVICES, "marc", registry)
        overlay, explain = await self._both(lat, lon)
        assert overlay["covered"] and overlay["tide_height_m"]
        assert "current_speed_kn" not in overlay and "current_source" not in overlay
        assert overlay["unknown"] == {
            "zone": "Barre d'Étel",
            "reason": "too_weak",
            "fields": ["current"],
            "source": "marc_sudbzh_250m",
            "max_spring_kt": 6.0,
        }
        assert overlay["underestimated"]["zone"] == "Barre d'Étel"
        assert overlay["underestimated"]["max_spring_kt"] == 6.0
        assert 0 <= overlay["underestimated"]["ratio"] < 0.1
        assert "confidence" not in overlay and "confidence" not in explain
        for key in ("unknown", "underestimated", "atlas_version"):
            assert explain[key] == overlay[key]
        # The card still names what would have answered.
        assert explain["answer"]["source"] == "marc_sudbzh_250m"
        assert explain["plan"] == {}

        # Two kilometres off the bar, the same atlas is taken at its word.
        overlay, explain = await self._both(lat - 0.02, lon)
        assert max(overlay["current_speed_kn"]) > 0.1
        for body in (overlay, explain):
            assert "underestimated" not in body and "unknown" not in body

    async def test_a_low_value_that_stands(self, tmp_path, monkeypatch) -> None:
        """The bar of the Gironde under AQUI, 40 %: value, warning and a poor level."""
        lat, lon = GIRONDE_BAR
        registry = _write_one_cell_atlas(tmp_path, "AQUI", 2, 250, lat, lon)
        monkeypatch.setattr(SERVICES, "marc", registry)
        overlay, explain = await self._both(lat, lon)
        assert overlay["current_speed_kn"] and "unknown" not in overlay
        assert overlay["underestimated"]["max_spring_kt"] == 4.5
        assert overlay["confidence"]["basis"] == "published"
        assert overlay["confidence"]["speed"] == {
            "level": "poor",
            "error_pct": 100,
            "error_over": True,
            "under": True,
        }
        assert explain["confidence"] == overlay["confidence"]

    async def test_the_global_model_gone_too_at_cordemais(self) -> None:
        """No atlas: the client would fall back to a model that holds a fifth of it."""
        overlay, explain = await self._both(47.2748, -1.8889)
        assert overlay["covered"] is False
        assert overlay["unknown"]["reason"] == "too_weak"
        assert overlay["unknown"]["source"] == "openmeteo_smoc"
        assert overlay["underestimated"]["max_spring_kt"] == 3.0
        assert explain["unknown"] == overlay["unknown"]

    async def test_silent_where_the_source_is_blind(self, tmp_path, monkeypatch) -> None:
        # Jack Sound under ATLNE 2 km: measured at half the published stream,
        # but it sets the wrong way for hours every day, so it reads "unknown".
        lat, lon = 51.735, -5.259
        monkeypatch.setattr(
            SERVICES, "marc", _write_one_cell_atlas(tmp_path, "ATLNE", 1, 2000, lat, lon, 0.6)
        )
        overlay, explain = await self._both(lat, lon)
        assert "current_speed_kn" not in overlay and overlay["tide_height_m"]
        assert overlay["unknown"]["reason"] == "unresolved"
        assert overlay["unknown"]["source"] == "marc_atlne_2000m"
        assert explain["plan"]["blind_pass"]["name"] == "Jack Sound"
        assert "underestimated" not in overlay and "underestimated" not in explain

    @pytest.mark.parametrize(
        ("lat", "lon", "source"),
        [
            (53.415, 1.548, "cmems_nws_1500m"),  # off Norfolk, nothing compared
            (55.28, -5.80, "cmems_nws_1500m"),  # beside the Mull of Kintyre, the same
            (55.30, -5.80, "cmems_nws_1500m"),  # the Mull itself, good
        ],
    )
    async def test_no_warning_without_a_comparison(self, monkeypatch, lat, lon, source) -> None:
        monkeypatch.setattr(SERVICES, "marc", _Answering(source))
        body, _ = marine_routes.explain_point(SERVICES, lat, lon)
        assert body["answer"]["source"] == source
        assert body["plan"] == {}
        assert "underestimated" not in body and "unknown" not in body

    async def test_a_pass_measured_weak_warns_and_a_blind_one_is_unknown(self, monkeypatch) -> None:
        monkeypatch.setattr(SERVICES, "marc", _Answering("cmems_nws_1500m"))
        pentland, _ = marine_routes.explain_point(SERVICES, 58.70, -3.20)
        assert pentland["underestimated"]["max_spring_kt"] == 16.0
        assert "unknown" not in pentland
        corryvreckan, _ = marine_routes.explain_point(SERVICES, 56.155, -5.7278)
        assert "Corryvreckan" in corryvreckan["plan"]["blind_pass"]["name"]
        assert corryvreckan["unknown"]["reason"] == "unresolved"


class TestConfidence:
    async def test_water_a_radar_measured_without_any_atlas(self) -> None:
        """``covered`` is false off Cornwall: the global model answers, and was judged."""
        params = _params(lat="50.35", lon="-5.6")
        overlay = _payload(await marine_routes.api_marc_overlay(_FakeRequest(params)))
        assert overlay["covered"] is False
        assert overlay["confidence"] == {
            "place": "Nord de la Cornouaille",
            "basis": "measured",
            "speed": {"level": "good", "error_pct": 10, "under": True},
            "timing": {"level": "good"},
        }
        explain = _payload(await marine_routes.api_marc_explain(_FakeRequest(params)))
        assert explain["confidence"] == overlay["confidence"]

    async def test_nothing_measured_nothing_said(self) -> None:
        overlay = _payload(
            await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="46.0", lon="-12.0")))
        )
        assert "confidence" not in overlay and "unknown" not in overlay

    async def test_the_card_of_a_pass_says_what_the_map_shows(self, monkeypatch) -> None:
        """``passes.json`` against ``/explain``, at every pass, the source it names answering."""
        passes = json.loads((_TIDAL / "passes.json").read_text())["passes"]
        for p in passes:
            monkeypatch.setattr(SERVICES, "marc", _Answering(p["source"]))
            monkeypatch.setattr(SERVICES, "shom", _Answering(p["source"]))
            body, _ = marine_routes.explain_point(SERVICES, p["lat"], p["lon"])
            assert body["answer"]["source"] == p["source"], p["name"]
            # One source at a time here: two that agree need the real atlases.
            if p.get("confidence", {}).get("basis") != "compared":
                assert body.get("confidence") == p.get("confidence"), p["name"]
            unknown = body.get("unknown")
            assert (unknown and {"reason": unknown["reason"]}) == p.get("unknown"), p["name"]

    @pytest.mark.skipif(
        not os.environ.get("MARC_ATLAS_DIR"), reason="needs the real atlases (MARC_ATLAS_DIR)"
    )
    async def test_the_real_atlases_answer_at_a_pass_what_the_map_names(self, monkeypatch) -> None:
        root = os.environ["MARC_ATLAS_DIR"]
        monkeypatch.setattr(SERVICES, "marc", _MarcAtlasRegistry.from_directory(root))
        monkeypatch.setattr(SERVICES, "shom", _ShomC2dRegistry.from_directory(root))
        monkeypatch.setattr(SERVICES, "sources", Sources(SERVICES.marc, SERVICES.shom))
        for p in json.loads((_TIDAL / "passes.json").read_text())["passes"]:
            body, _ = marine_routes.explain_point(SERVICES, p["lat"], p["lon"])
            assert body["answer"].get("source") == p["source"], p["name"]
            assert body.get("confidence") == p.get("confidence"), p["name"]
            unknown = body.get("unknown")
            assert (unknown and {"reason": unknown["reason"]}) == p.get("unknown"), p["name"]


class _Answering:
    """Both registries at once, answering with one label wherever asked."""

    def __init__(self, source: str) -> None:
        self._source = source
        self._shom = source.startswith("shom_")
        self.atlases = () if self._shom or source == "openmeteo_smoc" else (source,)

    def covers(self, lat: float, lon: float) -> bool:
        return self._shom

    def nearest_km(self, lat: float, lon: float) -> float | None:
        return 0.1 if self._shom else None

    def predict_current_series(self, lat: float, lon: float, times: list) -> tuple:
        return [0.0], [0.0], self._source

    def explain(self, lat: float, lon: float) -> list:
        atlas = SimpleNamespace(name="X", source_label=self._source, rank=1, resolution_m=250)
        return [SimpleNamespace(atlas=atlas, decision="used", max_tide_kt=None, box=None)]


class TestUncoveredPath:
    async def test_answers_200_rather_than_404_when_it_has_nothing(self) -> None:
        # The client fires this alongside its Open-Meteo call and simply keeps
        # the SMOC baseline when covered is false. A 404 here would be noise.
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params()))
        assert resp.status_code == 200
        assert _payload(resp)["covered"] is False

    async def test_says_why_when_no_atlas_is_loaded(self) -> None:
        # Distinguishes "this Space has no dataset" from "this point is
        # outside coverage", which are very different things to debug.
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params()))
        payload = _payload(resp)
        if not SERVICES.marc.atlases:
            assert payload["reason"] == "no atlas dataset loaded on this Space"

    async def test_uncovered_answers_are_cached(self) -> None:
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params()))
        assert "max-age" in resp.headers["cache-control"]


class TestRejectedQueries:
    @pytest.mark.parametrize("param", ["lat", "lon", "start", "end"])
    async def test_missing_required_param(self, param) -> None:
        params = _params()
        del params[param]
        resp = await marine_routes.api_marc_overlay(_FakeRequest(params))
        assert resp.status_code == 422
        assert "missing or invalid query params" in _payload(resp)["error"]

    async def test_unparseable_coordinates(self) -> None:
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="north")))
        assert resp.status_code == 422

    async def test_out_of_range_coordinates(self) -> None:
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(lat="120.0")))
        assert resp.status_code == 422

    async def test_end_before_start(self) -> None:
        resp = await marine_routes.api_marc_overlay(
            _FakeRequest(_params(end=(START - timedelta(hours=1)).isoformat()))
        )
        assert resp.status_code == 422
        assert _payload(resp)["error"] == "end must be after start"

    async def test_window_longer_than_a_month(self) -> None:
        # Guards the series length: the handler materialises one entry per
        # step over the whole window.
        resp = await marine_routes.api_marc_overlay(
            _FakeRequest(_params(end=(START + timedelta(days=31)).isoformat()))
        )
        assert resp.status_code == 422
        assert "at most 30 days" in _payload(resp)["error"]

    @pytest.mark.parametrize("step", ["4", "361"])
    async def test_step_outside_the_allowed_range(self, step) -> None:
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(step_minutes=step)))
        assert resp.status_code == 422
        assert "between 5 and 360" in _payload(resp)["error"]

    async def test_non_integer_step(self) -> None:
        resp = await marine_routes.api_marc_overlay(_FakeRequest(_params(step_minutes="hourly")))
        assert resp.status_code == 422
        assert "must be an integer" in _payload(resp)["error"]

    async def test_too_many_steps_for_one_call(self) -> None:
        # The window and the step were each bounded, their product was not:
        # 30 days at a 5-minute step is 8641 instants, and the SHOM predictor
        # runs a Python loop per instant on the event loop (~1 ms each), so
        # one request could block the single worker for ~9 s, MCP included.
        resp = await marine_routes.api_marc_overlay(
            _FakeRequest(_params(end=(START + timedelta(days=30)).isoformat(), step_minutes="5"))
        )
        assert resp.status_code == 422
        error = _payload(resp)["error"]
        assert f"at most {marine_routes.MAX_MARC_STEPS}" in error
        assert "step_minutes" in error

    async def test_a_month_of_hourly_steps_is_still_allowed(self) -> None:
        # 721 instants: the longest window the web app asks for, and the shape
        # the 30-day ceiling was written to permit. It must stay under the
        # step ceiling or the two rules contradict each other.
        resp = await marine_routes.api_marc_overlay(
            _FakeRequest(_params(end=(START + timedelta(days=30)).isoformat()))
        )
        assert resp.status_code == 200

    async def test_the_step_ceiling_is_checked_before_any_prediction(self) -> None:
        # Cheap-check-first: an over-sized request must cost arithmetic, not a
        # registry lookup followed by a series materialisation.
        called = False

        class _ExplodingRegistry:
            atlases = ()

            def cell_at(self, *_args):
                nonlocal called
                called = True
                raise AssertionError("coverage lookup ran on a rejected request")

        original = SERVICES.marc
        SERVICES.marc = _ExplodingRegistry()
        try:
            resp = await marine_routes.api_marc_overlay(
                _FakeRequest(
                    _params(end=(START + timedelta(days=30)).isoformat(), step_minutes="5")
                )
            )
        finally:
            SERVICES.marc = original
        assert resp.status_code == 422
        assert called is False


class TestNaiveTimestamps:
    async def test_naive_timestamps_are_read_as_utc_not_rejected(self) -> None:
        # Clients do send naive timestamps; assuming UTC beats a 422 here.
        resp = await marine_routes.api_marc_overlay(
            _FakeRequest(
                _params(
                    start="2026-05-01T06:00:00",
                    end="2026-05-01T12:00:00",
                )
            )
        )
        assert resp.status_code == 200


class TestCoverage:
    """``GET /api/v1/marine/marc/coverage``: where it is worth asking at all.

    The overlay answers 200 with ``covered: false`` outside coverage, once per
    corridor point. A Mediterranean plan measured 14 such answers out of 14
    calls. This endpoint exists so the client can skip them, which only works
    if the boxes are complete, ordered, and cheap to cache.
    """

    class _StubMarcAtlas:
        def __init__(self, name, bbox, cells=(), rank=2, resolution_m=250, source_short="marc"):
            self.name = name
            self.bbox = bbox
            self.cells = tuple(cells)
            self.rank = rank
            self.resolution_m = resolution_m
            self.source_short = source_short
            self.confidence = "high" if resolution_m <= 1000 else "medium"
            self.source_label = f"{source_short}_{name.lower()}_{resolution_m}m"
            self.built_at = None
            self.record_end = None

    class _StubMarcRegistry:
        def __init__(self, atlases):
            self.atlases = tuple(atlases)

        def coverage_cells(self):
            return tuple((a.name, a.cells) for a in self.atlases)

    class _StubShomRegistry:
        def __init__(self, zones):
            self._zones = tuple(zones)

        def coverage_zones(self):
            return self._zones

    @pytest.fixture
    def loaded(self, monkeypatch):
        """A Space with both datasets, declared out of alphabetical order."""
        monkeypatch.setattr(
            SERVICES,
            "marc",
            self._StubMarcRegistry(
                [
                    # Declared out of alphabetical order, and with a coverage
                    # envelope wider than the tiles that hold data, which is
                    # the real shape of every MARC atlas.
                    self._StubMarcAtlas(
                        "MANGA", (48.0, -5.0, 50.0, 0.0), [(49.0, -2.0, 49.5, -1.0)]
                    ),
                    self._StubMarcAtlas(
                        "FINIS",
                        (47.5, -5.5, 48.9, -3.5),
                        [(48.0, -5.0, 48.5, -4.0), (48.5, -5.0, 49.0, -4.5)],
                    ),
                ]
            ),
        )
        monkeypatch.setattr(
            SERVICES,
            "shom",
            self._StubShomRegistry(
                [
                    ("MORBIHAN", (47.4, -3.2, 47.7, -2.6)),
                    ("BREST", (48.2, -4.8, 48.5, -4.2)),
                ]
            ),
        )

    async def test_reports_every_loaded_atlas_and_zone(self, loaded) -> None:
        payload = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))
        assert [(a["source"], a["name"]) for a in payload["atlases"]] == [
            ("marc", "FINIS"),
            ("marc", "MANGA"),
            ("shom", "BREST"),
            ("shom", "MORBIHAN"),
        ]

    async def test_boxes_are_lat_lon_in_that_order(self, loaded) -> None:
        # Same order as the overlay's own lat/lon query params. Swapping them
        # would put every French box in the Indian Ocean and the client would
        # skip every call.
        finis = next(
            a for a in _payload(await marine_routes.api_marc_coverage(_FakeRequest()))["atlases"]
        )
        lat_min, lon_min, lat_max, lon_max = finis["bbox"]
        assert 47.0 < lat_min < lat_max < 49.0
        assert -6.0 < lon_min < lon_max < -3.0

    async def test_ordering_is_stable_across_calls(self, loaded) -> None:
        first = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))
        second = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))
        assert first == second

    async def test_rounding_only_ever_widens_a_box(self, monkeypatch) -> None:
        # A box is a promise that there is nothing outside it. Rounding a
        # bound inward would shave metres off that promise and silently drop
        # a covered point.
        raw = (47.123456789, -3.987654321, 48.111111111, -2.000000001)
        monkeypatch.setattr(
            SERVICES, "marc", self._StubMarcRegistry([self._StubMarcAtlas("X", raw, [raw])])
        )
        monkeypatch.setattr(SERVICES, "shom", self._StubShomRegistry([]))
        lat_min, lon_min, lat_max, lon_max = _payload(
            await marine_routes.api_marc_coverage(_FakeRequest())
        )["atlases"][0]["bbox"]
        assert lat_min <= raw[0] and lon_min <= raw[1]
        assert lat_max >= raw[2] and lon_max >= raw[3]

    async def test_every_entry_carries_its_cells(self, loaded) -> None:
        payload = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))
        by_name = {a["name"]: a for a in payload["atlases"]}
        assert by_name["FINIS"]["cells"] == [
            [48.0, -5.0, 48.5, -4.0],
            [48.5, -5.0, 49.0, -4.5],
        ]
        # SHOM has nothing finer than its zone box, which already wraps the
        # points themselves rather than a build-time envelope.
        assert by_name["MORBIHAN"]["cells"] == [by_name["MORBIHAN"]["bbox"]]

    async def test_bbox_is_unchanged_by_the_arrival_of_cells(self, loaded) -> None:
        # A client already reads bbox off the deployed answer; cells is added
        # beside it, not in its place.
        finis = next(
            a
            for a in _payload(await marine_routes.api_marc_coverage(_FakeRequest()))["atlases"]
            if a["name"] == "FINIS"
        )
        assert finis["bbox"] == [47.5, -5.5, 48.9, -3.5]

    async def test_cells_stay_within_one_tile_of_the_bbox_they_refine(self, loaded) -> None:
        """A cell may overrun the envelope, by at most one tile.

        Tiles are aligned on a half-degree grid while a coverage polygon ends
        wherever the model grid ends, so the topmost tile of an atlas whose
        bbox stops at 48.9 legitimately reaches 49.0. Anything further than
        that means the two are describing different atlases.
        """
        tile = 0.5
        for entry in _payload(await marine_routes.api_marc_coverage(_FakeRequest()))["atlases"]:
            lat_min, lon_min, lat_max, lon_max = entry["bbox"]
            for cell in entry["cells"]:
                assert cell[0] >= lat_min - tile and cell[2] <= lat_max + tile, entry["name"]
                assert cell[1] >= lon_min - tile and cell[3] <= lon_max + tile, entry["name"]

    async def test_a_mediterranean_point_is_in_the_bbox_and_in_no_cell(self, monkeypatch) -> None:
        """The whole reason ``cells`` exists, at the endpoint level.

        ATLNE's build-time coverage polygon is a bounding box that reaches
        from Madeira's latitude to Norway and from mid-Atlantic to Poland, so
        Porquerolles sits inside it while the overlay answers uncovered there,
        14 times out of 14 in the live measurement. Filtering on ``bbox`` a
        Mediterranean client skips nothing; filtering on ``cells`` it skips
        every call.
        """
        monkeypatch.setattr(
            SERVICES,
            "marc",
            self._StubMarcRegistry(
                [
                    self._StubMarcAtlas(
                        "ATLNE",
                        (39.982, -20.0295, 64.9911, 15.0004),
                        [(48.0, -5.0, 48.5, -4.0)],
                    )
                ]
            ),
        )
        monkeypatch.setattr(SERVICES, "shom", self._StubShomRegistry([]))
        entry = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))["atlases"][0]

        porquerolles = (43.0, 6.2)

        def contains(box):
            return box[0] <= porquerolles[0] <= box[2] and box[1] <= porquerolles[1] <= box[3]

        assert contains(entry["bbox"])
        assert not any(contains(cell) for cell in entry["cells"])

    async def test_no_float_artefacts_in_the_answer(self, monkeypatch) -> None:
        # The deployed answer carried -20.029500000000002. It is harmless
        # arithmetically and it makes the payload look broken.
        monkeypatch.setattr(
            SERVICES,
            "marc",
            self._StubMarcRegistry(
                [
                    self._StubMarcAtlas(
                        "ATLNE", (39.982, -20.0295, 64.9911, 15.0004), [(48.0, -5.0, 48.5, -4.0)]
                    )
                ]
            ),
        )
        monkeypatch.setattr(SERVICES, "shom", self._StubShomRegistry([]))
        raw = bytes((await marine_routes.api_marc_coverage(_FakeRequest())).body).decode()
        assert "-20.0295," in raw
        assert "0000000" not in raw

    async def test_reads_real_tiles_off_disk(self, monkeypatch, tmp_path) -> None:
        """End to end through the real registry, not a stub.

        The handler joins ``registry.atlases`` to ``coverage_cells()`` by
        atlas name. A stub cannot catch that join going wrong, and if it did
        every atlas would silently report an empty ``cells`` list, which a
        client would read as "skip everything".
        """
        import json

        import polars as pl
        from openwind_data.currents.marc_atlas import MarcAtlasRegistry

        atlas_dir = tmp_path / "FINIS"
        atlas_dir.mkdir()
        (atlas_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "atlas": "FINIS",
                    "rank": 2,
                    "resolution_m": 250,
                    "constituents_h": ["M2"],
                    "constituents_u": [],
                    "constituents_v": [],
                    "schema_version": 2,
                }
            )
        )
        (atlas_dir / "coverage.geojson").write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {},
                            "geometry": {
                                "type": "Polygon",
                                "coordinates": [
                                    [
                                        [-5.5, 47.5],
                                        [-4.5, 47.5],
                                        [-4.5, 49.0],
                                        [-5.5, 49.0],
                                        [-5.5, 47.5],
                                    ]
                                ],
                            },
                        }
                    ],
                }
            )
        )
        tile = atlas_dir / "tile_lat=48.0" / "tile_lon=-5.0"
        tile.mkdir(parents=True)
        pl.DataFrame(
            {
                "lat": [48.35],
                "lon": [-4.80],
                "z0_hydro_m": [0.0],
                "M2_h_amp": [1.0],
                "M2_h_g": [0.0],
            }
        ).write_parquet(tile / "data.parquet", compression="zstd")

        monkeypatch.setattr(SERVICES, "marc", MarcAtlasRegistry.from_directory(tmp_path))
        monkeypatch.setattr(SERVICES, "shom", self._StubShomRegistry([]))

        entry = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))["atlases"][0]
        assert entry["name"] == "FINIS"
        assert entry["cells"] == [[48.0, -5.0, 48.5, -4.5]]
        assert entry["bbox"] == [47.5, -5.5, 49.0, -4.5]

    async def test_an_empty_answer_still_has_no_cells_to_report(self) -> None:
        payload = _payload(await marine_routes.api_marc_coverage(_FakeRequest()))
        assert payload == {"atlases": []}

    async def test_answers_an_empty_list_without_a_dataset(self) -> None:
        # The registries are empty in CI, which is also the Space's state
        # whenever the dataset was not pulled at build time.
        resp = await marine_routes.api_marc_coverage(_FakeRequest())
        assert resp.status_code == 200
        assert _payload(resp) == {"atlases": []}

    async def test_an_empty_answer_is_only_cached_briefly(self) -> None:
        # Attaching the dataset must not take a day to become visible.
        assert SERVICES.marc.atlases == ()
        assert _payload(await marine_routes.api_marc_coverage(_FakeRequest())) == {"atlases": []}
        assert (await marine_routes.api_marc_coverage(_FakeRequest())).headers["cache-control"] == (
            "public, max-age=300"
        )

    async def test_a_loaded_answer_is_cached_for_a_day(self, loaded) -> None:
        # It only changes when a new image ships, and that restarts the Space.
        resp = await marine_routes.api_marc_coverage(_FakeRequest())
        assert resp.headers["cache-control"] == "public, max-age=86400"


def _landing_request(lang: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [],
            "query_string": f"lang={lang}".encode(),
        }
    )


async def _landing_body(lang: str) -> str:
    resp = await landing_routes.index(_landing_request(lang))
    return bytes(resp.body).decode()


@pytest.mark.parametrize("lang", landing_routes.LANGUAGES)
class TestLanding:
    async def test_landing_serves_html(self, lang: str) -> None:
        resp = await landing_routes.index(_landing_request(lang))
        assert resp.status_code == 200
        assert resp.media_type == "text/html"

    async def test_landing_points_at_the_web_app(self, lang: str) -> None:
        # The Space is the MCP endpoint; the landing exists to send humans who
        # land on it to the actual planner rather than leaving them stuck.
        assert "wind.fr" in await _landing_body(lang)

    async def test_landing_loads_nothing_from_youtube_until_play(self, lang: str) -> None:
        # The poster comes from this origin, not i.ytimg.com, and the player
        # is only built by the click handler: no iframe in the page as served.
        body = await _landing_body(lang)
        assert 'src="/static/video-poster.jpg"' in body
        assert "<iframe" not in body
        assert "ytimg.com" not in body
        # The player that does load on click is the cookieless one.
        assert "https://www.youtube-nocookie.com/embed/" in body
        # Without script, the poster is still a link to the video.
        assert 'href="https://www.youtube.com/watch?v=_bjDlNYJSgo"' in body

    async def test_landing_links_the_youtube_channel_through_the_app_redirect(
        self, lang: str
    ) -> None:
        # ohmywind.fr/youtube (public/_redirects) is the one place that knows
        # the channel's address, so a rename is a one-line change there.
        body = await _landing_body(lang)
        assert 'href="https://ohmywind.fr/youtube"' in body
        assert "youtube.com/@" not in body


class TestStaticAssets:
    """The landing media, served from wherever the deployment put them.

    That the files actually ship is the deployment's problem and is asserted
    in ``hf-space/tests``; what is checked here is the allowlist, which is
    what makes path traversal impossible by construction.
    """

    @pytest.fixture
    def media_dir(self, tmp_path):
        (tmp_path / "video-poster.jpg").write_bytes(b"\xff\xd8\xff\xe0")
        return tmp_path

    async def test_serves_the_poster_with_an_image_content_type(self, media_dir) -> None:
        resp = await landing_routes.static_asset_route(media_dir)(
            _FakeAssetRequest("video-poster.jpg")
        )
        assert resp.status_code == 200
        assert resp.media_type == "image/jpeg"
        assert "max-age" in resp.headers["cache-control"]

    async def test_a_name_outside_the_allowlist_is_a_404(self, media_dir) -> None:
        # Not "does the file exist": the allowlist is consulted first, so a
        # traversal attempt never reaches the filesystem.
        resp = await landing_routes.static_asset_route(media_dir)(
            _FakeAssetRequest("../security.py")
        )
        assert resp.status_code == 404

    async def test_without_a_media_directory_it_is_a_404(self) -> None:
        # A redeployment that has not copied the assets serves the landing
        # page with a poster that finds nothing, rather than crashing.
        resp = await landing_routes.static_asset_route(None)(_FakeAssetRequest("video-poster.jpg"))
        assert resp.status_code == 404
