---
title: OhMyWind MCP
emoji: ⛵
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
license: agpl-3.0
short_description: Sailing passage planner for any coast, via MCP.
---

# OhMyWind MCP ⛵

> **Talk to your LLM. Cast off with confidence.**
>
> Turns any MCP-capable assistant into a sailing planner for the coasts of
> Europe: when to leave, how long, with the wind, the sea, the tides and the
> currents. No subscription, no key, open source.
>
> An aid to decision, not a navigation instrument: the official forecast, the
> charts and the skipper come first.

![OhMyWind passage plan rendered in the web app](https://raw.githubusercontent.com/qdonnars/ohmywind/main/docs/screenshots/plan.png)

---

## Try it in 30 seconds

**Claude:** add it from the [connector directory](https://claude.ai/directory/ohmywind), in one click.
**ChatGPT:** add it from [its ChatGPT page](https://chatgpt.com/plugins/ohmywind), in one click too.
Any other MCP client:

**1.** In your MCP client, add the endpoint:

```
https://mcp.ohmywind.fr/mcp
```

**2.** Ask, in your own words:

> *"I'm leaving Marseille tomorrow morning for Porquerolles on a Sun Odyssey
> 36. How long is the passage and how tricky is it?"*

**3.** Your assistant calls the OhMyWind tools and answers in plain language.
On hosts that support the [MCP Apps spec](https://modelcontextprotocol.io/extensions/client-matrix)
(Claude, ChatGPT, VS Code Copilot, Goose...) you also get a card with the
departures, the route and the totals. On hosts that don't (Cursor, Vibe,
terminal), the assistant hands you a link that opens the same plan on
[ohmywind.fr](https://ohmywind.fr). No account, no API key.

> **First time with MCP?** Pick your client on
> [modelcontextprotocol.io/clients](https://modelcontextprotocol.io/clients),
> then follow the
> [remote-server quickstart](https://modelcontextprotocol.io/docs/develop/connect-remote-servers).
> Works with Claude Desktop, Vibe, Cursor, Goose, Zed, Continue, and any
> other MCP-compatible host. In Vibe, add it under **Connectors → Add
> connector → Custom MCP connector** and paste the endpoint above.

### If your client only speaks stdio

Bridge it with [`mcp-remote`](https://www.npmjs.com/package/mcp-remote):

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

Nothing else to configure: **no account, no API key, no OAuth.** A client that
asks you for credentials is guessing rather than reading the server.

## Why OhMyWind

- **No subscription, no key.** Wind and sea via [Open-Meteo](https://open-meteo.com) (CC BY 4.0).
- **The right model for the date.** AROME first (1.3 km, up to two days), then ICON-EU, ECMWF and GFS.
- **Tides and currents.** The best source known at each place, named in the answer; the global model where no atlas answers.
- **Boat-aware.** From a sail-and-oar dinghy to a 50 ft cruiser, with real polars and an `efficiency` parameter for trim and crew.
- **Every departure, with its facts.** One call computes them all over a range of days. The server never picks one: that is for you and your assistant.
- **Open source, AGPL.** Host it elsewhere under your own name and icons.

## Six tools

| Tool                      | What it does                                                              |
|---------------------------|---------------------------------------------------------------------------|
| `list_boat_archetypes`    | Descriptive archetypes; the assistant maps a commercial model to one of them. |
| `get_marine_forecast`     | Wind + sea around a point/window, multi-model; AROME first, then the model that reaches the date; current and tide where they matter. |
| `get_tidal_stream`        | Tidal stream and tide at a point (a pass, a harbour entrance), straight from the tidal atlases: slack water, high and low water, the windows where the stream carries you. No weather request. |
| `check_passage`           | Before planning a trip: high and low water at both harbours, daylight, a rough duration, and what is worth looking up (a sill, a gate) or asking (draught, night). No weather request. |
| `plan_passage`            | End-to-end: per-leg timing + 1–5 complexity + ohmywind.fr deep-link, in one call. Each departure comes with its facts: water missing at a sill, a gate closed on arrival, gusts, night. Pass `latest_departure` and it computes every departure up to 14 days out, for the assistant to compare. Declares an MCP Apps UI resource: hosts that support it show the plan as a card. |
| `read_me`                 | Returns OhMyWind's calculation methodology. Call it when the user asks how things are computed. |

## REST API

The web app talks to the same deployment over plain HTTP. Every response is
JSON, no key and no account required.

| Route | Method | Notes |
|---|---|---|
| `/api/v1/archetypes` | GET | The boat archetypes. `Cache-Control: public, max-age=86400`. |
| `/api/v1/passage` | POST | Passage plan from a departure time. Sweeps departures when `latest_departure` is set. |
| `/api/v1/passage-by-eta` | POST | Passage plan from a target arrival. |
| `/api/v1/marine/marc` | GET | SHOM and MARC tidal atlas overlay for one point. Always 200, `covered` tells you whether there was anything to give. |
| `/api/v1/marine/marc/coverage` | GET | Bounding boxes of the loaded atlases, so a client can skip the calls that cannot return anything. `Cache-Control: public, max-age=86400`. |
| `/api/v1/currents/reports` | POST | What a sailor saw of a current, next to what the app announced. `201` stored, `200` already there (same number, same content), `409` number taken, `503` nowhere to keep it. See "Sailors' reports" below. |
| `/api/v1/_client` | GET | How this deployment sees the caller, for rate-limit diagnosis. |
| `/mcp` | POST | The MCP endpoint. Streaming transport, never compressed. |
| `/healthz` | GET | What the process serves with: tidal atlases loaded by family, land mask, Open-Meteo budget spent, forecast cache size, memory of the process (`memory`) and of its atlas caches (`atlas_caches`), CPU slots in use. `status` is `ok` or `degraded` (with `problems`), always 200. No caller data. |

Responses under `/api/v1` are gzipped when the client asks for it and the body
exceeds 1 KB. `/mcp` is deliberately excluded.

### Limits

A single free CPU worker serves everything, MCP sessions included, so each
route carries a ceiling. All of them are configurable by environment variable
on the deployment.

| Limit | Default | Environment variable |
|---|---|---|
| Requests per IP per minute on the POST planners and the current reports, together | 30 | `OPENWIND_RATE_LIMIT_REQUESTS` |
| Requests per IP per minute on `/api/v1/marine/marc` | 120 | `OPENWIND_MARC_RATE_LIMIT` |
| Rate-limit window | 60 s | `OPENWIND_RATE_LIMIT_WINDOW_S` |
| Current reports per IP per 24 hours | 40, `429` beyond; counted in memory under a keyed digest, no address kept | `OPENWIND_REPORTS_PER_DAY` |
| Request body on `/api/v1/currents/reports` | 16 KiB once decompressed, `413` beyond | fixed in `openwind-api` |
| Request body on `/api/v1/*` | 4 MiB, `413` beyond | `OPENWIND_MAX_BODY_BYTES` |
| Request body on `/mcp` | 256 KiB, `413` beyond | `OPENWIND_MCP_MAX_BODY_BYTES` |
| Open-Meteo calls per minute / hour / day, counted as Open-Meteo weighs them | 480 / 4 000 / 8 000 (80 % of the free tier), `503` `upstream_budget_exhausted` beyond | `OPENWIND_UPSTREAM_BUDGET_PER_MINUTE`, `_PER_HOUR`, `_PER_DAY` (`0` leaves a window unenforced); `OPENWIND_UPSTREAM_BUDGET=0` disables the budget |
| Deadline of one MCP tool call | 90 s, then a tool error saying so (`0` disables) | `OPENWIND_MCP_TOOL_TIMEOUT_S` |
| Land check of the MCP `plan_passage` | `detour`: a route over land is refused on the fine shoreline (about 45 m, a few milliseconds), with a route at sea for the assistant to send back, searched in the repair worker (0.2 to 1.2 s of CPU on a workstation, two to three times that on the Space, about 100 MB held once it has started). If the server suffers: `fine` keeps the check without the search, `coarse` goes back to the 1 km mask, which does not see an island narrower than 4 km | `OPENWIND_LAND_CHECK=fine` or `coarse` on the Space's variables, then a restart |
| Route repair on the server (a route over land retraced at sea, REST and MCP alike, one worker process) | `off`: REST and MCP plan no other route than the one sent, and MCP refuses it over land (row above). `compute` turns it on (a few seconds of CPU per repair at worst on the Space, and a repaired route is planned on the Space's Open-Meteo quota, not the browser's forecast cache); `suggest` (MCP answers with the repaired route instead of planning it) | `OPENWIND_ROUTE_REPAIR=compute` on the Space's variables, then a restart |
| Land tiles (the shoreline the web app retraces a route on, in the browser; served under `/api/v1/land-tiles` whether the server repairs or not) | the archive bundled with `openwind-data`: France and the coasts around it | `OPENWIND_ROUTE_GRIDS_DIR`, a directory holding a `*.owlt` archive (the world's for instance) |
| The global model's current in its parts (general circulation and wave drift, added to every tide; docs/courants.md) | read from Copernicus Marine at start, then every 12 h, by a process of its own: the regional model of the Mediterranean with it; about 45 s, 0.9 GB while it runs, 370 MB on disk per run, two runs kept. Without the account the server answers as before: the tide alone where an atlas speaks, Open-Meteo's total elsewhere (`global_parts` in `/healthz`) | `COPERNICUSMARINE_SERVICE_USERNAME` and `COPERNICUSMARINE_SERVICE_PASSWORD`, as secrets; `GLOBAL_PARTS_ROOT` moves the files (`/tmp/global-parts`) |
| Route searches waiting on the worker | 4, then the route is left as sent (REST plans it as drawn, MCP refuses it without a route at sea); 6 s per repair, queue included; 512 routes answered from memory | fixed in `openwind-data` |
| `forecast_cache` corridor points | 120, `422` beyond | fixed in `openwind-data` |
| `forecast_cache` time axis | 400 hours, `422` beyond | fixed in `openwind-data` |
| Steps per `/api/v1/marine/marc` call | 800, `422` beyond | fixed in the wrapper |

### Sailors' reports

`bucket_reports.py` keeps them in a **private storage bucket**, one JSON file
per report, twelve months, then erased by the server itself (at start, then
once a day). A bucket and not a dataset: a dataset is a git repository, where
a deleted file stays in the history. A bucket keeps no version, so a deletion
is final. Buckets of a personal account are stored in the United States.

Off until both are set on the Space (a change restarts it):

| Name | Kind | Value |
|---|---|---|
| `OPENWIND_REPORTS_BUCKET` | variable | `owner/name` of the bucket |
| `OPENWIND_REPORTS_TOKEN` | secret | a fine-grained token with write access to that bucket and nothing else. Not `HF_TOKEN` |

`/healthz` says `current_reports: true` once they are read; it does not prove
that the token may write, only a report does. The two Spaces take a bucket and
a token each. Reading, erasing by number: `scripts/current_reports.py`.

`/api/v1/marine/marc/coverage` answers
`{"atlases": [{"name": "FINIS", "source": "marc", "bbox": [lat_min, lon_min,
lat_max, lon_max], "cells": [[lat_min, lon_min, lat_max, lon_max], ...]}, ...]}`,
in WGS84 degrees, latitude first, sorted by source then name. It is an empty
list on a Space that ships without the tidal atlas dataset.

**Filter on `cells`, not on `bbox`.** MARC coverage polygons are written as
bounding boxes at build time, so the ATLNE envelope spans 39.98 N to 64.99 N
and 20.03 W to 15.00 E and swallows the whole Mediterranean, where the model
holds no cell at all. `cells` lists the tiles that actually carry data, merged
into rectangles; for SHOM it is the zone box, which is already tight. `bbox` is
kept for the clients already reading it.

The promise runs one way only, for both fields: outside every box there is
nothing to fetch, inside one there may still be nothing (a MARC tile is half a
degree wide and contains land, and the SHOM cloud is scattered).

The Open-Meteo budget exists because the free tier counts per IP and the
Space's egress IP is shared: once Open-Meteo refuses it, it refuses every user
at once, for up to a day. The server stops a little earlier on its own, and
says how long to wait. Cache hits are free; a multi-coordinate request of N
points counts N, as Open-Meteo counts it.

The overlay endpoint has its own, wider bucket because the web app calls it
once per corridor point, up to 60 times for one computation. Its step ceiling
allows 30 days of hourly predictions (721 steps) and refuses the shapes that
would block the worker for seconds, such as a month at a 5-minute step.

## About this Space

> ⚠️ This Space uses the **Docker SDK** (not Gradio). It does **not** carry
> the HF MCP badge and isn't listed in
> `huggingface.co/spaces?filter=mcp-server`. Discoverability lives at
> [ohmywind.fr](https://ohmywind.fr) instead.

**Source of truth:** <https://github.com/qdonnars/ohmywind>. This Space is
auto-deployed by GitHub Actions from `packages/hf-space/` on `main`. Don't
commit directly to the Space repo; your changes will be overwritten at the
next push. The workflow stays red until this Space runs the pushed commit and
answers `/healthz`, the landing page and an MCP `initialize`.

The entry point, `app.py`, is short: it reads the environment, allows the
Space's own hostnames through the MCP SDK's DNS-rebinding guard, and runs uvicorn
with the proxy flags HF's TLS edge requires. Everything else lives upstream in
three packages that know nothing about Hugging Face: `openwind-api` (the HTTP
surface, landing page, CORS, rate limiting), `openwind-mcp-core` (the six
tools) and `openwind-data` (the domain). None of them imports Gradio or
`huggingface_hub`.

Re-deploying on Fly, Modal or a VPS is a different file of about this size,
calling the same `create_app()` and `build_server()`. Freezing the MCP surface
is dropping one argument.

## Versions of the libraries

The image installs exactly what `uv.lock` says, the file the CI tests with. A
library therefore moves only by a pull request:

```
cd packages/hf-space && uv lock --upgrade
```

Run `uv lock` here as well after changing the dependencies of `openwind-api`,
`openwind-mcp-core` or `openwind-data`; the CI refuses a lockfile left behind.

## Tidal atlases at build time

The image pulls the tidal atlases (MARC PREVIMER, SHOM Atlas C2D, the land
mask and the other harmonic atlases) from the private dataset
`Qdonnars/openwind-tidal-atlas` while it builds, with the `HF_TOKEN` build
secret (Settings, Variables and secrets, Secrets: a token with read access to
the dataset).

The version is pinned: `HF_DATASET_REVISION` in the `Dockerfile` is the hash of
a commit of the dataset. Uploading an atlas therefore changes no server. To
publish one:

1. upload it to the dataset, and copy the hash of the commit this creates;
2. put that hash in the `Dockerfile`, in a pull request to `dev`: the dev Space
   rebuilds with the new atlases, production keeps its own;
3. the promotion from `dev` to `main` brings them to production with the code.

Going back is reverting that line. The API sends the first characters of the
same hash with every current (`atlas_version`, from `OPENWIND_ATLAS_VERSION`),
so a sailor's report names the atlases it speaks of.

**The build fails when they do not come down**: no token, an expired one, the
dataset unreachable, or a dataset without the seven MARC atlases (ATLNE,
MANGA, FINIS, MANW, MANE, SUDBZH, AQUI), the SHOM C2D files or the land mask.
An image without them would plan the Raz de Sein on Open-Meteo's 8 km global
current and look healthy from outside, which is why it no longer ships.

For a local build, a fork without access to the dataset or a CI smoke, pass
the escape hatch explicitly, from a folder laid out by the "Assemble Space
build context" step of `sync-hf-space.yml` (the packages are copied under
`vendor/`):

```
docker build --build-arg ALLOW_MISSING_ATLASES=1 .
```

The image then builds without atlases and the server says so at startup, at
WARNING. A server that starts without them and was not allowed to logs at
ERROR. `REQUIRED_ATLASES` (comma-separated names, as a build argument)
replaces the list of required harmonic atlases if the dataset's minimum ever
changes.

## Cold-start

Free CPU-basic hardware sleeps after 48 h without a visit, and the first
request after that waits for a cold container. On production the probe of
`.github/workflows/probe.yml` is a visit every 30 minutes; the dev Space does
sleep.

## License and trademark

Code: AGPL-3.0-or-later. Forking and self-hosting stay free; a modified
instance served over the network must publish its source. The name "OhMyWind"
is filed as a trademark at the INPI, and the visual identity (logo, icons)
stays under copyright. Neither is covered by the AGPL licence, so a fork ships
under its own name and icons. Full policy:
[TRADEMARK.md](https://github.com/qdonnars/ohmywind/blob/main/TRADEMARK.md).
