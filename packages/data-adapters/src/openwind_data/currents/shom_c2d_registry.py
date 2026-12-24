# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Runtime SHOM Atlas C2D registry: spatial index + tide-relative predictor.

Loads the Parquet + JSON artefacts produced by ``scripts/build_shom_c2d.py``
and exposes prediction at any ``(lat, lon, datetime)`` independently of MARC.

Pipeline at query time:

1. Test bbox membership (cheap rectangle test). Outside the SHOM bbox, the
   caller falls back to MARC or SMOC.
2. KDTree-nearest lookup over the ~13 k scattered points → returns the
   point's 4 series (U/V at vives-eaux 95 and mortes-eaux 45) and its
   reference port key.
3. Harmonic prediction from the reference port's constants to find the PM
   (or BM) event nearest to the query time. Yields the ``hour_offset`` ∈
   [-6, +6] used to linear-interp the 13-sample series.
4. Linear interpolation in time over the 13-hour series, twice (coef 45
   and coef 95), and finally a linear interpolation in coefficient based
   on the semi-diurnal amplitude predicted at Brest at that instant.

Step 3 is evaluated for a whole series at once: it samples the harmonic on a
5-minute grid around each instant, the grids of neighbouring instants overlap
almost entirely, and the union of them is one call instead of 169 per
instant. See the block comment on the scan lattice below.

All harmonic constants live in the JSON file shipped alongside the
Parquet, so this module never imports MARC at runtime — the MARC
dependency is purely build-time. If MARC is dropped in a later iteration,
SHOM C2D keeps working.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from openwind_data.currents.harmonic import predict as harmonic_predict

# Hour offsets covered by the SHOM 13-sample series, in hours relative to
# PM/BM at the reference port.
_HOUR_OFFSETS = np.arange(-6, 7, dtype=float)
# SHOM's unit of height at Brest (m): the coefficient of a tide is 100 times
# its semi-diurnal amplitude (half its range) over 3.05 m.
_BREST_UNIT_HEIGHT_M = 3.05
# The semi-diurnal constituents, the only ones the coefficient counts.
_SEMI_DIURNAL = frozenset(
    {"2N2", "MU2", "N2", "NU2", "M2", "LAM2", "LA2", "L2", "T2", "S2", "R2", "K2"}
)
# K2 over S2, amplitudes, from the equilibrium tide. K2 is what sets the
# equinox springs apart from the solstice ones: when the port's constants
# leave it out, it is inferred from S2 (same phase lag, their speeds differ by
# 0.08 degree per hour).
_K2_OVER_S2 = 0.272
# How wide a window to scan around the query time when locating a tide
# event. Wider than half the M2 period (12.42 h) on each side, so the
# nearest high and low water are inside whichever side they fall; the
# window then often holds two high waters, and the search keeps the nearer.
_TIDE_SCAN_HALFWINDOW = timedelta(hours=7.0)
# Sampling step inside the scan window (minutes). 5-min step gives < 1 min
# of error on the located extremum, well below the harmonic resolution.
_TIDE_SCAN_STEP_MIN = 5

# ---------------------------------------------------------------------------
# The scan lattice
#
# The search for the tide event samples the harmonic on a regular grid around
# each query time, every 5 minutes over +-7 h. Done one query at a time, that
# is 169 harmonic predictions per instant, and a 30-day hourly series pays it
# 721 times over. Measured 1.4 ms per instant, 1.03 s for the series (audit C2),
# on the event loop, blocking every other request on the single worker.
#
# The windows of neighbouring instants overlap almost entirely, and they all
# fall on one 5-minute lattice: every query time in a series is a whole number
# of steps from the first. So the whole
# series needs the harmonic evaluated once, on the union of its windows, and
# everything after that is indexing. Same samples, same order, same numbers.
# ---------------------------------------------------------------------------
_LATTICE_STEP = timedelta(minutes=_TIDE_SCAN_STEP_MIN)
_LATTICE_STEP_US = _TIDE_SCAN_STEP_MIN * 60 * 1_000_000
# Lattice offsets of the tide-event window: +-7 h in 5-minute steps.
_EVENT_HALF_STEPS = int(_TIDE_SCAN_HALFWINDOW.total_seconds() / 60 / _TIDE_SCAN_STEP_MIN)
_EVENT_STEPS = np.arange(-_EVENT_HALF_STEPS, _EVENT_HALF_STEPS + 1)
# A high water stands above everything within three hours of it; two crests
# closer than that are one high water with a double top (the tenue du plein
# of the Seine), and its higher crest is the event.
_EVENT_MERGE_STEPS = int(3 * 60 / _TIDE_SCAN_STEP_MIN)
# How many lattice samples the harmonic sees at once. 16 384 keeps its
# working set around 30 MB whatever the caller asks for, and is well past the
# 9 000 a 30-day hourly series needs, so the common case runs in one block.
_HARMONIC_BLOCK = 16384


def _as_utc(t: datetime) -> datetime:
    """Match what the scalar helpers did: assume UTC when the caller was vague."""
    return t if t.tzinfo is not None else t.replace(tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _ScanGroup:
    """Query times that share one 5-minute lattice, and where each one sits on it.

    A series is normally one group: Open-Meteo answers on the hour, and the
    overlay endpoint steps by whole minutes from a single start. Two instants
    land in different groups only when they are not a whole number of
    5-minute steps apart, which costs nothing but a second, smaller lattice.
    """

    at: np.ndarray  # indices into the caller's list of times
    origin: datetime  # lattice point zero
    steps: np.ndarray  # lattice step of each query time, int64


def _semi_diurnal_constants(port: _RefPortMeta) -> dict[str, tuple[float, float]]:
    """The semi-diurnal constants of ``port``, K2 inferred from S2 when absent."""
    constants = {
        name: value for name, value in port.constants.items() if name.upper() in _SEMI_DIURNAL
    }
    if "K2" not in constants and "S2" in constants:
        amp, phase = constants["S2"]
        constants["K2"] = (_K2_OVER_S2 * amp, phase)
    return constants


def _scan_groups(times: list[datetime]) -> list[_ScanGroup]:
    """Partition ``times`` into groups sharing a 5-minute lattice.

    Integer microseconds throughout: a residual computed in floating-point
    seconds would scatter a perfectly regular series across groups on the
    rounding of a millisecond.

    Naive instants are read as UTC here rather than at each call site, which
    is what the scalar helpers this replaced did one by one.
    """
    times = [_as_utc(t) for t in times]
    anchor = times[0]
    deltas = np.array(
        [(t - anchor) // timedelta(microseconds=1) for t in times],
        dtype=np.int64,
    )
    residuals = deltas % _LATTICE_STEP_US
    groups: list[_ScanGroup] = []
    for residual in np.unique(residuals):
        at = np.flatnonzero(residuals == residual)
        groups.append(
            _ScanGroup(
                at=at,
                origin=anchor + timedelta(microseconds=int(residual)),
                steps=deltas[at] // _LATTICE_STEP_US,
            )
        )
    return groups


def _nearest_events(windows: np.ndarray, *, highest: bool) -> np.ndarray:
    """The lattice step of the tide event nearest to each query.

    ``windows`` holds one row per query, the harmonic sampled at
    ``_EVENT_STEPS`` around it. An event is a true turning point (a sample
    above both neighbours, below for a low water) that no higher crest
    within ``_EVENT_MERGE_STEPS`` outranks; of those, the one closest to the
    query wins, the earlier on a tie. A row with no turning point at all,
    which a 14 h window cannot produce on a semi-diurnal tide, falls back to
    its extreme sample.
    """
    w = windows if highest else -windows
    n = w.shape[0]
    steps = _EVENT_STEPS[1:-1]
    rows, cols = np.nonzero((w[:, 1:-1] >= w[:, :-2]) & (w[:, 1:-1] > w[:, 2:]))
    picked = _EVENT_STEPS[np.argmax(w, axis=1)]
    if rows.size == 0:
        return picked
    # Lay the few turning points of each row side by side, padded.
    counts = np.bincount(rows, minlength=n)
    rank = np.arange(rows.size) - np.repeat(np.cumsum(counts) - counts, counts)
    width = int(counts.max())
    pos = np.full((n, width), np.iinfo(np.int64).max // 4, dtype=np.int64)
    val = np.full((n, width), -np.inf)
    pos[rows, rank] = steps[cols]
    val[rows, rank] = w[rows, cols + 1]
    near = np.abs(pos[:, :, None] - pos[:, None, :]) <= _EVENT_MERGE_STEPS
    outranked = (near & (val[:, None, :] > val[:, :, None])).any(axis=2)
    eligible = np.isfinite(val) & ~outranked
    # Nearest first, then earliest: a distance doubled plus one for the
    # crests after the query breaks the tie towards the one before.
    score = np.where(eligible, 2 * np.abs(pos) + (pos > 0), np.iinfo(np.int64).max)
    best = np.argmin(score, axis=1)
    found = eligible[np.arange(n), best]
    picked[found] = pos[np.arange(n), best][found]
    return picked


def _sampled_windows(
    group: _ScanGroup,
    offsets: np.ndarray,
    constants: dict[str, tuple[float, float]],
) -> np.ndarray:
    """Harmonic heights over each query's window, shape ``(len(group), len(offsets))``.

    The union of the windows is evaluated once. For a 30-day hourly series
    that is about 9 000 samples instead of 721 x 169.

    Evaluated in blocks, because the predictor allocates several
    ``(samples, 60)`` float64 arrays and the overlay endpoint accepts 800
    steps of up to 6 h: a 4 800 h span sampled every 5 minutes is 57 000
    points, and letting one anonymous request allocate a quarter of a
    gigabyte in a container sized for a single worker is a denial of service
    with extra steps. Blocking changes nothing about the values: each sample's
    harmonic depends on its own instant and on nothing else.
    """
    wanted = group.steps[:, None] + offsets
    needed = np.unique(wanted)
    heights = np.empty(needed.size, dtype=float)
    for begin in range(0, needed.size, _HARMONIC_BLOCK):
        block = needed[begin : begin + _HARMONIC_BLOCK]
        heights[begin : begin + block.size] = harmonic_predict(
            [group.origin + int(step) * _LATTICE_STEP for step in block], constants
        )
    return heights[np.searchsorted(needed, wanted)]


@dataclass(frozen=True, slots=True)
class _RefPortMeta:
    display_name: str
    lat: float
    lon: float
    ref_tide: str  # "PM" or "BM"
    constants: dict[str, tuple[float, float]]


@dataclass(frozen=True, slots=True)
class ShomC2dRegistry:
    """All SHOM C2D points + reference-port constants, indexed for fast lookup.

    Construct via :meth:`from_directory` once at server startup; callers
    keep a long-lived instance and call :meth:`predict_current_series`
    repeatedly. The struct holds ~5 MB of numpy arrays plus the KDTree.

    Field semantics:

    - ``lats`` / ``lons``: WGS84 in degrees, shape ``(N,)`` of float32.
    - ``u_ve`` / ``v_ve`` / ``u_me`` / ``v_me``: shape ``(N, 13)`` float32,
      hour offsets ``-6h..+6h``, in knots. ``ve`` = vives-eaux (coef 95),
      ``me`` = mortes-eaux (coef 45).
    - ``ref_port_keys``: per-point lookup key into ``ref_ports`` (object
      dtype, shape ``(N,)``).
    - ``zone_names``: per-point zone label, e.g. ``"MORBIHAN"``. Used in
      ``current_source`` provenance strings.
    - ``atlas_ids``: per-point SHOM atlas number (557..565), int16.
    - ``ref_ports``: dict ``key → _RefPortMeta`` for tide-event prediction.
    - ``bbox``: ``(lat_min, lon_min, lat_max, lon_max)`` for fast pre-filter.

    Spatial nearest-neighbour is brute-force vectorised numpy: a single
    query computes squared distance to all ~13 k points (~80 µs) and
    returns the minimum index. A KDTree would be faster asymptotically
    but adds a scipy dependency and saves microseconds we don't need at
    this scale. The per-query cost is dominated by the harmonic
    prediction at the reference port, not by the spatial lookup.
    """

    lats: np.ndarray  # shape (N,), float32
    lons: np.ndarray
    u_ve: np.ndarray  # shape (N, 13)
    v_ve: np.ndarray
    u_me: np.ndarray
    v_me: np.ndarray
    ref_port_keys: np.ndarray  # shape (N,), object
    zone_names: np.ndarray
    atlas_ids: np.ndarray  # shape (N,), int16
    ref_ports: dict[str, _RefPortMeta]
    bbox: tuple[float, float, float, float]
    _cos_mean_lat: float  # cached for query-side projection

    @classmethod
    def from_directory(cls, root: Path | str) -> ShomC2dRegistry:
        """Load the Parquet + JSON pair from a build artefact directory.

        Returns an empty registry (zero points, ``bbox`` collapsed to
        ``(0, 0, 0, 0)``, an empty tree) if the directory is missing or
        the artefacts are absent. The runtime treats an empty registry as
        "not covered anywhere", so the cascade falls back to MARC / SMOC.
        """
        root = Path(root)
        points_path = root / "shom_c2d_points.parquet"
        ports_path = root / "shom_c2d_ref_ports.json"
        if not points_path.exists() or not ports_path.exists():
            return cls._empty()

        df = pl.read_parquet(points_path)
        if df.height == 0:
            return cls._empty()

        lats = df["lat"].to_numpy().astype(np.float32, copy=False)
        lons = df["lon"].to_numpy().astype(np.float32, copy=False)
        u_ve = np.array(df["u_ve_kn"].to_list(), dtype=np.float32)
        v_ve = np.array(df["v_ve_kn"].to_list(), dtype=np.float32)
        u_me = np.array(df["u_me_kn"].to_list(), dtype=np.float32)
        v_me = np.array(df["v_me_kn"].to_list(), dtype=np.float32)
        ref_port_keys = df["ref_port_key"].to_numpy()
        zone_names = df["zone"].to_numpy()
        atlas_ids = df["atlas_id"].to_numpy().astype(np.int16, copy=False)

        raw_ports = json.loads(ports_path.read_text())
        ref_ports = {
            key: _RefPortMeta(
                display_name=v["display_name"],
                lat=float(v["lat"]),
                lon=float(v["lon"]),
                ref_tide=str(v["ref_tide"]),
                constants={k: (float(amp), float(g)) for k, (amp, g) in v["constants"].items()},
            )
            for key, v in raw_ports.items()
        }

        cos_mean_lat = float(np.cos(np.deg2rad(lats.mean())))
        bbox = (
            float(lats.min()),
            float(lons.min()),
            float(lats.max()),
            float(lons.max()),
        )
        return cls(
            lats=lats,
            lons=lons,
            u_ve=u_ve,
            v_ve=v_ve,
            u_me=u_me,
            v_me=v_me,
            ref_port_keys=ref_port_keys,
            zone_names=zone_names,
            atlas_ids=atlas_ids,
            ref_ports=ref_ports,
            bbox=bbox,
            _cos_mean_lat=cos_mean_lat,
        )

    @classmethod
    def _empty(cls) -> ShomC2dRegistry:
        return cls(
            lats=np.zeros(0, dtype=np.float32),
            lons=np.zeros(0, dtype=np.float32),
            u_ve=np.zeros((0, 13), dtype=np.float32),
            v_ve=np.zeros((0, 13), dtype=np.float32),
            u_me=np.zeros((0, 13), dtype=np.float32),
            v_me=np.zeros((0, 13), dtype=np.float32),
            ref_port_keys=np.zeros(0, dtype=object),
            zone_names=np.zeros(0, dtype=object),
            atlas_ids=np.zeros(0, dtype=np.int16),
            ref_ports={},
            bbox=(0.0, 0.0, 0.0, 0.0),
            _cos_mean_lat=1.0,
        )

    # ------------------------------------------------------------------
    # Spatial coverage
    # ------------------------------------------------------------------

    # Maximum acceptable distance (km) between a query point and the nearest
    # SHOM C2D point for us to claim coverage. Beyond this, the query falls
    # back through the cascade to MARC.
    #
    # Was 5 km until 2026-09, on the belief that C2D was a measured reference.
    # The product notice (SHOM, édition 2005) says otherwise: the files are
    # outputs of 1988-2002 tidal models (TELEMAC-2D, finite differences),
    # depth-averaged, then spline-resampled onto a coarse lattice whose pitch
    # is 0.16 to 0.6 km in the fine cartouches (Golfe du Morbihan, Rade de
    # Brest, Sein, Cherbourg, Bretagne nord) but 1.3 to 20 km elsewhere
    # (Ouessant 1.3, Iroise and Hague 2.7, Pertuis 2.8, Bretagne sud 4.5,
    # Manche 17, Gascogne 20). At 5 km the cascade preferred a 1998 sample
    # 2.3 km away over a 250 m MARC cell, and pasted the Raz Blanchard onto
    # the sheltered water under the Hague. The bench of 2026-09-12
    # (docs/bench/currents_resolution_2026-09-12_1347.md) shows the two
    # sources agree on the open shelf whatever the distance, and that MARC
    # matches the HF-radar maxima in the Fromveur where SHOM's 1994 file
    # does not; SHOM keeps an edge only where its underlying mesh was
    # 50-150 m, i.e. exactly the cartouches with a sub-kilometre pitch.
    # 0.5 km selects those (a query midway between two 0.6 km points is
    # 0.3 km from one) and nothing else.
    _MAX_NEAREST_KM = 0.5

    # Tolerance applied to the bbox short-circuit so float32-derived bbox
    # bounds don't reject queries that sit exactly on the edge of the
    # cloud. ~0.01° ≈ 1 km, wider than the distance gate, so the bbox never
    # rejects a query the distance check would have accepted.
    _BBOX_SLACK_DEG = 0.01

    def covers(self, lat: float, lon: float) -> bool:
        """Whether SHOM C2D has a point within ``_MAX_NEAREST_KM`` of (lat, lon).

        SHOM C2D is a scattered point cloud, not a regular grid: a query
        can fall well inside the bbox of the Morbihan cartouche yet sit
        on land or in a region SHOM didn't sample. The bbox test alone
        would over-claim. We pair it with a real distance check.
        """
        if not self.lats.size:
            return False
        lat_min, lon_min, lat_max, lon_max = self.bbox
        s = self._BBOX_SLACK_DEG
        if not (lat_min - s <= lat <= lat_max + s and lon_min - s <= lon <= lon_max + s):
            return False
        idx, dist_km = self._nearest(lat, lon)
        return idx is not None and dist_km <= self._MAX_NEAREST_KM

    def nearest_km(self, lat: float, lon: float) -> float | None:
        """Distance in km from (lat, lon) to the nearest C2D point, or None when empty.

        Not gated by ``_MAX_NEAREST_KM``: the caller that already knows SHOM
        covers the point wants the number to show the user how far the
        sample was taken from (a caption under the currents table), and a
        caller probing an uncovered point gets the honest distance too.
        """
        idx, dist_km = self._nearest(lat, lon)
        return None if idx is None else float(dist_km)

    def nearest_point(self, lat: float, lon: float, within_km: float) -> tuple[float, float] | None:
        """Where the nearest C2D point lies, ``None`` when none is ``within_km``."""
        idx, dist_km = self._nearest(lat, lon)
        if idx is None or dist_km > within_km:
            return None
        return float(self.lats[idx]), float(self.lons[idx])

    def coverage_zones(self) -> tuple[tuple[str, tuple[float, float, float, float]], ...]:
        """One bounding box per SHOM zone, sorted by zone name.

        Exists so a caller can decide *not* to ask. The point cloud covers a
        few French Atlantic cartouches and nothing else, so a client planning
        in the Mediterranean can skip the round trip entirely rather than
        collect ``covered: false`` once per corridor point.

        Each box is the zone's own extent padded by the same tolerance
        :meth:`covers` applies, which buys the invariant that makes the
        endpoint safe to trust: **a point outside every returned box is a
        point ``covers`` refuses**. The converse does not hold, and cannot:
        the cloud is scattered, so a box contains land and gaps that
        ``covers`` rejects on the distance test. Skipping outside the boxes
        loses nothing; a call inside one may still come back uncovered.

        Boxes are ``(lat_min, lon_min, lat_max, lon_max)`` in WGS84 degrees,
        matching :attr:`bbox` and ``AtlasMeta.bbox`` on the MARC side.
        Returns an empty tuple for an empty registry.
        """
        if not self.lats.size:
            return ()
        # The tolerance is expressed in the same scaled space _nearest uses:
        # latitude degrees straight, longitude degrees divided by the mean
        # cosine. Padding in that space is what keeps the invariant exact
        # rather than approximately right.
        lat_pad = self._MAX_NEAREST_KM / 111.0
        lon_pad = lat_pad / max(self._cos_mean_lat, 1e-6)
        boxes: list[tuple[str, tuple[float, float, float, float]]] = []
        for name in sorted({str(z) for z in self.zone_names}):
            mask = self.zone_names == name
            lats = self.lats[mask]
            lons = self.lons[mask]
            boxes.append(
                (
                    name,
                    (
                        float(lats.min()) - lat_pad,
                        float(lons.min()) - lon_pad,
                        float(lats.max()) + lat_pad,
                        float(lons.max()) + lon_pad,
                    ),
                )
            )
        return tuple(boxes)

    def _nearest(self, lat: float, lon: float) -> tuple[int | None, float]:
        """Index of the nearest C2D point + distance in km, or ``(None, inf)``.

        Brute-force vectorised distance over the full point set in a
        local-tangent-plane projection (degrees-lon scaled by mean
        ``cos(lat)`` so the metric is roughly isotropic in km). At ~13 k
        points this runs in ~80 µs per query; no spatial index needed.
        """
        if not self.lats.size:
            return None, float("inf")
        dlat = self.lats - lat
        dlon = (self.lons - lon) * self._cos_mean_lat
        d2 = dlat * dlat + dlon * dlon  # squared distance in scaled degrees
        idx = int(np.argmin(d2))
        d_deg = float(np.sqrt(d2[idx]))
        # 1° in our scaled space ≈ 111 km on the ground (lat scale dominant).
        return idx, d_deg * 111.0

    # ------------------------------------------------------------------
    # Tide-event helpers (PM / BM at reference ports)
    # ------------------------------------------------------------------

    def _event_offsets_h(self, port: _RefPortMeta, times: list[datetime]) -> np.ndarray:
        """Hours from each query time to its nearest ``port.ref_tide`` event.

        The event is the high water (PM) or low water (BM) nearest to the
        query, among the turning points of the harmonic over a +-7 h window
        sampled every 5 minutes (see :func:`_nearest_events`). The result is
        what indexes the SHOM 13-sample series, which runs from -6 h to +6 h
        around the event.

        Until 2026-10 the event was the window's global maximum. A 14 h
        window holds two high waters for part of every tide, and on a day of
        diurnal inequality the higher one is the far one: the offset ran past
        +6 h, the clamp froze the stream for an hour and a half around low
        water, then the series flipped to the next tide's frame. At the
        Fromveur that read 1.8 kt from 14:00 to 15:30, then 5.3 kt the other
        way at 16:00, with no slack between.

        Sign convention: the offset is ``query - event``, negative before the
        event, matching the series' own axis.
        """
        offsets = np.empty(len(times), dtype=float)
        for group in _scan_groups(times):
            windows = _sampled_windows(group, _EVENT_STEPS, port.constants)
            picked = _nearest_events(windows, highest=port.ref_tide == "PM")
            # ``(query - event).total_seconds() / 3600`` written out: the
            # event sits ``picked`` lattice steps *after* the query, so the
            # offset is the negative of that, in hours.
            offsets[group.at] = -(picked * _LATTICE_STEP.total_seconds()) / 3600.0
        return offsets

    def tide_coefficient(self, target_t: datetime) -> int:
        """National tidal coefficient (Brest-anchored) at ``target_t``.

        An integer in [20, 120], within a point on average of the same
        computation on the constants of the Brest tide gauge. The coefficient is defined at Brest, so
        the same value applies nationwide whatever the query point.

        Used by the web client to render the "Coef 87 — vives-eaux" pill
        next to the tide chart, and by the MCP layer to surface the coef
        of the departure day in ``plan_passage``.
        """
        brest = self.ref_ports.get("BREST")
        if brest is None:
            # Defensive: Brest should always be among the ref ports since
            # it anchors atlas 560. Falling back to coef 20 is intentionally
            # conservative — better than crashing the response.
            return 20
        return round(float(self._coefficients(brest, [target_t])[0]))

    def _coefficients(self, port: _RefPortMeta, times: list[datetime]) -> np.ndarray:
        """The national coefficient at each of ``times``.

        SHOM's definition: 100 times the semi-diurnal amplitude at Brest over
        its unit of height. That amplitude is the envelope of the
        semi-diurnal constituents, read here from the tide and the same tide a
        quarter period later: it varies smoothly, with no window to choose.
        Taking the largest range of the 25 h around instead kept yesterday's
        springs for a day (6 points off on average in December 2026, 11 at
        worst) and mixed in the diurnal tide.

        Always on Brest's constants: the range of a local port is smaller, and
        scaling with it would understate every current. The port itself only
        stands in when the table holds no Brest.
        """
        constants = _semi_diurnal_constants(self.ref_ports.get("BREST") or port)
        quarter = {name: (amp, phase + 90.0) for name, (amp, phase) in constants.items()}
        amplitude = np.hypot(harmonic_predict(times, constants), harmonic_predict(times, quarter))
        return np.clip(100.0 * amplitude / _BREST_UNIT_HEIGHT_M, 20.0, 120.0)

    # ------------------------------------------------------------------
    # Public predictor
    # ------------------------------------------------------------------

    def predict_current_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray, str] | None:
        """Predict (speeds_kn, dirs_to_deg, source_label) at (lat, lon) for ``times``.

        Returns ``None`` when the query point is outside SHOM coverage
        (caller falls back to MARC / SMOC). The source label embeds the
        atlas id and zone name so downstream code can attribute the value,
        e.g. ``"shom_c2d_558_morbihan"``.

        Each query time still gets its own nearest tide event and its own
        coefficient; what changed in PR 2.4 is that the
        harmonic behind the event is evaluated once for the whole series instead
        of 220 times per instant. Same samples, same numbers, ~40x less time.
        """
        idx = self.locate(lat, lon)
        if idx is None:
            return None
        source_label = self.source_label(idx)
        if not times:
            return (
                np.empty(0, dtype=np.float32),
                np.empty(0, dtype=np.float32),
                source_label,
            )
        u, v = self.stream(idx, self.phases(idx, times))
        speeds = np.hypot(u, v).astype(np.float32)
        # Convert (u east, v north) to compass "to" direction.
        dirs = (np.rad2deg(np.arctan2(u, v)) % 360.0).astype(np.float32)
        return speeds, dirs, source_label

    # The three steps of the prediction, apart, for a caller that reads many
    # points over the same hours: the costly one, ``phases``, depends on the
    # reference port and not on the point.

    def locate(self, lat: float, lon: float) -> int | None:
        """The point that answers at (lat, lon), or ``None`` outside coverage."""
        idx, dist_km = self._nearest(lat, lon)
        if idx is None or dist_km > self._MAX_NEAREST_KM:
            return None
        if str(self.ref_port_keys[idx]) not in self.ref_ports:
            return None  # build artefact mismatch — fail closed
        return idx

    def source_label(self, idx: int) -> str:
        return f"shom_c2d_{int(self.atlas_ids[idx])}_{str(self.zone_names[idx]).lower()}"

    def phases(self, idx: int, times: list[datetime]) -> tuple[np.ndarray, np.ndarray]:
        """Where each time falls in the tide of the point's reference port.

        Returns the hours from the port's nearest tide event and the weight
        between neap (0) and spring (1) streams. The same for every point of
        that port.
        """
        port = self.ref_ports[str(self.ref_port_keys[idx])]
        # Clamp to the sampled range; np.interp already clips at the ends,
        # but clamping explicitly keeps the intent clear.
        offsets_h = np.clip(self._event_offsets_h(port, times), -6.0, 6.0)
        return offsets_h, (self._coefficients(port, times) - 45.0) / 50.0

    def stream(
        self, idx: int, phases: tuple[np.ndarray, np.ndarray]
    ) -> tuple[np.ndarray, np.ndarray]:
        """The stream of point ``idx`` over ``phases``: east and north, in knots."""
        offsets_h, w = phases
        u_ve_t = np.interp(offsets_h, _HOUR_OFFSETS, self.u_ve[idx])
        v_ve_t = np.interp(offsets_h, _HOUR_OFFSETS, self.v_ve[idx])
        u_me_t = np.interp(offsets_h, _HOUR_OFFSETS, self.u_me[idx])
        v_me_t = np.interp(offsets_h, _HOUR_OFFSETS, self.v_me[idx])
        return u_me_t + w * (u_ve_t - u_me_t), v_me_t + w * (v_ve_t - v_me_t)
