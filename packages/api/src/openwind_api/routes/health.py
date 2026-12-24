# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``GET /healthz``: what this process is actually serving with.

The deployment can boot in a state that answers every request and is still
wrong: built without the tidal atlases, it plans the Raz de Sein on an 8 km
global current and says nothing louder than one INFO line at warm-up. From
outside, the two look identical until a sailor reads a number. This route
says which datasets are loaded, how much of the Open-Meteo budget is spent,
how full the forecast cache is, what the process and its atlas caches weigh
and how many calculations are waiting, so a
post-deploy check, an uptime probe or a person with ``curl`` can tell.

Cheap on purpose: counters and lengths already in memory, no atlas walk, no
upstream call, no rate limit to consult. Nothing about callers: no address,
no bucket, no route.

Always 200 while the process answers. ``status`` is ``"ok"`` when every
dataset the cascade relies on is loaded and ``"degraded"`` otherwise, with
the reasons in ``problems``; a probe that wants a failing status reads the
field rather than the code, so a deployment that knowingly ships without the
atlases (a fork, a local run) is not reported as down.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from openwind_data.currents.atlas_streams import cache_stats
from starlette.requests import Request
from starlette.responses import JSONResponse

from openwind_api.services import Services

_PROC_STATUS = Path("/proc/self/status")


def process_memory() -> dict[str, float | None]:
    """Resident memory of this process now and at its highest, in megabytes.

    Read from the kernel's own page, a few tens of microseconds. ``None``
    where there is none (macOS). The route repair worker is another process
    and is not counted.
    """
    try:
        lines = _PROC_STATUS.read_text().splitlines()
    except OSError:
        lines = []
    fields = dict(line.split(":", 1) for line in lines if ":" in line)

    def megabytes(name: str) -> float | None:
        value = fields.get(name)
        return None if value is None else round(int(value.split()[0]) * 1024 / 1e6, 1)

    return {"rss_mb": megabytes("VmRSS"), "peak_rss_mb": megabytes("VmHWM")}


def health_view(services: Services) -> dict[str, Any]:
    """The health document for these services. Pure, and cheap."""
    families = Counter(atlas.source_short for atlas in services.marc.atlases)
    shom_points = int(services.shom.lats.size)
    shom_atlases = len({int(a) for a in services.shom.atlas_ids.tolist()}) if shom_points else 0
    problems: list[str] = []
    if not services.marc.atlases:
        problems.append("no_harmonic_atlas")
    if not shom_points:
        problems.append("no_shom_c2d")
    if not services.land.loaded:
        problems.append("no_land_mask")
    body: dict[str, Any] = {
        "status": "degraded" if problems else "ok",
        "problems": problems,
        "atlases": {
            # Per family of the harmonic registry (MARC, BSH, NorKyst, ...),
            # as the atlases name their source.
            "harmonic": dict(sorted(families.items())),
            "harmonic_total": len(services.marc.atlases),
            "shom_c2d": {"atlases": shom_atlases, "points": shom_points},
        },
        "land_mask": services.land.loaded,
        # The rest of the current, added to every tide. ``state``: "ok", "old"
        # (three refreshes missed), "expired", "missing" (the first minutes
        # after a restart, or a source that fails), "off". Not a problem in
        # itself: the tide then stands alone, and each answer says so.
        "global_parts": (
            services.parts.status if services.parts else {"loaded": False, "state": "off"}
        ),
        # Whether a sailor's report on a current has somewhere to go.
        "current_reports": services.reports is not None,
        "memory": process_memory(),
        "atlas_caches": cache_stats(),
        "compute": services.compute.stats(),
    }
    if services.weather is not None:
        body["forecast_cache"] = services.weather.stats()
    if services.budget is not None:
        body["upstream_budget"] = services.budget.snapshot()
    return body


async def healthz(request: Request) -> JSONResponse:
    services: Services = request.app.state.services
    return JSONResponse(health_view(services), headers={"Cache-Control": "no-store"})
