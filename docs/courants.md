# Courants et marées : qui répond, et avec quoi

Page de référence pour qui touche aux courants. Les seuils ne sont pas recopiés : chaque règle nomme la constante ou la fonction qui la porte. Sauf mention contraire, les fichiers sont dans `packages/data-adapters/src/openwind_data/currents/`.

## Table de décision

Le courant est une somme : la marée, plus une part du courant général et de la dérive des vagues, qui change d'un endroit à l'autre (`weights.npz`, [`tidal-world/surface-current.md`](tidal-world/surface-current.md), `currents/surface.py`). Le courant général est celui du modèle mondial SMOC, sauf en Méditerranée, où le modèle régional de Copernicus est plus juste. Quand le fichier de ces deux parts manque (redémarrage du serveur, panne de Copernicus, date au-delà de son dernier jour), la marée d'un atlas reste seule, et la réponse le dit là où les parts compteraient : `tide_only` sur un point, l'avertissement `currents.tide_only` dans un plan, `global_parts.state` dans `/healthz`. Cette table choisit la source de la **marée**. Les règles se lisent dans l'ordre, la première qui s'applique décide.

| # | Condition au point demandé | Réponse | Où dans le code |
|---|---|---|---|
| 0 | Le point est à terre | Rien. Appliqué par l'API web seulement, avant la cascade | `land_mask.py`, `api/routes/marine.py` |
| 1 | Zone documentée comme inconnue (Rance, Vilaine en amont d'Arzal, Seine maritime) | Courant retiré, et la hauteur si la zone le demande | `unknown_zones.py`, `unknown_zones.geojson` |
| 2 | Un point SHOM C2D est assez proche | SHOM | `ShomC2dRegistry._MAX_NEAREST_KM` |
| 3 | Un ou plusieurs atlas harmoniques contiennent le point | Le rang le plus élevé, puis la maille la plus fine, parmi ceux que la règle 4 n'écarte pas | `MarcAtlasRegistry.covers` |
| 4 | L'atlas est retiré, découpé ou confiné ici, n'a pas de cellule assez proche, ou est un atlas de large à marée trop faible | Atlas suivant | `serving_policy.py` (`WITHHELD_ATLASES`, `EXCLUDED_BOXES`, `WEAK_TIDE_KT`, `OCEAN_WEAK_TIDE_KT`), `validity_bbox` des métadonnées |
| 5 | L'atlas retenu est côtier et n'a que de l'eau morte autour du point | Courant retiré, pas de repli | `DEAD_CURRENT_M2_MS`, `DEAD_HEIGHT_M2_M`, `MarcAtlasRegistry.cell_at` |
| 6 | Aucun atlas ne répond | La marée du modèle global SMOC (`GlobalParts`). Hors de sa zone ou au-delà de neuf jours, son total, par Open-Meteo | `CompositeMarineAdapter` dans `router.py` |

Vient ensuite un contrôle, écrit à un seul endroit (`pass_verdict.py`) et lu tel quel par l'API, le calcul de passage et les outils du serveur MCP (`get_marine_forecast`, `get_tidal_stream`, `plan_passage`) : à moins de 1 km d'une passe où la source qui répond donne moins du quart du courant publié, le courant est retiré et le courant publié prend sa place (`too_weak_passes_along` dans `tidal_gaps.py`, seuil `LEVELS.unknown_ratio` dans `levels.py`). La hauteur reste.

Sans aucun atlas MARC chargé, il n'y a pas de cascade : tout vient d'Open-Meteo (`compose_marine_adapter`).

Deux règles s'ajoutent près des passes, au même endroit du code et donc les mêmes partout. Les tests `test_same_verdict_everywhere.py` les vérifient sur toutes les passes du registre :

- à moins de `DEFAULT_UNRESOLVED_RADIUS_KM` d'une passe que la source ne voit pas, le courant est retiré et un avis nomme la passe (`unknown_pass_along` dans `tidal_gaps.py`) ;
- à moins de `DEFAULT_UNDERESTIMATED_RADIUS_KM` d'une passe où la source a été mesurée trop faible, la valeur est gardée et un avis donne le courant publié (`underestimated_pass_along`, seuil `LEVELS.underestimated_ratio`).

**Sans comparaison, on fait confiance à la source.** Un avertissement demande une comparaison : la taille de la maille n'en est pas une. Là où rien n'a été comparé, la valeur est donnée telle quelle et la fiche du point dit « pas encore évaluée ».

La confiance par maille (`narrow_pass.py`) est transmise par le serveur avec chaque tronçon. Le site ne l'affiche pas.

### Confiance sur la force et sur les horaires

Deux questions séparées, chacune en trois niveaux (`good`, `fair`, `poor`) : le courant sera-t-il aussi fort qu'annoncé, et ses heures sont-elles bonnes ? `confidence_at` (`confidence.py`) répond là où une preuve existe, et `basis` dit laquelle. La passe l'emporte sur la zone mesurée autour d'elle. Ailleurs, rien n'est dit : la source garde notre confiance, sans note.

**Ordre des preuves** (`Evaluations.at`) :

1. le courant officiel publié d'une passe (`published`), puis un radar ou un courantomètre (`measured`) ;
2. une autre source de confiance (`compared`, `agreement.py`) : autre producteur, maille assez fine. Le SHOM n'y descend jamais sous `fair` ;
3. notre calcul face aux prévisions du producteur (`recomputed`, le BSH, table `CONTROLS`) ;
4. le SHOM sans rien pour le contredire (`official`, `good`).

Un site internet (guide, forum, encyclopédie) ne note que les sources à plus de 500 m de maille (`sees_a_pass`). L'avertissement « trop faible » qu'il porte tombe quand la source est officielle, ou quand deux sources fines s'accordent (`believed_over`). Une source qui tient moins du quart du courant d'une passe n'est pas dedans : sa valeur est retirée, quelle que soit la référence.

- **Erreur sur la vitesse** : relative à la valeur affichée, pas à la référence. `under` dit que la source annonce moins que la référence, le côté qui cache du courant. Seuils dans `LEVELS`, nulle part ailleurs.
- **Mauvais sens** plus d'un tiers du temps dans une zone mesurée : faible au mieux.
- **Horaires** : seulement là où le décalage mesuré est net, critère dans [`evaluation.md`](tidal-world/evaluation.md).
- **Données** : `current_confidence.json`, écrit par `scripts/build_tidal_world_map.py --write-gaps` à partir du gazetteer et de `evaluation.json`, jamais à la main. Les retours des navigateurs n'y entrent pas.

`/api/v1/marine/marc` (et `/batch`, `/explain`) envoie `confidence`, `unknown` et `atlas_version`, la révision du jeu d'atlas du serveur.

### Rangs

| Rang | Sens | Atlas servis |
|---|---|---|
| 3 | Estuaire ou passe | BSH Elbe (90 m) |
| 2 | Côtier | MARC 250 m : FINIS, MANW, MANE, SUDBZH, AQUI |
| 1 | Plateau | MARC MANGA (700 m) et ATLNE (2 km), BSH baie allemande (926 m) |
| 0 | Bassin | Copernicus NWS (1,5 km), IBI (3 km), MED (4,2 km) |

Le rang est écrit dans le `metadata.json` de l'atlas, pas déduit de la maille. La liste servie en ce moment se lit sur `/api/v1/marine/marc/coverage`.

### Hauteur d'eau

La hauteur ne suit pas toujours la source du courant : SHOM, BSH et Copernicus n'en ont pas. Sous un point SHOM, elle vient de l'atlas MARC. Sans atlas MARC, le site garde celle d'Open-Meteo, autour du niveau moyen de la mer.

- **Cellule lue.** Une cellule qui découvre a une marée coupée. La hauteur (jamais le courant) est lue dans la cellule entière la plus proche : signes et seuils dans `serving_policy.py` (`HEIGHT_*`). S'il n'y en a aucune à moins de 5 km, ou si le marnage publié du port la contredit de plus de 20 %, elle est inconnue, avec la raison (`tide_curve.py`).
- **Zéro.** MARC ne publie pas de zéro : le constructeur prend le minimum prédit sur 19 ans par cellule (`z0_hydro_m`), trop haut de 19 cm en médiane. Il est recalé sur les « Références altimétriques maritimes » du Shom (`port_levels.csv`, 182 ports, construit par `scripts/build_port_levels.py`), interpolées entre les ports à moins de 30 km. Chaque port prédit par les autres seuls : 8 cm en médiane, 24 cm au 90e centile.
- **Encore sous-estimé**, de 13 à 19 % en amplitude : bassin d'Arcachon, Gironde, Fromentine, Vannes.

### Coefficient de marée

Défini à Brest, le même partout : 100 fois l'amplitude semi-diurne sur 3,05 m (`ShomC2dRegistry._coefficients`). Contre le coefficient tiré des constantes du marégraphe de Brest, l'écart moyen est de 1 point (2,3 quand le port ne gardait que six composantes).

## Ce que contient chaque source

| Source | Nature | Marée | Circulation générale | Vent | Vagues | Profondeur | Hauteur |
|---|---|---|---|---|---|---|---|
| SHOM C2D | Sorties de modèles de 1988 à 2002, ajustées sur quelques mesures, rééchantillonnées. **Pas des mesures** | oui | non | non | non | moyenne sur la colonne d'eau | non |
| MARC PREVIMER | Constantes harmoniques du modèle MARS 2D, rejeu 2008-2009 | oui | non | non | non | moyenne sur la colonne d'eau | oui |
| BSH | Notre analyse harmonique de prévisions opérationnelles, sur deux mois (du 19 ou 21 octobre au 22 décembre 2026) | oui | non | non | non | 0 à 5 m | non |
| Copernicus NWS, IBI, MED | Notre analyse harmonique d'un an de prévisions horaires | oui | non | non | non | surface | non |
| SMOC (global) | Modèle global : ses trois parts, lues deux fois par jour chez Copernicus (`hf-space/fetch_global_parts.py`), sinon son total par Open-Meteo | oui (FES2014) | oui | oui | oui (dérive de Stokes) | surface | niveau de la mer |

À savoir :

- **Le courant moyen des atlas n'est pas servi.** MARC publie un `Z0` de courant, nos analyses un `z0_u_ms` : le prédicteur les ignore (`harmonic.py`, `docs/harmonic_atlas_format.md`). Un atlas donne la marée seule, et le courant général du jour s'y ajoute.
- **Sans les parts du modèle global, un atlas fait perdre le vent et la circulation.** C'est la raison d'origine des seuils de marée faible et des découpages de Gibraltar, du nord de la Cornouaille et de la Norvège de l'Ouest. Chaque choix est noté contre des mesures dans [`tidal-world/evaluation.md`](tidal-world/evaluation.md).
- **SHOM à 500 m ne veut pas dire SHOM fin.** Environ deux points sur trois appartiennent à des cartouches au pas de 1,3 km ou plus. Le seuil borne la distance au point, pas la finesse du modèle.
- **La case du modèle global est choisie par nous.** Open-Meteo déclare la grille de ses modèles marins Météo-France (courant, niveau, vagues) 1/24° trop au nord-est, et rend donc une case voisine de la bonne. Le serveur et le site demandent 1/24° plus au nord-est pour recevoir la plus proche, comme le banc de notes la lit (`MARINE_GRID_SHIFT_DEG` dans `openmeteo.py` et `marine.ts`). Aucune valeur n'est modifiée. Les coordonnées renvoyées disent si la grille a été corrigée : le décalage s'arrête alors seul, le serveur l'écrit dans son journal et `/healthz` passe `marine_grid_corrected` à 1. La constante peut être retirée ce jour-là.

Le banc derrière l'ordre SHOM puis MARC : [`bench/currents_resolution_2026-09-12_1347.md`](bench/currents_resolution_2026-09-12_1347.md). Les autres sources étudiées : [`tidal-world/README.md`](tidal-world/README.md). Le format des atlas : [`harmonic_atlas_format.md`](harmonic_atlas_format.md).

## Coefficient de marée

Il est calculé à Brest par `ShomC2dRegistry.tide_coefficient` (`shom_c2d_registry.py`), à partir du marnage prédit. C'est une approximation du coefficient officiel. SHOM C2D s'en sert pour interpoler entre mortes-eaux (45) et vives-eaux (95).

## Licences et mentions

Les mentions exactes, avec leurs liens, sont dans le tableau « Sources et licences » de la [méthodologie du site](../packages/web/src/content/methodologie.md). Une source ajoutée à la cascade s'ajoute aux deux tableaux.

| Source | Licence | Obligation | Redistribuer nos données dérivées |
|---|---|---|---|
| SHOM C2D, édition 2005 | [Licence Ouverte 2.0](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1) | Citer la source, « Ne pas utiliser pour la navigation » | Oui |
| BSH | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), `ftp://ftp.bsh.de/Stroemungsvorhersagen/LICENSE.txt` | Mention, lien vers la licence, signaler les modifications | Oui |
| Copernicus NWS, IBI, MED, global | [Licence Copernicus Marine](https://marine.copernicus.eu/user-corner/service-commitments-and-licence) | « Generated using E.U. Copernicus Marine Service Information » et DOI de chaque produit | Oui |
| Open-Meteo | [CC BY 4.0](https://open-meteo.com/en/licence) | Lien à côté des données. L'accès gratuit est réservé à un usage non commercial | Sans objet, lu en direct |
| Références altimétriques maritimes (zéro des ports) | Licence Ouverte 2.0 | Citer Shom, 2025, [doi.org/10.17183/MAREE_COURANTS_RAM](https://doi.org/10.17183/MAREE_COURANTS_RAM) | Oui |
| MARC PREVIMER | Conditions d'accès PREVIMER (formulaire de 2014) | Citer [Pineau-Guillou (2013)](http://archimer.ifremer.fr/doc/00157/26801/) | Fichiers d'origine : non, voir ci-dessous |

**MARC.** Le formulaire PREVIMER interdit de redistribuer les fichiers d'origine sans accord écrit, et ne parle pas des produits dérivés. Les tuiles que nous en tirons restent dans un jeu de données privé : elles ne se copient ni dans ce dépôt, ni ailleurs.
