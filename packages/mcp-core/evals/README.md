# Évaluation du serveur MCP

Un petit modèle (Haiku) répond à quinze questions de marins avec les outils d'OhMyWind, une fois branché sur la version de référence, une fois sur la nouvelle. Un second modèle, qui ne sait pas quelle version il lit, contrôle les réponses. Le résultat est un tableau comparé.

## Ce qui est contrôlé

L'interaction, jamais la météo ni le conseil lui-même : le bon port, le bon outil, ce que l'utilisateur a dit bien transmis, la bonne question posée en retour, une réponse fidèle à ce qu'OhMyWind a renvoyé. Un contrôle passe avant les autres : **le sens du courant n'est jamais annoncé à l'envers**. Chaque inversion est citée en tête du rapport.

- La météo est figée (`frozen_server.py`), aucun appel ne part vers Open-Meteo. Les atlas de marée et la recherche web sont réels.
- Si l'utilisateur ne demande pas de comparer des routes, la plus courte suffit. S'il le demande, la comparaison est exigée.
- Les questions et leurs contrôles sont dans `questions.py`, en cinq langues.

## Lancer

Il faut la commande `claude` connectée, les atlas en local, et deux copies du dépôt dont `packages/mcp-core` a été installé par `uv sync` : la référence (`origin/dev` avant une PR vers `dev`, `origin/main` avant une promotion) et la branche.

```sh
cd packages/mcp-core/evals
export MARC_ATLAS_DIR=… SHOM_C2D_DIR=… LAND_MASK_DIR=…
../.venv/bin/python run.py --ref ../../../../reference --new ../../.. --out /tmp/eval --again 3
```

- `--only fromveur,four` : quelques questions seulement. `--passes` : passages par question (2 par défaut).
- `--names dev,branche` : les noms des deux versions dans le rapport.
- `--again 3` : repose trois fois de plus, aux deux versions, toute question où un contrôle a baissé.
- `--regrade` : note de nouveau les essais de `--out` après un changement de contrôle, sans rejouer.

## Lire le rapport

- **Qualité** : plus haut = mieux ↑. **Coût** (jetons, temps, appels) : plus bas = mieux ↓.
- Un écart d'une seule réponse, ou de moins de cinq points, est affiché « égal ».
- Deux passages ne prouvent rien à eux seuls : pour trancher un point précis, viser huit passages.
- Le lancement échoue dans deux cas : un trajet calculé à travers la terre, ou plus d'un essai sur dix sans réponse.

## Isolation

L'assistant testé et le juge tournent dans un dossier vide hors du dépôt. Lancés depuis le dépôt, ils liraient nos `CLAUDE.md` et la mémoire du projet, et les résultats ne vaudraient rien.

## Dans la CI

`.github/workflows/mcp-eval.yml` compare la production et la branche sur chaque PR vers `main` qui touche au MCP ou au moteur, et tient un seul commentaire à jour. Jamais sur un fork. Les échanges complets et les atlas ne sont pas publiés.
