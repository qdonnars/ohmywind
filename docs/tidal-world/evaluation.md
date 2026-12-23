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
| Norvège de l'Ouest | Copernicus NWS | modèle mondial | NWS y rend 22 % des pointes et se trompe de sens 40 % du temps, contre 68 % et 16 % |
| Au large, marée de vive-eau sous 1 kt | ATLNE, Copernicus IBI et MED dès 0,2 kt | modèle mondial | ces atlas ne portent que la marée : ils rendent le plus souvent moins de la moitié des pointes, et se trompent de sens environ deux fois plus souvent |

Le découpage de Gibraltar va jusqu'à 6,50° O, au-delà de ce que voit le radar (5,85° O). C'est une extension raisonnée, pas une mesure : la même entrée d'eau atlantique s'y ajoute à la marée.

En Norvège, le radar voit de 59,38 à 61,89° N et de 1,0 à 4,6° E. Le modèle mondial y gagne dans chacune des quatre bandes de longitude et dans chacun des deux mois (janvier et juillet 2026). Vérifié ensuite sur deux mois qui n'avaient pas servi à décider, avril et octobre 2025 (81 points) : 61 % des pointes et 15 % de mauvais sens pour le modèle mondial, 21 % et 42 % pour Copernicus NWS. Le découpage va jusqu'à la côte et jusqu'au bord nord de l'atlas (62,74° N), où passe le même courant côtier : c'est aussi une extension raisonnée. Au sud de 59,35° N, rien n'a été mesuré, et l'atlas reste servi.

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
| **Détroits de Juan de Fuca et de Géorgie** (70) | 1,4 | **modèle mondial** | 61 % | 46 % | -180 min | 0,93 | gardée |
| **Skagerrak** (43) | 1,3 | **modèle mondial** | 68 % | 9 % | -40 min | 0,75 | gardée |
| **Baie Allemande** (430) | 1,2 | **BSH DB 926 m** | 92 % | 0 % | +20 min | 0,39 | gardée |
|  |  | modèle mondial | 98 % | 1 % | -40 min | 0,46 |  |
|  |  | Copernicus NWS 1,5 km | 95 % | 0 % | +20 min | 0,41 |  |
| **Canal de Malte** (1304) | 1,1 | **modèle mondial** | 60 % | 15 % | -20 min | 0,60 | gardée |
| **Lisbonne** (394) | 1,0 | **modèle mondial** | 54 % | 22 % | -20 min | 0,67 | gardée |
| **Algarve** (251) | 1,0 | **modèle mondial** | 57 % | 20 % | +20 min | 0,61 | gardée |
| **Norvège de l'Ouest** (97) | 1,0 | **modèle mondial** | 68 % | 16 % | -20 min | 0,61 | gardée |
|  |  | Copernicus NWS 1,5 km | 22 % | 40 % | -20 min | 0,68 |  |
| **Catalogne** (285) | 1,0 | **modèle mondial** | 59 % | 24 % | +20 min | 0,65 | gardée |
| **Galice** (2083) | 1,0 | **modèle mondial** | 62 % | 19 % | -40 min | 0,56 | gardée |
|  |  | MARC ATLNE 2 km | 14 % | 42 % | +20 min | 0,60 |  |
|  |  | Copernicus IBI 3 km | 25 % | 42 % | -40 min | 0,61 |  |
| **Canaries** (3325) | 0,9 | **modèle mondial** | 76 % | 15 % | -20 min | 0,56 | gardée |
|  |  | Copernicus IBI 3 km | 28 % | 30 % | -40 min | 0,59 |  |
| **Porto Rico, côte sud-ouest** (78) | 0,9 | **modèle mondial** | 72 % | 46 % | +20 min | 0,79 | gardée |
| **Mer Ligure** (198) | 0,9 | **modèle mondial** | 63 % | 13 % | -40 min | 0,54 | gardée |
| **Canal d'Ibiza** (516) | 0,9 | **modèle mondial** | 78 % | 26 % | -40 min | 0,60 | gardée |
| **Sud-ouest de la Sicile** (130) | 0,8 | **modèle mondial** | 64 % | 21 % | +20 min | 0,49 | gardée |
|  |  | Copernicus MED 4,2 km | 27 % | 39 % | -40 min | 0,52 |  |
| **Pays basque** (358) | 0,8 | **modèle mondial** | 68 % | 22 % | -20 min | 0,52 | gardée |
|  |  | MARC MANGA 700 m | 6 % | 50 % | -80 min | 0,51 |  |
|  |  | MARC ATLNE 2 km | 6 % | 49 % | -80 min | 0,51 |  |
| **Pays basque** (245) | 0,7 | **MARC AQUI 250 m** | 49 % | 40 % | +20 min | 0,49 | gardée, sans enjeu |
|  |  | modèle mondial | 75 % | 18 % | +20 min | 0,44 |  |
|  |  | MARC MANGA 700 m | 14 % | 41 % | -20 min | 0,44 |  |
|  |  | MARC ATLNE 2 km | 14 % | 40 % | -20 min | 0,44 |  |
| **Hawaï** (220) | 0,7 | **modèle mondial** | 65 % | 42 % | -80 min | 0,78 | gardée, sans enjeu |
| **Golfe de Gascogne (courantomètres)** (4) | 0,7 | **modèle mondial** | 94 % | 13 % | -40 min | 0,50 | gardée, sans enjeu |
|  |  | MARC ATLNE 2 km | 7 % | 45 % | -60 min | 0,49 |  |
| **Delta de l'Èbre** (289) | 0,7 | **modèle mondial** | 71 % | 15 % | -20 min | 0,44 | gardée, sans enjeu |
| **Golfe de Salerne** (213) | 0,7 | **modèle mondial** | 69 % | 42 % | -40 min | 0,56 | gardée, sans enjeu |
| **Golfe de Gascogne (courantomètres)** (1) | 0,7 | **MARC AQUI 250 m** | 81 % | 8 % | -20 min | 0,31 | gardée, sans enjeu |
|  |  | modèle mondial | 112 % | 0 % | -40 min | 0,25 |  |
|  |  | MARC MANGA 700 m | 76 % | 1 % | -20 min | 0,26 |  |
|  |  | MARC ATLNE 2 km | 79 % | 1 % | -20 min | 0,26 |  |
|  |  | Copernicus IBI 3 km | 79 % | 1 % | -20 min | 0,27 |  |
| **Nord de la Sardaigne** (351) | 0,6 | **modèle mondial** | 63 % | 15 % | +40 min | 0,38 | gardée, sans enjeu |
| **San Francisco** (622) | 0,6 | **modèle mondial** | 90 % | 13 % | -40 min | 0,44 | gardée, sans enjeu |
| **Baie de New York** (231) | 0,6 | **modèle mondial** | 86 % | 4 % | -40 min | 0,29 | gardée, sans enjeu |
| **Californie du Sud** (715) | 0,5 | **modèle mondial** | 89 % | 22 % | -40 min | 0,46 | gardée, sans enjeu |
| **Golfe de Trieste** (187) | 0,4 | **modèle mondial** | 83 % | 16 % | -20 min | 0,26 | gardée, sans enjeu |

<!-- /table:zones -->

### Les lieux hors d'Europe

Le modèle mondial y est la seule source : la règle ne peut donc que le garder, et « gardée » n'y veut pas dire « bon ». Deux lieux le montrent. Dans les détroits de Juan de Fuca et de Géorgie, il se trompe de sens 46 % du temps en courant fort et tourne trois heures trop tôt : la maille de 8 km ne voit pas ces détroits. Au sud-ouest de Porto Rico, 46 % aussi. Dans ces deux lieux, annoncer « aucun courant » ferait une erreur plus petite.

Deux autres zones ont été demandées et ne sont pas notées, faute de mesures : le cap Hatteras et la Floride. L'archive y couvre au mieux 20 à 30 % des heures au meilleur point, et il en faut 30 % en moyenne sur les deux mois.

Trois zones n'ont qu'un mois utilisable : Hawaï (janvier 2025), Salerne et le sud-ouest de la Sicile (juillet).

## Les horaires, là où la mesure permet de conclure

On trouve toujours un « meilleur décalage », même dans du bruit. Il n'est donc publié que si la mesure peut trancher. Le critère a été écrit avant de regarder les résultats (constantes en tête du script) :

1. au moins deux mois mesurés ;
2. la marée (six ondes : M2, S2, N2, K1, O1, M4) explique au moins la moitié du courant mesuré, chaque mois ;
3. décaler la source d'une heure de plus, dans un sens comme dans l'autre, augmente l'erreur d'au moins 10 % ;
4. chaque mois retrouve le décalage de l'ensemble, à 20 minutes près (le pas du calcul).

Dans une passe, on ne reprend pas le décalage de la zone autour : le même test est refait sur les seuls points mesurés à moins de 3 km de la passe, et il ne compte que si la même source y répond.

<!-- table:timing -->

| Lieu | Source | Part de marée | Erreur en plus à 1 h | On peut conclure | Décalage |
| --- | --- | --- | --- | --- | --- |
| Mer d'Iroise | MARC FINIS 250 m | 89 % | 16 % | oui | -20 min |
| Mer d'Iroise | MARC MANGA 700 m | 89 % | 50 % | oui | +20 min |
| Mer d'Iroise | SHOM | 87 % | 11 % | oui | +0 min |
| Passage du Fromveur | SHOM |  | 13 % | oui | -20 min |
| Baie Allemande | BSH DB 926 m | 89 % | 40 % | oui | +20 min |
| Helgoland - position F (BSH Bericht 27) | BSH DB 926 m |  | 21 % | oui | +0 min |
| Nord de la Cornouaille | modèle mondial | 89 % | 35 % | oui | -20 min |
| Pays basque | MARC AQUI 250 m | 9 % | 0 % | non, trop peu de marée |  |
| Embouchure de l'Adour | MARC AQUI 250 m |  |  | non, un seul mois |  |
| Pays basque | modèle mondial | 6 % | 0 % | non, trop peu de marée |  |
| Golfe de Gascogne (courantomètres) | MARC AQUI 250 m | 67 % | 11 % | non, un seul mois |  |
| Golfe de Gascogne (courantomètres) | modèle mondial | 5 % | 0 % | non, trop peu de marée |  |
| Détroit de Gibraltar | modèle mondial | 31 % | 2 % | non, trop peu de marée |  |
| Strait of Gibraltar (Tarifa narrows) | modèle mondial |  | 5 % | non, trop peu de marée |  |
| Galice | modèle mondial | 8 % | 1 % | non, trop peu de marée |  |
| Lisbonne | modèle mondial | 7 % | 0 % | non, trop peu de marée |  |
| Algarve | modèle mondial | 12 % | 0 % | non, trop peu de marée |  |
| Delta de l'Èbre | modèle mondial | 4 % | 1 % | non, trop peu de marée |  |
| Canal d'Ibiza | modèle mondial | 5 % | 1 % | non, trop peu de marée |  |
| Mer Ligure | modèle mondial | 4 % | 0 % | non, trop peu de marée |  |
| Nord de la Sardaigne | modèle mondial | 3 % | 0 % | non, trop peu de marée |  |
| Canal de Malte | modèle mondial | 5 % | 0 % | non, trop peu de marée |  |
| Golfe de Trieste | modèle mondial | 12 % | 1 % | non, trop peu de marée |  |
| Skagerrak | modèle mondial | 9 % | 0 % | non, trop peu de marée |  |
| Norvège de l'Ouest | modèle mondial | 6 % | 1 % | non, trop peu de marée |  |
| Golfe de Salerne | modèle mondial | 14 % | 0 % | non, un seul mois |  |
| Sud-ouest de la Sicile | modèle mondial | 10 % | 0 % | non, un seul mois |  |
| Catalogne | modèle mondial | 4 % | 0 % | non, trop peu de marée |  |
| Canaries | modèle mondial | 21 % | 1 % | non, trop peu de marée |  |
| Porto Rico, côte sud-ouest | modèle mondial | 39 % | 0 % | non, trop peu de marée |  |
| Hawaï | modèle mondial | 21 % | 0 % | non, un seul mois |  |
| San Francisco | modèle mondial | 18 % | 1 % | non, trop peu de marée |  |
| Détroits de Juan de Fuca et de Géorgie | modèle mondial | 64 % |  | non, aucun calage net |  |
| Californie du Sud | modèle mondial | 21 % | 1 % | non, trop peu de marée |  |
| Baie de New York | modèle mondial | 28 % | 3 % | non, trop peu de marée |  |

<!-- /table:timing -->

La coupure est nette : les lieux retenus dépassent 85 % de marée et 10 % d'erreur en plus, les autres restent presque tous sous 50 % et 3 %. Les détroits de Juan de Fuca et de Géorgie ont une marée franche, mais aucun décalage n'y cale le modèle mondial. À Gibraltar, un tiers seulement du courant suit la marée : l'heure annoncée n'y est pas jugée.

## Ce que l'application en fait

Le serveur tire de ces notes un niveau de confiance ([`levels.py`](../../packages/data-adapters/src/openwind_data/currents/levels.py) porte les seuils) :

- **Vitesse** : la part des pointes rendues par la source servie, lue comme un écart sur le chiffre annoncé. Si la source se trompe de sens plus d'un tiers du temps en courant fort, le niveau ne dépasse pas « faible ».
- **Horaires** : le décalage ci-dessus, seulement où l'on peut conclure.

La confiance ne baisse que si une référence officielle ou une mesure dit autre chose, ou si deux sources de confiance se contredisent ([`agreement.py`](../../packages/data-adapters/src/openwind_data/currents/agreement.py)). Une passe évaluée sur un site internet ne note plus que les sources trop grossières pour la voir.

### Les atlas MARC face au SHOM

Aux points SHOM où le courant de vive-eau atteint 0,8 kt, avec l'atlas qui répondrait sans lui, du 1er au 15 mars 2026 :

| Atlas | Points | Pointe MARC / SHOM (10 %, médiane, 90 %) | Écart faible / moyen / fort | Décalage de plus de 30 min |
|---|---|---|---|---|
| MANW 250 m | 2 451 | 0,78 / 1,01 / 1,18 | 86 / 10 / 4 % | 6 % |
| MANE 250 m | 914 | 0,75 / 0,87 / 1,06 | 81 / 16 / 3 % | 9 % |
| MANGA 700 m | 411 | 0,76 / 0,96 / 1,04 | 80 / 18 / 1 % | 1 % |
| AQUI 250 m | 1 121 | 0,56 / 0,86 / 0,94 | 66 / 22 / 12 % | 2 % |
| FINIS 250 m | 2 911 | 0,55 / 1,02 / 1,43 | 55 / 32 / 13 % | 23 % |
| SUDBZH 250 m | 807 | 0,47 / 0,83 / 1,03 | 55 / 25 / 20 % | 35 % |
| Tous | 8 706 | 0,61 / 0,93 / 1,24 | 69 / 21 / 9 % | 14 % |

Le sens est opposé plus d'un tiers du temps sur environ 1 % des points. Les seuils sont ceux de `levels.py` (25 et 67 % d'écart sur le chiffre annoncé).

Une zone vaut là où des points ont été mesurés (`area` dans `evaluation.json`), pas dans le rectangle qui les entoure. Une passe évaluée sur le courant publié l'emporte sur la zone mesurée autour d'elle.

## Pourquoi 1 kt au large

Chaque ligne compare un atlas (premier chiffre) au modèle mondial (second), selon la force de la marée de vive-eau dans l'atlas. Sous 1 kt, le modèle mondial rend mieux les pointes presque partout et se trompe moins de sens. Au-dessus, l'atlas reprend l'avantage en Iroise et en baie Allemande, pas en Cornouaille, d'où sa zone à part.

Le seuil ne monte à 1 kt que pour ATLNE, Copernicus IBI et MED. MANGA, BSH et Copernicus NWS gardent 0,2 kt : sur le plateau, un courantomètre près d'Oléron (marée de 0,7 kt) donne atlas et modèle mondial à égalité, et une zone de 63 points ne suffit pas pour en décider ailleurs. La Norvège de l'Ouest est un second cas contre Copernicus NWS sous 0,5 kt de marée (77 points) : elle a sa zone à part, comme la Cornouaille. Un troisième lieu dans le même sens justifierait de relever le seuil partout.

<!-- table:by_tide -->

| Marée de vive-eau (kt) | Atlas | Lieu (points) | Pointes rendues | Mauvais sens | Erreur (kt) |
| --- | --- | --- | --- | --- | --- |
| 0,2 à 0,5 | Copernicus IBI 3 km | Algarve (134) | 26 % / 64 % | 34 % / 14 % | 0,57 / 0,52 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Canaries (2479) | 26 % / 74 % | 28 % / 11 % | 0,55 / 0,49 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Pays basque (324) | 27 % / 74 % | 42 % / 22 % | 0,48 / 0,48 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Galice (1710) | 24 % / 62 % | 43 % / 19 % | 0,61 / 0,55 |
| 0,2 à 0,5 | Copernicus IBI 3 km | Lisbonne (142) | 15 % / 44 % | 42 % / 28 % | 0,76 / 0,75 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Pays basque (336) | 31 % / 75 % | 44 % / 23 % | 0,48 / 0,48 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Canal de Malte (43) | 19 % / 31 % | 44 % / 43 % | 0,81 / 0,83 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Sud-ouest de la Sicile (98) | 25 % / 62 % | 40 % / 20 % | 0,51 / 0,49 |
| 0,2 à 0,5 | Copernicus MED 4,2 km | Golfe de Trieste (77) | 46 % / 92 % | 11 % / 8 % | 0,24 / 0,24 |
| 0,2 à 0,5 | Copernicus NWS 1,5 km | Norvège de l'Ouest (77) | 21 % / 67 % | 41 % / 17 % | 0,70 / 0,62 |
| 0,2 à 0,5 | MARC AQUI 250 m | Pays basque (132) | 41 % / 71 % | 41 % / 17 % | 0,49 / 0,45 |
| 0,2 à 0,5 | MARC ATLNE 2 km | Pays basque (56) | 26 % / 83 % | 35 % / 17 % | 0,46 / 0,43 |
| 0,2 à 0,5 | MARC ATLNE 2 km | Galice (692) | 20 % / 69 % | 39 % / 14 % | 0,59 / 0,53 |
| 0,2 à 0,5 | MARC MANGA 700 m | Pays basque (61) | 26 % / 85 % | 35 % / 18 % | 0,43 / 0,42 |
| 0,2 à 0,5 | MARC MANGA 700 m | Nord de la Cornouaille (63) | 14 % / 90 % | 32 % / 0 % | 0,72 / 0,39 |
| 0,5 à 0,8 | Copernicus IBI 3 km | Canaries (663) | 41 % / 81 % | 32 % / 22 % | 0,66 / 0,67 |
| 0,5 à 0,8 | Copernicus IBI 3 km | Galice (169) | 40 % / 58 % | 35 % / 19 % | 0,65 / 0,57 |
| 0,5 à 0,8 | Copernicus MED 4,2 km | Pays basque (22) | 61 % / 81 % | 44 % / 25 % | 0,50 / 0,49 |
| 0,5 à 0,8 | Copernicus MED 4,2 km | Sud-ouest de la Sicile (19) | 59 % / 66 % | 36 % / 22 % | 0,55 / 0,51 |
| 0,5 à 0,8 | MARC AQUI 250 m | Pays basque (103) | 64 % / 81 % | 38 % / 21 % | 0,49 / 0,43 |
| 0,5 à 0,8 | MARC ATLNE 2 km | Galice (33) | 42 % / 71 % | 45 % / 17 % | 0,74 / 0,66 |
| 0,8 à 1,0 | Copernicus IBI 3 km | Canaries (80) | 32 % / 48 % | 42 % / 35 % | 1,09 / 1,23 |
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
- **Un échantillon indépendant.** Le seuil de 1 kt et les trois zones ont été choisis sur ces mêmes mesures. Les Canaries et la Sicile, notées après coup, vont dans le sens du seuil jusqu'à 0,8 kt de marée ; de 0,8 à 1 kt, les Canaries ne tranchent pas.

## Une piste non retenue

Ajouter à la marée de l'atlas la circulation du modèle mondial (sa moyenne sur 25 h) réduit l'erreur de 5 à 20 % là où la marée dépasse 1 kt, et de rien ailleurs. C'est trop peu pour compliquer le calcul aujourd'hui.

## Refaire le banc

```bash
cd packages/data-adapters
export OPENWIND_ATLAS_DIR=...   # atlas MARC, SHOM, BSH et Copernicus
run() { env -u VIRTUAL_ENV uv run --with copernicusmarine --with xarray \
        --with netcdf4 --with scipy --with shapely python ../../scripts/score_currents.py "$@"; }
run download   # radars et modèle mondial, compte Copernicus requis
run extract    # toutes les sources aux points mesurés
run score      # notes et verdicts
run publish    # evaluation.json et les tableaux de cette page
```

`OPENWIND_SCORES_DIR` change le dossier de travail, pour noter à plusieurs sans s'écraser.

Ajouter un lieu : une entrée dans `SITES` et son nom dans `SITE_NAMES`. Changer une source servie : modifier `serving_policy.py`, puis `extract`, `score` et `publish`.
