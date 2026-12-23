# Quelle source sert le courant, et pourquoi

Banc de décembre 2026. À chaque endroit où un radar côtier ou un courantomètre a mesuré le courant, on note **toutes les sources que le serveur pourrait servir**, pas seulement celle qu'il sert. Le choix se lit ensuite dans une règle écrite d'avance.

- Script : [`scripts/score_currents.py`](../../scripts/score_currents.py)
- Résultats complets, mois par mois : [`evaluation.json`](evaluation.json)
- Règles appliquées par le serveur : [`serving_policy.py`](../../packages/data-adapters/src/openwind_data/currents/serving_policy.py)

Un test (`test_serving_policy.py`) échoue si la politique change sans que les notes soient recalculées, ou si une note publiée demande un changement que personne n'a fait.

## Ce qu'on mesure

Une erreur moyenne seule trompe : une source qui n'annonce presque rien a une petite erreur là où le courant est souvent faible, et rate toutes les pointes. Au canal d'Ibiza et à Gibraltar, « aucun courant » a une erreur proche de celle des modèles. On regarde donc, dans cet ordre :

1. **Mauvais sens** : quand le courant mesuré est fort (le quart le plus fort des heures, jamais sous 0,5 kt), part du temps où la source pointe à plus de 90° de la mesure.
2. **Pointes rendues** : pointe du jour annoncée, en pourcentage de la pointe du jour mesurée.
3. **Heure** : avance (-) ou retard (+) de la source.
4. **Erreur** : écart moyen entre les deux vecteurs, en nœuds. Elle ne départage que des sources déjà bonnes sur les deux premiers points.

## La règle

Écrite avant de voir les notes (constantes en tête du script) :

1. Une source qui se trompe de sens plus de 5 points au-delà de la meilleure est écartée.
2. Une source dont les pointes sont plus de 20 points plus loin de 100 % que la meilleure est écartée.
3. Parmi celles qui restent, la plus petite erreur gagne.
4. La source servie est gardée si elle est à égalité (3 % d'erreur, mêmes marges), ou si la pointe mesurée reste sous 0,8 kt : aucun choix n'y change une traversée.
5. Un changement demande que tous les mois mesurés soient d'accord.

Deux points ont été ajoutés après une première lecture. Les deux rendent un changement plus difficile :

- un atlas fin est moyenné sur la surface que voit le radar avant d'être comparé, sans quoi on lui reproche son détail ;
- un changement demande un mois d'hiver **et** un mois d'été.

## Ce que ça a changé

| Où | Avant | Maintenant | Pourquoi |
|---|---|---|---|
| Gibraltar, est du détroit | Copernicus IBI | modèle mondial | IBI y rend 19 % des pointes et se trompe de sens 44 % du temps, contre 70 % et 18 % |
| Nord de la Cornouaille | Copernicus NWS, ATLNE | modèle mondial | 88 % des pointes, contre 74 % et 60 %, avec moins d'erreur |
| Au large, marée de vive-eau sous 1 kt | ATLNE, Copernicus IBI et MED dès 0,2 kt | modèle mondial | ces atlas ne portent que la marée : ils rendent le plus souvent moins de la moitié des pointes, et se trompent de sens environ deux fois plus souvent |

Le découpage de Gibraltar va jusqu'à 6,50° O, au-delà de ce que voit le radar (5,85° O). C'est une extension raisonnée, pas une mesure : la même entrée d'eau atlantique s'y ajoute à la marée.

La hauteur d'eau n'est pas touchée : là où seul le courant de l'atlas est écarté, sa hauteur reste servie.

## Les notes, lieu par lieu

En gras, la source servie aujourd'hui. « À revoir » : une autre source gagne, mais une seule saison a pu être mesurée. « Sans enjeu » : pointe mesurée sous 0,8 kt.

<!-- table:zones -->

| Lieu (points) | Pointe mesurée (kt) | Source | Pointes rendues | Mauvais sens | Heure | Erreur (kt) | Source servie |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Détroit de Gibraltar** (525) | 2,5 | **modèle mondial** | 82 % | 8 % | -40 min | 1,33 | gardée |
|  |  | Copernicus MED 4,2 km | 40 % | 34 % | -40 min | 1,52 |  |
|  |  | Copernicus IBI 3 km | 39 % | 34 % | -40 min | 1,52 |  |
| **Mer d'Iroise** (32) | 1,7 | **SHOM** | 74 % | 6 % | +0 min | 0,92 | gardée |
|  |  | MARC MANGA 700 m | 83 % | 5 % | +20 min | 0,91 |  |
|  |  | modèle mondial | 146 % | 3 % | -20 min | 1,33 |  |
|  |  | MARC FINIS 250 m | 88 % | 5 % | +20 min | 0,93 |  |
|  |  | MARC ATLNE 2 km | 89 % | 4 % | +40 min | 0,94 |  |
|  |  | Copernicus NWS 1,5 km | 98 % | 4 % | +40 min | 0,98 |  |
| **Mer d'Iroise** (62) | 1,5 | **MARC MANGA 700 m** | 83 % | 0 % | +20 min | 0,41 | gardée, à revoir |
|  |  | modèle mondial | 99 % | 0 % | -20 min | 0,35 |  |
|  |  | MARC ATLNE 2 km | 83 % | 0 % | +20 min | 0,41 |  |
|  |  | Copernicus NWS 1,5 km | 86 % | 0 % | +20 min | 0,40 |  |
| **Mer d'Iroise** (221) | 1,4 | **MARC FINIS 250 m** | 97 % | 5 % | -20 min | 0,74 | gardée, à revoir |
|  |  | MARC MANGA 700 m | 86 % | 4 % | +0 min | 0,69 |  |
|  |  | modèle mondial | 110 % | 5 % | -40 min | 0,81 |  |
|  |  | MARC ATLNE 2 km | 87 % | 4 % | +0 min | 0,69 |  |
|  |  | Copernicus NWS 1,5 km | 97 % | 4 % | +0 min | 0,77 |  |
| **Nord de la Cornouaille** (465) | 1,4 | **modèle mondial** | 88 % | 0 % | -20 min | 0,39 | gardée |
|  |  | MARC ATLNE 2 km | 60 % | 1 % | +40 min | 0,54 |  |
|  |  | Copernicus NWS 1,5 km | 74 % | 0 % | +20 min | 0,44 |  |
| **Baie Allemande** (430) | 1,2 | **BSH DB 926 m** | 92 % | 0 % | +20 min | 0,39 | gardée |
|  |  | modèle mondial | 98 % | 1 % | -40 min | 0,46 |  |
|  |  | Copernicus NWS 1,5 km | 95 % | 0 % | +20 min | 0,41 |  |
| **Canal de Malte** (1304) | 1,1 | **modèle mondial** | 60 % | 15 % | -20 min | 0,60 | gardée |
| **Lisbonne** (394) | 1,0 | **modèle mondial** | 54 % | 22 % | -20 min | 0,67 | gardée |
| **Algarve** (251) | 1,0 | **modèle mondial** | 57 % | 20 % | +20 min | 0,61 | gardée |
| **Galice** (2083) | 1,0 | **modèle mondial** | 62 % | 19 % | -40 min | 0,56 | gardée |
|  |  | MARC ATLNE 2 km | 14 % | 42 % | +20 min | 0,60 |  |
|  |  | Copernicus IBI 3 km | 25 % | 42 % | -40 min | 0,61 |  |
| **Mer Ligure** (198) | 0,9 | **modèle mondial** | 63 % | 13 % | -40 min | 0,54 | gardée |
| **Canal d'Ibiza** (516) | 0,9 | **modèle mondial** | 78 % | 26 % | -40 min | 0,60 | gardée |
| **Pays basque** (358) | 0,8 | **modèle mondial** | 68 % | 22 % | -20 min | 0,52 | gardée |
|  |  | MARC MANGA 700 m | 6 % | 50 % | -80 min | 0,51 |  |
|  |  | MARC ATLNE 2 km | 6 % | 49 % | -80 min | 0,51 |  |
| **Pays basque** (245) | 0,7 | **MARC AQUI 250 m** | 49 % | 40 % | +20 min | 0,49 | gardée, sans enjeu |
|  |  | modèle mondial | 75 % | 18 % | +20 min | 0,44 |  |
|  |  | MARC MANGA 700 m | 14 % | 41 % | -20 min | 0,44 |  |
|  |  | MARC ATLNE 2 km | 14 % | 40 % | -20 min | 0,44 |  |
| **Golfe de Gascogne (courantomètres)** (4) | 0,7 | **modèle mondial** | 94 % | 13 % | -40 min | 0,50 | gardée, sans enjeu |
|  |  | MARC ATLNE 2 km | 7 % | 45 % | -60 min | 0,49 |  |
| **Delta de l'Èbre** (289) | 0,7 | **modèle mondial** | 71 % | 15 % | -20 min | 0,44 | gardée, sans enjeu |
| **Golfe de Gascogne (courantomètres)** (1) | 0,7 | **MARC AQUI 250 m** | 81 % | 8 % | -20 min | 0,31 | gardée, sans enjeu |
|  |  | modèle mondial | 112 % | 0 % | -40 min | 0,25 |  |
|  |  | MARC MANGA 700 m | 76 % | 1 % | -20 min | 0,26 |  |
|  |  | MARC ATLNE 2 km | 79 % | 1 % | -20 min | 0,26 |  |
|  |  | Copernicus IBI 3 km | 79 % | 1 % | -20 min | 0,27 |  |
| **Nord de la Sardaigne** (351) | 0,6 | **modèle mondial** | 63 % | 15 % | +40 min | 0,38 | gardée, sans enjeu |
| **Golfe de Trieste** (187) | 0,4 | **modèle mondial** | 83 % | 16 % | -20 min | 0,26 | gardée, sans enjeu |

<!-- /table:zones -->

## Pourquoi 1 kt au large

Chaque ligne compare un atlas (premier chiffre) au modèle mondial (second), selon la force de la marée de vive-eau dans l'atlas. Sous 1 kt, le modèle mondial rend mieux les pointes presque partout et se trompe moins de sens. Au-dessus, l'atlas reprend l'avantage en Iroise et en baie Allemande, pas en Cornouaille, d'où sa zone à part.

Le seuil ne monte à 1 kt que pour ATLNE, Copernicus IBI et MED. MANGA, BSH et Copernicus NWS gardent 0,2 kt : sur le plateau, un courantomètre près d'Oléron (marée de 0,7 kt) donne atlas et modèle mondial à égalité, et une zone de 63 points ne suffit pas pour en décider ailleurs.

<!-- table:by_tide -->

| Marée de vive-eau (kt) | Atlas | Lieu (points) | Pointes rendues | Mauvais sens | Erreur (kt) |
| --- | --- | --- | --- | --- | --- |
| 0,2 à 0,5 | Copernicus IBI 3 km | Algarve (134) | 26 % / 64 % | 34 % / 14 % | 0,57 / 0,52 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Pays basque (324) | 27 % / 74 % | 42 % / 22 % | 0,48 / 0,48 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Galice (1710) | 24 % / 62 % | 43 % / 19 % | 0,61 / 0,55 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Lisbonne (142) | 15 % / 44 % | 42 % / 28 % | 0,76 / 0,75 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Pays basque (336) | 31 % / 75 % | 44 % / 23 % | 0,48 / 0,48 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Canal de Malte (43) | 19 % / 31 % | 44 % / 43 % | 0,81 / 0,83 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Golfe de Trieste (77) | 46 % / 92 % | 11 % / 8 % | 0,24 / 0,24 |
| 0,2 à 0,5 | MARC AQUI 250 m | Pays basque (132) | 41 % / 71 % | 41 % / 17 % | 0,49 / 0,45 |
| 0,2 à 0,5 | MARC ATLNE 2 km | Pays basque (56) | 26 % / 83 % | 35 % / 17 % | 0,46 / 0,43 |
| 0,2 à 0,5 | MARC ATLNE 2 km | Galice (692) | 20 % / 69 % | 39 % / 14 % | 0,59 / 0,53 |
| 0,2 à 0,5 | MARC MANGA 700 m | Pays basque (61) | 26 % / 85 % | 35 % / 18 % | 0,43 / 0,42 |
| 0,2 à 0,5 | MARC MANGA 700 m | Nord de la Cornouaille (63) | 14 % / 90 % | 32 % / 0 % | 0,72 / 0,39 |
| 0,5 à 0,8 | Copernicus IBI 3 km | Galice (169) | 40 % / 58 % | 35 % / 19 % | 0,65 / 0,57 |
| 0,5 à 0,8 | Copernicus MED 4,2 km | Pays basque (22) | 61 % / 81 % | 44 % / 25 % | 0,50 / 0,49 |
| 0,5 à 0,8 | MARC AQUI 250 m | Pays basque (103) | 64 % / 81 % | 38 % / 21 % | 0,49 / 0,43 |
| 0,5 à 0,8 | MARC ATLNE 2 km | Galice (33) | 42 % / 71 % | 45 % / 17 % | 0,74 / 0,66 |
| 0,8 à 1,0 | Copernicus IBI 3 km | Galice (19) | 51 % / 45 % | 22 % / 24 % | 0,69 / 0,65 |
| 0,8 à 1,0 | MARC ATLNE 2 km | Galice (14) | 53 % / 60 % | 47 % / 13 % | 0,79 / 0,62 |
| 0,8 à 1,0 | MARC FINIS 250 m | Mer d'Iroise (12) | 43 % / 83 % | 13 % / 22 % | 0,90 / 1,17 |
| 1,0 à 2,0 | BSH DB 926 m | Baie Allemande (403) | 92 % / 98 % | 0 % / 1 % | 0,38 / 0,44 |
| 1,0 à 2,0 | BSH IDB 926 m | Baie Allemande (98) | 94 % / 103 % | 1 % / 2 % | 0,43 / 0,55 |
| 1,0 à 2,0 | Copernicus NWS 1,5 km | Baie Allemande (393) | 95 % / 97 % | 1 % / 1 % | 0,40 / 0,44 |
| 1,0 à 2,0 | Copernicus NWS 1,5 km | Mer d'Iroise (130) | 86 % / 111 % | 2 % / 5 % | 0,54 / 0,73 |
| 1,0 à 2,0 | Copernicus NWS 1,5 km | Nord de la Cornouaille (390) | 73 % / 88 % | 0 % / 0 % | 0,43 / 0,36 |
| 1,0 à 2,0 | MARC ATLNE 2 km | Mer d'Iroise (204) | 86 % / 112 % | 2 % / 4 % | 0,54 / 0,75 |
| 1,0 à 2,0 | MARC ATLNE 2 km | Nord de la Cornouaille (437) | 60 % / 87 % | 1 % / 0 % | 0,54 / 0,38 |
| 1,0 à 2,0 | MARC FINIS 250 m | Mer d'Iroise (88) | 92 % / 119 % | 6 % / 6 % | 0,65 / 0,87 |
| 1,0 à 2,0 | MARC MANGA 700 m | Mer d'Iroise (193) | 85 % / 112 % | 2 % / 4 % | 0,54 / 0,73 |
| plus de 2,0 | BSH DB 926 m | Baie Allemande (29) | 95 % / 93 % | 1 % / 2 % | 0,63 / 0,73 |
| plus de 2,0 | BSH IDB 926 m | Baie Allemande (27) | 96 % / 92 % | 1 % / 2 % | 0,63 / 0,75 |
| plus de 2,0 | Copernicus NWS 1,5 km | Baie Allemande (41) | 105 % / 103 % | 0 % / 2 % | 0,53 / 0,67 |
| plus de 2,0 | Copernicus NWS 1,5 km | Mer d'Iroise (186) | 107 % / 114 % | 4 % / 3 % | 0,90 / 0,93 |
| plus de 2,0 | Copernicus NWS 1,5 km | Nord de la Cornouaille (71) | 92 % / 93 % | 0 % / 0 % | 0,50 / 0,51 |
| plus de 2,0 | MARC ATLNE 2 km | Mer d'Iroise (108) | 97 % / 110 % | 4 % / 2 % | 0,86 / 0,93 |
| plus de 2,0 | MARC ATLNE 2 km | Nord de la Cornouaille (21) | 90 % / 104 % | 0 % / 0 % | 0,63 / 0,56 |
| plus de 2,0 | MARC FINIS 250 m | Mer d'Iroise (150) | 104 % / 109 % | 3 % / 3 % | 0,82 / 0,88 |
| plus de 2,0 | MARC MANGA 700 m | Mer d'Iroise (107) | 96 % / 109 % | 4 % / 2 % | 0,84 / 0,93 |

<!-- /table:by_tide -->

## Ce que ce banc ne dit pas

- **Les passes.** Un radar moyenne sur 1 à 6 km et ne voit ni le raz de Sein ni Étel. Les passes se jugent sur le courant publié ([`zones-inconnues.md`](zones-inconnues.md)).
- **Les pointes les plus fortes de Gibraltar.** Le radar coupe à 4,86 kt et mesure la surface. Le modèle mondial rend 82 % des pointes de la zone, et bien moins au plus fort du détroit : la carte et l'avertissement donnent le courant publié, 4 kt et plus ([étude](https://www.mdpi.com/2077-1312/7/1/3)).
- **L'Iroise en été.** L'archive du radar s'arrête début 2021 et celle du modèle mondial commence fin 2020 : une seule saison en commun, donc aucun changement.
- **Les côtes sans mesure.** Ailleurs, la règle générale s'applique sans preuve locale.
- **Un échantillon indépendant.** Le seuil de 1 kt et les deux zones ont été choisis sur ces mêmes mesures. Un nouveau radar serait le vrai contrôle.

## Une piste non retenue

Ajouter à la marée de l'atlas la circulation du modèle mondial (sa moyenne sur 25 h) réduit l'erreur de 5 à 20 % là où la marée dépasse 1 kt, et de rien ailleurs. C'est trop peu pour compliquer le calcul aujourd'hui.

## Refaire le banc

```bash
cd packages/data-adapters
export OPENWIND_ATLAS_DIR=...   # atlas MARC, SHOM, BSH et Copernicus
run() { env -u VIRTUAL_ENV uv run --with copernicusmarine --with xarray \
        --with netcdf4 --with scipy python ../../scripts/score_currents.py "$@"; }
run download   # radars et modèle mondial, compte Copernicus requis
run extract    # toutes les sources aux points mesurés
run score      # notes et verdicts
run publish    # evaluation.json et les tableaux de cette page
```

Ajouter un lieu : une entrée dans `SITES`. Changer une source servie : modifier `serving_policy.py`, puis `extract`, `score` et `publish`.
