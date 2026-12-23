# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import numpy as np
import pytest

from openwind_data.adapters.base import (
    ForecastBundle,
    ForecastHorizonError,
    SeaPoint,
    SeaSeries,
    WindPoint,
    WindSeries,
)
from openwind_data.adapters.openmeteo import AUTO_FALLBACK_CHAIN, auto_chain_from
from openwind_data.routing.archetypes import BoatPolar, get_polar, lookup_polar
from openwind_data.routing.geometry import Point
from openwind_data.routing.passage import (
    LIGHT_WIND_THRESHOLD_KN,
    MAX_SWEEP_SIMULATIONS,
    MAX_SWEEP_WINDOWS,
    best_vmg_upwind,
    estimate_passage,
    estimate_passage_for_arrival,
    estimate_passage_windows,
    resolve_sweep_interval,
    wave_derate,
)
from openwind_data.routing.passage.models import SegmentReport

DEPARTURE = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
MARSEILLE = Point(43.30, 5.35)
PORQUEROLLES = Point(43.00, 6.20)


class StubAdapter:
    """Returns a constant-wind ForecastBundle, optionally schedule-varying."""

    def __init__(
        self,
        tws_kn: float = 10.0,
        twd_deg: float = 0.0,
        hs_m: float | None = None,
        current_kn: float | None = None,
        current_to_deg: float | None = None,
        gust_kn: float | None = None,
        wave_period_s: float | None = None,
        current_source: str | None = None,
    ) -> None:
        self.tws_kn = tws_kn
        self.twd_deg = twd_deg
        self.hs_m = hs_m
        self.current_kn = current_kn
        self.current_to_deg = current_to_deg
        self.gust_kn = gust_kn
        self.wave_period_s = wave_period_s
        self.current_source = current_source
        self.calls: list[tuple[float, float, datetime, datetime]] = []

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        self.calls.append((lat, lon, start, end))
        models = models or ["meteofrance_arome_france"]
        points: list[WindPoint] = []
        t = start
        while t <= end:
            points.append(
                WindPoint(
                    time=t,
                    speed_kn=self.tws_kn,
                    direction_deg=self.twd_deg,
                    gust_kn=self.gust_kn,
                )
            )
            t = t + timedelta(hours=1)
        wind = {m: WindSeries(model=m, points=tuple(points)) for m in models}
        sea_points: list[SeaPoint] = []
        emit_sea = (
            self.hs_m is not None
            or self.current_kn is not None
            or self.current_to_deg is not None
            or self.wave_period_s is not None
        )
        if emit_sea:
            t = start
            while t <= end:
                sea_points.append(
                    SeaPoint(
                        time=t,
                        wave_height_m=self.hs_m,
                        wave_period_s=self.wave_period_s,
                        wave_direction_deg=None,
                        wind_wave_height_m=None,
                        swell_wave_height_m=None,
                        current_speed_kn=self.current_kn,
                        current_direction_to_deg=self.current_to_deg,
                        current_source=self.current_source,
                    )
                )
                t = t + timedelta(hours=1)
        return ForecastBundle(
            lat=lat,
            lon=lon,
            start=start,
            end=end,
            wind_by_model=wind,
            sea=SeaSeries(points=tuple(sea_points)),
            requested_at=start,
        )


class TestEstimatePassage:
    async def test_marseille_to_porquerolles_north_wind(self) -> None:
        # Wind from north @ 10 kn, route bearing ~113° → TWA ~113° (broad reach).
        # cruiser_40ft polar at (10 kn, 113°) ≈ 6.66 kn x 0.75 efficiency ≈ 5.0 kn.
        # Distance ~41.4 NM → expected ~8.3 h.
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=5.0,
        )
        assert 40.0 < report.distance_nm < 43.0
        assert 6.5 < report.duration_h < 10.0
        assert report.archetype == "cruiser_40ft"
        assert report.efficiency == 0.75
        assert report.departure_time == DEPARTURE
        assert report.arrival_time == DEPARTURE + timedelta(hours=report.duration_h)
        assert all(seg.tws_kn == 10.0 for seg in report.segments)
        assert all(seg.twd_deg == 0.0 for seg in report.segments)
        assert all(seg.boat_speed_kn > 0 for seg in report.segments)
        # No light-wind warning at TWS=10 (boat speed comfortably above floor)
        assert all("vent faible" not in w for w in report.warnings)

    async def test_constant_wind_yields_exact_timing(self) -> None:
        # Challenge #7: single-pass approximation. Under constant wind in time,
        # the heuristic timing offset is irrelevant — the wind hit at any timestamp
        # is the same. So duration must equal sum(distance / boat_speed) exactly.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0)  # wind from south, course east
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 6.0)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        expected_h = sum(s.distance_nm / s.boat_speed_kn for s in report.segments)
        # Timedelta stores microseconds → drift ~1e-9 hours per segment
        assert report.duration_h == pytest.approx(expected_h, abs=1e-6)

    async def test_segment_speed_matches_polar_times_efficiency(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=270.0)  # wind from west
        polar = get_polar("racer_cruiser")
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.5)],
            DEPARTURE,
            "racer_cruiser",
            adapter=adapter,
            segment_length_nm=20.0,
            efficiency=0.8,
        )
        for seg in report.segments:
            expected_polar = lookup_polar(polar, 10.0, seg.twa_deg)
            assert seg.polar_speed_kn == pytest.approx(expected_polar, rel=1e-9)
            assert seg.boat_speed_kn == pytest.approx(expected_polar * 0.8, rel=1e-9)

    async def test_strong_wind_no_passage_warning(self) -> None:
        # Strong-wind warnings now live on the complexity score (richer message
        # with affected nm). The passage report itself emits no wind warning.
        adapter = StubAdapter(tws_kn=30.0, twd_deg=180.0)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.3)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
        )
        assert all("vent fort" not in w for w in report.warnings)

    async def test_light_wind_warning(self) -> None:
        # Upwind in light air: cruiser_30ft @ tws=6 (grid floor), twa~0 →
        # ~2.25 kn boat speed, below the 3.0 kn floor.
        adapter = StubAdapter(tws_kn=3.0, twd_deg=90.0)  # wind from east, route east → upwind
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.3)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
        )
        assert any("vent faible" in w for w in report.warnings)
        assert min(s.boat_speed_kn for s in report.segments) < LIGHT_WIND_THRESHOLD_KN

    async def test_light_wind_threshold_at_3_kn(self) -> None:
        # 12 kn beam reach on cruiser_30ft → boat speed comfortably above the
        # 3 kn floor. The previous 4 kn floor would still have stayed silent
        # too; this test pins the new threshold.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0)  # wind south, route east → beam reach
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.3)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
        )
        assert LIGHT_WIND_THRESHOLD_KN == 3.0
        assert all("vent faible" not in w for w in report.warnings)
        assert min(s.boat_speed_kn for s in report.segments) >= LIGHT_WIND_THRESHOLD_KN

    async def test_fetches_one_bundle_per_segment(self) -> None:
        adapter = StubAdapter(tws_kn=12.0, twd_deg=0.0)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 6.0)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=15.0,
        )
        assert len(adapter.calls) == len(report.segments)

    async def test_naive_departure_time_rejected(self) -> None:
        adapter = StubAdapter()
        with pytest.raises(ValueError, match="timezone-aware"):
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                datetime(2026, 5, 1, 6, 0),  # no tzinfo
                "cruiser_40ft",
                adapter=adapter,
            )

    async def test_invalid_efficiency_rejected(self) -> None:
        adapter = StubAdapter()
        with pytest.raises(ValueError, match="efficiency"):
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                DEPARTURE,
                "cruiser_40ft",
                adapter=adapter,
                efficiency=1.5,
            )

    async def test_unknown_archetype_propagates(self) -> None:
        adapter = StubAdapter()
        with pytest.raises(KeyError):
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                DEPARTURE,
                "battleship",
                adapter=adapter,
            )

    async def test_gust_and_wave_period_propagated_to_segments(self) -> None:
        # Web "Comment c'est calculé" build-up surfaces gust_kn and wave_period_s
        # alongside Hs — verify both ride through the full pipeline.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0, hs_m=1.4, gust_kn=22.0, wave_period_s=4.5)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        assert all(seg.gust_kn == 22.0 for seg in report.segments)
        assert all(seg.wave_period_s == 4.5 for seg in report.segments)

    async def test_segments_continuous_in_time(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=5.0,
        )
        for s1, s2 in pairwise(report.segments):
            assert s1.end_time == s2.start_time
        assert report.segments[0].start_time == DEPARTURE
        assert report.segments[-1].end_time == report.arrival_time


class TestSampleCap:
    """Long routes auto-stretch segment_length_nm to cap API fetches."""

    async def test_short_route_no_cap_no_warning(self) -> None:
        # Marseille → Porquerolles ~41 nm: 4 segments at default 10 nm.
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
        )
        assert len(report.segments) <= 5
        assert all("trajet long" not in w for w in report.warnings)

    async def test_long_route_caps_to_ten_points_and_warns(self) -> None:
        # Marseille → Ajaccio-ish ~170 nm. Default L=10 would give ~17 points;
        # cap should stretch to ~17 nm and yield ~10 segments.
        ajaccio = Point(41.92, 8.74)
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, ajaccio],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
        )
        assert len(report.segments) <= 11  # may overshoot by 1 due to per-leg ceil
        assert any("trajet long" in w for w in report.warnings)
        # One sampled point per segment: confirms the API budget cap holds. A
        # point may be read again at the hour the boat gets there, from the
        # adapter's cache (test_passage_crossing_time.py counts the requests).
        assert len({(lat, lon) for lat, lon, _, _ in adapter.calls}) == len(report.segments)

    async def test_very_long_route_clamped_at_max_seg(self) -> None:
        # Synthetic ~600 nm leg → target=60 nm > MAX_SEG (30 nm). Effective L=30,
        # so segments ~ ceil(600/30) = 20, not 10.
        far = Point(43.30, 18.0)  # ~600 nm east of Marseille
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, far],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
        )
        assert 15 <= len(report.segments) <= 25
        assert any("trajet long" in w for w in report.warnings)

    async def test_user_explicit_long_segment_not_overridden(self) -> None:
        # If caller already asks for a coarser segment than the cap target,
        # respect it (no cap, no warning).
        ajaccio = Point(41.92, 8.74)
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, ajaccio],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=25.0,
        )
        assert all("trajet long" not in w for w in report.warnings)


class TestWaveDerate:
    def test_flat_water_returns_one(self) -> None:
        assert wave_derate(0.0, 0.0) == 1.0
        assert wave_derate(0.0, 90.0) == 1.0
        assert wave_derate(0.0, 180.0) == 1.0

    def test_following_seas_no_effect(self) -> None:
        # cos²(180/2) = cos²(90) = 0 → angular factor 0 → factor 1.0
        assert wave_derate(3.0, 180.0) == pytest.approx(1.0, abs=1e-9)

    def test_head_seas_strongest_effect(self) -> None:
        # cos²(0) = 1, derate = 1 - 0.05 * Hs^1.75
        f = wave_derate(2.0, 0.0)
        assert f == pytest.approx(1.0 - 0.05 * 2.0**1.75, rel=1e-9)
        assert f < 1.0

    def test_floor_clamp(self) -> None:
        # Extreme Hs upwind → would go below 0.5, clamped
        assert wave_derate(20.0, 0.0) == 0.5

    def test_monotonic_in_hs_at_fixed_twa(self) -> None:
        a = wave_derate(0.5, 30.0)
        b = wave_derate(1.5, 30.0)
        c = wave_derate(2.5, 30.0)
        assert a > b > c

    def test_negative_hs_rejected(self) -> None:
        with pytest.raises(ValueError, match="hs_m"):
            wave_derate(-0.1, 0.0)


class TestEstimatePassageWaveCorrection:
    async def test_on_by_default_and_hs_always_surfaced(self) -> None:
        # The sea slows the boat unless a caller turns the correction off;
        # Hs is surfaced either way. A beam sea (TWD 180, course east) at
        # 3 m costs a visible share of the speed.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0, hs_m=3.0)
        wpts = [Point(43.0, 5.0), Point(43.0, 5.5)]
        on = await estimate_passage(
            wpts, DEPARTURE, "cruiser_40ft", adapter=adapter, segment_length_nm=20.0
        )
        off = await estimate_passage(
            wpts,
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
            use_wave_correction=False,
        )
        for s in on.segments:
            assert s.wave_derate_factor < 1.0
            assert s.hs_m == pytest.approx(3.0)
        for s in off.segments:
            assert s.wave_derate_factor == 1.0
            assert s.hs_m == pytest.approx(3.0)
        assert on.duration_h > off.duration_h

    async def test_a_following_sea_barely_slows(self) -> None:
        # Wind from the west, course east: TWA 180, the sea from behind.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=270.0, hs_m=3.0)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.5)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        for s in report.segments:
            assert s.wave_derate_factor == pytest.approx(1.0, abs=0.01)

    async def test_a_motor_segment_reports_no_derate(self) -> None:
        # Under engine the boat does its motoring speed whatever the sea: the
        # segment says 1.0, not the derate its sail speed would have had.
        polar = dataclasses.replace(
            get_polar("cruiser_40ft"), motor_threshold_kn=20.0, motor_speed_kn=5.5
        )
        adapter = StubAdapter(tws_kn=12.0, twd_deg=90.0, hs_m=2.5)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.5)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
            polar_override=polar,
        )
        for s in report.segments:
            assert s.motor_used
            assert s.wave_derate_factor == 1.0
            assert s.boat_speed_kn == pytest.approx(5.5)

    async def test_a_head_sea_in_strong_wind_is_not_called_light_wind(self) -> None:
        # 28 kn dead upwind in 3.5 m: the sea slows the boat a lot, but the
        # wind is anything but light, and the warning says the wind.
        adapter = StubAdapter(tws_kn=28.0, twd_deg=90.0, hs_m=3.5)
        wpts = [Point(43.0, 5.0), Point(43.0, 5.5)]
        off = await estimate_passage(
            wpts,
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=20.0,
            use_wave_correction=False,
        )
        on = await estimate_passage(
            wpts, DEPARTURE, "cruiser_30ft", adapter=adapter, segment_length_nm=20.0
        )
        # The sea takes the boat under the light-wind mark...
        assert min(s.boat_speed_kn for s in on.segments) < LIGHT_WIND_THRESHOLD_KN
        assert min(s.boat_speed_kn for s in off.segments) >= LIGHT_WIND_THRESHOLD_KN
        # ...and the warning still does not call the wind light.
        assert not any(n.code == "passage.light_wind" for n in on.notices)

    async def test_tacking_meets_the_sea_at_the_angle_sailed(self) -> None:
        # Dead upwind (TWD 90, course east, TWA 0): the boat tacks at its VMG
        # angle and takes the sea there, not head-on. The factor is the one of
        # the sailed angle, milder than a full head sea.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=90.0, hs_m=2.0)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 5.5)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        opt_twa, _ = best_vmg_upwind(get_polar("cruiser_40ft"), 12.0)
        for s in report.segments:
            assert s.wave_derate_factor == pytest.approx(wave_derate(2.0, opt_twa))
            assert s.wave_derate_factor > wave_derate(2.0, 0.0)

    async def test_enabled_slows_in_head_seas(self) -> None:
        # TWD=90 (wind from east), course east → TWA=0 (head seas).
        wpts = [Point(43.0, 5.0), Point(43.0, 5.5)]
        flat = StubAdapter(tws_kn=12.0, twd_deg=90.0, hs_m=0.5)
        rough = StubAdapter(tws_kn=12.0, twd_deg=90.0, hs_m=3.0)
        flat_report = await estimate_passage(
            wpts,
            DEPARTURE,
            "cruiser_40ft",
            adapter=flat,
            segment_length_nm=20.0,
            use_wave_correction=True,
        )
        rough_report = await estimate_passage(
            wpts,
            DEPARTURE,
            "cruiser_40ft",
            adapter=rough,
            segment_length_nm=20.0,
            use_wave_correction=True,
        )
        assert rough_report.duration_h > flat_report.duration_h * 1.05
        assert rough_report.segments[0].hs_m == pytest.approx(3.0)
        assert rough_report.segments[0].wave_derate_factor < 1.0


class HorizonLimitedStubAdapter:
    """Returns empty wind points for `short_horizon_models`; constant wind otherwise."""

    def __init__(
        self,
        short_horizon_models: tuple[str, ...] = ("meteofrance_arome_france",),
        tws_kn: float = 10.0,
        twd_deg: float = 0.0,
    ) -> None:
        self.short_horizon_models = short_horizon_models
        self.tws_kn = tws_kn
        self.twd_deg = twd_deg

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        models = models or ["meteofrance_arome_france"]
        wind: dict[str, WindSeries] = {}
        for m in models:
            if m in self.short_horizon_models:
                wind[m] = WindSeries(model=m, points=())
            else:
                points: list[WindPoint] = []
                t = start
                while t <= end:
                    points.append(
                        WindPoint(
                            time=t,
                            speed_kn=self.tws_kn,
                            direction_deg=self.twd_deg,
                            gust_kn=None,
                        )
                    )
                    t = t + timedelta(hours=1)
                wind[m] = WindSeries(model=m, points=tuple(points))
        return ForecastBundle(
            lat=lat,
            lon=lon,
            start=start,
            end=end,
            wind_by_model=wind,
            sea=SeaSeries(points=()),
            requested_at=start,
        )


class TestModelFallback:
    async def test_auto_uses_first_model(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            segment_length_nm=10.0,
        )
        assert report.model == "meteofrance_arome_france"

    async def test_auto_falls_back_when_first_horizon_short(self) -> None:
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("meteofrance_arome_france",))
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            segment_length_nm=10.0,
        )
        assert report.model == "icon_eu"

    async def test_explicit_model_horizon_error_propagates(self) -> None:
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("meteofrance_arome_france",))
        with pytest.raises(ForecastHorizonError) as excinfo:
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                DEPARTURE,
                "cruiser_40ft",
                adapter=adapter,
                model="meteofrance_arome_france",
                segment_length_nm=10.0,
            )
        assert excinfo.value.model == "meteofrance_arome_france"
        msg = str(excinfo.value)
        assert "horizon" in msg
        assert "meteofrance_arome_france" in msg

    async def test_auto_all_fail_raises_no_model_covered(self) -> None:
        """When every model in the chain returns empty wind data (not a real
        horizon error — just no data), the new per-segment fallback raises
        ``NoModelCoveredError`` to make the off-coverage cause explicit
        instead of masquerading it as a horizon issue. The outer AUTO loop
        still tries each model in order, but advance-on-empty-data is now
        per-segment, so exhaustion surfaces at fetch level.
        """
        from openwind_data.routing.passage import NoModelCoveredError

        adapter = HorizonLimitedStubAdapter(
            short_horizon_models=(
                "meteofrance_arome_france",
                "icon_eu",
                "ecmwf_ifs025",
                "gfs_seamless",
            )
        )
        with pytest.raises(NoModelCoveredError):
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                DEPARTURE,
                "cruiser_40ft",
                adapter=adapter,
                model="auto",
                segment_length_nm=10.0,
            )


def _inline_polar(twa_deg: tuple[float, ...], zero_first_column: bool) -> BoatPolar:
    """Small 2-TWS grid with speeds rising off the wind, mimicking an import."""

    def speed(tws: float, twa: float) -> float:
        if zero_first_column and twa == twa_deg[0]:
            return 0.0
        return round((3.0 + twa / 30.0) * (tws / 12.0), 2)

    tws_kn = (8.0, 12.0)
    return BoatPolar(
        name="inline",
        length_ft=0,
        type="monohull",
        category="cruising",
        examples=(),
        performance_class="custom",
        tws_kn=tws_kn,
        twa_deg=twa_deg,
        boat_speed_kn=tuple(tuple(speed(tws, twa) for twa in twa_deg) for tws in tws_kn),
    )


class TestBestVmgUpwind:
    def test_returns_positive_vmg_speed(self) -> None:
        polar = get_polar("cruiser_40ft")
        opt_twa, opt_speed = best_vmg_upwind(polar, 12.0)
        assert opt_twa > 0.0
        assert opt_speed > 0.0

    def test_optimal_twa_realistic_for_cruiser(self) -> None:
        # The old sweep started at 30° where lookup_polar clamps flat, so the
        # optimum was pinned at 30° for every monohull. It must now sit at a
        # realistic beat angle at or above the archetype's min upwind angle.
        polar = get_polar("cruiser_30ft")
        opt_twa, _ = best_vmg_upwind(polar, 10.0)
        assert opt_twa == pytest.approx(45.0, abs=3.0)

    def test_optimal_twa_never_below_min_upwind(self) -> None:
        from openwind_data.routing.archetypes import list_archetypes

        for archetype in list_archetypes():
            assert archetype.min_upwind_twa_deg is not None
            for tws in (6.0, 10.0, 16.0, 25.0):
                opt_twa, _ = best_vmg_upwind(archetype, tws)
                assert opt_twa >= archetype.min_upwind_twa_deg, (
                    f"{archetype.name} @ {tws} kn: opt {opt_twa} below floor"
                )
                assert opt_twa <= 60.0, f"{archetype.name} @ {tws} kn: opt {opt_twa} unrealistic"

    def test_catamaran_points_wide(self) -> None:
        opt_twa, _ = best_vmg_upwind(get_polar("catamaran_40ft"), 10.0)
        assert opt_twa >= 50.0

    def test_imported_grid_with_zero_column_skips_it(self) -> None:
        # Imported files often carry a 0° row of zeros; the derived floor must
        # skip it so interpolated half-zero speeds never win on geometry alone.
        polar = _inline_polar(twa_deg=(0.0, 40.0, 50.0, 60.0, 90.0), zero_first_column=True)
        opt_twa, opt_speed = best_vmg_upwind(polar, 10.0)
        assert opt_twa >= 40.0
        assert opt_speed > 0.0

    def test_imported_grid_with_real_30deg_column_may_use_it(self) -> None:
        # A grid carrying genuine speeds at 30° (e.g. a performance boat's
        # measured polar) is allowed to beat below the archetype defaults.
        polar = _inline_polar(twa_deg=(30.0, 40.0, 50.0, 60.0, 90.0), zero_first_column=False)
        opt_twa, opt_speed = best_vmg_upwind(polar, 10.0)
        assert 30.0 <= opt_twa < 60.0
        assert opt_speed > 0.0

    def test_all_archetypes_return_positive(self) -> None:
        from openwind_data.routing.archetypes import list_archetypes

        for archetype in list_archetypes():
            _, opt_speed = best_vmg_upwind(archetype, 10.0)
            assert opt_speed > 0.0, f"{archetype.name} returned zero speed"

    def test_light_wind_still_positive(self) -> None:
        polar = get_polar("cruiser_30ft")
        _, opt_speed = best_vmg_upwind(polar, 3.0)
        assert opt_speed > 0.0


class TestVmgUpwindCorrection:
    async def test_upwind_correction_gives_correct_vmg(self) -> None:
        # Dead upwind (TWA=0 deg): effective speed = polar(opt_twa) * cos(opt_twa).
        # This is the real VMG toward destination when tacking — always less than
        # polar(opt_twa) itself, and less than the clamped polar at 0° (which
        # lookup_polar returns as the first-column value, an inaccurate shortcut).
        polar = get_polar("cruiser_40ft")
        tws = 12.0
        opt_twa, opt_speed = best_vmg_upwind(polar, tws)
        vmg_effective = opt_speed * math.cos(math.radians(opt_twa))  # twa=0°
        # Must be positive and strictly less than the uncorrected polar at opt_twa.
        assert vmg_effective > 0.0
        assert vmg_effective < opt_speed
        # Also less than beam-reach speed (physically expected: upwind is slower).
        beam_speed = lookup_polar(polar, tws, 90.0)
        assert vmg_effective < beam_speed

    async def test_partial_upwind_less_penalty_than_dead_upwind(self) -> None:
        # TWA=20° → cos(opt-20°) is larger than cos(opt-0°) → less speed reduction.
        polar = get_polar("cruiser_40ft")
        tws = 12.0
        opt_twa, opt_speed = best_vmg_upwind(polar, tws)
        # Both are upwind (< opt_twa assumed > 20°)
        assert opt_twa > 20.0, "test premise: optimal twa must be >20° for this archetype"
        eff_0 = opt_speed * math.cos(math.radians(opt_twa - 0.0))
        eff_20 = opt_speed * math.cos(math.radians(opt_twa - 20.0))
        assert eff_20 > eff_0

    async def test_smooth_transition_at_optimal_angle(self) -> None:
        # At twa == opt_twa: cos(0) = 1 → effective_polar = opt_speed = lookup(polar, tws, opt_twa)
        polar = get_polar("cruiser_40ft")
        tws = 12.0
        opt_twa, opt_speed = best_vmg_upwind(polar, tws)
        effective = opt_speed * math.cos(math.radians(opt_twa - opt_twa))
        assert effective == pytest.approx(opt_speed, rel=1e-9)

    async def test_beam_reach_unchanged(self) -> None:
        # TWA=90° equals opt_twa threshold boundary or above → use direct polar.
        # Simulate: wind from west (270°), route northward (bearing≈0°).
        # normalize_twa(twd=270, course=0) → |270-0| normalized → 90°
        adapter = StubAdapter(tws_kn=12.0, twd_deg=270.0)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(44.0, 5.0)],  # northward
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        polar = get_polar("cruiser_40ft")
        for seg in report.segments:
            # At TWA=90°, no VMG correction should be applied.
            expected = lookup_polar(polar, seg.tws_kn, seg.twa_deg)
            assert seg.polar_speed_kn == pytest.approx(expected, rel=1e-9)

    async def test_downwind_route_unchanged(self) -> None:
        # TWD=270 (wind from west), route westward (bearing≈270°) → TWA=180°.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=270.0)
        report = await estimate_passage(
            [Point(43.0, 6.0), Point(43.0, 5.0)],  # westward
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        polar = get_polar("cruiser_40ft")
        for seg in report.segments:
            expected = lookup_polar(polar, seg.tws_kn, seg.twa_deg)
            assert seg.polar_speed_kn == pytest.approx(expected, rel=1e-9)


class TestEstimatePassageWindows:
    async def test_returns_correct_window_count_exact(self) -> None:
        # 6h sweep at 1h → 7 windows (06:00, 07:00, ..., 12:00)
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            earliest,
            latest,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        assert len(reports) == 7

    async def test_returns_correct_window_count_interval(self) -> None:
        # 6h sweep at 2h → 4 windows (06:00, 08:00, 10:00, 12:00)
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            earliest,
            latest,
            "cruiser_40ft",
            sweep_interval_hours=2,
            adapter=adapter,
            segment_length_nm=20.0,
        )
        assert len(reports) == 4

    async def test_each_window_departure_is_correct(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 8, 0, tzinfo=UTC)
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            earliest,
            latest,
            "cruiser_40ft",
            sweep_interval_hours=1,
            adapter=adapter,
            segment_length_nm=20.0,
        )
        assert len(reports) == 3
        assert reports[0].departure_time == earliest
        assert reports[1].departure_time == earliest + timedelta(hours=1)
        assert reports[2].departure_time == earliest + timedelta(hours=2)

    async def test_single_window_when_equal(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        t = datetime(2026, 5, 1, 8, 0, tzinfo=UTC)
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            t,
            t,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        assert len(reports) == 1
        assert reports[0].departure_time == t

    async def test_window_cap_raises(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        earliest = datetime(2026, 5, 1, 0, 0, tzinfo=UTC)
        latest = earliest + timedelta(days=15)  # 360 windows > 336 cap
        with pytest.raises(ValueError, match=str(MAX_SWEEP_WINDOWS)):
            await estimate_passage_windows(
                [MARSEILLE, PORQUEROLLES],
                earliest,
                latest,
                "cruiser_40ft",
                adapter=adapter,
            )

    async def test_naive_departure_rejected(self) -> None:
        adapter = StubAdapter()
        with pytest.raises(ValueError, match="timezone-aware"):
            await estimate_passage_windows(
                [MARSEILLE, PORQUEROLLES],
                datetime(2026, 5, 1, 6, 0),  # naive
                datetime(2026, 5, 1, 8, 0, tzinfo=UTC),
                "cruiser_40ft",
                adapter=adapter,
            )

    async def test_latest_before_earliest_rejected(self) -> None:
        adapter = StubAdapter()
        earliest = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        with pytest.raises(ValueError):
            await estimate_passage_windows(
                [MARSEILLE, PORQUEROLLES],
                earliest,
                latest,
                "cruiser_40ft",
                adapter=adapter,
            )

    async def test_all_windows_are_passagereports(self) -> None:
        from openwind_data.routing.passage import PassageReport

        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 8, 0, tzinfo=UTC)
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            earliest,
            latest,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        for r in reports:
            assert isinstance(r, PassageReport)
            assert r.duration_h > 0
            assert r.distance_nm > 0

    async def test_per_window_auto_fallback_to_longer_horizon(self) -> None:
        """When the cache-warmed model can't cover a later window, the sweep
        retries with auto so we escalate to ICON/ECMWF/GFS instead of
        silently dropping the window. The whole point of `model="auto"`."""
        # Adapter where AROME is empty (zero horizon) but ICON-EU works.
        # First window will resolve to icon_eu; later windows would still hit
        # icon_eu's horizon in the deployed scenario, but here we model the
        # common pattern: AROME-too-short → fallback chain finds the next.
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("meteofrance_arome_france",))
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)  # 7 windows at 1h
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            earliest,
            latest,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
            model="auto",
        )
        # All 7 windows must be covered by the fallback model — none dropped.
        assert len(reports) == 7
        # And every report uses the same fallback model (icon_eu, next in
        # the auto chain after AROME).
        assert all(r.model == "icon_eu" for r in reports)

    async def test_explicit_model_skips_on_horizon_error(self) -> None:
        """When the user pinned a specific model (no `auto`), out-of-horizon
        windows are skipped with no fallback — explicit choice wins."""
        # AROME-only adapter; user pins icon_eu → every window misses.
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("icon_eu",))
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 8, 0, tzinfo=UTC)
        # Pinning a model that has no data → first window raises, propagates.
        with pytest.raises(ForecastHorizonError):
            await estimate_passage_windows(
                [MARSEILLE, PORQUEROLLES],
                earliest,
                latest,
                "cruiser_40ft",
                adapter=adapter,
                segment_length_nm=20.0,
                model="icon_eu",
            )

    async def test_partial_skip_on_per_window_horizon_error(self) -> None:
        """Some windows hitting ForecastHorizonError must NOT fail the whole sweep.
        Caller infers skip count from len(reports) vs expected window count."""
        from openwind_data.adapters.base import (
            ForecastBundle,
            SeaSeries,
            WindSeries,
        )

        class FlakyAdapter(StubAdapter):
            """Returns empty wind for the 3rd fetch onward (mid-times past 2nd window)."""

            def __init__(self) -> None:
                super().__init__(tws_kn=10.0, twd_deg=0.0)
                self.fetch_count = 0
                self.fail_at_call = 6  # let prewarm + first sweep window pass

            async def fetch(
                self,
                lat: float,
                lon: float,
                start: datetime,
                end: datetime,
                models: list[str] | None = None,
            ) -> ForecastBundle:
                self.fetch_count += 1
                if self.fetch_count >= self.fail_at_call:
                    return ForecastBundle(
                        lat=lat,
                        lon=lon,
                        start=start,
                        end=end,
                        wind_by_model={
                            (models or ["meteofrance_arome_france"])[0]: WindSeries(
                                model=(models or ["meteofrance_arome_france"])[0], points=()
                            )
                        },
                        sea=SeaSeries(points=()),
                        requested_at=start,
                    )
                return await super().fetch(lat, lon, start, end, models)

        adapter = FlakyAdapter()
        earliest = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)
        latest = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)  # 7 windows at 1h
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            earliest,
            latest,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        # First window must succeed (resolved before flakiness kicks in).
        assert len(reports) >= 1
        # Some windows skipped → fewer than 7 total, no exception bubbled.
        assert len(reports) < 7


class TestSeaStateAlwaysSurfaced:
    """Hs must be populated on every segment when sea data is available,
    regardless of use_wave_correction. The flag only gates the speed derate."""

    async def test_hs_populated_when_correction_disabled(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0, hs_m=0.6)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
            use_wave_correction=False,
        )
        for seg in report.segments:
            assert seg.hs_m == pytest.approx(0.6)
            assert seg.wave_derate_factor == 1.0  # no derate applied

    async def test_hs_populated_when_correction_enabled(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0, hs_m=0.6)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
            use_wave_correction=True,
        )
        for seg in report.segments:
            assert seg.hs_m == pytest.approx(0.6)

    async def test_hs_none_when_no_sea_data(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0, hs_m=None)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        for seg in report.segments:
            assert seg.hs_m is None


class TestCurrentSog:
    """Currents are projected on the segment bearing to compute SOG, which
    drives duration. Following currents shorten the passage, opposing currents
    lengthen it. With no current data, SOG falls back to STW (legacy behavior).
    """

    async def test_following_current_shortens_passage(self) -> None:
        # Course east (~90°), current setting east (90°) → fully aligned.
        # SOG = boat_speed + current → faster passage than no-current baseline.
        baseline = StubAdapter(tws_kn=12.0, twd_deg=180.0)  # no current
        following = StubAdapter(tws_kn=12.0, twd_deg=180.0, current_kn=2.0, current_to_deg=90.0)
        route = [Point(43.0, 5.0), Point(43.0, 6.0)]  # ~44 nm bearing ~90°
        baseline_report = await estimate_passage(
            route, DEPARTURE, "cruiser_40ft", adapter=baseline, segment_length_nm=20.0
        )
        following_report = await estimate_passage(
            route, DEPARTURE, "cruiser_40ft", adapter=following, segment_length_nm=20.0
        )
        assert following_report.duration_h < baseline_report.duration_h
        for seg in following_report.segments:
            assert seg.current_speed_kn == pytest.approx(2.0)
            assert seg.sog_kn is not None and seg.sog_kn > seg.boat_speed_kn

    async def test_opposing_current_lengthens_passage(self) -> None:
        # Course east, current setting west (270°) → fully opposed.
        # SOG = boat_speed - current → slower passage.
        baseline = StubAdapter(tws_kn=12.0, twd_deg=180.0)
        opposing = StubAdapter(tws_kn=12.0, twd_deg=180.0, current_kn=2.0, current_to_deg=270.0)
        route = [Point(43.0, 5.0), Point(43.0, 6.0)]
        baseline_report = await estimate_passage(
            route, DEPARTURE, "cruiser_40ft", adapter=baseline, segment_length_nm=20.0
        )
        opposing_report = await estimate_passage(
            route, DEPARTURE, "cruiser_40ft", adapter=opposing, segment_length_nm=20.0
        )
        assert opposing_report.duration_h > baseline_report.duration_h
        for seg in opposing_report.segments:
            assert seg.sog_kn is not None and seg.sog_kn < seg.boat_speed_kn

    async def test_no_current_data_preserves_legacy_timing(self) -> None:
        # Sanity: when the adapter doesn't supply current fields, sog_kn is
        # None and duration matches the pre-currents formula exactly.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0)
        report = await estimate_passage(
            [Point(43.0, 5.0), Point(43.0, 6.0)],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        for seg in report.segments:
            assert seg.current_speed_kn is None
            assert seg.current_direction_to_deg is None
            assert seg.sog_kn is None
        expected_h = sum(s.distance_nm / s.boat_speed_kn for s in report.segments)
        assert report.duration_h == pytest.approx(expected_h, abs=1e-6)


class TestSeaStatePassageWarningsRemoved:
    """Sea-state warnings live on the complexity score now, not the passage
    report. The passage's `warnings` field stays free of mer/forte-mer entries
    so the UI can render them once via complexity without dedup."""

    async def test_no_sea_warning_on_passage_even_when_rough(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0, hs_m=3.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        assert not any("mer" in w.lower() for w in report.warnings)


class TestEstimatePassageForArrival:
    """ETA-driven solver: given a target arrival, find the right departure."""

    async def test_arrival_lands_exactly_on_target(self) -> None:
        # Backward resolution anchors the last segment's end_time at target,
        # so arrival must equal target to microsecond precision (the only
        # drift comes from cumulative timedelta arithmetic, sub-microsecond).
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        target = datetime(2026, 5, 1, 14, 0, tzinfo=UTC)
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        assert plan.target_arrival == target
        assert plan.report.arrival_time == target
        # And departure + duration ≈ arrival (sanity)
        expected_arrival = plan.report.departure_time + timedelta(hours=plan.report.duration_h)
        assert abs((plan.report.arrival_time - expected_arrival).total_seconds()) < 1e-3

    async def test_segments_chain_continuously_to_target(self) -> None:
        # End-to-end: each segment's end_time equals the next segment's
        # start_time, the last segment's end_time equals target.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0)
        target = datetime(2026, 5, 1, 16, 0, tzinfo=UTC)
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        for s1, s2 in pairwise(plan.report.segments):
            assert s1.end_time == s2.start_time
        assert plan.report.segments[-1].end_time == target
        assert plan.report.segments[0].start_time == plan.report.departure_time

    async def test_one_sampled_point_per_segment(self) -> None:
        # Backward solver samples one point per segment, like the forward one.
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        target = datetime(2026, 5, 1, 14, 0, tzinfo=UTC)
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        assert len({(lat, lon) for lat, lon, _, _ in adapter.calls}) == len(plan.report.segments)

    async def test_naive_target_rejected(self) -> None:
        adapter = StubAdapter()
        with pytest.raises(ValueError, match="timezone-aware"):
            await estimate_passage_for_arrival(
                [MARSEILLE, PORQUEROLLES],
                datetime(2026, 5, 1, 14, 0),  # naive
                "cruiser_40ft",
                adapter=adapter,
            )

    async def test_invalid_efficiency_rejected(self) -> None:
        adapter = StubAdapter()
        with pytest.raises(ValueError, match="efficiency"):
            await estimate_passage_for_arrival(
                [MARSEILLE, PORQUEROLLES],
                datetime(2026, 5, 1, 14, 0, tzinfo=UTC),
                "cruiser_40ft",
                adapter=adapter,
                efficiency=0.0,
            )

    async def test_target_arrival_with_local_tz_converted_to_utc(self) -> None:
        # A non-UTC tzinfo should be normalized; target_arrival on the result
        # is stored as UTC.
        from datetime import timezone as tz

        local = tz(timedelta(hours=2))
        target_local = datetime(2026, 5, 1, 16, 0, tzinfo=local)  # = 14:00 UTC
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target_local,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        assert plan.target_arrival == target_local.astimezone(UTC)


class TestPolarOverride:
    """Custom polar payload overrides the bundled archetype polar."""

    @staticmethod
    def _doubled_polar(base_name: str) -> BoatPolar:
        from openwind_data.routing.archetypes import BoatPolar

        base = get_polar(base_name)
        doubled = tuple(tuple(v * 2.0 for v in row) for row in base.boat_speed_kn)
        return BoatPolar(
            name="custom",
            length_ft=base.length_ft,
            type=base.type,
            category=base.category,
            examples=base.examples,
            performance_class=base.performance_class,
            tws_kn=base.tws_kn,
            twa_deg=base.twa_deg,
            boat_speed_kn=doubled,
        )

    async def test_override_changes_duration(self) -> None:
        # Doubling polar speeds → ~half the duration (modulo VMG kicker around
        # close-hauled, identical here because we set up a beam reach).
        adapter_base = StubAdapter(tws_kn=12.0, twd_deg=0.0)
        baseline = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter_base,
            segment_length_nm=10.0,
        )

        adapter_custom = StubAdapter(tws_kn=12.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter_custom,
            segment_length_nm=10.0,
            polar_override=self._doubled_polar("cruiser_40ft"),
        )
        # Halved speed → halved duration; allow 5 % slack for VMG corrections.
        assert report.duration_h == pytest.approx(baseline.duration_h / 2.0, rel=0.05)
        # Archetype label preserved (the override is a perf layer, not a relabel).
        assert report.archetype == "cruiser_40ft"

    async def test_override_used_in_compare_windows(self) -> None:
        # Sweep mode must thread polar_override through every window.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=0.0)
        custom = self._doubled_polar("cruiser_40ft")
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            DEPARTURE + timedelta(hours=3),
            "cruiser_40ft",
            sweep_interval_hours=1,
            adapter=adapter,
            segment_length_nm=10.0,
            polar_override=custom,
        )
        # 4 windows (hours 0..3), all using the custom polar.
        assert len(reports) == 4
        baseline_dur = reports[0].duration_h
        # Identical wind series + identical polar → identical durations across windows.
        for r in reports:
            assert r.duration_h == pytest.approx(baseline_dur, rel=0.01)

    async def test_override_used_in_eta_solver(self) -> None:
        adapter = StubAdapter(tws_kn=12.0, twd_deg=0.0)
        target = datetime(2026, 5, 1, 14, 0, tzinfo=UTC)
        baseline = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=StubAdapter(tws_kn=12.0, twd_deg=0.0),
            segment_length_nm=10.0,
        )
        custom = self._doubled_polar("cruiser_40ft")
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
            polar_override=custom,
        )
        assert plan.report.duration_h == pytest.approx(baseline.report.duration_h / 2.0, rel=0.05)
        assert plan.report.arrival_time == target


class TestMotorConfig:
    """When the polar carries motor_threshold_kn + motor_speed_kn, low-wind
    segments switch to the configured motor speed instead of crawling at the
    sail-derived polar speed."""

    @staticmethod
    def _polar_with_motor(
        base_name: str, *, threshold_kn: float | None, motor_kn: float | None
    ) -> BoatPolar:
        from openwind_data.routing.archetypes import BoatPolar

        base = get_polar(base_name)
        return BoatPolar(
            name=base.name,
            length_ft=base.length_ft,
            type=base.type,
            category=base.category,
            examples=base.examples,
            performance_class=base.performance_class,
            tws_kn=base.tws_kn,
            twa_deg=base.twa_deg,
            boat_speed_kn=base.boat_speed_kn,
            motor_threshold_kn=threshold_kn,
            motor_speed_kn=motor_kn,
        )

    async def test_motor_activates_in_light_wind(self) -> None:
        # 2 kn TWS on a 30 ft cruiser produces a sail speed well under 2 kn
        # post-efficiency, so the motor at 5 kn must kick in on every segment
        # and the resulting passage must be markedly faster than the no-motor
        # baseline.
        adapter_base = StubAdapter(tws_kn=2.0, twd_deg=90.0)
        baseline = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter_base,
            segment_length_nm=10.0,
        )
        assert all(not s.motor_used for s in baseline.segments)

        adapter_motor = StubAdapter(tws_kn=2.0, twd_deg=90.0)
        motor_polar = self._polar_with_motor("cruiser_30ft", threshold_kn=3.0, motor_kn=5.0)
        with_motor = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter_motor,
            segment_length_nm=10.0,
            polar_override=motor_polar,
        )
        # Every segment must report motor_used = True (light wind → all
        # segments under the 3 kn threshold).
        assert all(s.motor_used for s in with_motor.segments)
        # Each motor segment runs at exactly 5 kn (no efficiency / derate
        # applied under power).
        for s in with_motor.segments:
            assert s.boat_speed_kn == pytest.approx(5.0)
        # And the passage is much faster overall — order of magnitude check
        # only, since the StubAdapter floors at MIN_BOAT_SPEED_KN.
        assert with_motor.duration_h < baseline.duration_h * 0.6

    async def test_motor_skipped_above_threshold(self) -> None:
        # 12 kn TWS produces a polar speed >> 3 kn threshold → motor never
        # fires even when configured.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=90.0)
        motor_polar = self._polar_with_motor("cruiser_30ft", threshold_kn=3.0, motor_kn=5.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=10.0,
            polar_override=motor_polar,
        )
        assert all(not s.motor_used for s in report.segments)

    async def test_motor_ignored_when_only_one_field_set(self) -> None:
        # Defensive: threshold alone (no motor speed) must be a no-op so a
        # half-filled form on the frontend never silently changes durations.
        adapter_base = StubAdapter(tws_kn=2.0, twd_deg=90.0)
        baseline = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter_base,
            segment_length_nm=10.0,
        )

        adapter_half = StubAdapter(tws_kn=2.0, twd_deg=90.0)
        half = self._polar_with_motor("cruiser_30ft", threshold_kn=3.0, motor_kn=None)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter_half,
            segment_length_nm=10.0,
            polar_override=half,
        )
        assert report.duration_h == pytest.approx(baseline.duration_h, rel=1e-6)
        assert all(not s.motor_used for s in report.segments)


class TestModelChainOverride:
    """Caller-supplied model chain overrides the default AROME→ICON→ECMWF→GFS."""

    async def test_chain_walked_in_order(self) -> None:
        # AROME has no horizon → chain should fall through to ICON-EU.
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("meteofrance_arome_france",))
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        assert report.model == "icon_eu"

    async def test_chain_can_skip_default_models(self) -> None:
        # Only one model in the chain; if it has no horizon, all fail.
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("icon_eu",))
        with pytest.raises(ForecastHorizonError) as excinfo:
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                DEPARTURE,
                "cruiser_40ft",
                adapter=adapter,
                model="auto",
                model_chain=("icon_eu",),
                segment_length_nm=10.0,
            )
        assert excinfo.value.model == "icon_eu"

    async def test_chain_threaded_through_windows(self) -> None:
        # First-window resolution must respect model_chain, not fall back to
        # the hard-coded AUTO chain.
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("meteofrance_arome_france",))
        reports = await estimate_passage_windows(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            DEPARTURE + timedelta(hours=2),
            "cruiser_40ft",
            sweep_interval_hours=1,
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        assert all(r.model == "icon_eu" for r in reports)

    async def test_chain_threaded_through_eta_solver(self) -> None:
        adapter = HorizonLimitedStubAdapter(short_horizon_models=("meteofrance_arome_france",))
        target = datetime(2026, 5, 1, 14, 0, tzinfo=UTC)
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        assert plan.report.model == "icon_eu"


class GeoCoverageStubAdapter:
    """Per-(model, lat-band) coverage stub.

    ``model_coverage`` maps a model name to a predicate ``(lat, lon) -> bool``
    that returns True when the model has data at that point. Returns empty
    wind (``points=()``) when False; returns a constant-wind series when True.
    Lets us simulate the real-world "AROME France queried in the North Sea"
    scenario without going to network — each segment can independently hit
    or miss coverage for the primary model.
    """

    def __init__(
        self,
        model_coverage: dict[str, Callable[[float, float], bool]],
        tws_kn: float = 10.0,
        twd_deg: float = 0.0,
    ) -> None:
        self.model_coverage = model_coverage
        self.tws_kn = tws_kn
        self.twd_deg = twd_deg
        # Track every fetch call so tests can assert the per-segment retry
        # pattern (primary tried for all N segments, fallback for the K
        # missed ones only).
        self.calls: list[tuple[float, float, str]] = []

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        models = models or ["meteofrance_arome_france"]
        wind: dict[str, WindSeries] = {}
        for m in models:
            self.calls.append((lat, lon, m))
            predicate = self.model_coverage.get(m, lambda _lat, _lon: False)
            if predicate(lat, lon):
                points: list[WindPoint] = []
                t = start
                while t <= end:
                    points.append(
                        WindPoint(
                            time=t,
                            speed_kn=self.tws_kn,
                            direction_deg=self.twd_deg,
                            gust_kn=None,
                        )
                    )
                    t = t + timedelta(hours=1)
                wind[m] = WindSeries(model=m, points=tuple(points))
            else:
                wind[m] = WindSeries(model=m, points=())
        return ForecastBundle(
            lat=lat,
            lon=lon,
            start=start,
            end=end,
            wind_by_model=wind,
            sea=SeaSeries(points=()),
            requested_at=start,
        )


class TestNullDataPerSegmentFallback:
    """Per-segment fallback to the next chain model when the primary returns
    null wind for individual points — typical real-world case: route crosses
    the French / Dutch border and AROME France has data only on the south
    half. Issue raised by @f_blc on a German-border passage.
    """

    async def test_primary_covers_whole_route_uses_no_extra_fetches(self) -> None:
        """No fallback should fire when the primary covers everything —
        cost stays at 1 batched fetch per segment (preserves the existing
        behaviour for any route inside AROME's footprint).
        """
        adapter = GeoCoverageStubAdapter(
            model_coverage={
                "meteofrance_arome_france": lambda _lat, _lon: True,
                "icon_eu": lambda _lat, _lon: True,
            }
        )
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        # All segments use the primary; no fallback warning, no per-segment
        # extra HTTP call (only primary requests in adapter.calls).
        assert report.model == "meteofrance_arome_france"
        assert all(s.model_used == "meteofrance_arome_france" for s in report.segments)
        assert all(c[2] == "meteofrance_arome_france" for c in adapter.calls)
        assert not any("fallback" in w.lower() for w in report.warnings)

    async def test_primary_null_falls_back_to_next_model_per_segment(self) -> None:
        """Simulates a North-Sea-border route: AROME (France only) returns
        null everywhere; ICON-EU has full coverage. Every segment must
        resolve to icon_eu and the per-segment fallback re-fetches each.
        """
        adapter = GeoCoverageStubAdapter(
            model_coverage={
                # AROME has no coverage anywhere in this scenario.
                "meteofrance_arome_france": lambda _lat, _lon: False,
                "icon_eu": lambda _lat, _lon: True,
            }
        )
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],  # geographic position is opaque to the stub
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        # Full-route swap → ``model`` is promoted to icon_eu (matches the
        # legacy outer-AUTO-loop behaviour, no fallback warning needed).
        assert report.model == "icon_eu"
        assert all(s.model_used == "icon_eu" for s in report.segments)

    async def test_mixed_coverage_fallback_per_segment_with_warning(self) -> None:
        """Mixed case: AROME covers lat <= 43.2, ICON-EU covers everything.
        Some segments resolve to AROME, others to ICON-EU. ``report.model``
        stays the primary (AROME) and a warning surfaces the split.
        """
        adapter = GeoCoverageStubAdapter(
            model_coverage={
                "meteofrance_arome_france": lambda lat, _lon: lat <= 43.2,
                "icon_eu": lambda _lat, _lon: True,
            }
        )
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        # ``report.model`` keeps the primary so the UI doesn't lie about
        # which model was the user's pick.
        assert report.model == "meteofrance_arome_france"
        used = {s.model_used for s in report.segments}
        assert used == {"meteofrance_arome_france", "icon_eu"}
        # Warning surfaces the partial-coverage situation.
        assert any("fallback" in w.lower() for w in report.warnings)
        assert any("icon_eu" in w for w in report.warnings)

    async def test_all_models_null_raises_no_model_covered(self) -> None:
        """When every model in the chain returns null for a given point,
        the fallback exhausts and surfaces a user-actionable error
        (distinct from ForecastHorizonError, which is a time issue, not a
        coverage issue).
        """
        from openwind_data.routing.passage import NoModelCoveredError

        adapter = GeoCoverageStubAdapter(
            model_coverage={
                "meteofrance_arome_france": lambda _lat, _lon: False,
                "icon_eu": lambda _lat, _lon: False,
                "ecmwf_ifs025": lambda _lat, _lon: False,
                "gfs_seamless": lambda _lat, _lon: False,
            }
        )
        with pytest.raises(NoModelCoveredError) as excinfo:
            await estimate_passage(
                [MARSEILLE, PORQUEROLLES],
                DEPARTURE,
                "cruiser_40ft",
                adapter=adapter,
                model="auto",
                model_chain=(
                    "meteofrance_arome_france",
                    "icon_eu",
                    "ecmwf_ifs025",
                    "gfs_seamless",
                ),
                segment_length_nm=10.0,
            )
        msg = str(excinfo.value)
        assert "no model" in msg
        assert "off-coverage" in msg

    async def test_chain_walks_past_intermediate_null_model(self) -> None:
        """Three-model chain: AROME and ICON-D2 are both off-coverage,
        ICON-EU works. Each missed segment must walk past ICON-D2 and
        land on ICON-EU.
        """
        adapter = GeoCoverageStubAdapter(
            model_coverage={
                "meteofrance_arome_france": lambda _lat, _lon: False,
                "icon_d2": lambda _lat, _lon: False,
                "icon_eu": lambda _lat, _lon: True,
            }
        )
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_d2", "icon_eu"),
            segment_length_nm=10.0,
        )
        assert report.model == "icon_eu"
        assert all(s.model_used == "icon_eu" for s in report.segments)
        # Sanity check: ICON-D2 was attempted on at least one segment.
        models_attempted = {c[2] for c in adapter.calls}
        assert "icon_d2" in models_attempted
        assert "icon_eu" in models_attempted


class PrewarmingGeoCoverageStub(GeoCoverageStubAdapter):
    """The coverage stub, plus the batch warm-up the real adapter offers."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.prewarms: list[tuple[int, tuple[str, ...]]] = []

    async def prewarm_batch(
        self,
        points: list[tuple[float, float]],
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> None:
        self.prewarms.append((len(points), tuple(models or ())))


class TestAutoChainStartsWhereTheModelReaches:
    """Asking AROME about day 6 answers nulls, and the per-segment fallback
    then walks the chain point by point at two requests per point per step.
    The chain now starts at the first model that reaches the date."""

    NOW = datetime(2026, 10, 13, 6, 0, tzinfo=UTC)

    @pytest.mark.parametrize(
        ("lead_h", "first"),
        [
            (-24, "meteofrance_arome_france"),
            (12, "meteofrance_arome_france"),
            (48, "meteofrance_arome_france"),
            (49, "icon_eu"),
            (108, "icon_eu"),
            # ICON-EU's 120 h count from a run already hours old.
            (5 * 24, "ecmwf_ifs025"),
            (6 * 24, "ecmwf_ifs025"),
            (11 * 24, "gfs_seamless"),
            (20 * 24, "gfs_seamless"),
        ],
    )
    def test_chain_starts_at_the_first_model_that_reaches(self, lead_h, first) -> None:
        chain = auto_chain_from(self.NOW + timedelta(hours=lead_h), now=self.NOW)
        assert chain == AUTO_FALLBACK_CHAIN[AUTO_FALLBACK_CHAIN.index(first) :]

    async def test_day_six_passage_never_asks_arome_or_icon(self) -> None:
        # Every model has data in this stub, so only the date can steer the
        # choice: before the fix, auto picked AROME here.
        adapter = GeoCoverageStubAdapter(
            model_coverage={m: (lambda _lat, _lon: True) for m in AUTO_FALLBACK_CHAIN}
        )
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            datetime.now(UTC) + timedelta(days=6),
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            segment_length_nm=10.0,
        )
        assert report.model == "ecmwf_ifs025"
        assert {model for _, _, model in adapter.calls} == {"ecmwf_ifs025"}

    async def test_fallback_model_is_warmed_in_one_batch(self) -> None:
        # The points the primary cannot cover get their fallback model in one
        # batched call, like the primary, instead of two requests each.
        adapter = PrewarmingGeoCoverageStub(
            model_coverage={
                "meteofrance_arome_france": lambda lat, _lon: lat <= 43.2,
                "icon_eu": lambda _lat, _lon: True,
            }
        )
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            model="auto",
            model_chain=("meteofrance_arome_france", "icon_eu"),
            segment_length_nm=10.0,
        )
        missed = sum(1 for s in report.segments if s.model_used == "icon_eu")
        assert missed > 0
        assert (missed, ("icon_eu",)) in adapter.prewarms


class TestSweepFloorNeverBelowGridData:
    def test_pin_below_grid_does_not_resurrect_the_30deg_bug(self) -> None:
        # A user pinning 28 deg on a grid starting at 40 deg must not put the
        # sweep back on clamp-flat speeds where cos alone picks the optimum.
        import dataclasses

        polar = dataclasses.replace(get_polar("cruiser_30ft"), min_upwind_twa_deg=28.0)
        opt_twa, _ = best_vmg_upwind(polar, 10.0)
        assert opt_twa >= 40.0

    def test_pin_above_grid_still_wins(self) -> None:
        import dataclasses

        polar = dataclasses.replace(get_polar("cruiser_30ft"), min_upwind_twa_deg=55.0)
        opt_twa, _ = best_vmg_upwind(polar, 10.0)
        assert opt_twa >= 55.0


class TestBoatAwareLayout:
    """Weather-sampling mid-times are laid out at a boat-aware speed
    (`_layout_speed_kn`), not the historical 6 kn constant."""

    def _motor_polar(self, threshold_kn: float, motor_kn: float) -> BoatPolar:
        import dataclasses

        return dataclasses.replace(
            get_polar("cruiser_40ft"),
            motor_threshold_kn=threshold_kn,
            motor_speed_kn=motor_kn,
        )

    def test_layout_speed_mirrors_motor_rule(self) -> None:
        from openwind_data.routing.passage import _layout_speed_kn

        base = get_polar("cruiser_40ft")
        sail_ref = lookup_polar(base, 12.0, 110.0) * 0.75
        assert _layout_speed_kn(base, 0.75) == pytest.approx(sail_ref)
        # A motor-dominant config lays out at motor speed…
        assert _layout_speed_kn(self._motor_polar(15.0, 25.0), 0.75) == pytest.approx(25.0)
        # …but a low threshold leaves the sail estimate in charge.
        assert _layout_speed_kn(self._motor_polar(2.0, 5.0), 0.75) == pytest.approx(sail_ref)

    async def test_fast_motor_config_compresses_sampling_times(self) -> None:
        # ~41 nm at motor 25 kn: the passage lasts ~1.6 h, so the fetch
        # windows must be laid out on that scale — the old 6 kn constant
        # spread them over ~7 h (last fetch end past departure + 8 h).
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
            polar_override=self._motor_polar(15.0, 25.0),
        )
        assert all(s.motor_used for s in report.segments)
        last_fetch_end = max(end for (_, _, _, end) in adapter.calls)
        assert last_fetch_end < DEPARTURE + timedelta(hours=4)
        # Layout speed == actual speed (motor everywhere) → near-zero drift.
        assert report.max_sampling_drift_h is not None
        assert report.max_sampling_drift_h < 0.1

    async def test_drift_reported_for_plain_sailing(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        report = await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
        )
        # 10 kn TWS sails under the 12 kn reference layout, and each segment
        # is still read at the hour it is crossed.
        assert report.max_sampling_drift_h is not None
        assert report.max_sampling_drift_h < 0.1

    async def test_explicit_heuristic_still_wins(self) -> None:
        # Pinning heuristic_speed_kn keeps the historical layout even for a
        # motor-dominant config: 41 nm at 6 kn puts the last fetch window
        # past departure + 6 h.
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        await estimate_passage(
            [MARSEILLE, PORQUEROLLES],
            DEPARTURE,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
            heuristic_speed_kn=6.0,
            polar_override=self._motor_polar(15.0, 25.0),
        )
        last_fetch_end = max(end for (_, _, _, end) in adapter.calls)
        assert last_fetch_end > DEPARTURE + timedelta(hours=6)

    async def test_backward_path_uses_boat_aware_layout(self) -> None:
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        target = DEPARTURE + timedelta(hours=12)
        plan = await estimate_passage_for_arrival(
            [MARSEILLE, PORQUEROLLES],
            target,
            "cruiser_40ft",
            adapter=adapter,
            segment_length_nm=10.0,
            model="meteofrance_arome_france",
            polar_override=self._motor_polar(15.0, 25.0),
        )
        assert all(s.motor_used for s in plan.report.segments)
        earliest_fetch_start = min(start for (_, _, start, _) in adapter.calls)
        # Backward layout at 25 kn: earliest window ≈ target - 3 h. The old
        # 6 kn layout reached back past target - 7.5 h.
        assert earliest_fetch_start > target - timedelta(hours=4)
        assert plan.report.max_sampling_drift_h is not None
        assert plan.report.max_sampling_drift_h < 0.1


class TestSweepSimulationBudget:
    """A sweep costs windows x segments. Both factors were capped, their
    product was not, and the product is what runs on the CPU. Reachable
    without a key through /mcp, which is exempt from the REST rate limiter.
    """

    def test_leaves_a_request_within_budget_untouched(self) -> None:
        # 24 h at 1 h on a 4-segment route: 25 x 4 = 100 sims, nowhere near.
        interval, windows = resolve_sweep_interval(24, 1, 4)
        assert interval == 1
        assert windows == 25

    def test_widens_the_interval_until_the_product_fits(self) -> None:
        # 14 d at 1 h on a 49-segment route: 337 x 49 = 16513 sims.
        interval, windows = resolve_sweep_interval(336, 1, 49)
        assert interval > 1
        assert windows * 49 <= MAX_SWEEP_SIMULATIONS

    def test_never_narrows_what_the_caller_asked_for(self) -> None:
        """A caller asking for a coarse sweep keeps it, budget or no budget."""
        interval, _ = resolve_sweep_interval(336, 6, 4)
        assert interval == 6

    def test_a_single_window_is_always_allowed(self) -> None:
        """Degrading must bottom out at one window rather than loop forever
        on a route so long that even one simulation exceeds the budget."""
        interval, windows = resolve_sweep_interval(336, 1, MAX_SWEEP_SIMULATIONS * 2)
        assert windows == 1
        assert interval >= 1

    async def test_sweep_honours_the_budget_end_to_end(self) -> None:
        """The public entry point returns fewer, wider-spaced windows rather
        than refusing, and the departure times carry the effective interval."""
        adapter = StubAdapter(tws_kn=10.0, twd_deg=0.0)
        earliest = datetime(2026, 5, 1, 0, 0, tzinfo=UTC)
        # 50 waypoints ~8 nm apart: 49 segments, no sub-segmentation.
        route = [Point(43.0 + i * 0.10, 5.0 + i * 0.10) for i in range(50)]
        reports = await estimate_passage_windows(
            route,
            earliest,
            earliest + timedelta(days=13),
            "cruiser_40ft",
            sweep_interval_hours=1,
            adapter=adapter,
        )
        n_segments = len(reports[0].segments)
        assert len(reports) * n_segments <= MAX_SWEEP_SIMULATIONS
        # Spacing actually widened, and uniformly.
        spacing = reports[1].departure_time - reports[0].departure_time
        assert spacing > timedelta(hours=1)
        for a, b in pairwise(reports):
            assert b.departure_time - a.departure_time == spacing


class TestTidalGapNotice:
    """The ``currents.tidal_gap`` notice: raised where the current is not from a fine source."""

    async def test_cuxhaven_to_helgoland_names_the_elbe(self) -> None:
        # The stub adapter carries a current with no source label, which the
        # engine reads as "not from a fine source"; Cuxhaven roads sit within
        # 15 km of the Elbe entry the gap dataset lists.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0, current_kn=0.4, current_to_deg=90.0)
        report = await estimate_passage(
            [Point(53.87, 8.70), Point(54.18, 7.89)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
        )
        gap = [n for n in report.notices if n.code == "currents.tidal_gap"]
        assert len(gap) == 1
        assert "Elbe" in gap[0].params["zones"] or "Cuxhaven" in gap[0].params["zones"]
        assert gap[0].params["count"] >= 1
        assert "un point tous les 2 à 8 km" in gap[0].message
        assert any("courants de marée probablement forts" in w for w in report.warnings)

    @pytest.mark.parametrize(
        ("lat", "lon", "source", "warned"),
        [
            (55.30, -5.80, "cmems_nws_1500m", False),  # Mull of Kintyre: nine tenths
            (55.25, -5.80, "cmems_nws_1500m", True),  # three miles south: not compared
            (52.98, 4.77, "cmems_nws_1500m", False),  # Marsdiep: 1.4 times the stream
            (51.87, -5.33, "marc_atlne_2000m", True),  # Ramsey: 61 % of it
            (51.393, -3.145, "marc_atlne_2000m", True),  # Lavernock: 74 % of it
        ],
    )
    async def test_too_weak_is_not_said_where_the_comparison_says_otherwise(
        self, lat, lon, source, warned
    ) -> None:
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=270.0,
            current_kn=3.0,
            current_to_deg=10.0,
            current_source=source,
        )
        report = await estimate_passage(
            [Point(lat, lon - 0.005), Point(lat, lon + 0.005)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
        )
        gap = [n for n in report.notices if n.code == "currents.tidal_gap"]
        assert bool(gap) is warned

    async def test_marseille_to_porquerolles_is_quiet(self) -> None:
        adapter = StubAdapter(tws_kn=12.0, twd_deg=0.0, current_kn=0.3, current_to_deg=90.0)
        report = await estimate_passage(
            [Point(43.29, 5.37), Point(43.00, 6.20)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
        )
        assert not [n for n in report.notices if n.code == "currents.tidal_gap"]

    async def test_a_fine_source_silences_the_notice(self) -> None:
        # Same Elbe passage, but the legs carry a high-confidence current
        # (what a 90 m atlas will give): nothing to warn about.
        from openwind_data.routing.passage import engine as engine_module

        adapter = StubAdapter(tws_kn=12.0, twd_deg=180.0, current_kn=2.0, current_to_deg=300.0)
        original = engine_module.confidence_for_leg
        engine_module.confidence_for_leg = lambda *a: "high"  # type: ignore[assignment]
        try:
            report = await estimate_passage(
                [Point(53.87, 8.70), Point(54.18, 7.89)],
                DEPARTURE,
                "cruiser_30ft",
                adapter=adapter,
            )
        finally:
            engine_module.confidence_for_leg = original
        assert not [n for n in report.notices if n.code == "currents.tidal_gap"]

    async def test_a_fine_atlas_blind_to_the_pass_withholds_the_current(self, monkeypatch) -> None:
        # Bodø roads to Saltstraumen with NorKyst 800 m answering: the grid
        # has no cell in the 150 m channel and the snapshot lists it as blind.
        # Inside the 3 km blind spot the leg carries no current at all, runs
        # at boat speed, and the passage hears "current unknown", named.
        from openwind_data.currents import tidal_gaps

        passes = (
            tidal_gaps._Pass(
                "Saltstraumen", 67.2281, 14.6164, 8.0, frozenset({"norkyst_lofoten_800m"})
            ),
        )
        monkeypatch.setattr(
            tidal_gaps,
            "_load",
            lambda: tidal_gaps._Gaps(
                rings=(),
                passes=passes,
                pass_lat=np.array([67.2281]),
                pass_lon=np.array([14.6164]),
            ),
        )
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=200.0,
            current_kn=0.3,
            current_to_deg=60.0,
            current_source="norkyst_lofoten_800m",
        )
        report = await estimate_passage(
            [Point(67.25, 14.50), Point(67.2281, 14.6164)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=1.0,
        )
        unknown = [n for n in report.notices if n.code == "currents.unknown"]
        assert len(unknown) == 1 and unknown[0].params["zones"] == "Saltstraumen"
        assert "courant inconnu" in unknown[0].message
        assert not [n for n in report.notices if n.code == "currents.tidal_gap"]

        def km_to_pass(s: SegmentReport) -> float:
            # Closest end of the leg: the rule measures from the whole leg.
            return min(
                math.hypot((p.lat - 67.2281) * 111, (p.lon - 14.6164) * 111 * 0.39)
                for p in (s.start, s.end)
            )

        near = [s for s in report.segments if km_to_pass(s) < 2.5]
        far = [s for s in report.segments if km_to_pass(s) > 3.5]
        assert near and far
        for s in near:
            assert s.current_source == "unknown"
            assert s.current_speed_kn is None and s.current_direction_to_deg is None
            assert s.current_confidence is None and s.sog_kn is None
        for s in far:
            assert s.current_source == "norkyst_lofoten_800m"
            assert s.current_speed_kn == 0.3 and s.current_confidence == "high"

    async def test_a_long_leg_through_the_blind_pass_is_caught_too(self, monkeypatch) -> None:
        # Default 10 nm legs: the midpoint of the leg that crosses Saltstraumen
        # sits 9 km away, outside the 3 km blind spot, yet the leg crosses the
        # channel; the blind spot is measured from the closest point of the leg.
        from openwind_data.currents import tidal_gaps

        passes = (
            tidal_gaps._Pass(
                "Saltstraumen", 67.2281, 14.6164, 8.0, frozenset({"norkyst_lofoten_800m"})
            ),
        )
        monkeypatch.setattr(
            tidal_gaps,
            "_load",
            lambda: tidal_gaps._Gaps(
                rings=(), passes=passes, pass_lat=np.array([67.2281]), pass_lon=np.array([14.6164])
            ),
        )
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=200.0,
            current_kn=0.3,
            current_to_deg=60.0,
            current_source="norkyst_lofoten_800m",
        )
        # One leg from 8 nm west of the pass to 8 nm east of it, through it.
        report = await estimate_passage(
            [Point(67.2281, 14.28), Point(67.2281, 14.95)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=20.0,
        )
        assert len(report.segments) == 1
        assert report.segments[0].current_source == "unknown"
        assert report.segments[0].current_speed_kn is None
        unknown = [n for n in report.notices if n.code == "currents.unknown"]
        assert len(unknown) == 1 and unknown[0].params["zones"] == "Saltstraumen"

    async def test_a_coarse_source_beside_a_listed_pass_withholds_the_current(self) -> None:
        # Euripus with the 4.2 km Mediterranean atlas: the pass is on file
        # because no fine source serves it, so any coarse value there is a
        # cell's average of the race. Withheld within 3 km, kept beyond.
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=0.0,
            current_kn=0.8,
            current_to_deg=180.0,
            current_source="cmems_med_4200m",
        )
        report = await estimate_passage(
            [Point(38.40, 23.70), Point(38.4628, 23.5894)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=1.0,
        )
        assert report.segments[0].current_source == "cmems_med_4200m"
        assert report.segments[-1].current_source == "unknown"
        unknown = [n for n in report.notices if n.code == "currents.unknown"]
        assert len(unknown) == 1 and "Euripus" in unknown[0].params["zones"]
        # The approach legs sit within 15 km of the same pass: named once,
        # as unknown, not again as "probably too weak".
        assert not [n for n in report.notices if n.code == "currents.tidal_gap"]

    async def test_a_pass_served_low_keeps_its_current_and_says_so(self) -> None:
        # Dorus Mor under Copernicus 1.5 km: 47 % of the published 8 kt, but
        # turning at the right time. The leg keeps it, and the passage quotes
        # the published figure once, not the vaguer "probably too weak" too.
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=270.0,
            current_kn=0.8,
            current_to_deg=10.0,
            current_source="cmems_nws_1500m",
        )
        report = await estimate_passage(
            [Point(56.12, -5.615), Point(56.13, -5.60)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=1.0,
        )
        assert {s.current_source for s in report.segments} == {"cmems_nws_1500m"}
        assert all(s.current_speed_kn == 0.8 for s in report.segments)
        # Corryvreckan, 8 km away, is another matter.
        low, gap = [n for n in report.notices if n.code.startswith("currents.")]
        assert low.code == "currents.underestimated"
        assert gap.code == "currents.tidal_gap" and "Dorus Mor" not in gap.params["zones"]
        assert low.params == {"zones": "Dorus Mor", "spring_range": "8", "count": 1}
        assert "atteint 8 kt en vives-eaux" in low.message

    async def test_under_a_quarter_of_the_current_the_leg_is_unknown(self) -> None:
        # Kyle Rhea under the same atlas: 11 % of the published 8 kt. No value,
        # an arrival computed without current, and the figure to count with.
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=270.0,
            current_kn=0.8,
            current_to_deg=10.0,
            current_source="cmems_nws_1500m",
        )
        report = await estimate_passage(
            [Point(57.23, -5.66), Point(57.28, -5.63)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=5.0,
        )
        assert {s.current_source for s in report.segments} == {"unknown"}
        assert all(s.current_speed_kn is None and s.sog_kn is None for s in report.segments)
        [unknown] = [n for n in report.notices if n.code.startswith("currents.")]
        assert unknown.code == "currents.unknown"
        assert unknown.params == {"zones": "Kyle Rhea 8 kt", "count": 1}

    async def test_a_current_withheld_upstream_still_names_its_pass(self) -> None:
        # Cordemais on the global model: the cascade already took the value and
        # its label away, no atlas is read along the leg.
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=270.0,
            hs_m=0.3,
            current_source="unknown",
        )
        report = await estimate_passage(
            [Point(47.276, -1.90), Point(47.273, -1.87)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=5.0,
        )
        [unknown] = [n for n in report.notices if n.code.startswith("currents.")]
        assert unknown.params == {"zones": "Loire - Cordemais 3 kt", "count": 1}

    async def test_the_rance_basin_has_no_current(self) -> None:
        # Saint-Malo roads to Saint-Suliac, above the tidal power plant: the
        # stub answers 1 kt everywhere with a fine label, as MARC would. In
        # the basin the plant sets the stream, so the leg runs at boat speed
        # and the notice names the Rance; out at sea the value stays.
        adapter = StubAdapter(
            tws_kn=12.0,
            twd_deg=270.0,
            current_kn=1.0,
            current_to_deg=0.0,
            current_source="marc_finis_250m",
        )
        report = await estimate_passage(
            [Point(48.66, -2.05), Point(48.6181, -2.0233), Point(48.567, -1.975)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
            segment_length_nm=1.0,
        )
        first, last = report.segments[0], report.segments[-1]
        assert first.current_source == "marc_finis_250m" and first.current_speed_kn == 1.0
        assert last.current_source == "unknown" and last.current_speed_kn is None
        assert last.sog_kn is None
        assert last.duration_h == pytest.approx(last.distance_nm / last.boat_speed_kn)
        unknown = [n for n in report.notices if n.code == "currents.unknown"]
        assert len(unknown) == 1 and "Rance" in unknown[0].params["zones"]


class TestDeadWaterNotice:
    async def test_a_leg_the_cascade_withheld_is_named_as_dead_water(self) -> None:
        # A river beyond the tidal model, outside every documented zone: the
        # cascade hands the engine an "unknown" source with no current (dead
        # water of a coastal atlas). No zone or pass explains it, so the
        # notice is the dead-water one.
        adapter = StubAdapter(tws_kn=12.0, twd_deg=270.0, hs_m=0.3, current_source="unknown")
        report = await estimate_passage(
            [Point(47.44, -2.40), Point(47.30, -2.10)],
            DEPARTURE,
            "cruiser_30ft",
            adapter=adapter,
        )
        assert all(
            s.current_source == "unknown" and s.current_speed_kn is None for s in report.segments
        )
        assert all(s.current_confidence is None for s in report.segments)
        dead = [n for n in report.notices if n.code == "currents.unknown_water"]
        assert len(dead) == 1 and dead[0].params["count"] == len(report.segments)
        assert not [n for n in report.notices if n.code == "currents.unknown"]
