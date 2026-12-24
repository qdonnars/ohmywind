# OhMyWind ⛵

**When to leave, and which way: OhMyWind works out your sailing passage with the wind, the sea and the currents, without a subscription.**

*Quand partir, et par où : OhMyWind calcule votre trajet à la voile, avec le vent, la mer et les courants, sans abonnement.*

[**Open ohmywind.fr**](https://ohmywind.fr) · [App Store](https://apps.apple.com/app/id6838474525) · [Google Play](https://play.google.com/store/apps/details?id=fr.ohmywind.app) · [Claude](https://claude.ai/directory/ohmywind) · [ChatGPT](https://chatgpt.com/plugins/ohmywind)

![A passage plan in OhMyWind](docs/screenshots/plan.png)

> [!WARNING]
> **An aid to decision, not a navigation instrument.** OhMyWind does not replace the official marine forecast, up-to-date charts or the skipper's judgement. Models are sometimes wrong: you remain responsible for your passage.

## For sailors

Draw your route on the coasts of Europe, choose your boat and your departure. OhMyWind gives:

- **the time under way and at each point**, with your boat's speed in that wind and that sea, tacking included;
- **what to watch**: wind, gusts, sea state, wind against current, a pass at the wrong hour;
- **the other departures**, side by side, to choose yours;
- **tides and tidal currents**, from the best source known at each place, which the app names.

No account, in English, French, German, Italian and Spanish. The app says where every figure comes from and [how it is computed](https://ohmywind.fr/methodologie).

## With your assistant

Ask in your own words: *"Marseille to Porquerolles tomorrow morning on a Sun Odyssey 36, good idea?"* The assistant calls OhMyWind, compares the departures and shows the plan, or a link that opens it.

- **Claude**: [add it from the directory](https://claude.ai/directory/ohmywind), in one click.
- **ChatGPT**: [add it from its page](https://chatgpt.com/plugins/ohmywind), in one click.
- **Any other assistant that speaks MCP** (Vibe, Cursor, Goose, Zed...): add this address, with no key and no login.

  ```
  https://mcp.ohmywind.fr/mcp
  ```

How it works, step by step: [mcp.ohmywind.fr](https://mcp.ohmywind.fr). If your client only runs local servers, `npx -y mcp-remote https://mcp.ohmywind.fr/mcp` makes the bridge.

## For developers

One engine, in plain Python, behind three doors: the web app, the mobile apps that load it, and an MCP server.

| Folder | What it holds |
|---|---|
| [`packages/data-adapters`](packages/data-adapters) | The engine: weather, tides and currents, polars, passage computation, route repair |
| [`packages/api`](packages/api) | The REST API (Starlette) |
| [`packages/mcp-core`](packages/mcp-core) | The MCP server and its tools, tied to no host |
| [`packages/hf-space`](packages/hf-space) | The Docker image of the public server |
| [`packages/web`](packages/web) | The web app (React, TypeScript, Vite) |
| [`packages/mobile`](packages/mobile) | The Android and iOS shell (Capacitor) |

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
make install   # dependencies, and the git hook that signs your commits
make dev       # the web app
make mcp       # the MCP server, for a client on this machine
make check     # lint, tests and build
```

Then read, depending on the subject:

- [Architecture](docs/architecture.md): who does what, and what must not depend on what.
- [Methodology](packages/web/src/content/methodologie.en.md): the calculation, its assumptions and its limits.
- [Currents and tides](docs/courants.md) (in French): which source answers where, what it contains, its licence.
- [Contributing](CONTRIBUTING.md) (in French), [security](SECURITY.md), [changelog](CHANGELOG.en.md).

The tidal atlases are not in this repository: one of their sources may not be redistributed. Without them everything runs, on the global current model.

## Credits

- Wind, sea, global currents: [Weather data by Open-Meteo.com](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
- Tidal currents, modified by OhMyWind:
  - SHOM Atlas C2D, 2005 edition, [Licence Ouverte 2.0](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1). Not to be used for navigation.
  - MARC PREVIMER (Ifremer, SHOM): [Pineau-Guillou (2013)](http://archimer.ifremer.fr/doc/00157/26801/).
  - Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Generated using E.U. Copernicus Marine Service Information: [NWS](https://doi.org/10.48670/moi-00054), [IBI](https://doi.org/10.48670/moi-00027), [MED](https://doi.org/10.48670/mds-00359), [global currents](https://doi.org/10.48670/moi-00016), [waves](https://doi.org/10.48670/moi-00017).
- Map: [OpenFreeMap](https://openfreemap.org/), © [OpenMapTiles](https://openmaptiles.org/), © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. The shoreline of the route repair comes from OpenStreetMap too ([ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)).

The full table is in the [methodology](https://ohmywind.fr/methodologie).

## Licence and name

The code is under [AGPL-3.0-or-later](LICENSE): fork it freely, and publish your source if you serve a modified version. Versions up to commit `f276c3c` remain [under MIT](COPYING.MIT). The name "OhMyWind", its logo and its icons are not covered: a fork takes its own. See [TRADEMARK.md](TRADEMARK.md).
