# Méthodologie

La méthodologie est écrite une seule fois, pour les lecteurs du site :

- [Méthodologie](https://ohmywind.fr/methodologie) : sources, calcul d'un passage, complexité, conventions, licences. Texte : [`methodologie.md`](../packages/web/src/content/methodologie.md) et [`methodologie.en.md`](../packages/web/src/content/methodologie.en.md) dans `packages/web/src/content/`.
- [Courants de marée](https://ohmywind.fr/methodologie/courants) : sources de courant, priorité, couverture. Texte : [`methodologie-courants.md`](../packages/web/src/content/methodologie-courants.md) et [`methodologie-courants.en.md`](../packages/web/src/content/methodologie-courants.en.md).

Le français fait référence. L'allemand, l'italien et l'espagnol lisent le texte anglais.

Cette page garde ce que seul le code a besoin de savoir. Le choix d'une source de courant est décrit dans [`courants.md`](courants.md).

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
  jusqu'à la fin de la route. `max_sampling_drift_h` donne l'écart restant.
- Le courant d'un sous-segment (10 milles en général, jusqu'à 30 sur une longue
  route) est celui de son milieu géographique : ses variations d'un bout à
  l'autre ne sont pas détaillées. `sog_kn` est la moyenne du sous-segment,
  `current_speed_kn` le courant au milieu du passage.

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
