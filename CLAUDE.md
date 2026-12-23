# OhMyWind : notes de travail

Planificateur de navigation open source (AGPL-3.0-or-later) pour les côtes européennes. Trois portes d'entrée sur un même moteur : l'app web (ohmywind.fr), les apps Android et iOS qui la chargent, et un serveur MCP pour les assistants IA.

Ce fichier donne les règles et dit où chercher. Il ne recopie pas ce que le code ou `docs/` disent déjà : quand un chiffre ou une liste compte, lire la source citée.

## Où est quoi

| Dossier | Rôle |
|---|---|
| `packages/data-adapters` | Le moteur, en Python pur : météo, courants, marées, polaires, calcul de passage, réparation de route |
| `packages/api` | API REST (Starlette) et page d'accueil du serveur. N'importe jamais `mcp` |
| `packages/mcp-core` | Serveur MCP (SDK Python `mcp` 2, `MCPServer`), indépendant de l'hébergeur |
| `packages/hf-space` | Emballage Docker pour Hugging Face Spaces, seul endroit où `huggingface_hub` est permis |
| `packages/web` | React 19, TypeScript, Vite. Cloudflare Pages |
| `packages/mobile` | Coquille Capacitor Android et iOS, charge le site en direct |
| `packages/android`, `packages/android-dev` | Ancienne app Android (TWA) |
| `packages/edge-proxy`, `packages/app-link` | Workers Cloudflare (`mcp.ohmywind.fr`, `go.ohmywind.fr`), déployés à la main par wrangler |
| `scripts` | Construction des atlas et bancs de mesure, hors ligne |

À lire selon le sujet : `docs/architecture.md` (découpage), `packages/web/src/content/methodologie.md` (calculs), `docs/courants.md` (sources de courant : qui répond, contenu, licences), `docs/tidal-world/README.md` (sources étudiées), `docs/releases.md` (versions, stores), `docs/qa/user-journeys.md` (recette), le `README.md` de chaque paquet.

## Branches et déploiement

- Partir de `origin/dev`, ouvrir la PR vers `dev`. `dev` déploie dev.ohmywind.fr et le Space de dev.
- `main` est la production. On n'y arrive que par une PR de promotion `dev` vers `main`, mergée en **merge commit, jamais en squash** : un squash fait diverger les deux branches.
- Ne merger une PR que sur l'accord du mainteneur pour cette PR.
- Commits conventionnels (`feat:`, `fix:`, `refacto:`, `docs:`, `chore:`, `test:`), signés DCO. `make hooks` active la signature.
- Un worktree par chantier : `git worktree add ../open_wind-<sujet> -b <type>/<sujet> origin/dev`. Ne pas en supprimer sans accord. Exception : lecture seule, ou runner de CI.

## Vérifier avant de proposer

- `make check` lance lint, tests et build. La CI ajoute `npm run knip` (dans `packages/web`) et `uv run pyright` (dans `packages/data-adapters` et `packages/api`).
- Un correctif commence par la reproduction du défaut : un test qui échoue ou une capture.
- Une PR qui touche au MCP passe l'évaluation de `packages/mcp-core/evals` contre `dev`, et son tableau va dans la PR. La CI la refait contre la production sur les PR vers `main`.
- **Tout changement visible se regarde à l'écran**, sur le build de production (`npm run build` puis `npm run preview`) : l'ordre des CSS y diffère du serveur de dev. Regarder un téléphone étroit et un ordinateur, en clair et en sombre.
- Une surface ancrée en bas de l'écran se vérifie avec une marge système simulée de 48 px (barre Android à trois boutons).
- Ce qui n'a pas pu être vérifié (vrai téléphone, iOS) se dit dans la PR.
- Une nouveauté ou un correctif visible s'écrit dans `CHANGELOG.md` et `CHANGELOG.en.md`, selon `docs/releases.md`.

## Règles du moteur

- Vent en **nœuds**, jamais en km/h. Caps **vrais**. Nommer la convention d'un angle (TWD, TWA, AWA).
- Modèle `auto` par défaut : AROME d'abord, puis des modèles à plus longue portée (`AUTO_FALLBACK_CHAIN`).
- Le serveur donne des faits. Pas de `find_best_window` ni de classement chiffré des départs : comparer est le travail du lecteur ou de l'assistant.
- Pas de table « modèle commercial vers archétype » : l'assistant choisit d'après `list_boat_archetypes()`.
- Pas de zones d'accélération côtière.
- L'état de la mer est décidé par le serveur (`routing/sea_state.py`). Le web traduit, il ne reclasse jamais une hauteur de vagues.
- Les avertissements partent en code et valeurs (`routing/notices.py`), le web compose la phrase dans la langue du lecteur.
- Courants : servir la valeur la plus proche du réel avec un avertissement, plutôt que rien. La seule erreur dangereuse est le mauvais sens. Sous le quart du courant publié d'une passe, la valeur ne dit plus rien du courant : elle devient « inconnu », et le courant publié la remplace. Les zones documentées comme inconnues le restent.
- `mcp-core`, `api` et `data-adapters` n'importent ni `gradio`, ni `huggingface_hub`, ni aucun SDK d'hébergeur.

## Règles de l'interface

- Cinq langues (`packages/web/src/i18n`), le français fait référence. Un texte ajouté l'est dans les cinq.
- On **vouvoie**. Pas de tiret cadratin dans les textes destinés aux utilisateurs. Pas de jargon technique (« API », nom de composant).
- Un réglage n'affiche sa valeur qu'à un endroit. Un texte d'aide ne recopie jamais un défaut en dur.
- Un contenu à lire est une page avec retour « ← » en haut à gauche, pas une fenêtre modale.
- L'app couvre l'Europe : pas de fonction qui n'a de sens qu'en France.
- L'app est autonome : elle ne propose jamais de discuter avec un assistant.
- L'URL du serveur vient de `src/api/config.ts` (`VITE_API_BASE`), jamais en dur ailleurs.

## Code

- Python : uv, ruff, pytest, async partout. Chaque paquet a son projet et son lockfile.
- TypeScript : ESLint en budget (`npm run lint:budget`), pas de dépendance serveur dans `packages/web`.
- En-tête SPDX sur tout nouveau fichier source, comme ses voisins.
- Aucune clé dans le bundle. Open-Meteo s'utilise sans clé, et son quota est compté par adresse IP : éviter les bancs massifs avant un test en direct.
