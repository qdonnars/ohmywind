# Le contrat entre le moteur et le MCP

Session 1 : le moteur et l'app. Session 2 : le MCP. Ce fichier est identique dans les deux dossiers, et n'existe qu'une fois dans le dépôt : `docs/design/CONTRAT-moteur-mcp.md`.

Il dit ce que le moteur fournit et que le MCP utilise. Les noms sont des propositions : celui qui en change un met ce fichier à jour dans la même PR.

## Fonctions fournies par `data-adapters`

- `openwind_data.currents.tide_curve` : `tide_curve(adapter, lat, lon, start, end)` rend une `TideCurve` ou un `TideUnknown(reason)`, avec `reason` parmi `no_atlas`, `unknown_zone`, `no_healthy_cell` ; `tide_ends` et `tide_fields` pour les deux extrémités d'une route.
- `openwind_data.sun` : `sun_times(lat, lon, day, tz)`, `night_departure(lat, lon, t)`, `night_arrival(lat, lon, t)`, avec 35 minutes de marge.
- `notices.py` : code `strong_gust` à partir de 34 kn, et la rafale dans l'avis de vent.

| Besoin | Rend | Tâche |
|---|---|---|
| Hauteur d'eau à un point, sur une période | Soit une courbe (hauteur, sens, pleines et basses mers, zéro des cartes), soit « inconnue » avec la raison. Jamais une valeur absente sans explication | 1 |
| Lever et coucher du soleil | Deux heures locales, pour un point et un jour | 4 |
| Alerte de rafales | Un avis avec un code, comme les avis de vent et de mer existants (`notices.py`) | 4 |

Règles communes :

- **« Inconnue » ne vaut jamais « il manque de l'eau ».** Elle peut faire poser une question.
- Pas de profondeur approximative : les valeurs EMODnet, mesurées le 22 décembre 2026, sont fausses de plusieurs mètres au fond des ports, parfois dans le mauvais sens (au bassin d'Ars, 0,2 à 2,2 m d'eau là où le radier découvre de 2,5 m).
- La hauteur d'eau est juste à environ 30 cm près, une fois la tâche 1 faite. Le MCP écrit « juste » en dessous de cet écart.
- Comparer la hauteur d'eau au seuil et au tirant d'eau est le travail du MCP. Le moteur ne connaît ni les ports ni le tirant d'eau.

## Le lien du MCP vers l'app

Le MCP l'écrit (`mcp-core/.../render.py` et la carte), l'app le lit (`web/src/plan/parseUrl.ts`). Même adresse qu'aujourd'hui, paramètres ajoutés à la fin.

```
Plusieurs départs :
/plan?wpts=48.641,-2.028;48.838,-1.603&departure=2026-12-23T10:00:00+01:00&archetype=cruiser_30ft
     &compare=slots&from=2026-12-23T07:00:00+01:00&to=2026-12-23T18:00:00+01:00&step=1

Deux routes :
/plan?wpts=<route choisie>&departure=<heure choisie>&archetype=cruiser_30ft
     &compare=tracks&alt=<autre route>&names=Par le nord|Par le sud

Une route, une heure : rien à ajouter.
```

(Les valeurs sont encodées dans l'adresse réelle.)

- `wpts` et `departure` désignent toujours **ce qui est choisi**. Une app qui ne connaît pas `compare` ouvre donc le bon plan.
- `alt` se répète, deux fois au plus. `names` suit l'ordre `wpts`, puis `alt`.
- `draught=1.4` et `night=0` sont facultatifs. **La règle du port n'est pas dans le lien.**
- Une valeur illisible est ignorée, le plan s'ouvre quand même.
- Les trois exemples deviennent un test de chaque côté, avec les mêmes adresses.

## Ordre de publication

1. Hauteur d'eau (session 1, tâche 1), dès que possible.
2. L'app sait lire les liens de comparaison (session 1, tâche 6), **puis** le MCP les écrit (session 2, tâche 2).
3. Rafales et nuit (session 1, tâche 4), puis leur affichage (session 2, tâche 4).
4. `check_passage`, puis les faits de chaque départ, sans tri ni sélection : choisir est le travail de l'assistant (session 2, tâches 5 et 6).
