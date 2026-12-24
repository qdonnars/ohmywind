# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Harmonic atlas runtime loader and predictor.

Reads tiled Parquet datasets in the layout described by
``docs/harmonic_atlas_format.md``: one directory per atlas holding
``metadata.json``, ``coverage.geojson`` and 0.5 degree tiles. Built for the
MARC PREVIMER atlases (ATLNE / MANGA / FINIS / MANW / MANE / SUDBZH / AQUI),
the loader knows only the format: any builder writing it (BSH, CMEMS, FES)
gets the same treatment. ``HarmonicAtlasRegistry`` is the name to use in new
code; ``MarcAtlasRegistry`` stays as the historical alias.

Priority between atlases is decided by the metadata, never deduced here:
the explicit ``rank`` first (3 estuary or pass, 2 coastal, 1 shelf, 0 basin),
the finest ``resolution_m`` at equal rank. An atlas may also declare a
``validity_bbox`` smaller than its emprise: outside it the atlas refuses to
cover, which is how a model gets confined to the waters it was validated
in (ATLNE reaches the North Sea, PREVIMER only validated it on the French
coasts). Outside every atlas, callers fall back to Open-Meteo SMOC.

Predictor convention: standard SHOM/Schureman (see ``harmonic.py``). Heights
are around mean sea level (MSL = 0); add the cell's ``z0_hydro_m`` to convert
to chart datum (zéro hydrographique). Current direction follows oceanographic
convention "to" (0° = current setting toward the north).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import polars as pl

from openwind_data.currents.byte_lru import ByteLru
from openwind_data.currents.harmonic import predict as schureman_predict
from openwind_data.currents.port_levels import chart_datum_shift_m, nearest_port
from openwind_data.currents.serving_policy import (
    BOX_NAMES,
    COASTAL_MIN_RANK,
    CURRENT_ONLY_BOXES,
    DEAD_CURRENT_M2_MS,
    DEAD_HEIGHT_M2_M,
    EXCLUDED_BOXES,
    HEIGHT_FAR_RADIUS_M,
    HEIGHT_MAX_PHASE_GAP_DEG,
    HEIGHT_MAX_PORT_GAP,
    HEIGHT_MAX_SKEW,
    HEIGHT_MIN_LOW_RATIO,
    HEIGHT_MIN_M2_RATIO,
    HEIGHT_PORT_RADIUS_COARSE_M,
    HEIGHT_PORT_RADIUS_M,
    HEIGHT_RADIUS_M,
    OPEN_SEA_MAX_RANK,
    WATER_EVIDENCE_MAX_RESOLUTION_M,
    WITHHELD_ATLASES,
    weak_tide_kt,
)

# Tile pitch of the historical MARC layout. An atlas may declare its own in
# ``metadata.json`` (``grid.tile_deg``): a global 7 km atlas cut in 0.5 degree
# tiles would be a quarter of a million files, and ``coverage_cells`` opens
# one footer per tile at start-up.
_TILE_SIZE_DEG = 0.5
# m/s to knots — conversion shared with the runtime adapters layer.
MS_TO_KN = 1.0 / 0.514444
# Metres per degree of latitude, the flat-earth constant the cell-distance
# check has always used. Named here because the tile-edge search compares
# distances to tile boundaries against distances to cells and the two have to
# be measured with the same ruler.
_M_PER_DEG = 111_000.0


@dataclass(frozen=True, slots=True)
class AtlasMeta:
    """One atlas as discovered on disk.

    ``source_short``, ``zone``, ``confidence`` and ``validity_bbox`` come from
    a schema 3 ``metadata.json``; a schema 2 (MARC) file gets the defaults
    that reproduce the historical behaviour, except that nothing is inferred
    about validity: an atlas without ``validity_bbox`` covers its whole bbox.
    """

    name: str
    rank: int
    resolution_m: int
    parquet_dir: Path
    bbox: tuple[float, float, float, float]  # (lat_min, lon_min, lat_max, lon_max)
    constituents_h: tuple[str, ...]
    constituents_u: tuple[str, ...]
    constituents_v: tuple[str, ...]
    source_short: str = "marc"
    zone: str = ""
    confidence: str = "high"
    validity_bbox: tuple[float, float, float, float] | None = None
    tile_deg: float = _TILE_SIZE_DEG
    # When the atlas was built and the last instant its analysis covered,
    # ISO 8601 strings from ``metadata.json`` (``build_at``,
    # ``analysis.record_end``); ``None`` for a product that does not carry
    # them (the MARC and SHOM editions are frozen, not rebuilt).
    built_at: str | None = None
    record_end: str | None = None
    # Boxes inside its validity where the atlas must not answer anyway
    # (``serving_policy.EXCLUDED_BOXES``: Gibraltar for the Copernicus tide).
    excluded_bboxes: tuple[tuple[float, float, float, float], ...] = ()
    # The tide under which the builder dropped cells (``analysis.min_speed_kt``,
    # 0.2 kt for the Copernicus atlases): a point in such an atlas without a
    # cell is, most of the time, water whose tide stayed under it.
    min_speed_kt: float | None = None
    # ``grid.origin`` of a schema 3 ``metadata.json``: ``native`` when the
    # cells are the model's own, ``regrid`` when a lattice was interpolated
    # over them (MARC), empty when the file does not say.
    grid_origin: str = ""

    @property
    def source_label(self) -> str:
        """Provenance label carried on every point, e.g. ``marc_finis_250m``.

        ``<source>_<zone>_<resolution>m``: the pattern the web legend and the
        MCP read_me document. ``zone`` defaults to the atlas name in lower
        case, which keeps every existing MARC label byte for byte.
        """
        zone = self.zone or self.name.lower()
        return f"{self.source_short}_{zone}_{self.resolution_m}m"


@dataclass(frozen=True, slots=True)
class CurrentConstants:
    """The harmonic constants of the current at a point, and the atlas they come from."""

    atlas: AtlasMeta
    u: dict[str, tuple[float, float]]
    v: dict[str, tuple[float, float]]
    dead: bool  # water the model cut off from the tide: withhold


@dataclass(frozen=True, slots=True)
class CellPrediction:
    """All MARC outputs at a single grid cell, ready for harmonic reconstruction."""

    atlas_name: str
    lat: float
    lon: float
    z0_hydro_m: float | None
    h_constants: dict[str, tuple[float, float]]
    u_constants: dict[str, tuple[float, float]]
    v_constants: dict[str, tuple[float, float]]
    # Dead water in a coastal atlas (rank 2 and up): no living current cell
    # near the point, or a height cell the model cut off from the tide (the
    # Seine above Tancarville, a basin behind a barrage). The cascade withholds
    # what is dead instead of serving a zero with a high-confidence label.
    current_dead: bool = False
    height_dead: bool = False


@dataclass(frozen=True, slots=True)
class HeightPrediction:
    """The tide height at a point: the atlas, its chart datum and its constants."""

    atlas: AtlasMeta
    z0_hydro_m: float | None
    constants: dict[str, tuple[float, float]]


@dataclass(frozen=True, slots=True)
class _HeightCell:
    """The cell a height is read in. ``dead`` when every cell around is cut."""

    found: tuple[_Tile, int]
    z0_hydro_m: float | None
    constants: dict[str, tuple[float, float]]
    dead: bool = False


def _scan_atlas(parquet_dir: Path) -> AtlasMeta | None:
    """Load one atlas from a directory containing ``metadata.json`` + tiles."""
    meta_file = parquet_dir / "metadata.json"
    if not meta_file.exists():
        return None
    meta = json.loads(meta_file.read_text())
    coverage = parquet_dir / "coverage.geojson"
    if coverage.exists():
        cov = json.loads(coverage.read_text())
        coords = cov["features"][0]["geometry"]["coordinates"][0]
        lons = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        bbox = (min(lats), min(lons), max(lats), max(lons))
    else:
        # Fallback: scan tile names. Not robust against partial atlas builds.
        bbox = (-90.0, -180.0, 90.0, 180.0)
    source = meta.get("source") or {}
    validity = meta.get("validity_bbox")
    validity_bbox: tuple[float, float, float, float] | None = None
    if isinstance(validity, list | tuple) and len(validity) == 4:
        validity_bbox = (
            float(validity[0]),
            float(validity[1]),
            float(validity[2]),
            float(validity[3]),
        )
    return AtlasMeta(
        name=meta["atlas"],
        rank=meta["rank"],
        resolution_m=meta["resolution_m"],
        parquet_dir=parquet_dir,
        bbox=bbox,
        constituents_h=tuple(meta.get("constituents_h", meta.get("constituents", []))),
        constituents_u=tuple(meta.get("constituents_u", [])),
        constituents_v=tuple(meta.get("constituents_v", [])),
        source_short=str(source.get("short") or "marc"),
        zone=str(meta.get("zone") or meta["atlas"].lower()),
        confidence=str(meta.get("confidence") or "high"),
        validity_bbox=validity_bbox,
        tile_deg=float((meta.get("grid") or {}).get("tile_deg") or _TILE_SIZE_DEG),
        built_at=_iso_or_none(meta.get("build_at")),
        record_end=_iso_or_none((meta.get("analysis") or {}).get("record_end")),
        excluded_bboxes=EXCLUDED_BOXES.get(meta["atlas"], ()),
        min_speed_kt=_float_or_none((meta.get("analysis") or {}).get("min_speed_kt")),
        grid_origin=str((meta.get("grid") or {}).get("origin") or ""),
    )


def _float_or_none(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _iso_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _bbox_contains(bbox: tuple[float, float, float, float], lat: float, lon: float) -> bool:
    return bbox[0] <= lat <= bbox[2] and bbox[1] <= lon <= bbox[3]


# What the search for a cell reads. A MARC tile carries over two hundred
# columns, the constants of forty constituents: they matter for the one cell
# found, and are read apart (``_Tile.constants``).
_SEARCH_COLUMNS = frozenset(
    {
        "lat",
        "lon",
        "z0_hydro_m",
        "M2_h_amp",
        "M2_h_g",
        "M4_h_amp",
        "M4_h_g",
        "M2_u_amp",
        "M2_v_amp",
    }
)
_CURRENT_SUFFIXES = ("_u_amp", "_u_g", "_v_amp", "_v_g")
_HEIGHT_SUFFIXES = ("_h_amp", "_h_g")


def _weight(df: pl.DataFrame | None) -> int:
    return 0 if df is None else int(df.estimated_size())


# The tiles in memory, in bytes and not in tiles: one of a 2 km atlas weighs
# 0.5 MB, one of a 250 m atlas 57 MB, of which 2 to search, 40 for the
# currents and 16 for the heights. Two budgets, or the constants of one point
# would push out the search columns of the thirty around it. The cells read
# are remembered further up (``_cell_at_cached``, ``atlas_streams``), so a
# block pushed out costs its read again (35 ms) to a new point only.
_SEARCHED: ByteLru[str, pl.DataFrame | None] = ByteLru(64 * 2**20, size=_weight)
_CONSTANTS: ByteLru[tuple[str, str], pl.DataFrame] = ByteLru(192 * 2**20, size=_weight)


def _read_columns(parquet_path: str, wanted: Callable[[str], bool]) -> pl.DataFrame:
    """The columns of a tile whose name is ``wanted``, in the order of the file."""
    names = [c for c in pl.read_parquet_schema(parquet_path) if wanted(c)]
    return pl.read_parquet(parquet_path, columns=names) if names else pl.DataFrame()


@dataclass(frozen=True, slots=True)
class _Tile:
    """One tile: the columns a cell is searched in, and its constants on demand."""

    path: str
    cells: pl.DataFrame

    @property
    def height(self) -> int:
        return self.cells.height

    @property
    def columns(self) -> list[str]:
        return self.cells.columns

    def __getitem__(self, column: str) -> pl.Series:
        return self.cells[column]

    def constants(self, suffix: str) -> pl.DataFrame:
        """Amplitudes and phases of ``"h"``, or of ``"u"`` and ``"v"`` together."""
        kind, suffixes = (
            ("heights", _HEIGHT_SUFFIXES) if suffix == "h" else ("currents", _CURRENT_SUFFIXES)
        )
        return _CONSTANTS.get(
            (self.path, kind), lambda: _read_columns(self.path, lambda c: c.endswith(suffixes))
        )


def _read_tile(parquet_path: str) -> _Tile | None:
    """The tile at ``parquet_path``, or ``None`` if there is no such file."""

    def load() -> pl.DataFrame | None:
        if not Path(parquet_path).exists():
            return None
        return _read_columns(parquet_path, _SEARCH_COLUMNS.__contains__)

    cells = _SEARCHED.get(parquet_path, load)
    return None if cells is None else _Tile(parquet_path, cells)


# The window the weak-tide rule measures a cell's spring current over: 15
# days hourly from a fixed start, so the answer never depends on the date of
# the request. The same window as the map rasters
# (``scripts/build_tidal_world_raster.py``), so a cell the map draws is a
# cell the server serves: 2026-03-01 to 03-16, the equinoctial spring tides
# of the 3 March full moon.
_WEAK_TIDE_WINDOW = [datetime(2026, 3, 1, tzinfo=UTC) + timedelta(hours=h) for h in range(15 * 24)]


def _max_tide_kt(
    u: tuple[tuple[str, tuple[float, float]], ...],
    v: tuple[tuple[str, tuple[float, float]], ...],
) -> float:
    """Spring tidal current of one cell, in knots: the maximum over the window."""
    u_ms = schureman_predict(_WEAK_TIDE_WINDOW, dict(u))
    v_ms = schureman_predict(_WEAK_TIDE_WINDOW, dict(v))
    return float(np.max(np.hypot(u_ms, v_ms)) * MS_TO_KN)


@lru_cache(maxsize=16384)
def _cell_tide_kt(parquet_path: str, idx: int) -> float | None:
    """:func:`_max_tide_kt` of one cell of a tile; ``None`` without current constants.

    Remembered by the place of the cell, not by its constants: a key of the
    two currents weighed up to 16 kB for a value of eight bytes.
    """
    tile = _read_tile(parquet_path)
    if tile is None:
        return None
    u = tuple(sorted(_extract_constants(tile, idx, "u").items()))
    v = tuple(sorted(_extract_constants(tile, idx, "v").items()))
    return _max_tide_kt(u, v) if u and v else None


def _m2_amp(found: tuple[_Tile, int], col: str) -> float:
    df, idx = found
    if col not in df.columns:
        return float("nan")
    return float(df[col].to_numpy()[idx])


def _alive(found: tuple[_Tile, int] | None) -> bool:
    """Whether a current cell carries a living M2 current (u and v read on its row)."""
    if found is None:
        return False
    u, v = _m2_amp(found, "M2_u_amp"), _m2_amp(found, "M2_v_amp")
    return bool(np.isfinite(u) and np.isfinite(v) and np.hypot(u, v) >= DEAD_CURRENT_M2_MS)


def _height_signs(df: _Tile) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Per cell of a tile: M2 amplitude, M2 phase, lopsidedness, depth of the lowest tide.

    The signs ``serving_policy.HEIGHT_MAX_SKEW`` and its neighbours read. A
    tile without M4 reads as symmetric, one without ``z0_hydro_m`` as going
    equally low everywhere: what is not measured condemns no cell.
    """
    m2 = df["M2_h_amp"].to_numpy().astype(float)
    g2 = df["M2_h_g"].to_numpy().astype(float)
    skew = np.zeros_like(m2)
    if "M4_h_amp" in df.columns and "M4_h_g" in df.columns:
        m4 = df["M4_h_amp"].to_numpy() * np.cos(np.deg2rad(2.0 * g2 - df["M4_h_g"].to_numpy()))
        with np.errstate(divide="ignore", invalid="ignore"):
            skew = np.nan_to_num(m4 / m2, nan=0.0, posinf=0.0, neginf=0.0)
    low = np.ones_like(m2)
    if "z0_hydro_m" in df.columns:
        low = np.nan_to_num(-df["z0_hydro_m"].to_numpy().astype(float), nan=0.0)
    return m2, g2, skew, low


@dataclass(frozen=True, slots=True)
class AtlasVerdict:
    """One atlas holding a point, and what the cascade does with it there.

    ``decision``: ``used``, ``dead_water`` (used, but no living current near
    the point: the current is withheld), ``lower_priority``, ``weak_tide``,
    ``excluded`` (``box`` names it), ``no_cell``, ``outside_validity``.
    ``max_tide_kt`` is the spring current of the cell when it was measured.
    """

    atlas: AtlasMeta
    decision: str
    max_tide_kt: float | None = None
    box: str | None = None


@dataclass(frozen=True, slots=True)
class Declined:
    """An atlas that holds the point but does not answer there, and why.

    ``reason`` is ``weak_tide`` (an open-sea atlas whose spring current stays
    under ``weak_tide_kt``: the general current answers), ``excluded`` (a box
    the serving policy cuts out, named in ``box``), or ``no_cell`` (no cell
    within the distance threshold).
    """

    atlas: AtlasMeta
    reason: str
    max_tide_kt: float | None = None
    box: str | None = None
    # The current alone is set aside: the tide height of the atlas stands.
    keeps_height: bool = False


def _tile_origin_of(
    lat: float, lon: float, tile_deg: float = _TILE_SIZE_DEG
) -> tuple[float, float]:
    """South-west corner of the tile a point falls in, in degrees."""
    return (
        float(np.floor(lat / tile_deg) * tile_deg),
        float(np.floor(lon / tile_deg) * tile_deg),
    )


def _tile_path_at(atlas: AtlasMeta, tile_lat: float, tile_lon: float) -> Path:
    return (
        atlas.parquet_dir / f"tile_lat={tile_lat:.1f}" / f"tile_lon={tile_lon:.1f}" / "data.parquet"
    )


def _neighbour_tiles(
    lat: float, lon: float, tile_deg: float = _TILE_SIZE_DEG
) -> list[tuple[float, float, float]]:
    """The eight tiles around the one holding ``(lat, lon)``, nearest first.

    Each entry is ``(tile_lat, tile_lon, floor_distance_m)`` where the floor is
    the shortest possible distance from the query point to *any* point of that
    tile: the distance to the shared edge for a side neighbour, the diagonal
    to the shared corner for a diagonal one. That floor is what makes the
    search exact and cheap at the same time. A cell in a neighbour cannot be
    nearer than the floor, so a caller holding a cell closer than the floor
    can skip the tile without opening it, and a caller holding nothing has a
    sound order to try them in.

    Distances use the same flat-earth ruler as the cell-distance check, so a
    tile is never opened for a cell the threshold would then reject.
    """
    tile_lat, tile_lon = _tile_origin_of(lat, lon, tile_deg)
    m_per_deg_lon = _M_PER_DEG * float(np.cos(np.deg2rad(lat)))
    to_south = (lat - tile_lat) * _M_PER_DEG
    to_north = (tile_lat + tile_deg - lat) * _M_PER_DEG
    to_west = (lon - tile_lon) * m_per_deg_lon
    to_east = (tile_lon + tile_deg - lon) * m_per_deg_lon

    out: list[tuple[float, float, float]] = []
    for di, d_lat_m in ((-1, to_south), (0, 0.0), (1, to_north)):
        for dj, d_lon_m in ((-1, to_west), (0, 0.0), (1, to_east)):
            if di == 0 and dj == 0:
                continue
            floor_m = float(np.hypot(d_lat_m if di else 0.0, d_lon_m if dj else 0.0))
            out.append(
                (
                    tile_lat + di * tile_deg,
                    tile_lon + dj * tile_deg,
                    floor_m,
                )
            )
    out.sort(key=lambda t: t[2])
    return out


# One rectangle in degrees, ``(lat_min, lon_min, lat_max, lon_max)``, same
# order as ``AtlasMeta.bbox``.
_Box = tuple[float, float, float, float]
_Boxes = tuple[_Box, ...]


def _tile_origin(dir_name: str) -> float | None:
    """Read the degree value out of a ``tile_lat=48.0`` / ``tile_lon=-5.0`` name."""
    _, _, raw = dir_name.partition("=")
    try:
        return float(raw)
    except ValueError:
        return None


def _tile_has_rows(parquet_path: Path) -> bool:
    """Whether a tile holds at least one cell, from the footer alone.

    ``pl.len()`` over a scan is answered from the Parquet metadata: measured
    1.0 ms on a 41 MB tile against 52 ms for a full read, and the same 0.9 ms
    on a 3-row tile, so the cost is the file open and not the payload. Reading
    the columns here would be catastrophic: a single 250 m tile is 30 k cells
    x 183 columns, and an atlas has thousands of tiles.
    """
    try:
        return pl.scan_parquet(parquet_path).select(pl.len()).collect().item() > 0
    except Exception:
        # A truncated or half-written tile is not coverage. ``covers`` would
        # skip it too (``_read_tile`` -> empty frame -> next candidate), so
        # dropping it here keeps the two consistent.
        return False


def _merge_tiles_into_rectangles(
    tiles: Iterable[tuple[float, float]], tile_deg: float = _TILE_SIZE_DEG
) -> _Boxes:
    """Coalesce ``(tile_lat, tile_lon)`` origins into as few boxes as possible.

    Run-length along longitude inside each latitude row: a row of adjacent
    tiles becomes one rectangle, a gap starts a new one. Rows stay separate,
    which keeps the merge O(n log n) and its output stable whatever order the
    filesystem hands the tiles back.

    Boxes are ``(lat_min, lon_min, lat_max, lon_max)``, sorted by latitude
    then longitude, and closed on all four sides where a tile is half-open on
    its upper edges. That makes a point on a seam belong to both neighbours
    rather than to neither, which is the direction that never loses coverage.
    """
    rows: dict[float, list[float]] = {}
    for tile_lat, tile_lon in tiles:
        rows.setdefault(tile_lat, []).append(tile_lon)

    boxes: list[_Box] = []
    for tile_lat in sorted(rows):
        lons = sorted(rows[tile_lat])
        run_start = run_end = lons[0]
        for lon in lons[1:]:
            if abs(lon - run_end - tile_deg) < 1e-9:
                run_end = lon
                continue
            boxes.append((tile_lat, run_start, tile_lat + tile_deg, run_end + tile_deg))
            run_start = run_end = lon
        boxes.append((tile_lat, run_start, tile_lat + tile_deg, run_end + tile_deg))
    return tuple(boxes)


def _clip_boxes(boxes: _Boxes, clip: _Box | None) -> _Boxes:
    """Intersect coverage rectangles with a validity box, dropping the rest.

    Keeps the promise of :meth:`MarcAtlasRegistry.coverage_cells` exact once
    ``covers`` refuses outside ``validity_bbox``: a client filtering on the
    published rectangles must not be told to ask where the atlas will not
    answer.
    """
    if clip is None:
        return boxes
    out: list[_Box] = []
    for lat_min, lon_min, lat_max, lon_max in boxes:
        c_lat_min, c_lon_min = max(lat_min, clip[0]), max(lon_min, clip[1])
        c_lat_max, c_lon_max = min(lat_max, clip[2]), min(lon_max, clip[3])
        if c_lat_min < c_lat_max and c_lon_min < c_lon_max:
            out.append((c_lat_min, c_lon_min, c_lat_max, c_lon_max))
    return tuple(out)


@lru_cache(maxsize=32)
def _atlas_coverage_cells(parquet_dir: str, tile_deg: float = _TILE_SIZE_DEG) -> _Boxes:
    """Rectangles covering the non-empty tiles of one atlas directory.

    Module-level cache rather than per-instance state on purpose: the
    registries are built twice in the current deployment (once for the REST
    routes, once inside ``build_server``), and both copies of the same atlas
    directory should pay the directory walk once between them. Keyed by path,
    so a test building a fresh atlas under a new ``tmp_path`` never reads a
    previous one's answer.
    """
    root = Path(parquet_dir)
    if not root.is_dir():
        return ()
    tiles: list[tuple[float, float]] = []
    for lat_dir in sorted(root.glob("tile_lat=*")):
        tile_lat = _tile_origin(lat_dir.name)
        if tile_lat is None or not lat_dir.is_dir():
            continue
        for lon_dir in sorted(lat_dir.glob("tile_lon=*")):
            tile_lon = _tile_origin(lon_dir.name)
            if tile_lon is None:
                continue
            parquet = lon_dir / "data.parquet"
            if parquet.is_file() and _tile_has_rows(parquet):
                tiles.append((tile_lat, tile_lon))
    return _merge_tiles_into_rectangles(tiles, tile_deg)


def _nearest_cell_with_distance(
    df: _Tile, lat: float, lon: float, required_col: str | None = None
) -> tuple[int, float] | None:
    """Metric-nearest cell of one tile and its distance in metres, or None.

    Uses local-tangent-plane distance: degrees-lon are scaled by cos(lat) so
    we don't bias toward longitudinal neighbours at high latitude. When
    ``required_col`` is given, only cells with a finite value in that column
    are considered — this matters for currents because MARC's Arakawa C-grid
    offsets U and V by half a step from XE, so the metric-nearest XE cell can
    have an on-land U face (NaN) even when XE itself is valid sea. ~50 cells
    in FINIS exhibit this; routing through a slightly further cell with
    finite U/V is a sub-resolution shift, well within harmonic precision.

    Selection is exactly what it always was. The distance is the same
    flat-earth hypotenuse the caller used to recompute on the winning row,
    returned here so the tile-edge search can rank candidates coming from
    different tiles without redoing the trigonometry each time.
    """
    lats = df["lat"].to_numpy()
    lons = df["lon"].to_numpy()
    if len(lats) == 0:
        return None
    cos_lat = np.cos(np.deg2rad(lat))
    d2 = ((lats - lat) ** 2) + ((lons - lon) * cos_lat) ** 2
    if required_col is not None and required_col in df.columns:
        valid = np.isfinite(df[required_col].to_numpy())
        if not valid.any():
            return None
        d2 = np.where(valid, d2, np.inf)
    idx = int(np.argmin(d2))
    dlat_m = (float(lats[idx]) - lat) * _M_PER_DEG
    dlon_m = (float(lons[idx]) - lon) * _M_PER_DEG * cos_lat
    return idx, float(np.hypot(dlat_m, dlon_m))


def _extract_constants(tile: _Tile, idx: int, suffix: str) -> dict[str, tuple[float, float]]:
    """Pull constituent (amp, phase) pairs from one cell row.

    ``suffix`` is one of ``"h"``, ``"u"``, ``"v"`` — selects which trio of
    columns (e.g. ``M2_h_amp`` / ``M2_h_g``) to read.
    """
    out: dict[str, tuple[float, float]] = {}
    amp_suffix = f"_{suffix}_amp"
    g_suffix = f"_{suffix}_g"
    constants = tile.constants(suffix)
    if constants.width == 0:
        return out  # an atlas without this variable
    row = constants.row(idx, named=True)
    for col, value in row.items():
        if not col.endswith(amp_suffix):
            continue
        cname = col[: -len(amp_suffix)]
        phase_col = f"{cname}{g_suffix}"
        if phase_col not in row:
            continue
        amp, phase = float(value), float(row[phase_col])
        if np.isfinite(amp) and np.isfinite(phase):
            out[cname] = (amp, phase)
    return out


@dataclass(frozen=True, slots=True)
class MarcAtlasRegistry:
    """All atlases discovered on disk. Picks the finest covering each query."""

    atlases: tuple[AtlasMeta, ...]

    @classmethod
    def from_directory(
        cls, root: Path | str, *, withheld: frozenset[str] = WITHHELD_ATLASES
    ) -> MarcAtlasRegistry:
        """Every atlas under ``root``, except those ``withheld`` by name.

        The default is the serving policy (``serving_policy``): an atlas
        published in the dataset is not served for that alone. Tools that
        study the atlases rather than serve them pass ``frozenset()``.
        """
        root = Path(root)
        if not root.exists():
            return cls(atlases=())
        found: list[AtlasMeta] = []
        for sub in sorted(root.iterdir()):
            if not sub.is_dir():
                continue
            atlas = _scan_atlas(sub)
            if atlas is not None and atlas.name not in withheld:
                found.append(atlas)
        return cls(atlases=tuple(found))

    def water_cells(
        self, max_resolution_m: int = WATER_EVIDENCE_MAX_RESOLUTION_M
    ) -> tuple[np.ndarray, np.ndarray]:
        """Latitudes and longitudes of every cell of the fine native atlases.

        The water the land mask must not call land (``land_mask``): only an
        atlas on its native grid, at ``max_resolution_m`` or finer, counts.
        Reads the two coordinate columns of each tile and nothing else.
        """
        lats: list[np.ndarray] = []
        lons: list[np.ndarray] = []
        for atlas in self.atlases:
            if atlas.grid_origin != "native" or atlas.resolution_m > max_resolution_m:
                continue
            for tile in sorted(atlas.parquet_dir.glob("tile_lat=*/tile_lon=*/data.parquet")):
                df = pl.read_parquet(tile, columns=["lat", "lon"])
                lats.append(df["lat"].to_numpy().astype(np.float64))
                lons.append(df["lon"].to_numpy().astype(np.float64))
        if not lats:
            return np.empty(0), np.empty(0)
        return np.concatenate(lats), np.concatenate(lons)

    def coverage_cells(self) -> tuple[tuple[str, _Boxes], ...]:
        """Where each atlas actually holds data, as rectangles of whole tiles.

        Exists because :attr:`AtlasMeta.bbox` is far too coarse to decide with.
        The build writes coverage polygons as bounding boxes, so ATLNE's runs
        from 39.98 N to 64.99 N and from 20.03 W to 15.00 E: it swallows the
        entire Mediterranean, where the model has no valid cell at all. A
        client filtering on ``bbox`` alone skips nothing in the Med, which is
        precisely the case worth skipping (14 uncovered answers out of 14 in
        the live measurement).

        Rectangles are clipped to the atlas's ``validity_bbox`` when it has
        one, so the contract survives the validity rule.

        The contract, and it is exact rather than approximate: **a point
        outside every rectangle is a point :meth:`covers` refuses**;
        :attr:`AtlasMeta.bbox` stays the outer envelope. ``covers`` reads the
        single tile the point falls in and moves on when that tile is missing
        or empty, so a point outside every non-empty tile cannot be covered.
        The converse still does not hold: a tile is 0.5 degrees wide and
        contains land, so a point inside a rectangle may sit further than the
        distance threshold from any real cell.

        Result is ``(atlas name, boxes)`` per atlas, boxes as
        ``(lat_min, lon_min, lat_max, lon_max)``, ordered by latitude then
        longitude. Cached for the life of the process, keyed by atlas
        directory: the walk reads one Parquet footer per tile and nothing
        else, but that is still thousands of file opens on a large atlas.
        """
        return tuple(
            (
                a.name,
                _clip_boxes(_atlas_coverage_cells(str(a.parquet_dir), a.tile_deg), a.validity_bbox),
            )
            for a in self.atlases
        )

    # Tolerance for "the nearest cell is close enough to be considered valid".
    # Coverage polygons are bbox-only at build time, so the bbox can extend
    # beyond actual sea cells (e.g. ATLNE bbox includes parts of the Med where
    # the model has no valid cells).
    _MAX_CELL_DISTANCE_M = 5000.0  # 5 km, generous

    def _cell_threshold_m(self, atlas: AtlasMeta) -> float:
        """How far a cell may sit from the query and still answer for it.

        An atlas built without its weak cells (``min_speed_kt`` in its
        metadata: the Copernicus atlases dropped every cell under 0.2 kt) has
        holes that mean "weak tide here", not gaps to bridge: within one cell
        or nothing. With the generous 5 km to 5 cells, a point in the deep Bay
        of Biscay borrowed a cell 7 to 15 km away on the slope (0.3 to
        0.7 kt) while the map, drawn at the native pitch, showed no atlas
        there (2026-10-11 acceptance run).
        """
        if atlas.min_speed_kt is not None:
            return float(atlas.resolution_m)
        return max(self._MAX_CELL_DISTANCE_M, 5.0 * atlas.resolution_m)

    def _best_cell(
        self,
        atlas: AtlasMeta,
        lat: float,
        lon: float,
        required_col: str | None = None,
        *,
        neighbours: bool = False,
    ) -> tuple[_Tile, int] | None:
        """Nearest qualifying cell of ``atlas``, optionally across tile seams.

        Returns the frame it was found in and its row index, or ``None`` when
        no cell with a finite ``required_col`` sits within
        ``max(5 km, 5x atlas resolution)`` of the query.

        Tiles are 0.5 degrees, so a point can sit a few hundred metres inside
        one and have its true nearest cell in the next: reading only the
        containing tile, which is what this did everywhere until now, handed
        such a point a cell further away than the one it should have got,
        precisely along the coastlines where the 250 m atlases are worth
        having. The audit filed this as Mo4.

        ``neighbours`` is what fixes it, and it is deliberately off by
        default. Two invariants would break if the seam search also decided
        *whether* a point is covered:

        - :meth:`coverage_cells` publishes whole non-empty tiles and promises
          that a point outside all of them is a point :meth:`covers` refuses.
          The web client skips its request on that promise, so a neighbour
          rescuing a point standing in an empty tile would make the server
          answer where the client has already been told not to ask.
        - the cascade picks the finest atlas that covers, so letting a
          neighbour tile establish coverage would promote a fine atlas whose
          nearest cell is kilometres away over a coarser one with a cell a few
          hundred metres away. Measured on the real atlases: 40 points of an
          Iroise grid would have moved from MANGA at 160 to 280 m to FINIS at
          3 to 5 km. Finer grid, worse answer.

        So coverage stays decided by the containing tile alone, exactly as
        before, and the seam search only changes *which* cell answers inside
        coverage. That makes the effect provably one-directional: the search
        starts from the containing tile's own candidate and replaces it only
        with something strictly nearer, so a cell can never come out further
        than it used to be.

        When it does look around, neighbours are visited in order of their
        floor distance (see `_neighbour_tiles`) and the loop stops as soon as
        the best cell held is nearer than the next tile could possibly offer.
        The usual case, a dense grid with a cell a few dozen metres away,
        opens exactly one tile.
        """
        threshold = self._cell_threshold_m(atlas)
        tile_lat, tile_lon = _tile_origin_of(lat, lon, atlas.tile_deg)
        df = _read_tile(str(_tile_path_at(atlas, tile_lat, tile_lon)))
        if df is None or df.height == 0:
            return None
        best: tuple[_Tile, int] | None = None
        best_d = threshold
        found = _nearest_cell_with_distance(df, lat, lon, required_col=required_col)
        if found is not None and found[1] <= best_d:
            best, best_d = (df, found[0]), found[1]
        if not neighbours:
            return best
        for n_lat, n_lon, floor_m in _neighbour_tiles(lat, lon, atlas.tile_deg):
            if floor_m >= best_d:
                # Sorted by floor distance, so nothing further can win either.
                break
            n_df = _read_tile(str(_tile_path_at(atlas, n_lat, n_lon)))
            if n_df is None or n_df.height == 0:
                continue
            found = _nearest_cell_with_distance(n_df, lat, lon, required_col=required_col)
            if found is not None and found[1] < best_d:
                best, best_d = (n_df, found[0]), found[1]
        return best

    def atlas_named(self, name: str) -> AtlasMeta | None:
        """The atlas whose ``name`` matches, for callers holding a ``CellPrediction``."""
        return next((a for a in self.atlases if a.name == name), None)

    def covers(self, lat: float, lon: float) -> AtlasMeta | None:
        """Return the finest atlas with actual data near (lat, lon), or None.

        Filters by bbox and, when the atlas declares one, by ``validity_bbox``,
        and drops the boxes the serving policy cuts out of it; then verifies
        the nearest cell in the matching tile is within the distance
        threshold. This catches false bbox matches (e.g. ATLNE bbox spuriously
        covering the Mediterranean) and confines a model to the waters its
        producer validated it in. Last, an open-sea atlas (rank 0 or 1) must
        reach ``weak_tide_kt`` of spring current at its cell: below, the
        general current of the global model matters more (``serving_policy``).

        Reads the containing tile only, on purpose: see `_best_cell` for why
        the seam search must not reach the coverage decision.
        """
        for atlas in self._candidates(lat, lon):
            if self._decline(atlas, lat, lon) is None:
                return atlas
        return None

    def declined_at(self, lat: float, lon: float) -> list[Declined]:
        """The atlases that hold (lat, lon) in their validity but pass on it, in cascade order.

        What the cascade would say if asked why it fell back: the overlay
        sends it with an uncovered answer, so the map can name the atlas and
        the reason (a 0.08 kt tide in ATLNE off Brittany, the Gibraltar box)
        rather than leave the global model unexplained. Stops at the atlas
        that answers, if one does.
        """
        out: list[Declined] = []
        for atlas in self._candidates(lat, lon, keep_excluded=True):
            declined = self._decline(atlas, lat, lon)
            if declined is None:
                break
            out.append(declined)
        return out

    def explain(self, lat: float, lon: float) -> list[AtlasVerdict]:
        """Every atlas whose emprise holds (lat, lon), in cascade order, with its decision.

        The audit behind the map's card: which atlas answers (``used``, or
        ``dead_water`` when it covers but holds no living current there), and
        why each other one does not (``lower_priority``, ``weak_tide``,
        ``excluded``, ``no_cell``, ``outside_validity``). Built from the very
        functions ``covers`` and ``cell_at`` use, so the card cannot tell a
        story the cascade does not follow.
        """
        held = [a for a in self.atlases if _bbox_contains(a.bbox, lat, lon)]
        held.sort(key=lambda a: (-a.rank, a.resolution_m))
        out: list[AtlasVerdict] = []
        chosen: AtlasMeta | None = None
        for atlas in held:
            if atlas.validity_bbox is not None and not _bbox_contains(
                atlas.validity_bbox, lat, lon
            ):
                out.append(AtlasVerdict(atlas, "outside_validity"))
                continue
            declined = self._decline(atlas, lat, lon)
            if declined is not None:
                out.append(AtlasVerdict(atlas, declined.reason, declined.max_tide_kt, declined.box))
                continue
            if chosen is not None:
                out.append(AtlasVerdict(atlas, "lower_priority"))
                continue
            chosen = atlas
            cell = self.cell_at(lat, lon)
            if cell is not None and cell.current_dead:
                out.append(AtlasVerdict(atlas, "dead_water"))
                continue
            kt = None
            if cell is not None and cell.u_constants and cell.v_constants:
                kt = _max_tide_kt(
                    tuple(sorted(cell.u_constants.items())), tuple(sorted(cell.v_constants.items()))
                )
            out.append(AtlasVerdict(atlas, "used", kt))
        return out

    def _candidates(
        self, lat: float, lon: float, *, keep_excluded: bool = False
    ) -> list[AtlasMeta]:
        candidates = [
            a
            for a in self.atlases
            if _bbox_contains(a.bbox, lat, lon)
            and (a.validity_bbox is None or _bbox_contains(a.validity_bbox, lat, lon))
            and (keep_excluded or not any(_bbox_contains(b, lat, lon) for b in a.excluded_bboxes))
        ]
        candidates.sort(key=lambda a: (-a.rank, a.resolution_m))
        return candidates

    def _decline(self, atlas: AtlasMeta, lat: float, lon: float) -> Declined | None:
        """Why ``atlas`` does not answer at (lat, lon), or ``None`` when it does."""
        box = next((b for b in atlas.excluded_bboxes if _bbox_contains(b, lat, lon)), None)
        if box is not None:
            return Declined(
                atlas,
                "excluded",
                box=BOX_NAMES.get(box),
                keeps_height=box in CURRENT_ONLY_BOXES,
            )
        # Use the unfiltered metric-nearest as the coverage signal; the
        # variable-specific lookup happens at predict time.
        if self._best_cell(atlas, lat, lon, required_col=None) is None:
            if atlas.min_speed_kt is not None:
                # The builder dropped the weak cells: same rule, applied earlier.
                return Declined(atlas, "weak_tide", keeps_height=True)
            return Declined(atlas, "no_cell")
        if atlas.rank <= OPEN_SEA_MAX_RANK:
            found = self._best_cell(atlas, lat, lon, required_col="M2_u_amp")
            if found is not None:
                tile, idx = found
                # An atlas without current constants (heights only) has no
                # tidal current to weigh against the general one.
                kt = _cell_tide_kt(tile.path, idx)
                if kt is not None and kt < weak_tide_kt(atlas.name):
                    return Declined(atlas, "weak_tide", max_tide_kt=kt, keeps_height=True)
        return None

    def cell_at(self, lat: float, lon: float) -> CellPrediction | None:
        """Return the nearest cells (per-variable) across the best covering atlas.

        MARC's Arakawa C-grid stores XE / U / V on offset half-step grids.
        The metric-nearest XE cell may have an on-land U or V face (NaN);
        in that case we fall back to the nearest cell whose U / V is finite.
        Anchor lat/lon and z0 come from the height cell, which is the nearest
        one whose tide is whole (``_sound_height_cell``), not merely the
        nearest: that move concerns the height alone, never the current.
        ``z0_hydro_m`` is the atlas's lowest tide brought to the chart datum
        of the ports around (``port_levels``).

        Memoised per ``(atlas registry, lat, lon)``: one overlay request calls
        this three times for the same point (once directly, once through each
        of the height and current series), and the tidal router twice more.
        The key is the exact pair of floats the caller passed, never a rounded
        one, so the memo can only return what a recomputation would.
        """
        return _cell_at_cached(self, lat, lon)

    def _nearest_live_current(
        self, atlas: AtlasMeta, lat: float, lon: float, radius_m: float
    ) -> tuple[_Tile, int] | None:
        """Nearest cell within ``radius_m`` whose M2 current is alive, across tile seams.

        A coastal MARC lattice holds zero-current cells on its land fringe
        (regridded heights, no flow) and in water the model cut off from the
        tide. The nearest finite U face can be one of them while a living sea
        cell sits one or two cells away; this finds the living one, and finds
        nothing in a river beyond the model.
        """
        best: tuple[_Tile, int] | None = None
        best_d = radius_m
        tile_lat, tile_lon = _tile_origin_of(lat, lon, atlas.tile_deg)
        tiles = [(tile_lat, tile_lon, 0.0), *_neighbour_tiles(lat, lon, atlas.tile_deg)]
        for t_lat, t_lon, floor_m in tiles:
            if floor_m >= best_d:
                break
            df = _read_tile(str(_tile_path_at(atlas, t_lat, t_lon)))
            if (
                df is None
                or df.height == 0
                or "M2_u_amp" not in df.columns
                or "M2_v_amp" not in df.columns
            ):
                continue
            u = df["M2_u_amp"].to_numpy()
            v = df["M2_v_amp"].to_numpy()
            alive = np.isfinite(u) & np.isfinite(v) & (np.hypot(u, v) >= DEAD_CURRENT_M2_MS)
            if not alive.any():
                continue
            lats = df["lat"].to_numpy()
            lons = df["lon"].to_numpy()
            cos_lat = np.cos(np.deg2rad(lat))
            d = np.hypot((lats - lat) * _M_PER_DEG, (lons - lon) * _M_PER_DEG * cos_lat)
            d = np.where(alive, d, np.inf)
            idx = int(np.argmin(d))
            if d[idx] < best_d:
                best, best_d = (df, idx), float(d[idx])
        return best

    def _sound_height_cell(
        self, atlas: AtlasMeta, lat: float, lon: float, nearest: tuple[_Tile, int]
    ) -> tuple[_Tile, int] | None:
        """The nearest cell whose tide is whole, or ``None`` when every one around is cut.

        ``serving_policy`` says what a cut tide looks like and where the
        thresholds come from. At sea the nearest cell passes and is returned
        as it was; at the back of a harbour the answer moves a few cells out.
        """
        frames: list[_Tile] = []
        parts: list[np.ndarray] = []
        cos_lat = np.cos(np.deg2rad(lat))
        fine = atlas.rank >= COASTAL_MIN_RANK
        reach = HEIGHT_FAR_RADIUS_M if fine else HEIGHT_RADIUS_M
        tile_lat, tile_lon = _tile_origin_of(lat, lon, atlas.tile_deg)
        tiles = [(tile_lat, tile_lon, 0.0), *_neighbour_tiles(lat, lon, atlas.tile_deg)]
        for t_lat, t_lon, floor_m in tiles:
            if floor_m >= reach:
                break
            df = _read_tile(str(_tile_path_at(atlas, t_lat, t_lon)))
            if df is None or df.height == 0 or "M2_h_amp" not in df.columns:
                continue
            d = np.hypot(
                (df["lat"].to_numpy() - lat) * _M_PER_DEG,
                (df["lon"].to_numpy() - lon) * _M_PER_DEG * cos_lat,
            )
            near = np.flatnonzero(d <= reach)
            if near.size == 0:
                continue
            m2, g2, skew, low = (a[near] for a in _height_signs(df))
            rows = np.column_stack(
                [d[near], m2, g2, skew, low, np.full(near.size, len(frames)), near]
            )
            parts.append(rows[np.isfinite(m2) & np.isfinite(g2)])
            frames.append(df)
        if not parts:
            return None if fine else nearest
        cells = np.vstack(parts)
        first = cells[np.argmin(cells[:, 0])]
        close = cells[cells[:, 0] <= HEIGHT_RADIUS_M]
        if fine:
            sound = cells[(cells[:, 3] < HEIGHT_MAX_SKEW) & (cells[:, 1] >= DEAD_HEIGHT_M2_M)]
            if sound.shape[0] == 0:
                return None
            around = sound[sound[:, 0] <= HEIGHT_RADIUS_M]
            if around.shape[0] == 0 or (
                first[3] >= HEIGHT_MAX_SKEW
                and around[:, 1].max() < HEIGHT_MIN_M2_RATIO * sound[:, 1].max()
            ):
                around = sound
        elif close.shape[0] == 0:
            return nearest
        else:
            strongest = close[np.argmax(close[:, 1])]
            around = close[close[:, 3] <= strongest[3] + HEIGHT_MAX_SKEW]
        if first[3] < HEIGHT_MAX_SKEW:
            # The nearest cell is not lopsided: only the same tide may judge it.
            gap = np.abs((around[:, 2] - first[2] + 180.0) % 360.0 - 180.0)
            same = around[gap <= HEIGHT_MAX_PHASE_GAP_DEG]
            around = same if same.shape[0] else around
        whole = around[
            (around[:, 1] >= HEIGHT_MIN_M2_RATIO * around[:, 1].max())
            & (around[:, 4] >= HEIGHT_MIN_LOW_RATIO * around[:, 4].max())
        ]
        if whole.shape[0] == 0:
            row = around[np.argmax(around[:, 1])]
        else:
            row = whole[np.argmin(whole[:, 0])]
        return frames[int(row[5])], int(row[6])

    def _contradicts_port(self, atlas: AtlasMeta, lat: float, lon: float, m2: float) -> bool:
        """Whether a port at the point's doorstep has another range than the cell."""
        radius = (
            HEIGHT_PORT_RADIUS_M if atlas.rank >= COASTAL_MIN_RANK else HEIGHT_PORT_RADIUS_COARSE_M
        )
        port = nearest_port(lat, lon, radius)
        return port is not None and abs(m2 / port.m2_m - 1.0) > HEIGHT_MAX_PORT_GAP

    def _height_cell(self, atlas: AtlasMeta, lat: float, lon: float) -> _HeightCell | None:
        """The height cell answering for (lat, lon) in ``atlas``; ``None`` when it has none near."""
        nearest = self._best_cell(atlas, lat, lon, required_col="M2_h_amp", neighbours=True)
        if nearest is None or "M2_h_amp" not in nearest[0].columns:
            return None
        found = self._sound_height_cell(atlas, lat, lon, nearest)
        if found is None or self._contradicts_port(atlas, lat, lon, _m2_amp(found, "M2_h_amp")):
            return _HeightCell(nearest, None, {}, dead=True)
        df, idx = found
        z0 = float(df["z0_hydro_m"].to_numpy()[idx]) if "z0_hydro_m" in df.columns else np.nan
        return _HeightCell(
            found,
            z0 - chart_datum_shift_m(lat, lon) if np.isfinite(z0) else None,
            _extract_constants(df, idx, "h"),
        )

    def height_cell_at(self, lat: float, lon: float) -> HeightPrediction | None:
        """The tide height at a point, for what reads the height alone.

        Same cell as ``cell_at`` where the atlas that serves the current also
        holds the height. Where the cascade hands the current to the global
        model because the tidal stream is weak (Saint-Gilles-Croix-de-Vie,
        Saint-Jean-de-Luz), the tide still rises by metres: the height stays
        the atlas's. Same where a box sets aside the current alone
        (``CURRENT_ONLY_BOXES``). ``constants`` is empty where every cell around is cut.
        """
        for atlas in self._candidates(lat, lon, keep_excluded=True):
            declined = self._decline(atlas, lat, lon)
            if declined is not None and not declined.keeps_height:
                continue
            cell = self._height_cell(atlas, lat, lon)
            if cell is not None:
                return HeightPrediction(atlas, cell.z0_hydro_m, cell.constants)
            if declined is None:
                return None
        return None

    def _current_cells(
        self, atlas: AtlasMeta, lat: float, lon: float
    ) -> tuple[tuple[_Tile, int] | None, tuple[_Tile, int] | None, bool]:
        """The cells answering for U and V, and whether the water there is dead.

        Per-variable nearest cell with finite data. M2 is the canonical proxy
        (always present in every MARC atlas). Each may land in a different
        tile when the query sits near a boundary, so each carries the frame it
        was found in.
        """
        u_found = self._best_cell(atlas, lat, lon, required_col="M2_u_amp", neighbours=True)
        v_found = self._best_cell(atlas, lat, lon, required_col="M2_v_amp", neighbours=True)
        coastal = atlas.rank >= COASTAL_MIN_RANK and bool(atlas.constituents_u)
        if not coastal or (_alive(u_found) and _alive(v_found)):
            return u_found, v_found, False
        # Coastal atlas: a dead nearest cell is either land fringe, with a
        # living sea cell a cell or two away, or water the model cut off
        # from the tide. Look three cells around; past that, say dead.
        live = self._nearest_live_current(atlas, lat, lon, 3.0 * atlas.resolution_m)
        return live, live, live is None

    def current_constants_at(self, lat: float, lon: float) -> CurrentConstants | None:
        """What ``cell_at`` says of the current alone, without looking for the height.

        For a route read every half mile: the height costs a search of its own
        at each point, for a value nobody asks. Not memoised here.
        """
        atlas = self.covers(lat, lon)
        return None if atlas is None else self._constants(atlas, lat, lon)

    def _constants(self, atlas: AtlasMeta, lat: float, lon: float) -> CurrentConstants:
        u_found, v_found, dead = self._current_cells(atlas, lat, lon)
        return CurrentConstants(
            atlas,
            _extract_constants(u_found[0], u_found[1], "u") if u_found else {},
            _extract_constants(v_found[0], v_found[1], "v") if v_found else {},
            dead,
        )

    def _cell_at_uncached(self, lat: float, lon: float) -> CellPrediction | None:
        atlas = self.covers(lat, lon)
        if atlas is None:
            return None
        height = self._height_cell(atlas, lat, lon)
        h_found = height.found if height is not None else None
        u_found, v_found, current_dead = self._current_cells(atlas, lat, lon)
        # Dead water keeps no current cell, but it is an answer: anchored on
        # the nearest cell, whatever it holds, in an atlas without heights.
        anchor = h_found or u_found or v_found
        if anchor is None and current_dead:
            anchor = self._best_cell(atlas, lat, lon, neighbours=True)
        if anchor is None:
            return None
        anchor_df, anchor_idx = anchor
        cell_lat = float(anchor_df["lat"].to_numpy()[anchor_idx])
        cell_lon = float(anchor_df["lon"].to_numpy()[anchor_idx])
        return CellPrediction(
            atlas_name=atlas.name,
            lat=cell_lat,
            lon=cell_lon,
            z0_hydro_m=height.z0_hydro_m if height is not None else None,
            h_constants=height.constants if height is not None else {},
            u_constants=_extract_constants(u_found[0], u_found[1], "u") if u_found else {},
            v_constants=_extract_constants(v_found[0], v_found[1], "v") if v_found else {},
            current_dead=current_dead,
            height_dead=height is not None and height.dead,
        )

    def predict_height(self, lat: float, lon: float, t: datetime) -> tuple[float, str] | None:
        """Tide height in metres above MSL at (lat, lon, t).

        Returns ``(h_m, atlas_name)`` or ``None`` outside any MARC coverage
        or when the cell has no height constants.
        """
        found = self.predict_height_series(lat, lon, [t])
        return None if found is None else (float(found[0][0]), found[1])

    def predict_current(
        self, lat: float, lon: float, t: datetime
    ) -> tuple[float, float, str] | None:
        """Current at (lat, lon, t) as ``(speed_kn, direction_to_deg, atlas_name)``.

        ``direction_to_deg`` follows oceanographic convention (0° = setting
        toward the north). Returns ``None`` outside MARC coverage or when
        the cell has no U/V constants.
        """
        cell = self.cell_at(lat, lon)
        if cell is None or not cell.u_constants or not cell.v_constants:
            return None
        u_ms = float(schureman_predict([t], cell.u_constants)[0])
        v_ms = float(schureman_predict([t], cell.v_constants)[0])
        # MARS2D: u is zonal (east+), v is meridional (north+). Convert to
        # speed + nautical "to" direction (compass, 0° = north, 90° = east).
        speed_ms = float(np.hypot(u_ms, v_ms))
        speed_kn = speed_ms * MS_TO_KN
        direction_to_deg = float((np.rad2deg(np.arctan2(u_ms, v_ms))) % 360.0)
        return speed_kn, direction_to_deg, cell.atlas_name

    def predict_height_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, str] | None:
        """Vectorised tide height for many times (single cell).

        Answers too where the current is the global model's and the tide still
        an atlas's (``height_cell_at``): Falmouth or Saint-Jean-de-Luz.
        """
        cell = self.cell_at(lat, lon)
        if cell is None:
            height = self.height_cell_at(lat, lon)
            if height is None or not height.constants:
                return None
            return schureman_predict(times, height.constants), height.atlas.name
        if not cell.h_constants:
            return None
        return schureman_predict(times, cell.h_constants), cell.atlas_name

    def predict_current_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray, str] | None:
        """Vectorised current for many times: (speeds_kn, dirs_to_deg, atlas_name)."""
        cell = self.cell_at(lat, lon)
        if cell is None or not cell.u_constants or not cell.v_constants:
            return None
        u_ms = schureman_predict(times, cell.u_constants)
        v_ms = schureman_predict(times, cell.v_constants)
        speeds_kn = np.hypot(u_ms, v_ms) * MS_TO_KN
        dirs_to_deg = (np.rad2deg(np.arctan2(u_ms, v_ms))) % 360.0
        return speeds_kn, dirs_to_deg, cell.atlas_name

    def candidates(self, lat: float, lon: float) -> list[AtlasMeta]:
        """The atlases whose waters hold the point, in cascade order, weak tide or not."""
        return self._candidates(lat, lon)

    def current_of(self, atlas: AtlasMeta, lat: float, lon: float) -> CurrentConstants | None:
        """:meth:`current_constants_at` of one atlas, whichever answers there.

        For comparing sources (``agreement``): ``None`` without a cell in reach.
        """
        if self._best_cell(atlas, lat, lon) is None:
            return None
        return self._constants(atlas, lat, lon)


@lru_cache(maxsize=512)
def _cell_at_cached(registry: MarcAtlasRegistry, lat: float, lon: float) -> CellPrediction | None:
    """Process-wide memo behind :meth:`MarcAtlasRegistry.cell_at`.

    Module-level rather than per-instance because the registry is a frozen
    dataclass and because the same atlas directory is opened by both shells:
    keying on the registry itself lets the two share one answer. Bounded at
    512 points, roughly twenty corridors' worth, and never keyed on anything
    the caller did not pass verbatim.
    """
    return registry._cell_at_uncached(lat, lon)


def cache_stats() -> dict[str, dict[str, int]]:
    """What this module holds in memory, for a health check: counters only."""
    cells, tides = _cell_at_cached.cache_info(), _cell_tide_kt.cache_info()
    return {
        "tiles_searched": _SEARCHED.stats(),
        "tiles_constants": _CONSTANTS.stats(),
        "cells": {"entries": cells.currsize, "max_entries": cells.maxsize or 0},
        "weak_tides": {"entries": tides.currsize, "max_entries": tides.maxsize or 0},
    }


# The name new code should use. The class keeps its historical name so that
# the API, the MCP server and the tests keep importing it unchanged.
HarmonicAtlasRegistry = MarcAtlasRegistry
