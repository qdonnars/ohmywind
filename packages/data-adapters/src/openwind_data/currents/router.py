# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Composite marine adapter — SHOM > MARC > Open-Meteo cascade.

Wraps an upstream ``MarineDataAdapter`` (typically ``OpenMeteoAdapter``)
plus a ``MarcAtlasRegistry`` and a ``ShomC2dRegistry``. Returns a
``ForecastBundle`` whose ``sea`` series has currents (and tide heights, for
MARC only — SHOM C2D does not carry heights) overridden by the finest
available source at each waypoint:

1. **SHOM Atlas C2D** (top priority, but only up close): the digital
   edition of the French tidal-stream atlases. Per the SHOM notice these
   are outputs of 1988-2002 tidal models, depth-averaged and resampled on
   a lattice whose pitch is sub-kilometre in a few cartouches (Golfe du
   Morbihan, Rade de Brest, Sein, Bretagne nord) and 1.3 to 20 km
   elsewhere. Used only where a C2D point sits within 0.5 km of the query,
   which selects those fine cartouches and nothing else (see
   ``ShomC2dRegistry._MAX_NEAREST_KM`` for the evidence).
2. **MARC PREVIMER** (mid priority): regular harmonic grid (250 m to
   2 km, 38 constituents, recent bathymetry). Carries the shelf, the wide
   races and everything SHOM only sampled coarsely.
3. **Open-Meteo SMOC** (fallback): 8 km global Mercator. Used only when
   neither SHOM nor MARC cover the waypoint.

Wave fields are always passed through from Open-Meteo (no SHOM/MARC wave
atlases). Tide heights come from MARC only when the waypoint falls
inside a MARC emprise — SHOM C2D doesn't ship height series.

Ahead of all three, a **documented unknown zone** (``unknown_zones``: the
Rance above its tidal power plant) withholds what it lists: currents and,
when the zone says so, tide heights come back ``None`` with the source
``"unknown"``, whatever an atlas or SMOC holds there. Behind all three, a
current its source cannot give beside a known pass is withheld too
(``pass_verdict``); the height stays.

The source found is that of the **tide**. The general circulation and the wave
drift are then added to it (``currents.surface``), the same way everywhere,
when the deployment holds the global model's parts.

Provenance is exposed on each ``SeaPoint`` via ``current_source``:
``"shom_c2d_<atlas_id>_<zone>"`` inside SHOM, the atlas's own
``source_label`` (``"marc_<atlas>_<res>m"`` for MARC, ``"<source>_<zone>_<res>m"``
for any other atlas in the standard format) inside an atlas,
``"openmeteo_smoc"`` outside both, and ``"unknown"`` in a documented zone.
The label names the source of the current: where an atlas gives a height but
has no current cell, the current is the upstream's and keeps its label.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np

from openwind_data.adapters.base import (
    GLOBAL_CURRENT_SOURCE,
    ForecastBundle,
    MarineDataAdapter,
    SeaPoint,
    SeaSeries,
    StreamingAdapter,
    StreamReader,
)
from openwind_data.currents.atlas_streams import AtlasStreams
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.pass_verdict import passes_at
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.surface import GlobalParts
from openwind_data.currents.sweep_memo import (
    MarcReader,
    SeaMemo,
    ShomReader,
    SweepMarcReader,
    SweepShomReader,
)
from openwind_data.currents.unknown_zones import (
    UNKNOWN_CURRENT_SOURCE,
    unknown_zone_at,
)


@dataclass
class CompositeMarineAdapter:
    """``MarineDataAdapter`` that overrides Open-Meteo currents/tide via the
    SHOM > MARC > SMOC cascade.

    Lifecycle methods on the upstream adapter (e.g. ``aclose``) are not
    delegated; callers manage the lifecycle of the upstream they pass in.
    ``prewarm_batch`` is delegated, because it is not lifecycle: it is the
    optimisation that turns one fetch per route segment into one batched call
    for the whole corridor, and an engine probing this adapter with
    ``hasattr`` would otherwise silently lose it the moment the cascade is
    wired in front of Open-Meteo. The overrides are applied on read, in
    ``fetch``, so warming the upstream cache changes nothing but the number of
    round-trips.

    ``shom`` is optional; when omitted (or empty), the cascade reduces to
    MARC > SMOC and the adapter behaves identically to the previous
    two-tier version. This lets callers skip SHOM in benches or in
    deployments where the C2D artefacts aren't shipped.
    """

    upstream: MarineDataAdapter
    marc: MarcAtlasRegistry
    shom: ShomC2dRegistry | None = None
    parts: GlobalParts | None = None

    async def prewarm_batch(
        self,
        points: list[tuple[float, float]],
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> None:
        """Hand the corridor to the upstream's batched warm-up, if it has one.

        Best-effort on both counts: an upstream without the method (a browser
        cache, a stub) simply has nothing to warm, and the upstream's own
        implementation already swallows its failures.
        """
        warm = getattr(self.upstream, "prewarm_batch", None)
        if warm is None:
            return
        await warm(points, start, end, models=models)

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        bundle = await self.upstream.fetch(lat, lon, start, end, models=models)
        return self.apply_atlases(bundle, lat, lon)

    def streams(self) -> AtlasStreams:
        """The atlases alone, at any place of a route, for one passage estimate."""
        return AtlasStreams(self.marc, self.shom, self.parts)

    def for_sweep(self) -> CompositeMarineAdapter:
        """The same cascade for one sweep, reading each atlas once per point and day.

        Same upstream, same registries, same answers; only the repeated
        predictions go away. Drop it when the sweep ends.
        """
        return _SweepMarineAdapter(self.upstream, self.marc, self.shom, self.parts)

    def apply_atlases(self, bundle: ForecastBundle, lat: float, lon: float) -> ForecastBundle:
        """The cascade on a bundle already in hand, with no request.

        What ``fetch`` does once Open-Meteo has answered. Public so a caller
        can run the atlases alone on a bare series of times: a sea series
        whose fields are all ``None`` comes back with the atlas current and
        tide where an atlas covers the point, and untouched (``current_source``
        still ``None``) where none does. That is how the MCP tidal-stream tool
        answers without spending an Open-Meteo request.
        """
        return self._cascade(bundle, lat, lon, self.marc, self.shom)

    def _cascade(
        self,
        bundle: ForecastBundle,
        lat: float,
        lon: float,
        marc: MarcReader,
        shom: ShomReader | None,
    ) -> ForecastBundle:
        """``apply_atlases``, on the readers it is handed: the registries or their memo."""
        zone = unknown_zone_at(lat, lon)
        if zone is not None:
            return _withhold(bundle, zone.fields)
        served = self._served(bundle, lat, lon, marc, shom)
        source = next((p.current_source for p in served.sea.points if p.current_source), None)
        if passes_at(lat, lon, source or GLOBAL_CURRENT_SOURCE).unknown is not None:
            # A tenth of a knot at the Étel bar is no current to plan on, nor
            # is the quiet stream a coarse grid puts through Corryvreckan.
            return replace(_withhold(served, frozenset({"current"})), open_sea=bundle.sea)
        if self.parts is None or source == UNKNOWN_CURRENT_SOURCE:
            return served
        return _with_parts(served, bundle, lat, lon, source, self.parts)

    def _served(
        self,
        bundle: ForecastBundle,
        lat: float,
        lon: float,
        marc: MarcReader,
        shom: ShomReader | None,
    ) -> ForecastBundle:
        """The first source of the cascade that answers, before anything is withheld."""
        # Try SHOM first (highest priority). When it covers, override the
        # currents; waves stay on Open-Meteo, the tide height is MARC's.
        if shom is not None and shom.covers(lat, lon):
            return self._apply_shom(bundle, lat, lon, marc, shom)
        atlas = marc.covers(lat, lon)
        if atlas is None:
            # The current stays Open-Meteo's: no atlas here, or a tide too weak
            # to speak for it. The height of an atlas that only passes on the
            # current stands (``height_cell_at``).
            return _with_atlas_height(bundle, lat, lon, marc)

        # Inside MARC: predict the full series in one shot (vectorised).
        times = [p.time for p in bundle.sea.points]
        if not times:
            return bundle
        h_series = marc.predict_height_series(lat, lon, times)
        c_series = marc.predict_current_series(lat, lon, times)
        # Dead water in a coastal atlas (the Seine above Tancarville): withheld,
        # not replaced by a zero nor by the global model under the atlas's name.
        cell = marc.cell_at(lat, lon)
        current_dead = cell is not None and cell.current_dead
        height_dead = cell is not None and cell.height_dead
        if h_series is None and c_series is None and not (current_dead or height_dead):
            # No MARC data at this exact cell despite atlas coverage — fall back.
            return bundle

        source_label = UNKNOWN_CURRENT_SOURCE if current_dead else atlas.source_label
        if c_series is None and not current_dead:
            # The atlas has a height here but no current cell (a coastal cell
            # its U/V grid masks): the current stays the upstream's, and so
            # does its name. Under the atlas's label an 8 km global value read
            # as a 700 m one, with the confidence that goes with it and none
            # of the warnings a coarse source earns near a pass. Where the
            # upstream carries no current at all (the bare series of the
            # tidal-stream tool), the label still names the atlas the height
            # comes from.
            upstream_label = next(
                (
                    p.current_source
                    for p in bundle.sea.points
                    if p.current_speed_kn is not None and p.current_source
                ),
                None,
            )
            if upstream_label is not None:
                source_label = upstream_label
        h_arr = h_series[0] if h_series is not None else None
        if c_series is not None:
            speeds_kn, dirs_to_deg, _ = c_series
        else:
            speeds_kn, dirs_to_deg = None, None

        new_points: list[SeaPoint] = []
        for i, p in enumerate(bundle.sea.points):
            new_tide = float(h_arr[i]) if h_arr is not None else p.tide_height_m
            new_speed = float(speeds_kn[i]) if speeds_kn is not None else p.current_speed_kn
            new_dir = (
                float(dirs_to_deg[i]) if dirs_to_deg is not None else p.current_direction_to_deg
            )
            if current_dead:
                new_speed = new_dir = None
            if height_dead:
                new_tide = None
            new_points.append(
                SeaPoint(
                    time=p.time,
                    wave_height_m=p.wave_height_m,
                    wave_period_s=p.wave_period_s,
                    wave_direction_deg=p.wave_direction_deg,
                    wind_wave_height_m=p.wind_wave_height_m,
                    swell_wave_height_m=p.swell_wave_height_m,
                    current_speed_kn=new_speed,
                    current_direction_to_deg=new_dir,
                    tide_height_m=new_tide,
                    current_source=source_label,
                )
            )
        return ForecastBundle(
            lat=bundle.lat,
            lon=bundle.lon,
            start=bundle.start,
            end=bundle.end,
            wind_by_model=bundle.wind_by_model,
            sea=SeaSeries(points=tuple(new_points)),
            requested_at=bundle.requested_at,
            open_sea=bundle.sea,
        )

    def _apply_shom(
        self,
        bundle: ForecastBundle,
        lat: float,
        lon: float,
        marc: MarcReader,
        shom: ShomReader,
    ) -> ForecastBundle:
        """Override the bundle's currents with SHOM Atlas C2D predictions.

        Wave fields stay on Open-Meteo. The C2D ships no height: the tide is
        MARC's where MARC holds one, and nothing where every cell around is
        cut, rather than the global model's (4.9 m of range at Vannes for
        2.7 in the gulf). The source label embeds atlas id + zone
        name, e.g. ``"shom_c2d_558_morbihan"``.
        """
        times = [p.time for p in bundle.sea.points]
        if not times:
            return bundle
        result = shom.predict_current_series(lat, lon, times)
        if result is None:
            return bundle
        speeds_kn, dirs_to_deg, source_label = result
        heights = marc.predict_height_series(lat, lon, times)
        cell = marc.cell_at(lat, lon) if heights is None else None
        height_dead = cell is not None and cell.height_dead
        new_points: list[SeaPoint] = []
        for i, p in enumerate(bundle.sea.points):
            new_points.append(
                SeaPoint(
                    time=p.time,
                    wave_height_m=p.wave_height_m,
                    wave_period_s=p.wave_period_s,
                    wave_direction_deg=p.wave_direction_deg,
                    wind_wave_height_m=p.wind_wave_height_m,
                    swell_wave_height_m=p.swell_wave_height_m,
                    current_speed_kn=float(speeds_kn[i]),
                    current_direction_to_deg=float(dirs_to_deg[i]),
                    tide_height_m=(
                        float(heights[0][i])
                        if heights is not None
                        else (None if height_dead else p.tide_height_m)
                    ),
                    current_source=source_label,
                )
            )
        return ForecastBundle(
            lat=bundle.lat,
            lon=bundle.lon,
            start=bundle.start,
            end=bundle.end,
            wind_by_model=bundle.wind_by_model,
            sea=SeaSeries(points=tuple(new_points)),
            requested_at=bundle.requested_at,
            open_sea=bundle.sea,
        )


@dataclass
class _SweepMarineAdapter(CompositeMarineAdapter):
    """The composite adapter of one sweep: see ``CompositeMarineAdapter.for_sweep``."""

    def __post_init__(self) -> None:
        self._marc_reader = SweepMarcReader(self.marc)
        self._shom_reader = SweepShomReader(self.shom) if self.shom is not None else None
        self._streams = AtlasStreams(self.marc, self.shom, self.parts)
        self._seas = SeaMemo(
            lambda bundle, lat, lon: self._cascade(
                bundle, lat, lon, self._marc_reader, self._shom_reader
            )
        )

    def streams(self) -> AtlasStreams:
        return self._streams

    def apply_atlases(self, bundle: ForecastBundle, lat: float, lon: float) -> ForecastBundle:
        return self._seas(bundle, lat, lon)


def _with_parts(
    served: ForecastBundle,
    upstream: ForecastBundle,
    lat: float,
    lon: float,
    source: str | None,
    parts: GlobalParts,
) -> ForecastBundle:
    """The served tide with the rest of the current on top (``currents.surface``).

    Where no atlas spoke, the tide is the global model's: the whole equation
    replaces the total the upstream carried, at the hours the parts hold.
    """
    points = served.sea.points
    times = [p.time for p in points]
    if source in (None, GLOBAL_CURRENT_SOURCE):
        total = parts.total(lat, lon, times)
        if total is None:
            return served
        east, north = total
        label = GLOBAL_CURRENT_SOURCE
    else:
        speed = np.array([_or_nan(p.current_speed_kn) for p in points])
        to = np.radians([_or_nan(p.current_direction_to_deg) for p in points])
        east, north = speed * np.sin(to), speed * np.cos(to)
        extra = parts.added(lat, lon, times, (east, north))
        if extra is None:
            return served
        east, north = east + extra[0], north + extra[1]
        label = source
    speeds = np.hypot(east, north)
    dirs = np.degrees(np.arctan2(east, north)) % 360.0
    mixed = tuple(
        p
        if np.isnan(s)
        else replace(
            p,
            current_speed_kn=float(s),
            current_direction_to_deg=float(d),
            current_source=label,
        )
        for p, s, d in zip(points, speeds, dirs, strict=True)
    )
    return replace(served, sea=SeaSeries(points=mixed), open_sea=served.open_sea or upstream.sea)


def _or_nan(value: float | None) -> float:
    return float("nan") if value is None else value


def _with_atlas_height(
    bundle: ForecastBundle, lat: float, lon: float, marc: MarcReader
) -> ForecastBundle:
    """The bundle with the tide height of the atlas that holds one, if any."""
    times = [p.time for p in bundle.sea.points]
    heights = marc.predict_height_series(lat, lon, times) if times else None
    if heights is None:
        return bundle
    points = tuple(
        replace(p, tide_height_m=float(h))
        for p, h in zip(bundle.sea.points, heights[0], strict=True)
    )
    return replace(bundle, sea=SeaSeries(points=points))


def _withhold(bundle: ForecastBundle, fields: frozenset[str]) -> ForecastBundle:
    """The bundle with ``fields`` blanked: currents, tide heights or both.

    Waves pass through: a zone documents a stream nobody describes, not a
    sea state. Wind is never touched.
    """
    no_current = "current" in fields
    no_tide = "tide" in fields
    new_points = tuple(
        SeaPoint(
            time=p.time,
            wave_height_m=p.wave_height_m,
            wave_period_s=p.wave_period_s,
            wave_direction_deg=p.wave_direction_deg,
            wind_wave_height_m=p.wind_wave_height_m,
            swell_wave_height_m=p.swell_wave_height_m,
            current_speed_kn=None if no_current else p.current_speed_kn,
            current_direction_to_deg=None if no_current else p.current_direction_to_deg,
            tide_height_m=None if no_tide else p.tide_height_m,
            current_source=UNKNOWN_CURRENT_SOURCE if no_current else p.current_source,
        )
        for p in bundle.sea.points
    )
    return ForecastBundle(
        lat=bundle.lat,
        lon=bundle.lon,
        start=bundle.start,
        end=bundle.end,
        wind_by_model=bundle.wind_by_model,
        sea=SeaSeries(points=new_points),
        requested_at=bundle.requested_at,
        open_sea=bundle.sea,
    )


@dataclass(frozen=True, slots=True)
class _WeatherWithStreams:
    weather: MarineDataAdapter
    reader: StreamReader

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        return await self.weather.fetch(lat, lon, start, end, models=models)

    def streams(self) -> StreamReader:
        return self.reader


def answering_source(adapter: MarineDataAdapter, lat: float, lon: float) -> str:
    """The label of what answers for the current at (lat, lon), before a pass withholds it.

    The global model where no atlas does, ``"unknown"`` in a documented zone
    and in the dead water of an atlas. A series already withheld has lost this
    name, and with it the reason: ask here, then
    :func:`~openwind_data.currents.pass_verdict.passes_at`.
    """
    if not isinstance(adapter, CompositeMarineAdapter):
        return GLOBAL_CURRENT_SOURCE
    return adapter.streams().point(lat, lon).source or GLOBAL_CURRENT_SOURCE


def with_streams(weather: MarineDataAdapter, atlases: MarineDataAdapter) -> MarineDataAdapter:
    """``weather``, with the current read along the route in the atlases of ``atlases``.

    For the weather the web app samples itself and posts with its request. It
    holds one current per corridor point, from these same atlases, which says
    nothing of what lies between two points. Reading the atlases costs a few
    tens of milliseconds and no request. ``weather`` comes back as it is where
    the deployment has no atlas.
    """
    if not isinstance(atlases, StreamingAdapter):
        return weather
    return _WeatherWithStreams(weather, atlases.streams())


def compose_marine_adapter(
    upstream: MarineDataAdapter,
    marc: MarcAtlasRegistry | None,
    shom: ShomC2dRegistry | None,
    parts: GlobalParts | None = None,
) -> MarineDataAdapter:
    """Wrap ``upstream`` in the cascade the shipped datasets can actually feed.

    The rule used to be written twice, once in ``build_server()`` for the MCP
    tools and nowhere at all for the REST live path, which is how the two
    ended up answering different currents for the same waypoint (audit M2).
    It is a rule worth stating once:

    - no MARC atlas, no composite. SHOM alone would give a route that jumps
      between hand-curated cartouches and 8 km SMOC with nothing in between,
      which reads as noise rather than as detail. MARC is what makes the
      cascade continuous, so without it the plain upstream is the honest
      answer.
    - MARC present: compose, and add SHOM on top when it has points.

    An empty registry is treated as an absent one: a deployment built without
    the dataset secret gets objects that load fine and cover nothing.
    """
    if marc is None or not marc.atlases:
        return upstream
    shom_available = shom is not None and shom.lats.size > 0
    return CompositeMarineAdapter(
        upstream=upstream,
        marc=marc,
        shom=shom if shom_available else None,
        parts=parts,
    )
