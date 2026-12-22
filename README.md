# OhMyWind ⛵

> **Talk to your LLM. Cast off with confidence.**
>
> OhMyWind turns any MCP-capable assistant (Claude, Vibe, Cursor, Goose,
> Zed, Continue) into a sailing planner. Ask in plain language, anywhere in
> the world: get a per-leg ETA, a 1‑5 complexity score, and a deep-link to
> the full plan. On the French Atlantic coast it goes further, swapping the
> global current model for the SHOM Atlas C2D and MARC PREVIMER atlases.
> Free, keyless, open source.

[![CI](https://github.com/qdonnars/ohmywind/actions/workflows/ci.yml/badge.svg)](https://github.com/qdonnars/ohmywind/actions/workflows/ci.yml)

[**ohmywind.fr**](https://ohmywind.fr) · [MCP endpoint](https://mcp.ohmywind.fr/mcp) · [Changelog](CHANGELOG.en.md) · [AGPL-3.0](LICENSE) + [trademark](TRADEMARK.md)

> [!WARNING]
> **Decision-support tool, not a navigation instrument.** OhMyWind does not
> replace the official marine forecast from your national weather service,
> up-to-date charts, or the skipper's judgement. Forecast models are sometimes
> wrong: you remain responsible for your passage.

![OhMyWind passage plan rendered in the web app](docs/screenshots/plan.png)

---

## Try it in 30 seconds

**Claude:** add it from the [connector directory](https://claude.ai/directory/ohmywind), in one click.
**ChatGPT:** add it from [its ChatGPT page](https://chatgpt.com/plugins/ohmywind), in one click too.
Any other MCP client:

**1.** Open your MCP client and add the endpoint:

```
https://mcp.ohmywind.fr/mcp
```

**2.** Ask, in your own words:

> *"Demain matin, Marseille → Porquerolles, sur un Sun Odyssey 36. Bonne
> idée ? Combien de temps et c'est tendu comment ?"*

**3.** Your assistant calls the OhMyWind tools and answers in plain language.
On hosts that support the [MCP Apps spec](https://modelcontextprotocol.io/extensions/client-matrix)
(Claude, Claude Desktop, ChatGPT, VS Code Copilot, Goose, Postman, MCPJam) you
also get a live, interactive widget: the [ohmywind.fr](https://ohmywind.fr)
plan view rendered inline. On hosts that don't (Cursor, Vibe, terminal),
the assistant hands you the same plan as an [ohmywind.fr](https://ohmywind.fr)
deep-link. No account. No API key. No credit card.

> **First time with MCP?** It takes 2 minutes. Pick your client on
> [modelcontextprotocol.io/clients](https://modelcontextprotocol.io/clients),
> then follow the
> [remote-server quickstart](https://modelcontextprotocol.io/docs/develop/connect-remote-servers).
> Claude Desktop users can start with the
> [user quickstart](https://modelcontextprotocol.io/quickstart/user). In Vibe,
> add it under **Connectors → Add connector → Custom MCP connector** and paste
> the endpoint above.

### If your client only speaks stdio

Some hosts cannot reach a remote MCP server directly yet. Bridge it with
[`mcp-remote`](https://www.npmjs.com/package/mcp-remote), which runs locally
and forwards to the endpoint:

```json
{
  "mcpServers": {
    "ohmywind": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://mcp.ohmywind.fr/mcp"]
    }
  }
}
```

Nothing else to configure: **no account, no API key, no OAuth, no credit
card.** A client that asks you for credentials is guessing rather than reading
the server, and you can leave those fields empty.

### Ask it something real

Three prompts, each exercising a different tool:

- *"Quels bateaux tu connais ? J'ai un First 27."* maps your boat to a polar
  archetype. The assistant chooses from the descriptions; there is no
  server-side lookup table.
- *"Le vent au cap Sicié samedi après-midi ?"* returns wind and sea at one
  point, AROME first, in knots.
- *"Meilleur créneau cette semaine pour Marseille → Porquerolles ?"* walks
  every hourly departure up to 14 days out and compares them in one call.

## Why OhMyWind

|                              |                                                                                              |
|------------------------------|----------------------------------------------------------------------------------------------|
| 🆓 **Free, keyless**         | Wind & sea via [Open-Meteo](https://open-meteo.com) (CC BY 4.0). No account, no API key.     |
| 🌍 **Works anywhere**        | Global models (ECMWF, GFS) cover any coast. Over France, AROME 1.3 km takes over and catches thermals, mistral, tramontane. |
| ⛵ **Boat-aware**             | Eight archetypes from a 16 ft sail-and-oar dinghy and 20 ft trailer-cruisers to bluewater 50-footers, real polars, an `efficiency` parameter for trim and crew level. |
| 🗓️ **Window-aware**           | One call sweeps a 14-day departure range and lets your LLM pick the calmest weekend slot, no math by hand. |
| 🔌 **Client-agnostic**        | One HTTP MCP endpoint. Works in Claude Desktop, Vibe, Cursor, Goose, Zed, Continue, …     |
| 🖼️ **Rich on supporting hosts** | On Claude / ChatGPT / VS Code Copilot / Goose, an interactive widget renders inline via [MCP Apps](https://modelcontextprotocol.io/extensions/client-matrix). Other hosts fall back to a clean text summary + deep-link. |
| 🛠️ **Open source, AGPL**      | Self-host on Fly, Modal, or your own VPS: `mcp-core` is deployment-agnostic. The HF Space is one wrapper among many. Fork it under your own name and icons, see [TRADEMARK.md](TRADEMARK.md). |

## What the LLM sees

Six MCP tools, all async, all keyless:

| Tool                      | What it does                                                              |
|---------------------------|---------------------------------------------------------------------------|
| `list_boat_archetypes`    | Eight descriptive archetypes; the LLM maps "Sun Odyssey 36" → `cruiser_30ft` itself. |
| `get_marine_forecast`     | Wind + sea around a point/window, multi-model; AROME first, then the model that reaches the date; current and tide where they matter. |
| `get_tidal_stream`        | Tidal stream and tide at a point (a pass, a harbour entrance), straight from the tidal atlases: slack water, high and low water, the windows where the stream carries you. No weather request. |
| `check_passage`           | Before planning a trip: high and low water at both harbours, daylight, a rough duration, and what is worth looking up (a sill, a gate) or asking (draught, night). No weather request. |
| `plan_passage`            | End-to-end: per-leg timing + 1‑5 complexity + ohmywind.fr deep-link, in one call. Each departure comes with its facts: water missing at a sill, a gate closed on arrival, gusts, night. Pass `latest_departure` to compare every hourly window up to 14 days out, and the LLM picks the calmest slot. |
| `read_me`                 | Returns OhMyWind's calculation methodology. Call it when the user asks how things are computed. |

`plan_passage` declares an MCP Apps UI resource (`ui://openwind/plan-passage`)
on its `_meta`. Hosts that support [MCP Apps](https://modelcontextprotocol.io/extensions/client-matrix)
render the live `ohmywind.fr/plan?…` view in a sandboxed iframe automatically,
with no host-specific CSS and no vendor lock-in. Hosts without MCP Apps support
silently get the structured payload + the `openwind_url` deep-link.

## Architecture

```
packages/
├── data-adapters/   # pure domain logic (forecast adapters, polars, routing, complexity)
├── api/             # REST API as a Starlette app: create_app(settings, mcp_app=None)
├── mcp-core/        # MCP server (cloud-agnostic, no Gradio, no HF deps)
├── hf-space/        # Docker wrapper for Hugging Face Spaces (~100 lines + Dockerfile)
└── web/             # React 19 + Vite app deployed to Cloudflare Pages (ohmywind.fr)
```

`api` and `mcp-core` both stay deployment-agnostic, and neither depends on the
other: the API serves without an MCP server behind it, and the MCP tools run
over stdio with no HTTP at all. Re-deploying on Fly, Modal, or a VPS is a
different `Dockerfile` and an entry point that calls `create_app()` and
`build_server()`. See [docs/architecture.md](docs/architecture.md).

## Run locally

```bash
# Tests + lint (data-adapters & mcp-core, Python via uv)
cd packages/mcp-core
uv sync --all-extras
uv run pytest -x -q
uv run ruff check .

# Local HTTP MCP smoke
cd packages/hf-space
uv run python app.py   # serves :7860, point any MCP client at /mcp

# Web app (ohmywind.fr)
cd packages/web
npm install
npm run dev            # vite dev server
npm run build          # outputs packages/web/dist
```

## V1 scope

Wind, sea (`Hs` max), per-leg ETA, 1–5 complexity. Tides and currents ignored
on the Med (negligible). No automatic routing optimisation: the LLM and the
human stay in the loop. Roadmap and scope decisions live in a `plan/` directory kept
local to the working copy, not published here.

## Calculation method

Defaults below are what the MCP server uses unless overridden by tool parameters.
Implementation: [`packages/data-adapters/src/openwind_data/routing/passage.py`](packages/data-adapters/src/openwind_data/routing/passage.py).

### Polar speed model

- 9 archetypes (`cruiser_20ft`, `cruiser_25ft`, `cruiser_30ft`, `cruiser_40ft`, `cruiser_50ft`, `racer_cruiser`, `catamaran_40ft`, `voile_aviron_16ft`, `imoca`), each with an ORC-style polar in [`packages/data-adapters/src/openwind_data/routing/polars/`](packages/data-adapters/src/openwind_data/routing/polars/).
- Lookup is **bilinear interpolation** in (TWS, TWA), clamped at grid edges.
- TWA is symmetric `[0°, 180°]` only, no port/starboard distinction.

### Boat speed adjustments

- **Efficiency factor (default 0.75).** ORC polars are theoretical maxima. Real cruising loses ~25% (sail trim, comfort margins, helmsman, untracked currents). Override per call: `0.85` racing, `0.75` cruising, `0.65` loaded family cruising, `0.55` heavy seas / fouled hull.
- **VMG / tacking correction.** When the route's TWA is below the boat's optimal upwind angle (typically ~42-48°), the simulator assumes the sailor tacks. Effective speed toward destination is `polar(optimal_TWA) × cos(optimal_TWA − route_TWA)`. At dead upwind this reduces to `polar(opt) × cos(opt) ≈ polar / √2`; at TWA=20° with opt=45° the reduction is only `cos(25°) ≈ 0.91`.
- **Wave derate.** `max(0.5, 1 − 0.05 × Hs^1.75 × cos²(TWA/2))`, at the angle the boat sails (its VMG angle when tacking). A head sea slows the boat, a following sea barely does; the sea state also feeds the warnings.
- **Minimum boat speed.** 0.5 kn floor, prevents division blow-up in extreme stalls.

### Timing

- **Single-pass approximation.** A 6 kn heuristic estimates segment mid-times, then real polar speeds are computed at each mid-time's actual wind. No convergence iteration. Bias is bounded by the Mediterranean's multi-hour wind correlation length.
- Routes are split into ~10 nm sub-segments by default for per-segment weather sampling. Drop to 5 nm for tight coastal work; raise to 20 nm for long offshore legs.

### Compare-windows mode

`plan_passage` accepts an optional `latest_departure` that turns the call into a window comparison: it walks N hourly departures over the same route and returns one entry per window. Weather is fetched once (cache prewarm), simulations are in-memory. Hard cap: 14 d × 24 h = 336 windows. The LLM (not the server) picks the best option qualitatively.

### Currents: why SHOM and MARC, not just the global model

Open-Meteo's SMOC current field is global and 8 km wide. On the French Atlantic
coast that is not enough: the passes where a current decides the passage are
narrower than one grid cell. The adapter therefore stacks two coastal sources on
top of it, the SHOM Atlas C2D and the MARC PREVIMER atlases, and falls back to
SMOC outside their coverage.

The gap is measured, not assumed. Over 120 SHOM-covered points and 24 hourly
snapshots each (2880 pairs, seed 42), pairwise speed disagreement in knots:

| Pair | mean | median | p95 | max |
|---|---:|---:|---:|---:|
| SHOM vs MARC | 0.293 | 0.177 | 0.951 | 2.879 |
| SHOM vs SMOC | 0.549 | 0.385 | 1.606 | 3.907 |
| MARC vs SMOC | 0.490 | 0.347 | 1.460 | 4.068 |

Read the first row against the second. The MARC harmonic engine tracks the SHOM
atlas about twice as closely as the global model does, and direction tells
the same story (7.3° median between SHOM and MARC, 23.6° between SHOM and SMOC).
A p95 spread of 1.6 kn against a 5 kn boat is the difference between carrying a
pass and fighting it. Note what this is not: SMOC adds wind-driven and Stokes
components that SHOM's harmonic atlas leaves out, so the second row mixes
predictor skill with a genuine physical difference and is not a pure error
metric. The third row is the one that decided the 5 GB payload was worth
shipping.

Which of the two coastal sources wins where is measured too. SHOM C2D is not a
set of measurements: per its own notice it is the output of 1988 to 2002 tidal
models, depth-averaged and resampled on a lattice whose pitch is under a
kilometre only in a few insets (Golfe du Morbihan, Rade de Brest, Sein, north
Brittany) and 1.3 to 20 km elsewhere. A second bench (September 2026, 750 shelf
points by distance to the nearest SHOM point, 16 named passes, 1,500 random
points) found the two sources agree offshore whatever that distance, that MARC
matches the HF-radar maxima in the Fromveur where SHOM's 1994 file does not,
and that SHOM keeps an edge only in its fine insets. The cascade therefore
takes SHOM only when a C2D point lies within 500 m, MARC next, SMOC last.

Full reports, per-atlas breakdown and method:
[`docs/bench/currents_3way_2026-05-10_1818.md`](docs/bench/currents_3way_2026-05-10_1818.md)
and [`docs/bench/currents_resolution_2026-09-12_1347.md`](docs/bench/currents_resolution_2026-09-12_1347.md).

### Mediterranean defaults

- **Tides ignored.** < 40 cm in the Med, negligible vs. forecast uncertainty.
- **Currents ignored.** Liguro-Provençal current too weak / variable for V1.
- **Wind model.** AROME 1.3 km (≤48 h horizon, captures thermals and local winds). Auto-falls back to ICON-EU (≤5 d) → ECMWF IFS 0.25° (≤10 d) → GFS (≤16 d) when the passage extends past AROME.
- **Wave model.** Open-Meteo Marine (significant Hs, period, direction).

### What's not modelled (V1)

- No automatic routing optimisation: the LLM and human stay in the loop on departure choice.
- Route repair, not routing: on the coasts of France and its neighbours (Lisbon to Rotterdam with the south coast of England, Alicante to Naples with the Balearics, Corsica and Sardinia), a route that crosses land is retraced at sea on an OpenStreetMap shoreline at about 45 m, and an end placed ashore is moved to the nearest open water. It avoids the land, nothing else: no chart, no rocks, no depths. The web app computes it in the browser, on land tiles the server only hands out (`/api/v1/land-tiles`). The MCP server runs the same search on the same tiles, but only where a deployment sets `OPENWIND_ROUTE_REPAIR=compute` (the public server runs without it); `packages/web/tests/route-repair-parity.test.ts` keeps the two in step, and both say what changed. The tiles cover the world once a deployment is given the world's archive (`scripts/build_land_tiles.py`, `OPENWIND_ROUTE_GRIDS_DIR`).
- No coastal acceleration zones (capes, peninsulas): the caller adds intermediate waypoints.
- No port/starboard polar asymmetry, no spinnaker-specific curves, no hull condition modelling beyond the `efficiency` knob.

## Credits

Tidal currents (tide only, all modified by OhMyWind):

- SHOM Atlas C2D, 2005 edition, [Licence Ouverte 2.0](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1). Not to be used for navigation.
- MARC PREVIMER (Ifremer, SHOM): [Pineau-Guillou (2013)](http://archimer.ifremer.fr/doc/00157/26801/).
- Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Generated using E.U. Copernicus Marine Service Information: [NWS](https://doi.org/10.48670/moi-00054), [IBI](https://doi.org/10.48670/moi-00027), [MED](https://doi.org/10.48670/mds-00359).

The prebuilt atlases live in a **private** HF dataset, and stay private: the
PREVIMER terms forbid redistributing the original MARC files and say nothing
of derived ones, so the Space pulls them with a read token rather than
shipping them here. Building without that token is supported and falls back to
the global current model.

Wind & sea: [Weather data by Open-Meteo.com](https://open-meteo.com/)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Its global
currents, sea level and waves are generated using E.U. Copernicus Marine
Service Information ([currents and sea level](https://doi.org/10.48670/moi-00016),
[waves](https://doi.org/10.48670/moi-00017)). Hosting:
[Hugging Face Spaces](https://huggingface.co/spaces). Map tiles on
[ohmywind.fr](https://ohmywind.fr): [OpenFreeMap](https://openfreemap.org/),
© [OpenMapTiles](https://openmaptiles.org/), data ©
[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
Shoreline of the route repair: © OpenStreetMap contributors,
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), rasterised into the
grids under `packages/data-adapters/src/openwind_data/routing/auto_route/grids/`
(see the `NOTICE.md` there).

## License and trademark

Code: [AGPL-3.0-or-later](LICENSE). That covers everything under `packages/`,
the web app, the MCP server and the data adapters alike. Forking and
redistribution stay free; if you serve a modified instance over the network
(your own MCP endpoint, a derived web app), you must publish its source.
Versions up to commit `f276c3c` were MIT-licensed and remain so: see
[COPYING.MIT](COPYING.MIT).

Two things the AGPL licence does **not** cover:

- **The name "OhMyWind"**, filed as a trademark at the INPI, the French
  industrial property office.
- **The visual identity** (logo, app icons), which stays under copyright.

Forks are welcome. Publish them under your own name and your own icons. The
full policy, and what counts as a technical figure rather than brand identity,
is in [TRADEMARK.md](TRADEMARK.md).

Data is licensed separately by each provider, see [Credits](#credits). Which
source answers where, what each one contains and what its licence asks for:
[docs/courants.md](docs/courants.md) (in French). The table shown to users is on
[ohmywind.fr/methodologie](https://ohmywind.fr/methodologie).
