# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Process-wide objects the request handlers borrow rather than build.

The tidal atlases are the reason this module exists. A ``ShomC2dRegistry`` is
about 5 MB of numpy arrays and takes ~50 ms to load; a ``MarcAtlasRegistry``
scans a directory tree. Both used to be module-level globals in the REST
entry point, built again at import time, while ``build_server()`` in mcp-core
built a second copy of each for the MCP tools: two copies of everything in one
process, which the 2026-09 audit filed as M5. This holds one copy, built once
by ``create_app`` and reachable from any handler through
``request.app.state.services``.

Since PR 2.3 it also holds the *marine adapter*, and that is what closed the
other half of the audit's finding (M2). A REST request carrying no
``forecast_cache`` used to let the engine build itself a bare
``OpenMeteoAdapter``: no atlases, so the currents in the Raz de Sein came from
an 8 km global model while the same passage asked over MCP got SHOM; no cache
shared with the next request; and an ``httpx.AsyncClient`` opened and closed
around every upstream call. One adapter here, handed to both shells, retires
the three at once.

Nothing in this module knows about MCP. Handing the same adapter to
``build_server()`` is the deployment's job, which is what keeps this package
free of the MCP SDK.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

import httpx
from openwind_data.adapters.base import MarineDataAdapter
from openwind_data.adapters.budget import UpstreamBudget
from openwind_data.adapters.openmeteo import OpenMeteoAdapter
from openwind_data.compute import ComputeGate
from openwind_data.currents.agreement import Sources
from openwind_data.currents.land_mask import LandMask, load_land_mask
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import compose_marine_adapter
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.surface import GlobalParts
from openwind_data.routing.auto_route.dispatch import RepairPool
from openwind_data.routing.auto_route.land_tiles import LandTiles, largest_archive
from openwind_data.routing.auto_route.repair import resolve_grids_dir

from openwind_api.reports import FileReportStore, ReportDesk, ReportStore
from openwind_api.settings import Settings

_logger = logging.getLogger(__name__)

# Matches ``OpenMeteoAdapter``'s own default. Named here because the client is
# now built outside the adapter, and a shared client with no timeout would
# pin a worker on an upstream that stops answering mid-body.
UPSTREAM_TIMEOUT_S = 10.0

# Connection pool for the whole process. Open-Meteo is two hosts (forecast and
# marine), the deployment runs a single uvicorn worker, and a passage fans out
# a dozen or so concurrent calls before the adapter's own 10 req/s pacing
# throttles them, so a small pool is plenty and bounds what a burst can open.
_POOL_LIMITS = httpx.Limits(max_connections=16, max_keepalive_connections=8)


class Shoreline:
    """The land tiles of this deployment, opened on the first request for them.

    The archive ``OPENWIND_ROUTE_GRIDS_DIR`` names, else the one bundled with
    ``openwind_data``: the same choice as the route repair, so a server that
    repairs and a browser that repairs read one shoreline.
    """

    def __init__(self, grids_dir: str | None) -> None:
        self._dir = resolve_grids_dir(grids_dir)
        self._tiles: LandTiles | None = None
        self._opened = False

    def tiles(self) -> LandTiles | None:
        """The archive, None when the directory holds none. Reads the disk once."""
        if not self._opened:
            self._tiles = largest_archive(self._dir)
            self._opened = True
        return self._tiles


@dataclass(frozen=True, slots=True)
class Services:
    """The atlases and the upstream adapter, built once.

    Both registries answer honestly when empty (no coverage anywhere), which
    is the state of any deployment built without the dataset secret, so
    nothing downstream needs to know whether they were populated.

    ``marine`` is the adapter every live passage goes through: an
    ``OpenMeteoAdapter`` on the shared HTTP client, wrapped in the SHOM > MARC
    > SMOC cascade when the shipped datasets can feed it. Requests that arrive
    with a ``forecast_cache`` still read from that instead: the browser
    already sampled the corridor, and the point of that payload is to keep the
    upstream load off the single deployment IP.

    ``weather`` is that Open-Meteo adapter, unwrapped, and ``budget`` the
    counter it spends from: both kept by name for the health route, which
    reports the cache size and the budget without reaching through the
    cascade. ``None`` on a ``Services`` built by hand in a test.
    """

    marc: MarcAtlasRegistry
    shom: ShomC2dRegistry
    http: httpx.AsyncClient
    marine: MarineDataAdapter
    # Where the tidal overlay answers nothing: a packed bitmap shipped next
    # to the atlases (``land_mask.npz``), with the water of the fine atlases
    # cleared from it; empty when the dataset lacks it.
    land: LandMask = field(default_factory=LandMask.empty)
    weather: OpenMeteoAdapter | None = None
    # The global model's current in its parts, added to every tide. The same
    # object as in ``marine``; None when the deployment keeps none.
    parts: GlobalParts | None = None
    budget: UpstreamBudget | None = None
    # The worker that repairs a route crossing land, None unless the
    # deployment turned the repair on (off by default, so nothing is built
    # and no grid is read). One per process: the deployment
    # hands this one to the MCP server too, so the web app and the connector
    # repair a route with the same code, the same grids and the same worker.
    repair: RepairPool | None = None
    # The land tiles handed to the web app, which retraces its routes itself:
    # served whether this server repairs or not.
    shoreline: Shoreline = field(default_factory=lambda: Shoreline(None))
    # The revision of the atlases above, None when there are none or when the
    # deployment does not say.
    atlas_version: str | None = None
    # Where every calculation of the process runs, a few at a time. The
    # deployment hands it to the MCP server too.
    compute: ComputeGate = field(default_factory=ComputeGate)
    # Where sailors' reports on the currents go, None when nowhere.
    reports: ReportDesk | None = None
    # The same atlases, set against each other: what a point's confidence reads.
    sources: Sources = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", Sources(self.marc, self.shom))

    @classmethod
    def from_settings(cls, settings: Settings, *, reports: ReportStore | None = None) -> Services:
        """Build them all. ``reports`` is the deployment's own store of current
        reports; without one they go to ``settings.reports_dir``, if any."""
        if reports is None and settings.reports_dir is not None:
            reports = FileReportStore(settings.reports_dir)
        marc = MarcAtlasRegistry.from_directory(settings.marc_atlas_dir)
        shom = ShomC2dRegistry.from_directory(settings.shom_c2d_dir)
        land = load_land_mask(
            settings.marc_atlas_dir or settings.shom_c2d_dir, marc=marc, shom=shom
        )
        # Constructed outside a running loop on purpose: httpx binds nothing
        # at construction, and building it here rather than in the lifespan is
        # what lets ``create_app`` stay synchronous and lets a deployment hand
        # the same adapter to an MCP server before any loop exists. The
        # lifespan closes it.
        http = httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT_S, limits=_POOL_LIMITS)
        budget = settings.upstream_budget()
        parts = GlobalParts(settings.global_parts_dir) if settings.global_parts_dir else None
        weather = OpenMeteoAdapter(http, budget=budget)
        return cls(
            marc=marc,
            shom=shom,
            http=http,
            marine=compose_marine_adapter(weather, marc, shom, parts),
            land=land,
            weather=weather,
            parts=parts,
            budget=budget,
            repair=(
                RepairPool(settings.route_grids_dir) if settings.route_repair != "off" else None
            ),
            shoreline=Shoreline(settings.route_grids_dir),
            atlas_version=(settings.atlas_version or None) if marc.atlases else None,
            reports=None if reports is None else ReportDesk(reports),
        )

    async def aclose(self) -> None:
        """Release the connection pool, the threads and the repair worker.

        Called by the app's lifespan.
        """
        await self.http.aclose()
        self.compute.close()
        if self.repair is not None:
            self.repair.close()
        if self.reports is not None:
            self.reports.close()

    async def warm_atlas_coverage(self) -> None:
        """Compute the MARC coverage rectangles once, in a worker thread.

        The walk reads one Parquet footer per tile and nothing else, but an
        ATLNE-sized atlas has thousands of them: 2.4 s measured over 3500
        tiles. Doing it at startup rather than on the first request keeps that
        cost off the critical path of whoever asks first, and doing it in a
        thread keeps it off the event loop, where 2.4 s would stall every MCP
        session on the single worker.

        Deliberately not awaited before the app starts serving: the Space
        already takes ~5 s to wake, and delaying the first request by another
        2.4 s to pre-compute an answer it may never ask for is the wrong
        trade. A request landing mid-warm-up recomputes rather than waiting on
        this task, which costs one duplicated walk in a thread and never a
        wrong answer.

        Never raises: a warm-up that fails must not take the deployment down
        with it, the endpoint would simply pay the cost itself.
        """
        started = time.perf_counter()
        try:
            cells = await asyncio.to_thread(self.marc.coverage_cells)
        except Exception:
            _logger.exception("atlas coverage warm-up failed; the endpoint will compute on demand")
            return
        # The one number that says whether this dataset still fits the design.
        # 2.4 s over 3500 tiles locally; if it ever creeps into the tens of
        # seconds the walk needs an index rather than a bigger thread.
        _logger.info(
            "atlas coverage warmed in %.2f s: %d atlas(es), %d rectangle(s)",
            time.perf_counter() - started,
            len(cells),
            sum(len(boxes) for _, boxes in cells),
        )
