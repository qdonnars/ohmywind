# OhMyWind : Méthodologie

> **Note** : ce document est destiné à être affiché aux utilisateurs (extrait
> dans le tool MCP `read_me`, footer du frontend web, README repo). Il est
> volontairement non technique. Pour les détails d'implémentation, voir les
> docs spécifiques dans ce répertoire.

## Sources de données

### Vent (multi-modèle)

Les prévisions vent proviennent d'**Open-Meteo Forecast API** (keyless, données sous CC BY 4.0) avec une cascade de modèles à horizon croissant :

- **AROME** (Météo-France, 1.3 km) : modèle haute résolution sur l'Atlantique
  français + Méditerranée, ~48 h. Capture les thermiques et les vents locaux.
- **ICON-EU** (DWD, 7 km) : Europe, ~5 jours.
- **ECMWF IFS** (Centre européen, 25 km) : global, ~10 jours.
- **GFS** (NOAA, 25 km) : global, ~16 jours, fallback.

Convention : vitesses en nœuds, directions en TWD ("from", convention météo).

### État de mer (vagues, courants totaux, niveaux)

**Open-Meteo Marine API** (basé sur Mercator SMOC, 8 km global, keyless) :

- Hauteur, période et direction des vagues (totales, vagues de vent, houle).
- Vitesse et direction des courants (somme tides + circulation océanique +
  dérive Stokes).
- Niveau de la mer relatif au MSL.

Couverture : monde entier, suffisant pour l'open-water et la Méditerranée.

### Marées et courants haute précision (Atlantique français, V2)

**Atlas harmoniques MARC** (PREVIMER, Ifremer + SHOM, version V0/V1 Février
2013), résolution 250 m sur les passes critiques (Finistère, Manche Ouest /
Est, Sud Bretagne, Aquitaine), 700 m en Manche / Golfe de Gascogne, 2 km en
Atlantique Nord-Est :

- Composantes harmoniques (38 constituants) pour la hauteur (XE) et le
  courant (U, V).
- Inclus le résiduel moyen non-tidal (Z0) sur les courants.
- Phase G en convention Greenwich standard (formule SHOM
  `h(t) = Z0 + Σ Hᵢ cos(σᵢt + V0ᵢ(t) + uᵢ - gᵢ)`), reconstruction par
  prédicteur Schureman/Cartwright 1985.
- Validation end-to-end vs marégraphe REFMAR Brest 2008 :
  RMSE 14 cm, r² 0.99 sur 8000+ observations horaires.

→ **Citation obligatoire** : Pineau-Guillou Lucia (2013). PREVIMER :
Validation des atlas de composantes harmoniques de hauteurs et courants de
marée. Rapport Ifremer, 89 p.
[archimer.ifremer.fr/doc/00157/26801/](http://archimer.ifremer.fr/doc/00157/26801/)

### Cascade de routing courants

À chaque waypoint, OhMyWind utilise la donnée la plus précise disponible :

```
si point ∈ emprise MARC valide  →  MARC (résolution la plus fine si overlap)
sinon                            →  Open-Meteo SMOC
```

Conséquence : couverture précise sur les passes côtières françaises (Raz de
Sein, Goulet de Brest, Raz Blanchard, etc.), fallback global ailleurs.
Sémantique : MARC ne capture que la composante tidale + résiduel moyen
2008-2009, pas la variabilité météo court-terme. Pour Brest et passes
similaires (>90 % de signal tidal), la précision MARC dépasse SMOC.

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

### Triangle des courants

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

## Conventions

### Directions

Mixte par phénomène (standard métier, pas normalisé) :

- **Vent et houle** : "from" (TWD/TWA standard météo).
- **Courant** : "to" (standard océanographique / nautique).

Le serveur normalise explicitement quand il compare vent et courant
(détection vent contre courant pour le score de complexité).

### Lever, coucher et nuit

Lever et coucher du soleil sont ceux des almanachs : bord supérieur du disque
sur l'horizon de la mer, réfraction standard comprise (centre du soleil à
0,833° sous l'horizon). Calculés par `openwind_data/sun.py`, sans donnée
externe, à la minute près des heures de l'US Naval Observatory.

Un départ ou une arrivée est **de nuit** plus de 35 minutes avant le lever ou
plus de 35 minutes après le coucher. Sous le soleil de minuit il n'y a pas de
nuit ; pendant la nuit polaire il n'y a que de la nuit, midi compris.

### Référentiel hauteur

- **Open-Meteo** publie le niveau relatif au MSL (Mean Sea Level), valeurs
  signées.
- **MARC PREVIMER** ne publie pas de constante Z0-XE (analyse harmonique
  faite sur l'anomalie de niveau, moyenne pré-soustraite).
- Pour l'affichage en convention française : le constructeur calcule le
  **minimum de la prédiction sur 19 ans** par cellule (`z0_hydro_m`), dans les
  zones MARC. Hors zones MARC, on garde l'affichage MSL.
- Ce minimum n'est pas le zéro des cartes du Shom : il est trop haut de 19 cm en
  médiane (valeur absolue), donc on annonçait trop peu d'eau. Il est recalé sur
  les « Références altimétriques maritimes » du Shom
  (`currents/port_levels.csv`, 182 ports, construit par
  `scripts/build_port_levels.py`), interpolées entre les ports à moins de
  30 km. Chaque port prédit par les autres seuls : 8 cm en médiane, 24 cm au
  90e centile.
- Une cellule qui découvre a une marée coupée : ses hauteurs sont des écarts
  autour d'une moyenne que la coupure relève. La hauteur (jamais le courant)
  est lue dans la cellule entière la plus proche : signes et seuils dans
  `currents/serving_policy.py` (`HEIGHT_*`). S'il n'y en a aucune à moins de
  5 km, ou si le marnage publié du port la contredit de plus de 20 %, la hauteur
  est inconnue, avec la raison (`currents/tide_curve.py`).
- Reste sous-estimé de 13 à 19 % en amplitude : bassin d'Arcachon, Gironde,
  Fromentine, Vannes. Non corrigé.

### Coefficient de marée

Calculé à partir des amplitudes des constituants principaux (M2 + S2
essentiellement) selon la formule SHOM `C = (H - N0)/U × 100`. Affiché dans
les zones MARC.

## Limites assumées

- **Courants tidal-only en zone MARC** : la composante atmosphérique
  variable (storm surge, dérive Ekman du moment) n'est pas capturée. Pour
  V2, le résiduel moyen (Z0) compense partiellement la moyenne climatologique.
- **Bord des modèles MARC rang 2** : les courants ne sont pas valides sur
  une bande de 5-10 % aux limites du domaine. On érode automatiquement le
  polygon de couverture sur les bords ouverts (côté large), pas sur les
  bords terre.
- **MARC est un produit V0 figé en 2013** : pas de mise à jour de la
  constante harmonique depuis. Les amplitudes/phases sont stables dans le
  temps (variation millimétrique sur 10 ans).
- **OhMyWind n'est pas un routeur** : pas d'optimisation, pas de
  `find_best_window`. On surface les données brutes (courants, étales, marnage,
  coefficient) et le LLM client rédige le conseil.
- **OhMyWind ne remplace pas un atlas SHOM ou une carte papier** pour la nav
  précise dans une passe étroite. C'est un outil de planification, pas de
  pilotage.

## Citations et licences

| Source | Licence | Citation |
|--------|---------|----------|
| Open-Meteo Forecast / Marine | CC BY 4.0 | open-meteo.com |
| AROME (via Open-Meteo) | Open Etalab 2.0 | Météo-France |
| SHOM Atlas C2D | Licence Ouverte Etalab 2.0 | SHOM, via data.gouv.fr |
| Références altimétriques maritimes (RAM) | Licence Ouverte Etalab 2.0 | Shom, 2025, https://dx.doi.org/10.17183/MAREE_COURANTS_RAM |
| Atlas MARC PREVIMER | Engagement non-redistribution NetCDF brut, Parquet dérivé OK | Pineau-Guillou (2013), URL ci-dessus |
| Marégraphes REFMAR (validation) | Libre, source obligatoire | "REFMAR. http://dx.doi.org/10.17183/REFMAR#RONIM" |
| Code OhMyWind | AGPL-3.0-or-later, hors nom « OhMyWind » et identité visuelle | [LICENSE](../LICENSE), [TRADEMARK.md](../TRADEMARK.md) |

## Documentation technique

- [docs/marc_atlas_format.md](marc_atlas_format.md) : format NetCDF MARC,
  predictor, conventions, build pipeline.
- [packages/data-adapters/](../packages/data-adapters/) : sources des
  adapters et du predictor harmonique.
- [scripts/build_marc_atlas.py](../scripts/build_marc_atlas.py) : build
  offline des atlas MARC vers Parquet.
