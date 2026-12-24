# OhMyWind: architecture

## In one sentence

One engine computes facts about a sailing passage, and three doors lead to it: the web app, the mobile apps that load it, and an MCP server for assistants. The engine never says whether a trip is a good idea: comparing and deciding belong to the sailor, helped or not by an assistant.

```
  Browser, Android and iOS apps              MCP client (Claude, ChatGPT, Goose...)
             │ HTTPS, JSON                            │ MCP (streamable HTTP)
             └──────────────┬─────────────────────────┘
                 mcp.ohmywind.fr: Cloudflare Worker (packages/edge-proxy)
                            │
        ┌───────────────────▼──────────────────────────────────┐
        │ One process: packages/hf-space (Docker, uvicorn)     │
        │                                                      │
        │  openwind-api               openwind-mcp-core        │
        │  create_app(...)            build_server(...)        │
        │  REST /api/v1, landing      six read-only tools      │
        │             └──────────┬──────────┘                  │
        │                  openwind-data                       │
        │  weather, tides and currents, polars, timing,        │
        │  difficulty, warnings, route repair                  │
        └───────┬──────────────────┬───────────────────┬───────┘
                │ HTTPS            │ files            │ twice a day
           Open-Meteo      tidal atlases, land    Copernicus Marine
           (no key)        (private dataset)      (current in its parts)
```

The web app is static (Cloudflare Pages). It asks Open-Meteo for the forecast tables itself, from the visitor's browser, and the server for passages and tidal currents.

## The packages, a cloud-agnostic split

| Package | Role | May not import |
|---|---|---|
| `packages/data-adapters` (`openwind-data`) | The engine, plain Python | `mcp`, `openwind_api`, `openwind_mcp_core`, any host's SDK |
| `packages/api` (`openwind-api`) | REST API and landing page (Starlette) | `mcp`, `openwind_mcp_core`, any host's SDK |
| `packages/mcp-core` (`openwind-mcp-core`) | MCP server | `openwind_api`, any host's SDK |
| `packages/hf-space` | Docker image for Hugging Face Spaces: reads the environment, builds both, runs uvicorn | nothing: `huggingface_hub` lives here and only here |
| `packages/web` | Web app: React, TypeScript, Vite | any server dependency |
| `packages/mobile` | Capacitor shell for Android and iOS, loads the site live | |
| `packages/edge-proxy`, `packages/app-link` | Cloudflare Workers: `mcp.ohmywind.fr`, `go.ohmywind.fr` | |

"Host's SDK" means `gradio`, `huggingface_hub` and the like. Ruff enforces the Python rules (`banned-api` in each `pyproject.toml`), and a test of `packages/api` imports the package with `mcp` blocked. This is what keeps the MCP surface freezable without touching the API, and the whole server movable to another host with one entry point of about the size of `packages/hf-space/app.py`.

`create_app()` and `build_server()` receive the same objects, so one process holds one connection pool, one forecast cache and one copy of the atlases. Both serialise a passage through `openwind_data.views`: the same plan read in the app and through an assistant is the same document.

They also compute in the same place, `openwind_data.compute.ComputeGate`: a thread off the event loop, one comparison of departures and one short calculation at a time, so that `/healthz` and the other callers keep being answered. The network stays on the server's loop. Past eight comparisons waiting, or thirty seconds in line, the caller is told to come back (429 `rate_limited` over REST, an error the model can read over MCP); a caller gone or past its deadline stops its calculation at the next departure.

## The tools

| Tool | What it answers | Weather request |
|---|---|---|
| `read_me` | How OhMyWind computes | no |
| `list_boat_archetypes` | The boats it knows, described; the assistant picks, there is no table of commercial models | no |
| `get_marine_forecast` | Wind, sea and current at a place | yes |
| `get_tidal_stream` | Stream, slack water, high and low water at a point | no |
| `check_passage` | Before planning: tide at both harbours, daylight, what to look up and what to ask | no |
| `plan_passage` | The passage, or every departure of a range, each with its facts and a link to ohmywind.fr | yes |

`plan_passage` declares a UI resource, `ui://openwind/plan-passage`. Hosts that support [MCP Apps](https://modelcontextprotocol.io/extensions/client-matrix) show it as a card: a page of our own (`plan_card.html`) that draws the departures, the route and the totals from the tool's answer. It does not embed the site, which some hosts block. The others get the same facts as text, with the link.

The skill `ohmywind-skipper`, served beside the tools, tells an assistant how to prepare a trip with them.

## How a passage is computed

1. Each leg is cut into sub-segments, longer on a long route.
2. On each one, the engine reads the wind and the sea at the hour the boat is there. That hour depends on the speed, which depends on the wind: it starts again until the two agree, and the next sub-segment leaves from the hour found, so the error does not build up. A pinned arrival is computed the same way, backwards.
3. The polar of the boat gives its speed, corrected for tacking, trim and crew, and waves.
4. The current is followed along the route and through time, wherever a tidal atlas answers, and set against the boat's speed as a triangle.
5. Difficulty is the worse of wind and sea, never their average. Warnings leave as a code and its values; the web app writes the sentence in the reader's language.

The formulas, the defaults and the limits are in the [methodology](../packages/web/src/content/methodologie.en.md), what the code alone needs to know in [`methodologie.md`](methodologie.md), and the choice of a source of current in [`courants.md`](courants.md) (both in French). Tides and currents count everywhere, the Mediterranean included, where a regional model gives the general current.

## Conventions

- Knots, nautical miles, metres, hours. Never km/h or m/s in an answer.
- True bearings. TWD is where the wind blows from; TWA is in `[0, 180]`, the same on both tacks. A current's direction is where it carries to.
- Times are ISO 8601 with an offset. A time without one is refused.

## What this is not

- **Not a router.** It moves a route off the land when needed ([`auto_route`](../packages/data-adapters/src/openwind_data/routing/auto_route)), and does not look for the fastest one. No rocks, no depths, no traffic lanes.
- **Not a judge.** No `find_best_window()` and no score that ranks departures: every departure is returned with its facts.
- **Not a chat.** The web app stands on its own and never sends the reader to an assistant.
