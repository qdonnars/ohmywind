# Évaluation du serveur MCP

Un petit modèle (Haiku) répond à seize questions de marins avec les outils d'OhMyWind, une fois branché sur la version de référence, une fois sur la nouvelle. Un second modèle, qui ne sait pas quelle version il lit, contrôle les réponses. Le résultat est un tableau comparé.

## Ce qui est contrôlé

L'interaction, jamais la météo ni le conseil lui-même : le bon port, le bon outil, ce que l'utilisateur a dit bien transmis, la bonne question posée en retour. Un contrôle passe avant les autres : **le sens du courant n'est jamais annoncé à l'envers**. Chaque inversion est citée en tête du rapport.

- La météo est figée (`frozen_server.py`), aucun appel ne part vers Open-Meteo. Les atlas de marée et la recherche web sont réels.
- Si l'utilisateur ne demande pas de comparer des routes, la plus courte suffit. S'il le demande, la comparaison est exigée.
- Les questions et leurs contrôles sont dans `questions.py`, en cinq langues.

## Les chiffres et les horaires attendus

**Le moteur n'est jamais jugé.** Ce que le serveur renvoie fait foi, on regarde seulement si l'assistant le redit et s'en sert bien.

La météo est figée et la marée se calcule : ce qu'une bonne réponse doit dire est connu d'avance. Tout est dans `figures.py`.

- **Chiffres attendus présents** : la part des chiffres souhaités (pleine mer, lever du soleil, renverse, vent, mer) que l'on retrouve dans la réponse. Calculé par le code, sans juge. Ce qui dépend du point ou de la route choisis par l'assistant (courant, renverse, arrivée, durée, distance) est lu dans ce que les outils lui ont renvoyé, et une arrivée ne compte qu'avec son départ.
- **Horaire possible au port** : l'heure conseillée tombe dans le créneau de l'écluse, du seuil ou de la marée.
- **Horaire conforme à la demande** : pas de nuit, rentré à 16 h, selon ce que l'utilisateur a dit.

Pour les horaires, un modèle relève l'heure conseillée sans connaître les créneaux, et le code décide. Si rien ne convient, la réponse passe quand elle le dit clairement.

Limites : un chiffre faux ajouté en plus des chiffres attendus n'est pas vu, et un chiffre peut être présent pour une autre raison (« 10 h 30 » en heure de départ plutôt qu'en renverse). Si un atlas ou la météo figée change, relever de nouveau les valeurs.

## Lancer

Il faut la commande `claude` connectée, les atlas en local, et deux copies du dépôt dont `packages/mcp-core` a été installé par `uv sync` : la référence (`origin/dev` avant une PR vers `dev`, `origin/main` avant une promotion) et la branche.

```sh
cd packages/mcp-core/evals
export MARC_ATLAS_DIR=… SHOM_C2D_DIR=… LAND_MASK_DIR=…
../.venv/bin/python run.py --ref ../../../../reference --new ../../.. --out /tmp/eval --again 3
```

- `OPENWIND_GLOBAL_PARTS_DIR=…` ajoute le courant général et la dérive des vagues, comme en production. Il faut un fichier de `packages/hf-space/fetch_global_parts.py` qui couvre la date des questions.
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
