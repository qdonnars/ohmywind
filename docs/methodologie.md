# Méthodologie

La méthodologie est écrite une seule fois, pour les lecteurs du site :

- [Méthodologie](https://ohmywind.fr/methodologie) : sources, calcul d'un passage, complexité, conventions, licences. Texte : [`methodologie.md`](../packages/web/src/content/methodologie.md) et [`methodologie.en.md`](../packages/web/src/content/methodologie.en.md) dans `packages/web/src/content/`.
- [Courants de marée](https://ohmywind.fr/methodologie/courants) : sources de courant, priorité, couverture. Texte : [`methodologie-courants.md`](../packages/web/src/content/methodologie-courants.md) et [`methodologie-courants.en.md`](../packages/web/src/content/methodologie-courants.en.md).

Le français fait référence. L'allemand, l'italien et l'espagnol lisent le texte anglais.

Cette page garde ce que seul le code a besoin de savoir. Le choix d'une source de courant est décrit dans [`courants.md`](courants.md).

## Choix d'une source de courant

Le cadre est le même partout et se lit sur la page Courants de marée : droit,
nature de l'eau, preuve, notes, origine de la valeur, ajustements permis. Une
source nouvelle, ou une mesure nouvelle, repasse par ces questions dans l'ordre.
Ce que chacune touche dans le dépôt :

| Règle | Où elle s'écrit |
|---|---|
| Droit : licence lue chez le producteur, datée | [`sources.geojson`](tidal-world/map/sources.geojson) et `licence.read_at` dans les métadonnées de l'atlas |
| Nature de l'eau | rang et maille de l'atlas, `WEAK_TIDE_KT` et `OCEAN_WEAK_TIDE_KT` (`currents/serving_policy.py`) |
| Preuve par la mesure, et notes | `scripts/score_currents.py`, [`evaluation.md`](tidal-world/evaluation.md) |
| Preuve par le courant publié | [`gazetteer.geojson`](tidal-world/map/gazetteer.geojson), [`zones-inconnues.md`](tidal-world/zones-inconnues.md) |
| Durée, dates et composantes d'une analyse | `analysis` dans les métadonnées de l'atlas (`inferred_u` et `inferred_v` : les composantes déduites) |

La vitesse ou la direction d'une marée n'est jamais corrigée pour rejoindre un
courant publié : son poids dans la somme est toujours 1. La liste des ajustements permis, sur la page, est fermée : en ajouter
un, c'est modifier la page. Un atlas demande au moins 30 jours de série ; aucun
script ne le vérifie.

## Courant et heure de passage

Le moteur lit le vent, la mer et le courant de chaque sous-segment aux heures où
le bateau le parcourt (`routing/passage/engine.py`, `_sail_segment`). L'extrémité
déjà connue est exacte, départ ou arrivée fixé, et rien ne s'accumule d'un
sous-segment au suivant.

- Le **courant** est suivi par pas d'une heure tout au long du sous-segment,
  interpolé en vecteur entre deux heures de prévision. Une seule valeur ne
  suffit pas : un bateau lent met une demi-marée à faire dix milles.
- Le **vent** et les **vagues** sont ceux de l'heure la plus proche du milieu du
  passage.
- Aucune requête de plus : la prévision en mémoire couvre au moins sept jours
  par point, et les atlas de marée sont locaux.
- Au-delà de la portée du modèle de vent, ses dernières heures sont conservées
  jusqu'à la fin de la route. `max_sampling_drift_h` donne l'écart restant, et
  au-delà de deux heures (`STALE_WIND_LIMIT`) un avertissement dit sur combien de
  milles la durée et la difficulté sont approximatives.
- Là où un atlas de marée répond, le courant est aussi suivi **le long de la
  route**, tous les 0,5 mille (`STREAM_SPACING_NM`, espacé au-delà de
  `MAX_STREAM_STATIONS` lectures par route) : un sous-segment fait 10 milles en
  général, un raz un seul (`currents/atlas_streams.py`). Même cascade et mêmes
  valeurs horaires qu'au milieu du sous-segment, sans requête. La météo envoyée
  par l'application passe par la même lecture.
- Le courant général et la dérive des vagues s'ajoutent à la marée aux mêmes
  stations (`currents/surface.py`). Hors de tout atlas, la marée du modèle global
  prend sa place. Sans ces parts (au-delà de neuf jours, hors d'Europe), le
  courant reste le total du modèle global au milieu du sous-segment.
- `sog_kn` est la moyenne du sous-segment, `current_speed_kn` le courant au
  milieu du passage, `current_max_kn` le plus fort rencontré, avec
  `current_max_direction_to_deg`. Le drapeau « vent contre courant » est cherché
  sur toutes les lectures.
- Une passe que la source ne voit pas rend le courant du sous-segment inconnu
  dans le rapport ; la durée tient compte du courant du reste du sous-segment.
  De même à moins de 1 km d'une passe où la source donne moins du quart du
  courant publié : l'avis donne alors ce courant.

## Triangle des courants

`routing/passage/physics.py`, `_apply_current`. Le bateau reste sur la route
tracée : il corrige son cap pour annuler la part du courant en travers.

```
travers = courant · sin(angle)      axe = courant · cos(angle)
SOG = racine(vitesse² − travers²) + axe      (plancher : 0,5 nœud)
```

La vitesse est celle **dans l'eau** :

- hors louvoyage, polaire × efficacité (× mer) ;
- au louvoyage, la polaire à l'angle de VMG optimal, plus élevée que la
  progression vers la destination. Le travers s'annule en allongeant un bord,
  sans perte jusqu'à ce que les bords n'y suffisent plus : la progression est
  le plus petit de la VMG et de `racine(vitesse² − travers²)` ;
- au moteur, la vitesse moteur.

Quand le courant dépasse la vitesse du bateau (en travers, ou de face sans
qu'il puisse l'étaler), la route ne peut pas être tenue. La SOG garde la part
dans l'axe, avec le plancher, et l'avis `currents.overpowered` donne le courant,
la vitesse et la distance des sous-segments concernés.

**Durée prudente quand le courant s'inverse en route.** Le moteur compense le
travers à chaque instant, dans un sens puis dans l'autre. Sur une traversée d'une
marée ou plus (Manche), un équipage peut se laisser dériver et laisser les deux
sens se compenser : il arrive plus tôt, à l'écart de la route tracée. Le moteur
ne calcule pas ce cap constant.

## Lever, coucher et nuit

Lever et coucher du soleil sont ceux des almanachs : bord supérieur du disque
sur l'horizon de la mer, réfraction standard comprise (centre du soleil à
0,833° sous l'horizon). Calculés par `openwind_data/sun.py`, sans donnée
externe, à la minute près des heures de l'US Naval Observatory.

Un départ ou une arrivée est **de nuit** plus de 35 minutes avant le lever ou
plus de 35 minutes après le coucher. Sous le soleil de minuit il n'y a pas de
nuit ; pendant la nuit polaire il n'y a que de la nuit, midi compris.
