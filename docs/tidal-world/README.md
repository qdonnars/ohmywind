# Courants de marée partout dans le monde, étape par étape

Rapport de recommandation issu de l'exploration `explore/tidal-currents-worldwide`
(2026-09-19). Mise à jour du 2026-09-20 : la branche `feat/tidal-currents-coverage`
regroupe ce rapport avec ce qu'il recommandait en premier, désormais fait :
registry générique et règles de priorité dans les métadonnées (section 8,
implémentée), ATLNE confiné à sa zone validée, page méthodologie avec la carte
interactive dans `packages/web`. L'avertissement `currents.tidal_gap`, levé
quand un tronçon sans source fine traversait une zone de fort courant, a été
supprimé le 2026-12-23 : sans comparaison, on fait confiance à la source (voir
[`zones-inconnues.md`](zones-inconnues.md)). Les sections 8 et 11 se lisent
donc au passé pour la première PR.

Chaque affirmation est marquée **[vérifié]** (source et date de consultation)
ou **[supposé]**. Les licences ont toutes été lues le **2026-09-19** par
recherche web, jamais de mémoire ; les URL sont dans le registre
[`map/sources.geojson`](map/sources.geojson) et reprises ci-dessous.

Documents liés :

- [`../harmonic_atlas_format.md`](../harmonic_atlas_format.md) : spec du format standard (schéma 3).
- [`spike-bsh.md`](spike-bsh.md) : spike bout en bout sur la source BSH (Allemagne).
- [`spike-cmems-arctic.md`](spike-cmems-arctic.md) : trous de la zone objectif au 2026-09-22 et spike Copernicus Arctique avec marée (Islande, 3 km).
- [`bench-observations.md`](bench-observations.md) : la cascade servie, SMOC et l'hybride contre les radars HF (Iroise, baie allemande, Pays basque, Gibraltar) et des courantomètres du golfe de Gascogne (2026-10-11).
- [`evaluation.md`](evaluation.md) : **quelle source sert le courant et pourquoi**, toutes les sources notées contre les mesures avec une règle écrite (2026-12-23).
- [`map/index.html`](map/index.html) : carte interactive (ouvrir le fichier dans un navigateur).
- `.github/workflows/archive-bsh-currents.yml` : archivage deux fois par jour, actif dès que la variable `HF_ARCHIVE_DATASET` est posée.

## Revue du 2026-10-11 : périmètre servi et feuille de route

Cette section prime sur les recommandations plus bas quand elles divergent.

**Diagnostic.** Le problème n'est pas « une source locale contre Copernicus » : Copernicus est déjà dans la cascade, en global (SMOC, servi par Open-Meteo) et en régional (NWS, IBI, MED). Le problème est la grandeur servie. Tous nos atlas ne portent que la marée, et partout où l'un d'eux a une cellule, il remplace le courant total, circulation comprise. Le banc `bench-global.md` (branche `bench/tide-vs-global`) le mesure contre le modèle régional dont chaque atlas est tiré, une référence qui avantage l'atlas par construction. Même ainsi :
- la Norvège et la Méditerranée finissent à égalité avec le global ;
- Gibraltar est pire (1,1 à 1,9 kt d'erreur contre 0,5 à 0,75) ;
- combiner la marée de l'atlas et la circulation SMOC gagne 10 %.

**Périmètre servi** (`packages/data-adapters/src/openwind_data/currents/serving_policy.py`, dans le code et non dans le jeu de données, que dev et prod partagent) :
- NorKyst (huit boîtes) et Copernicus Arctique Islande sont retirés de la cascade. Ils sortent de la mission, la façade française et ses voisins. NorKyst efface en plus le courant côtier norvégien sans battre le global. L'Islande coûte 0,02 kt contre le global, retirée quand même pour le périmètre.
- Le détroit de Gibraltar (35,70 à 36,25 N, 6,50 à 5,00 W) est découpé hors des atlas Copernicus IBI et MED, et le nord de la Cornouaille (50,17 à 51,02 N, 6,20 à 5,08 W) hors d'ATLNE et de Copernicus NWS, et la Norvège de l'Ouest (59,35 à 63,00 N, 1,00 à 7,00 E) hors de Copernicus NWS, pour le courant seulement : la hauteur reste servie. Le modèle mondial y rend mieux les pointes et le sens ([`evaluation.md`](evaluation.md), 2026-12-23).
- L'atlas Copernicus MED est confiné à la Méditerranée : le domaine de son modèle déborde sur le golfe de Gascogne et la façade atlantique ibérique, où le banc contre observations l'a mesuré à 1,7 à 3,1 fois la M2 observée (`bench-observations.md`).
- Un atlas de large (rang 0 bassin ou 1 plateau : ATLNE, MANGA, BSH 926 m, Copernicus) ne répond que là où sa marée de vives-eaux atteint 0,2 kt (`WEAK_TIDE_KT`), ou 1 kt pour ATLNE, Copernicus IBI et MED (`OCEAN_WEAK_TIDE_KT`, depuis le 2026-12-23). C'est le seuil que les builders Copernicus appliquaient déjà, alors qu'ATLNE et MANGA gardaient toutes leurs cellules : au large et dans le golfe de Gascogne profond, une marée de 0,06 à 0,1 kt remplaçait le courant général. En dessous du seuil, le modèle global répond, et la carte le dit « courants généraux ». Les atlas côtiers et de passe (rang 2 et 3) gardent toutes leurs cellules : près des côtes, la maille de 8 km ne voit pas la géométrie. Le critère est le rang et non la maille : MANGA fait 700 m mais travaille au large.
- Les atlas restent dans le jeu de données : les remettre se fait en retirant une ligne.

**Savoir qu'on ne sait pas** (`zones-inconnues.md`). Le courant est retiré, plutôt qu'affiché avec une confiance, dans les zones documentées (la Rance en amont de l'usine marémotrice, la Vilaine en amont du barrage d'Arzal), à moins de 3 km d'une passe que la source ne voit pas, et à moins de 1 km d'une passe où elle donne moins du quart du courant publié.

**Feuille de route :**
1. Fait : zones inconnues et passes aveugles (PR #450), périmètre servi (cette section).
2. Valider contre des **observations**, pas contre les modèles eux-mêmes : radars HF d'Iroise et du Pas de Calais, ADCP, stations. C'est la condition avant tout changement de règle de la cascade.
3. Hybridation : marée de l'atlas plus circulation SMOC (`uo`, `vo`) sans dérive de Stokes, et SMOC sans Stokes hors atlas. Cela demande SMOC en composantes, donc un accès Copernicus et un cache côté serveur.
4. Enrichir la liste des zones par contribution, chaque zone avec sa source : formulaire d'issue, candidats du scan des cellules mortes.
5. Plus tard, des données spécifiques là où elles existent (prévisions de niveau du bassin de la Rance si EDF les publie sous une forme exploitable).

Restent gelés tant que le périmètre ne bouge pas : Salish et Fundy, FES2014 mondial, DMI, Écosse.

## Résumé

1. **La prémisse « hors France on retombe sur SMOC » est fausse pour l'Allemagne** [vérifié]. MARC ATLNE (2 km, 17 constituants de courant) couvre la mer du Nord entière et répond `marc_atlne_2000m` à Cuxhaven, Helgoland, Texel et au Skagerrak. Ce qu'il répond est faux : 0,09 kt devant Brunsbüttel et 0,8 kt à Cuxhaven sur 24 h, contre 2 à 3,5 kt publiés et 4,6 kt dans la prévision BSH du 19 septembre. Le problème allemand est « ATLNE hors de sa zone validée », et il est aujourd'hui masqué par un label de confiance `high`.
2. **Une source ouverte, sans clé, en CC BY 4.0, résout la baie allemande à 0,5 nm et l'Elbe à 90 m** [vérifié] : les prévisions de courant de surface du BSH (`ftp.bsh.de/Stroemungsvorhersagen`). Le spike a construit quatre atlas au format standard à partir de trois jours d'archive et les a validés contre trois ans de radar HF : sur six points au large, phase M2 à moins de 19° (40 minutes) et inclinaison à moins de 14° des observations, amplitude +6 à +23 % ; ATLNE sous-estime M2 de 21 à 39 % et retarde de 8 à 37°.
3. **FES est tranché** [vérifié, texte de licence lu in extenso] : la licence AVISO Issue 20 (effective 10 août 2026) réserve le non commercial aux courants de la *dernière* version FES (FES2022, annexe A) ; les courants **FES2014 sont sous licence standard**, usage commercial et dérivés autorisés. Les deux lectures internes étaient vraies, pour deux versions différentes.
4. **La direction « un format, un registry, N builders » tient** avec deux amendements : le rang de priorité doit être explicite dans les métadonnées (pas déduit de la résolution) et une `validity_bbox` doit pouvoir restreindre un atlas à sa zone validée. Le registry actuel lit déjà les atlas BSH tels quels ; trois petits changements le rendent générique (section 8).
5. **Roadmap** : (1) Allemagne par BSH, archive d'un mois puis d'un an ; (2) fallback tidal mondial par FES2014 (compte AVISO) ou par analyse du `utide/vtide` de SMOC ; (3) UK, Irlande, mer du Nord, Manche par CMEMS NWS 1,5 km (compte Copernicus) ; (4) Norvège par NorKyst800 et Danemark par DMI ; (5) Amérique du Nord par NOAA OFS et ECCC CIOPS. Les trous qui restent sans source ouverte sont listés en 9.

## 1. Où on en est [vérifié dans le code]

Cascade dans `packages/data-adapters/src/openwind_data/currents/router.py` :
SHOM C2D (à moins de 0,5 km d'un point) > MARC (rang le plus élevé, puis
résolution la plus fine) > Open-Meteo SMOC. Vérifié par lecture de
`router.py`, `marc_atlas.py`, `shom_c2d_registry.py`, `narrow_pass.py` et
des builders `scripts/build_marc_atlas.py`, `scripts/build_shom_c2d.py`.

Ce que le registry sait faire aujourd'hui et qui est réutilisable tel quel :
découverte par `metadata.json`, tuiles 0,5° lues à la demande (LRU 128),
cellule la plus proche par variable avec recherche dans les tuiles voisines,
seuil `max(5 km, 5 × résolution)`, prédiction vectorisée. Il ne sait pas :
lire un label de source dans les métadonnées (`_marc_source_label` est codé
en dur), lire une confiance dans les métadonnées (`narrow_pass` regarde le
préfixe du label), refuser une zone non validée.

Mesure faite le 2026-09-19 sur les atlas locaux (`build/marc`, identiques
au dataset HF) :

| Point | Atlas répondu | Courant max sur 24 h (prédit) |
|---|---|---|
| Cuxhaven (53,87 N 8,70 E) | ATLNE 2 000 m | 0,78 kt |
| Elbe devant Brunsbüttel | ATLNE 2 000 m | 0,09 kt |
| Helgoland | ATLNE 2 000 m | 0,54 kt |
| Texel (Marsdiep) | ATLNE 2 000 m | 0,49 kt |
| Skagerrak | ATLNE 2 000 m | 0,08 kt |
| Détroit de Douvres | MANE 250 m | 1,46 kt |
| Portland Bill | MANGA 700 m | 1,53 kt |
| Bergen, Gibraltar, Lisbonne | non couverts (SMOC) | |

Contrôle indépendant des hauteurs ATLNE contre les constantes TICON-3
(DGFI-TUM, CC BY 4.0, marégraphes GESLA-3, lues le 2026-09-19) [vérifié] :

| Marégraphe | M2 TICON-3 | M2 ATLNE (cellule voisine) | Écart |
|---|---|---|---|
| Cuxhaven (1917-2018) | 134,9 cm / 343,6° | 94,1 cm / 19,5° | −30 %, +36° (1 h 14 de retard) |
| Helgoland (2014-2020) | 106,0 cm / 311,1° | 93,7 cm / 321,2° | −12 %, +10° |

Le rapport d'un utilisateur (« sur l'Elbe l'heure de départ ne change pas
l'ETA ») est donc reproductible : à 2 km, la maille ATLNE devant
Brunsbüttel est un mélange terre-eau qui donne 0,1 kt, et PREVIMER n'a
jamais validé ATLNE en mer du Nord (le rapport de validation 2013 porte sur
les côtes françaises) [vérifié : `docs/marc_atlas_format.md`, citation
Pineau-Guillou 2013].

## 2. Direction confirmée, avec deux amendements

**Confirmé** : un seul format d'atlas harmonique (schéma 3, spec dans
`docs/harmonic_atlas_format.md`), un seul registry, un builder par source.
Le spike l'a éprouvé de bout en bout : `scripts/build_bsh_atlas.py` écrit le
format, et `MarcAtlasRegistry.from_directory()` charge le résultat sans
modification (`covers`, `predict_current_series` répondent). Le moteur n'a
pas changé.

**Amendement 1, le rang est une décision, pas une déduction.** Trier par
résolution suffirait ici (90 m < 926 m < 2 000 m) mais ne répondrait pas au
cas ATLNE : un atlas plus fin mais ancien, ou hors de sa zone validée, doit
pouvoir perdre. Le format porte donc un `rank` explicite décidé par le
builder (0 bassin, 1 plateau, 2 côtier, 3 estuaire/passe), et à rang égal la
résolution départage. Décision du 2026-09-20, en préparant les atlas
Copernicus : ATLNE passe du rang 0 au rang 1 (c'est un atlas de plateau
validé par PREVIMER), et les atlas régionaux Copernicus (NWS 1,5 km, IBI
3 km, MED 4,2 km) comme FES2014 (7 km) prennent le rang 0. Sans cela, NWS à
1,5 km aurait battu ATLNE à 2 km sur toute la façade française par la seule
résolution, alors qu'il n'y est pas validé et qu'il s'écarte de 10 à 40 %
du radar en baie allemande (`spike-cmems.md`). `migrate_atlas_metadata.py`
porte la décision.

**Amendement 2, `validity_bbox`.** Un atlas peut déclarer une boîte de
validité plus petite que son emprise. Hors de cette boîte, `covers` refuse
et passe au suivant. C'est le moyen de garder ATLNE en Atlantique et de le
retirer de mer du Nord dès qu'un meilleur atlas y existe, sans le rebâtir.

**Ce que je challenge** : l'idée que le monde entier passe par des
constantes harmoniques. Là où la marée est faible et la météo domine
(Baltique, Méditerranée, Skagerrak intérieur), un atlas harmonique est
inutile et un modèle de prévision (SMOC ou mieux) reste la bonne réponse.
Le format n'en souffre pas : il suffit de ne pas construire d'atlas là.

## 3. Inventaire des sources

Colonnes : emprise, résolution native, type (**CH** constantes harmoniques,
**ST** séries temporelles à analyser, **PT** points station, **PG** grille
de prévision), constituants, vertical (**DA** moyenné sur la verticale,
**S** surface), format, accès, volume, licence lue le 2026-09-19 (URL),
attribution, redistribution d'un dérivé (nos Parquet), statut.

### 3.1 Europe

| Source | Emprise | Résolution | Type | Constituants | Vert. | Format | Accès | Volume | Licence (URL) | Attribution | Dérivé redistribuable | Statut |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **BSH Strömungsvorhersagen** [vérifié, FTP et README lus] | mer du Nord 3 nm ; baie allemande, Frise N et E 0,5 nm ; Elbe 90 m ; Baltique | 5,6 km / 926 m / 90 m | PG, 15 min, 2 runs/jour, 2 à 3 jours | à analyser | S (0 à 5 m) | GRIB2 (u, v en m/s, param. 10-1-2/3) | FTP anonyme, sans clé | 55 Mo/jour pour les 8 zones allemandes | CC BY 4.0, `ftp://ftp.bsh.de/Stroemungsvorhersagen/LICENSE.txt` (daté 2026-08-03) ; la fiche GDI-DE du même modèle dit DL-DE-BY-2.0 | « Data provided by BSH, CC BY 4.0 », indiquer les modifications | oui | **OK, spike fait** |
| **CMEMS NWS 004_013** [vérifié via PUM et fiche produit] | 16 W à 13 E, 46 à 63 N | 1,5 km, 33 niveaux | PG horaire et 15 min, marée incluse, produit « detided » aussi | à analyser | S et 3D | NetCDF, toolbox `copernicusmarine` | compte gratuit | 1 an de u/v surface horaire sur la baie allemande ≈ 4 Go | Licence Copernicus Marine, `marine.copernicus.eu/user-corner/service-commitments-and-licence` : usage commercial, dérivés et redistribution autorisés | « Generated using E.U. Copernicus Marine Service Information; DOI » | oui | OK, pas d'identifiant en local |
| **CMEMS IBI 005_001** [vérifié] | 19 W à 5 E, 26 à 56 N | 1/36° (≈ 2,5 km), 50 niveaux | PG horaire (surface), 2 ans + 10 jours | à analyser | S et 3D | NetCDF | compte gratuit | idem | idem | idem | oui | OK |
| **CMEMS SMOC 001_024** [vérifié] | monde | 1/12° (8 km) | PG horaire ; `utide/vtide` = FES2014 sur grille 1/12° | FES2014 | S | NetCDF | compte gratuit ; via Open-Meteo sans clé | | idem | idem | oui | **dans la cascade** (fallback) |
| **NorKyst v3 800 m** [vérifié, spike du 2026-09-21] | 4,6 W à 37,6 E, 54,3 à 75,7 N | 800 m, 15 niveaux z, grille polaire stéréo, `u_eastward` / `v_northward` déjà tournés | PG horaire, agrégat `fou-hi/norkystv3_800m_m00_be` depuis le 2024-01-01 (la v2 2017-2025 est arrêtée) | analysé (Lofoten, 32 j) | S et 3D | NetCDF OPeNDAP `thredds.met.no` | sans clé | 1 an surface, bande côtière ≈ 20 à 30 Go | CC BY 4.0 (attribut `license` du jeu) / NLOD, page de licence MET | MET Norway | oui | OK |
| **Copernicus Arctique avec marée, ARCTIC_ANALYSISFORECAST_PHY_TIDE_002_015** [vérifié, spike du 2026-09-22] | latitude ≥ 41,6 à 57 N selon la longitude : Islande, Féroé, Norvège, Barents, Groenland | 3 km (2,86 km en Islande), grille polaire stéréo, `vxo` / `vyo` le long des axes | PG, 15 min, marée forcée aux frontières, 2018 à aujourd'hui | analysé (Islande, un an, 18 constituants) | S | ARCO zarr, toolbox `copernicusmarine` | compte gratuit | un an sur l'Islande : 2,6 Go horaires, 7 min | Licence Copernicus Marine (relue le 2026-09-22) | « Generated using E.U. Copernicus Marine Service Information; DOI » | oui | **OK, atlas islandais construit** ; à ne pas confondre avec le produit Arctique 002_001, détidé |
| **Marine Institute NE Atlantic ROMS** [vérifié, fiche geonetwork] | 18 W à 1 W, 48 à 58 N | 1,9 km, 40 niveaux ; 200 à 250 m Galway et Bantry | PG, depuis 2012 (pas de temps à confirmer) | à analyser | 3D | NetCDF ERDDAP | sans clé | non mesuré | CC BY 4.0, `data.marine.ie/geonetwork/…/ie.marine.data:dataset.3778` | Marine Institute | oui | OK |
| **DMI Open Data, DKSS** [vérifié via registre AWS ; page « terms » DMI en 404] | mer du Nord, Skagerrak, Kattegat, Baltique | non confirmée | PG, 4 runs/jour, 5 jours ; rétention 48 h | à analyser | S et 3D (52 niveaux) | GRIB (STAC), JSON (EDR) | clé API gratuite ; miroir S3 sans signature | non mesuré | CC BY 4.0, `registry.opendata.aws/dmi-opendata/` | DMI | oui | OK |
| **SMHI** [vérifié licence, données non confirmées] | Baltique, Kattegat | | PG | | | | sans clé | | CC BY 4.0 SE, `smhi.se/data/om-smhis-data/villkor-for-anvandning` | SMHI | oui | à clarifier (champs de courant ?) |
| **FES2014 courants** [vérifié, licence PDF lue] | monde | 1/16° (7 km) | CH | 34 (u, v, h) | DA | NetCDF | compte AVISO+ gratuit, FTP/THREDDS | ≈ 1 Go | Licence AVISO Issue 20 du 10/08/2026, `aviso.altimetry.fr/fileadmin/documents/data/License_Aviso.pdf` : version précédente = licence standard, commercial autorisé | citation produit + CNES/AVISO + lien licence + mention des modifications | oui (seule la redistribution en masse de l'original est soumise à autorisation, section 3.2) | **OK** |
| **FES2022 courants** [vérifié] | monde | 1/16° | CH | | DA | | sur demande, équipes scientifiques | | même licence, annexe A : non commercial | | non | **bloqué** (se libère à la version suivante) |
| **TPXO10-atlas** [vérifié] | monde | 1/30° | CH | | DA | | inscription | | académique / non commercial, `tpxo.net/tpxo-products-and-registration` ; licence commerciale via ModEM | | non | **bloqué** |
| **EOT20** [vérifié] | monde | 1/8° | CH | 17, hauteurs seulement | | NetCDF | SEANOE sans clé | 2 Go | CC BY 4.0 | | oui | sans courants |
| **Puertos del Estado SAMOA** [vérifié, FAQ lue] | Espagne, Gibraltar, Baléares | sub-km côtier | PG 3D, +72 h | | S et 3D | NetCDF THREDDS | sans clé | | FAQ `puertos.es/en/services/oceanography/faqs` : « under no circumstances is the transfer of the data to third parties permitted » | obligatoire | **non** | **bloqué** pour un dérivé publié |
| **UKHO ADMIRALTY** [vérifié, modèle de licence lu] | UK, Irlande, île de Man, Anglo-Normandes | | PT (3 000 stations de courant) | | | | abonnement payant | | licence commerciale ; « low-value » plafonnée à 1 port ≤ 1 an | | non | **bloqué** |
| **ABPmer Renewables Atlas** [vérifié] | UK | 1,8 km | CH (ellipses, pics) | | DA | shapefile | accord signé | | propriétaire ABPmer, `metadata.naturalresources.wales/…/EXT_DS121665` | | non | **bloqué** |
| **SSW-RS Écosse** [vérifié] | 13 W à 13 E, 48 à 62 N | FVCOM non structuré | ST horaire, réanalyse 1993-2019 | à analyser | S et 3D | NetCDF | inscription JASMIN | To | Open Government Licence UK, `marine.gov.scot/information/scottish-shelf-waters-reanalysis-service` | OGL | oui | à clarifier (volume, maillage) |
| **Rijkswaterstaat** [vérifié, page open data lue] | Pays-Bas | stations ; DCSM-FM via Matroos | PT, ST | | | API | Waterinfo sans clé ; Matroos mot de passe gratuit, 3 semaines | | « vrij inzien en hergebruiken », **aucun texte de licence** | non requise | oui, sans licence opposable | à clarifier |
| **NOC Atlas of Tides AMM7** [non confirmé : Zenodo en 504] | plateau NO européen | 7 km | CH | 115, hauteurs d'après la fiche NORA | | | Zenodo | | non lue | | | sans courants (probable) |
| **COSYNA radar HF** [vérifié, attributs ERDDAP lus] | baie allemande 5,9 à 9 E, 53,4 à 55,2 N | 2 km | ST 20 min, 2019-01 à 2022-10 | à analyser | S (0,3 à 2,5 m) | ERDDAP CSV/NetCDF | sans clé | 6 Mo par point sur 3 ans | CC BY 4.0 (attribut `license` du jeu NRT) | Hereon / COSYNA | oui | OK, **référence de validation** |
| **Pegelonline** [vérifié] | Allemagne | stations | PT hauteurs, 30 jours | | | REST JSON | sans clé | | DL-DE Zero 2.0, `pegelonline.wsv.de/gast/nutzungsbedingungen` | aucune | oui | OK, hauteurs seulement |
| **MARC PREVIMER** [vérifié] | 20 W à 15 E, 40 à 65 N | 2 km / 700 m / 250 m | CH | 17 à 38 | DA | NetCDF → Parquet | FTP Ifremer avec compte | 5,3 Go en Parquet | engagement de non redistribution du brut, citation Pineau-Guillou 2013 | obligatoire | brut non, dérivés tolérés (déjà servis par l'app) | **dans la cascade** |
| **SHOM C2D** [vérifié sur data.gouv.fr, édition NetCDF non confirmée] | cartouches françaises | 500 m à 20 km (30 m à 2 km dans l'édition NetCDF) | PT | séries relatives à la PM, coef 45 et 95 | DA | ASCII → Parquet | data.gouv.fr (fiche archivée), diffusion.shom.fr | | **Licence Ouverte 2.0** sur la fiche data.gouv.fr « Courants de marée des côtes de France (Manche/Atlantique), produit numérique » ; la recherche signale une édition NetCDF 2026 (DOI 10.17183/ATLASCOURANTS2D_NETCDF) sous la même licence, non lue par moi | « Source : Shom » + date | oui si la licence de l'édition téléchargée est bien la Licence Ouverte | **dans la cascade** ; découverte : les artefacts C2D pourraient aller dans le dataset public |
| **BSH WMS « Gezeitenstrom Positionen »** [vérifié par GetFeatureInfo] | côtes allemandes | points | PT, 13 pas horaires HW Helgoland −6 à +6 h, vive-eau et morte-eau | | | WMS | sans clé | | DL-DE-BY-2.0 | BSH | oui | OK, référence de validation |
| **WSV service SOS, courants Elbe** [vérifié, appels testés] | Elbe, stations LZ et D1 à D4 | points | ST 5 min, 1997 à 2025 selon station | | capteur 2,5 m au-dessus du fond | OGC SOS JSON | sans clé | | DL-DE Zero 2.0 | aucune | oui | OK, mesures ; non exploitées dans le spike |
| **TICON-3** [vérifié, fichier téléchargé] | marégraphes du monde | points | CH hauteurs | 40 | | texte | PANGAEA sans clé | 2,7 Mo | CC BY 4.0 | Hart-Davis et al. 2022 | oui | OK, contrôle de phase des hauteurs |

### 3.2 Hors Europe [recherche déléguée à un sous-agent, pages lues le 2026-09-19]

| Source | Emprise | Résolution | Type | Constituants | Vert. | Accès | Archive | Licence (URL) | Dérivé redistribuable | Statut |
|---|---|---|---|---|---|---|---|---|---|---|
| **NOAA CO-OPS harcon courants** [vérifié live sur `cb0102`] | côtes US, Alaska, Hawaï, Grands Lacs | stations, bins de profondeur | PT, CH | 37 | par bin | REST sans clé (`mdapi …/harcon.json?bin=N`) | permanent | domaine public, `tidesandcurrents.noaa.gov/disclaimers.html` | oui (attribution demandée, non obligatoire) | OK |
| **NOAA OFS** (CBOFS, DBOFS, TBOFS, GoMOFS, NGOFS2, SFBOFS, SSCOFS, CIOFS, WCOFS, lacs) [vérifié live S3, spike SSCOFS du 2026-09-21] | baies et façades US | 10 m à 14 km selon système (SSCOFS 163 m médian, SFBOFS 104 m) | PG 3D horaire, marée incluse ; NetCDF-4 non compressés, la surface se lit par requêtes Range | analysé (SSCOFS, 32 j, validé contre 8 stations CO-OPS) | S et 3D | S3 `noaa-nos-ofs-pds` sans clé, THREDDS | `noaa-nos-ofs-pds` depuis 2022-01 (SSCOFS depuis 2024-09) | NODD, `registry.opendata.aws/noaa-ofs/` : « can be used as desired » | oui | OK, 210 Mo par fichier de champs SSCOFS, 5 Mo lus par heure |
| **ECCC CIOPS East / West / Salish Sea** [vérifié live Datamart] | Canada atlantique et pacifique | 2 km ; Salish Sea 500 m | PG horaire, marée incluse, `SeaWaterVelocityX/Y` à 0,5 m et 3D | à analyser | S et 3D | HTTPS `dd.weather.gc.ca` sans clé | 30 jours | Open Government Licence Canada 2.0 + licence ECCC Data Services v2.1.1 (août 2026) | oui | OK, ≈ 1 Go/jour pour les 3 domaines en surface |
| **DFO WebTide** [vérifié : lien « terms » en 404, conditions génériques GoC lues] | Canada, Fundy, Arctique | maillage EF | CH (h, u, v) | 8 (non confirmé) | DA | téléchargement libre | statique | pas de licence propre ; conditions GoC : pas de redistribution commerciale sans autorisation écrite | **non** | **bloqué** |
| **CSIRO AusTEN** [vérifié] | plateau australien | non structuré, jusqu'à 500 m | CH (h, u, v) + 95 courantomètres | 11 | DA | CSIRO DAP sans clé | statique v3 | **CC BY-SA 4.0**, DOI 10.25919/q8dw-c732 | oui, mais share-alike | à clarifier (viral) |
| **eReefs GBR1/GBR4** [vérifié] | Grande Barrière | 1 km / 4 km, 44 niveaux | PG 3D horaire, marée TPXO incluse | à analyser | 3D | THREDDS sans clé | 2010-2024 | CC BY 4.0, `ereefs.org.au/outputs/open-access-datasets/marine-model-results` | oui | OK, To |
| **NIWA ZEE / LINZ** [vérifié partiellement] | Nouvelle-Zélande | | CH | 8 publiés | | aucun téléchargement ouvert trouvé | | Crown copyright (LINZ) ; NIWA non précisé | non confirmé | à clarifier, de facto fermé |
| **KHOA** [vérifié] | Corée | grille non confirmée | PG | | S | clé API gratuite data.go.kr | temps réel | KOGL type 1 (attribution, commercial OK) | oui | OK, effort élevé |
| **JODC** [vérifié] | Japon | points | ST | | | libre après recherche | long | politique IOC : non commercial | **non** | **bloqué** |
| **SANHO** [vérifié] | Afrique du Sud | | PT | | | publication | | reproduction interdite sans autorisation écrite | non | **bloqué** |
| Chili, Brésil, Chine, Portugal IH, Italie (Messine), Grèce (Euripe) | | | | | | | | aucune donnée ouverte de courant identifiée ; Messine : publication payante de l'Istituto Idrografico | | absents |
| HAMTIDE, DTU, TICON, ArcTiCA, GTSM/CDS, HYCOM | monde | | CH ou ST | | | | | hauteurs seulement, ou marée absente (HYCOM) | | sans courants |

Ce que je n'ai pas pu confirmer : la résolution du domaine DKSS « idw »
du DMI ; la disponibilité en open data des champs de courant SMHI et FMI ;
le pas de temps de l'ERDDAP du Marine Institute ; les constituants et le
format des bases WebTide ; la licence du NOC Atlas of Tides (Zenodo
injoignable) ; la licence AIMS pour les agrégats eReefs (la fiche NCI dit
CC BY 4.0, la page AIMS n'affiche rien).

## 4. Licences : le cas FES [vérifié, texte lu in extenso]

Licence AVISO Issue 20, effective le 10 août 2026, remplace l'Issue 19 de
février 2024. Points qui tranchent :

- Section 2.1 : licence « worldwide, royalty-free, non-exclusive,
  irrevocable » pour reproduire, partager et produire des dérivés « for any
  purpose, including commercial purposes ».
- Section 3.2 : interdiction de re-diffuser **l'original non modifié** via
  une plateforme de diffusion de masse sans autorisation. Ne s'applique pas
  aux dérivés (dit explicitement). Nos Parquet sont des dérivés.
- Section 3.3 et annexe A : **non commercial pour « Currents from the latest
  released version of the FES ocean tide model (currently FES2022) »**. Note
  de l'annexe : « Once a newer version is released, the restriction moves to
  that new version, and the previous version becomes available under the
  standard License terms (including for Commercial Use) ».
- Page FES2022 d'AVISO (lue le même jour) : « the FES2014 currents are now
  also delivered for any purpose under the standard licence » et « The
  FES2022 currents are not disseminated yet ».

Conclusion : **FES2014 courants = utilisable**, avec attribution (produit,
CNES/AVISO, lien vers la licence, mention des modifications), y compris
pour publier nos Parquet dérivés. **FES2022 courants = bloqué** jusqu'à la
sortie de FES2026 ou équivalent. Il faut un compte AVISO+ (formulaire, pas
de credential en local aujourd'hui).

Alternative sans compte AVISO : SMOC (Copernicus, via Open-Meteo) contient
`utide` et `vtide`, qui sont FES2014 rééchantillonné à 1/12°. Un mois
d'archive horaire de ces deux champs, analysé avec `harmonic_analysis`,
redonne M2, S2, N2, K1, O1, M4 à 8 km, sous licence Copernicus. C'est un
fallback mondial honnête, moins fin que FES2014 natif (1/16°), mais
constructible sans autre compte que Copernicus. Attention au quota
Open-Meteo : l'archive se fait par la toolbox Copernicus, pas par
l'API Open-Meteo.

Contrainte de projet à garder en tête pour toutes les sources : AGPL-3.0 +
sponsoring de marques. Toute clause « non commercial », « research and
education » ou « pas de cession à des tiers » est bloquante, ce qui exclut
TPXO, FES2022, WebTide (conditions génériques du gouvernement canadien),
JODC, Puertos del Estado, UKHO, ABPmer, SANHO. La CC BY-SA d'AusTEN n'est
pas bloquante pour l'usage, mais elle impose de publier le Parquet dérivé
sous CC BY-SA : à arbitrer, ce n'est pas une contamination de l'AGPL du
code, seulement du dataset.

## 5. Enjeux techniques d'agrégation

| Enjeu | Constat | Recommandation |
|---|---|---|
| **Grilles hétérogènes** (régulière BSH, curvilinéaire MARC, polaire NorKyst, non structurée AusTEN, SSW-RS) | Le runtime fait « cellule la plus proche » dans une tuile, il n'interpole pas. | Regrid **hors ligne** vers une grille régulière lat/lon au pas natif (ce que fait déjà `build_marc_atlas.py`, interpolation complexe pour les phases). Grille native conservée quand elle est déjà régulière (BSH). Nearest au runtime reste suffisant tant que la maille est ≤ à l'échelle des structures ; c'est la résolution de la source qui compte, pas l'interpolation. |
| **Convention de phase** | MARC, FES, NOAA harcon, AusTEN publient en phase Greenwich (UTC). NOAA publie aussi des « local » ; les tables SHOM papier sont en phase locale. | Un seul champ `phase_convention: greenwich_utc` dans le format ; un builder qui lit du local convertit `G = g + σ × Δt`. Pour les séries, l'analyse dans la convention du prédicteur garantit la cohérence par construction (test d'aller-retour exact). |
| **Unités** | m/s partout dans les modèles ; nœuds dans NOAA harcon ; cm/s parfois. | SI dans l'atlas, nœuds au runtime. Une seule constante de conversion, déjà en place. |
| **Nommage des constituants** | `Mf`/`MF`, `Mu2`/`MU2`, `La2`/`LAM2`, `Ki1`/`CHI1`, NOAA `RHO`/`RO1`, `LAM2`/`LDA2`. | Noms canoniques NOC-60 dans les nouveaux atlas ; table `ALIASES` étendue à la demande (NOAA `RHO`, `LDA2`, `2MK3`, `M8` inconnus aujourd'hui, à ajouter quand NOAA entre). |
| **Nombre minimal de constituants pour le routage** | Sur un plateau à marée semi-diurne, M2 + S2 + N2 + K1 + O1 donnent > 95 % de la variance ; M4 (+ MS4, M6) comptent dans les estuaires pour l'asymétrie flot/jusant (Elbe : flot plus court et plus fort). | Minimum **8** : M2, S2, N2, K2, K1, O1, M4, MS4 ; **14** confortable (+ P1, Q1, MN4, M6, 2N2, NU2). Au-delà, rendement décroissant pour un ETA à la demi-heure. |
| **Sources sans constantes (séries)** | Rayleigh : 15 jours pour S2, 29 jours pour N2, 183 jours pour K2 et P1, 1 an pour SA. Un modèle de prévision porte aussi la météo. | Archiver **≥ 1 an** pour un atlas définitif ; **≥ 29 jours** pour un atlas utilisable (M2, S2, N2, K1, O1, M4, MS4 ; K2 et P1 inférés). Coût : `GridAnalysis` en flux, ~10 s par million de cellules-jours sur un portable ; 1 an d'Elbe 90 m ≈ 20 minutes. Qualité : la moyenne `z0` n'a de sens qu'au-delà de 30 jours (`mean_is_weather`). `utide` n'est pas nécessaire : le module maison partage le code du prédicteur, ce qu'`utide` ne fait pas (conventions V0 différentes, déjà documenté). |
| **Estuaires à débit fluvial (Elbe)** | Le débit se voit dans la moyenne et dans l'asymétrie ; un atlas harmonique fige une moyenne. À Cuxhaven, le hold-out montre 0,18 kt de biais sur la vitesse sans la moyenne, 0,16 avec. | Stocker `z0_u_ms`/`z0_v_ms` (déjà), ne pas les appliquer au runtime (déjà le cas), documenter dans la légende que les crues ne sont pas dans l'atlas. Niveau 2 : un correctif de débit via Pegelonline (hauteur à Neu Darchau) hors périmètre. |
| **Datum des hauteurs** | MARC : anomalie autour de la moyenne d'analyse ; BSH : pas de hauteurs dans le produit courant ; FES : hauteurs autour du niveau moyen. | `datum: msl_analysis` + `z0_hydro_m` par cellule (calcul 19 ans, déjà fait pour MARC). Les atlas de courants seuls déclarent `datum: null`. |
| **Recouvrements et priorité** | Trois critères possibles : résolution, ancienneté, rang explicite. | **Rang explicite** décidé par le builder (section 2), résolution en départage, `validity_bbox` pour amputer une emprise. L'ancienneté n'est pas un critère en soi : des constantes harmoniques ne vieillissent pas, un modèle sans validation locale si. |
| **Raccord aux frontières** | Bascule brute d'un atlas à l'autre ; deux atlas cohérents (BSH 90 m et 926 m) donnent des écarts de 10 à 20 % à la frontière, deux atlas incohérents (ATLNE et BSH) donnent un saut. | Accepter le saut tant que la frontière est en eau libre ; fusionner les emprises d'une même source hors ligne (les quatre tronçons Elbe en un atlas) ; envisager plus tard une pondération sur 1 km au runtime, hors format. |
| **RAM et disque sur le Space** | Lecture par tuile, LRU 128 : la RAM ne dépend pas de la taille totale. Le disque, si. `coverage_cells()` ouvre un footer par tuile au démarrage (2,4 s mesurées sur ATLNE). | Mettre les atlas CC BY dans un dataset public séparé et ne monter que ce qui sert. Europe complète à 1 km ≈ 600 Mo, monde côtier ≈ 5 Go : le Space actuel encaisse l'Europe ; le monde demande un stockage objet ou une sélection par région (section 7 de la spec). |
| **Versioning** | `build_at`, commit du builder, sha256 des entrées, date de lecture de la licence dans `metadata.json` (spec section 8). | Un build = un répertoire immuable ; un dataset HF taggé par mois. |

## 6. Carte interactive

Deux rendus, générés par `scripts/build_tidal_world_map.py` : la page « Les
courants » du site (`/methodologie/courants`, `packages/web`,
`src/routes/CurrentsPage.tsx` et `src/currents/`), qui lit des fichiers écrits
sous `public/methodologie/tidal/` par l'option `--web-dir`, et la page autonome
`docs/tidal-world/map/index.html` (Leaflet, `data.js`, toutes les couches de
travail).

**La page du site** répond à une question d'un marin : à quel point se fier au
courant annoncé ici. La fiche ne donne pas de valeur : elle est dans les
prévisions du spot, à un toucher de là. La couleur (dégradé violet, 0 à 5 kt)
dit la vitesse ; une pastille posée sur chaque passe évaluée dit la confiance ;
« Inconnu » est hachuré. Elle lit quatre choses :

- `raster/rasters.json` et ses images : le courant maximal des atlas servis,
  recoloré selon le thème. Aucune valeur affichée ne vient d'un pixel. De près,
  la carte trace le contour des cellules de la source, d'après `rows` ;
- `raster/sources.json` : le modèle mondial, peint sous les atlas (l'Europe
  d'abord, le reste du monde seulement pour qui s'y déplace), et les images du
  SHOM et du modèle mondial que la liste des sources montre à l'ouverture de
  leur ligne ;
- `passes.json` et `served_sources.json` : les passes avec leur
  confiance et leur pointe (qui ne sert qu'à choisir la pastille gardée quand
  plusieurs se chevauchent), les sources classées par surface servie. Sans ces fichiers, la
  page se passe des pastilles et des décomptes ;
- `/api/v1/marine/marc/explain` pour le point touché : la source, la
  confiance ou la raison d'un courant inconnu, telles que le serveur les donne ;
- `/api/v1/marine/marc?parts=1` pour ses 48 prochaines heures : le courant et,
  dans `parts`, la marée, le courant général et la dérive des vagues, poids déjà
  compté, dont la somme vectorielle est le courant.

Les autres couches écrites par `--web-dir` (`gazetteer`, `status`, `objective`,
`strong_general`, `negligible`, `coverage_built`, `sources`) servaient la carte
à quatre couleurs, retirée du site : le web ne les lit plus.

**La carte de travail : quatre couleurs** (demande du 2026-09-20), selon les
statuts calculés par `zone_status()` et `pass_status()` :

- **vert, couvert** : une source de marée à 5 km ou plus fin sert la zone
  (SHOM, MARC dans sa zone validée, atlas construits BSH et Copernicus) ;
  pour une passe, 1 km ou plus fin ;
- **orange, cible identifiée** : pas couvert, mais une source en licence
  ouverte du registre (`status: ok`, grille de modèle ou constantes
  harmoniques, résolution 5 km ou mieux, 1 km ou mieux pour une passe)
  existe à cet endroit ;
- **violet, données fermées ou à clarifier** : pas couvert, et les seules
  sources connues sont `blocked` ou `clarify` (UKHO, Puertos del Estado,
  SSW-RS, Rijkswaterstaat) ;
- **rouge, aucune source connue** : rien dans le registre (Messine, Euripe,
  Bosphore, Dardanelles).

Les sources d'emprise mondiale (FES, TPXO) ne colorent jamais une zone :
elles sont le dernier étage de la cascade, pas une cible. Une source ouverte
sans résolution déclarée (DMI DKSS) peut colorer une zone en orange, pas une
passe. Les atlas construits mais pas encore publiés dans le dataset (BSH,
Copernicus) comptent comme couverts : leur publication fait partie de la
liste de merge, sinon la carte promet plus que le serveur.

Entrées du script :

- `sources.geojson` : **le registre de référence** (52 sources au 2026-09-22, une fiche
  par source avec licence, URL, date de lecture, accès, effort, étape) ;
- `coverage_current.geojson` : SHOM C2D (boîtes des 40 cartouches), MARC
  (7 emprises, tuiles réelles coupées à la boîte de validité), atlas
  construits (`bsh/atlas`, `cmems/atlas`, couche `built`), SMOC ;
  recalculé depuis `build/` quand il est présent ;
- `mask_atlne.geojson` : **masque calculé** des zones où le courant tidal
  maximal dépasse 0,5 et 1,5 kt, par `scripts/build_tidal_world_mask.py`
  depuis ATLNE (2 km, Atlantique nord-est) ;
- `mask_fes.geojson` : le même masque, mondial, depuis l'atlas FES2014
  construit par `scripts/build_fes_atlas.py` (compte AVISO créé le
  2026-09-20, archives de courants téléchargées, 16 constituants, 1/16°) ;
- `gazetteer.geojson` : passes, raz et estuaires, avec le courant de
  vive-eau typique et le statut « source ouverte » ;
- `build/natural_earth/ne_10m_ocean.geojson` (Natural Earth 10 m, domaine
  public, téléchargé depuis le miroir `nvkelso/natural-earth-vector`, non
  versionné) : les quatre couleurs sont coupées à l'océan, parce que les
  grilles régulières MARC portent des valeurs extrapolées sur la terre et
  qu'un pixel FES de 7 km chevauche la côte. À chaque endroit, seul le
  masque de l'atlas le plus fin compte (`layered_mask`) ; les plus grossiers
  ne servent qu'en dehors de l'emprise réelle des cellules des plus fins
  (le trait `threshold_kt: 0` que le builder de masques écrit ; l'emprise en
  tuiles de 0,5° rendait le canal de Bristol « calme » parce que MANGA y a
  quelques cellules) ;
- `scripts/build_tidal_world_raster.py` : le courant le plus fort de chaque
  cellule des atlas servis, additionné comme le fait le serveur (marée, part du courant
  général, part des vagues : `--parts`, le fichier de
  `fetch_global_parts.py <dossier> 2026-03-01 15`), en une image PNG 8 bits par atlas à sa maille
  native (valeur `1 + 40 × kt`, lignes rééchantillonnées en Mercator, atlas
  grossier effacé sous les cellules d'un atlas plus fin). L'image suit les
  règles du serveur : son masque de terre et non le trait Natural Earth brut,
  qui met à terre le sud du goulet de Brest, son emprise de chaque atlas, et
  pour un atlas côtier la cellule vivante la plus proche plutôt qu'un atlas
  plus grossier ; la valeur 1 y marque l'eau morte, où il répond « inconnu ».
  La page coupe le reste au trait de côte de son fond. La page colore les
  pixels en continu de 0,5 à 5 kt et lit la valeur sous le clic. Les polygones
  par tranches, simplifiés à 500 m, faisaient des facettes à l'échelle d'une
  passe ; le raster est la donnée telle quelle ;
- `scripts/fetch_global_max_current.py` puis `scripts/build_source_pictures.py` :
  la même mesure (l'heure la plus forte de 15 jours) pour les deux sources qui
  ne sont pas des atlas. En Europe, le même calcul sur la marée du modèle mondial ; hors de cette zone,
  son courant total, lu chez Copernicus. Chaque case garde sa valeur ;
  le long des côtes, une case vide prend celle de sa voisine en mer, comme le
  fait le serveur. À relancer quand la cascade change ;
- `--shipped-from https://…hf.space` : la liste des atlas servis est lue sur
  le serveur (`/api/v1/marine/marc/coverage`), la même que la page lit au
  chargement pour badger « dans la cascade » dans le registre. Sans
  serveur, `--shipped` donne la liste à la main.

Sorties : `coverage_current.geojson`, `gaps.geojson` (gazetteer enrichi du
statut et de la meilleure source, polygones du masque sans source fine),
`status.geojson` (les quatre statuts), `data.js`. Avec `--write-gaps`, le
script réécrit aussi le cliché des passes dont le moteur retire le courant ou
avertit (`openwind_data/currents/tidal_gaps.geojson` et sa copie
`packages/web/src/domain/tidalGaps.json`, identiques) : les passes sans source
SHOM ou MARC à 1 km ou plus fin, et celles où une source servie a été mesurée
trop faible. Le masque à 1,5 kt n'y est plus depuis le 2026-12-23, il ne sert
qu'à la carte.

**Marée négligeable (2026-09-23).** Autour de la Suède, aucun atlas ne répondait : Copernicus NWS couvre le Kattegat et l'Øresund jusqu'à 13° E mais la marée y reste sous 0,2 kt, seuil sous lequel le builder écarte les cellules, et la Baltique n'avait aucune source. La carte montrait donc un vide qui se lisait comme un manque de données. Un mois du produit Copernicus Baltique (`cmems_mod_bal_phy_anfc_PT1H-i`, 1 nm, marée incluse : Copernicus en publie une version détidée à part) a été analysé avec `--min-speed-kt 0` pour la carte seulement, dans `build/cmems_bal/atlas_maponly/`, hors des motifs d'atlas construits : médiane 0,22 kt au Kattegat, 0,13 kt dans les Belts et l'Øresund, 0,07 kt en Baltique, 0,09 kt en Botnie, jamais plus de 0,85 kt hors de l'estuaire de l'Elbe. FES2014, qui y annonce 1,5 à 2 kt, se trompe à 7 km. Le mask builder écrit `map/negligible_bal.geojson`, et `negligible_tide()` en tire la couche « marée négligeable » (étendue des cellules, moins les zones à 0,5 kt, moins la couverture servie, coupée à l'océan), exportée en `negligible.geojson` et dessinée en gris. L'atlas n'est **pas servi** : il remplacerait le courant global SMOC, qui porte les vrais courants de vent de l'Øresund, par une marée quasi nulle.

La même couleur, « couvert, marée non significative », couvre ensuite tout ce qu'un modèle **servi** calcule sans marée, **sans rien télécharger** : les atlas ne gardent que les cellules à 0,2 kt ou plus, donc le domaine mouillé du modèle moins ses cellules gardées est exactement là où il a trouvé moins que ça. `scripts/build_tidal_domain.py` lit ce domaine dans le masque terre-mer d'un seul fichier brut par modèle (`map/domain_<modèle>.geojson` : Copernicus MED, IBI, NWS, Arctique Islande, les huit boîtes NorKyst), et `negligible_tide()` en retire les étendues de cellules des masques servis puis la terre. Résultat du 2026-09-23 : 421 degrés carrés, la Méditerranée ouverte, le Kattegat, les fjords norvégiens calmes, le large islandais, plus la Baltique mesurée. Fichier web `negligible.geojson`, 83 ko compressés.

**Retiré le 2026-12-23.** La nouvelle page « Les courants » ne dessine plus cette couche : `--web-dir` n'écrit plus que `passes.json` et `served_sources.json`, et `negligible_tide()` est sortie du script avec les six autres copies (gazetteer, registre, statuts, zone objectif, emprises construites, boîte de Gibraltar). `negligible_bal.geojson` et les `domain_*.geojson` restent dans `map/`, comme trace de la mesure.

Chaque passe du cliché porte aussi `unresolved_by` : les libellés des atlas
à 1 km ou plus fin (construits ou servis, tous ceux dont l'emprise contient
la passe ; les plus grossiers sont déjà `medium` par leur maille) dont le
courant maximal reconstruit à 3 km de la passe reste **sous la moitié du
courant de vive-eau publié** par le gazetteer, ou qui n'y ont aucune cellule.
C'est la mesure qui remplace toute liste de largeurs de passes : NorKyst
800 m lit 0,3 kt à Saltstraumen (8 kt publiés, le chenal de 150 m est de la
terre dans la grille), MARC MANGA 700 m lit 0,04 kt au raz de Lundy et
0,5 kt aux Shoots de la Severn et dans le canal de Bristol, à la lisière de
son domaine où Copernicus NWS voit 4 à 5 kt. Au runtime, `confidence_for_leg`
rétrograde une source fine à `medium` sur toute étape dont un point passe à
moins de 3 km d'une passe qui la liste (le milieu d'une étape de 10 nm est à
9 km du chenal qu'elle traverse, la distance se mesure au point le plus
proche de l'étape), et le moteur retire le courant de ces étapes et lève
`currents.unknown`. Le rayon de 3 km, le même que la zone aveugle du
runtime, absorbe un point de gazetteer posé à côté de l'axe du chenal : à
1,5 km de l'ancien point du chenal du Four (déplacé dans le chenal le
2026-12-22), FINIS 250 m ne lisait que 1,8 kt contre « ~5 » publiés, à 3 km
il lisait 3,7 kt et n'était pas listé. Une passe résolue
par l'atlas servi n'est jamais listée pour lui (Raz de Sein, Fromveur, Elbe
à 90 m). Sur la carte, une passe dont la meilleure source servie est aveugle
n'est plus comptée comme couverte : Saltstraumen repasse en rouge sous
NorKyst, Lundy et les Shoots en violet sous MANGA.

**Passes sous-estimées (2026-12-22).** Le
critère ci-dessus absout un chenal lent dès qu'un courant fort passe à moins
de 3 km. Le script en mesure donc un second, `underestimated_passes()` : le
maximum que la source **répond** à moins de 500 m de la passe reste sous 60 %
du courant publié (`UNDERESTIMATED_RADIUS_KM`, `UNDERESTIMATED_RATIO`). Il
interroge les registres du serveur, règles de service comprises, pour chaque
source servie, SHOM et atlas grossiers inclus ; SMOC, absent de `build/`, n'est
pas mesuré. La quinzaine de calcul culmine au coefficient 100 à Brest, un
peu plus que la vive-eau moyenne (95). Le cliché porte alors une entité `underestimated_pass` par
passe, avec `underestimated_by` (`{libellé: rapport}`), et `gaps.geojson` le
rapport de toutes les sources (`source_ratio`). Exemples : 2 % à la barre
d'Étel sous SUDBZH 250 m, 16 % à la Citadelle de Lorient, 11 % à Kyle Rhea sous
Copernicus NWS.

Ces entités ont leur propre `kind` parce qu'une entité `pass` fait **retirer**
le courant de toute source grossière à moins de 3 km, sauf celles que la passe
nomme dans `served_by`. Le gazetteer décide passe par passe (`served_by`, ou
`engine: warn` pour une passe qui avertit sans rien retirer) ; le tableau des
décisions est dans [`zones-inconnues.md`](zones-inconnues.md), et un test fige
l'empreinte de ce que le moteur retire.

Ce qui s'en sert : le calcul de passage (notice `currents.underestimated`), l'API (`underestimated` dans `/marine/marc` et `/explain`),
la fiche du spot, qui applique la même règle à sa copie du cliché
(`findUnderestimatedPass` ; `underestimated_points.json` est lu par les deux
tests), et la carte publique. Celle-ci peint en brun une passe que la cascade
sert au point même avec moins de 60 % du courant publié
(`mark_underestimated()`), sauf là où l'application n'affiche aucune valeur.
Décision par passe : `docs/tidal-world/zones-inconnues.md`.

**Confiance et couche des passes (2026-12-23).** La référence d'une passe est la
borne haute du courant publié (`max_spring_high_kt`), pas `max_spring_kt`, que
`unresolved_by` garde seul. `--write-gaps` écrit aussi
`openwind_data/currents/current_confidence.json` (passes et zones mesurées, lu
par le serveur), et `--web-dir` deux fichiers que la page affiche :
`passes.json`, la réponse du serveur à chaque passe (source, courant maximal
annoncé, confiance ou « inconnu »), et `served_sources.json`, l'étendue et les
passes de chaque source servie. Les deux sont identiques d'une génération à
l'autre tant que les atlas ne changent pas, et un test compare `passes.json` à
`/marine/marc/explain`. Ordre : `score_currents.py`, puis ce script avec les
deux options.

**Masques « là où les courants comptent »** : reconstruction horaire sur
15 jours de chaque cellule d'un atlas, maximum, rastérisation, fermeture
morphologique, vectorisation. Le masque ATLNE est juste là où ATLNE l'est
et ne voit pas une passe plus étroite que 2 km ; le masque FES2014 couvre le
monde à 7 km et voit encore moins fin. Le gazetteer complète donc les deux
(Saltstraumen, Corryvreckan, Menai).

Le gazetteer compte 111 entrées : 88 du 2026-09-19 (recherche déléguée) et
23 passes européennes du 2026-12-22, chacune lue à la source citée (NGA
Pub. 141, 142, 143 et 191, port de Nantes, guides de plaisance). Confiance
haute pour 26 d'entre elles issues de services hydrographiques ou de
publications revues, moyenne pour 59, basse pour 26. Une passe sans chiffre
lu n'entre pas : Calf Sound (île de Man) attend sa source. Trois entrées
sont marquées « non tidal » (Bosphore, Dardanelles, mascaret du Qiantang)
pour ne jamais être traitées comme des raz. Aucun chiffre du gazetteer
n'est une donnée de navigation.

Piste à confirmer pour la France : si l'édition NetCDF du SHOM Courants 2D
est bien sous Licence Ouverte 2.0, le masque France se calcule directement
depuis la vitesse maximale au coefficient 95 de chaque maille, à 250 m en
Iroise, sans analyse harmonique, et remplace avantageusement le masque
ATLNE sur la façade.

## 6b. Masque de terre côté API

Les grilles régulières MARC portent des valeurs extrapolées quelques
kilomètres à l'intérieur des terres, et le registry accepte une cellule à
5 km du point demandé : un clic sur Guipavas, à 5 km de l'Elorn, recevait
un atlas à 700 m et 0,3 kt. Depuis le 2026-09-21, `scripts/build_land_mask.py`
rasterise le trait de côte Natural Earth 10 m (domaine public) sur la zone
objectif à 1 km, toute case touchant l'océan est mer, la mer est dilatée de
deux cases (un port, une embouchure, un trait un peu décalé restent en mer),
et le reste est terre : `land_mask.npz`, 100 ko, à déposer à la racine du
dataset à côté des fichiers SHOM. `openwind_data.currents.land_mask.LandMask`
le lit en numpy pur ; `/api/v1/marine/marc` (et le lot) répondent
`{"covered": false, "land": true}` plus de 2 km à l'intérieur des terres,
sans lire aucun atlas ; hors du masque ou sans fichier, rien ne change. Les
tronçons d'un passage ne sont pas filtrés : ils sont en mer par
construction, et un point d'escale dans un port doit garder son courant.
Vérifié : Guipavas, Rennes, Nantes, Bordeaux, Paris à terre ; rade de Brest,
Moulin Blanc, Vieux-Port de Marseille, La Rochelle, Cuxhaven, Brunsbüttel en
mer.

## 7. Spike BSH, en bref

Détails, méthode, chiffres et limites dans [`spike-bsh.md`](spike-bsh.md).

- Source choisie : BSH, parce que c'est la seule source qui couvre l'Elbe
  à 90 m et la baie allemande à 0,5 nm **sans compte** et en CC BY 4.0 ;
  CMEMS NWS aurait donné 1,5 km avec un compte que je n'ai pas.
- Chaîne : `archive_bsh_currents.py` (FTP → archive locale + manifeste) →
  `build_bsh_atlas.py` (pour chaque instant le fichier au délai le plus
  court, analyse en flux, inférence des constituants non résolus depuis
  ATLNE, écriture au format standard) → `validate_bsh_atlas.py`.
- Résultat : 4 atlas (Elbe extérieure 90 m, Cuxhaven-Brunsbüttel 90 m,
  baie allemande intérieure et étendue 926 m), 34 Mo, construits en moins
  de 8 s chacun à partir de 3 à 5 jours d'archive.
- Validation indépendante (radar HF COSYNA, 3 ans, 6 points au large) :
  M2 de l'atlas BSH à 0 à 19° de phase des observations (moins de 40
  minutes), 1 à 21° d'inclinaison, +6 à +23 % d'amplitude ; ATLNE : −21 à
  −39 % d'amplitude, +8 à +37° de retard. Hold-out d'une journée : RMSE
  vectoriel 0,61 kt sur Cuxhaven-Brunsbüttel (skill 0,76) contre 1,07 kt
  pour ATLNE (skill 0,26) et 1,24 kt sans courant ; jusant de 4,6 kt en
  rade de Cuxhaven dans la prévision, 3,5 kt dans l'atlas, 0,9 kt dans
  ATLNE.
- Limite majeure : trois jours ne résolvent que M2, K1, M4, M6 ; S2, N2, K2
  et le reste sont inférés depuis ATLNE, donc la modulation vive-eau /
  morte-eau vient d'ATLNE. Il faut l'archive d'un mois pour S2 et N2, d'un
  an pour le reste. D'où le workflow.

## 8. Refacto du registry, décrit sans être fait

Le registry lit déjà les atlas BSH. Pour être générique, trois changements,
tous petits, aucun ne touchant les contrats MCP :

```diff
--- a/packages/data-adapters/src/openwind_data/currents/marc_atlas.py
+++ b/packages/data-adapters/src/openwind_data/currents/harmonic_atlas.py
-class AtlasMeta:
+class AtlasMeta:
     name: str
     rank: int
     resolution_m: int
+    source_short: str          # metadata["source"]["short"], "marc" par défaut
+    zone: str                  # metadata["zone"], name.lower() par défaut
+    confidence: str            # metadata["confidence"], "high" par défaut
+    validity_bbox: tuple | None  # metadata["validity_bbox"], None par défaut
+
+    @property
+    def source_label(self) -> str:
+        return f"{self.source_short}_{self.zone}_{self.resolution_m}m"

 def covers(self, lat, lon):
-    candidates = [a for a in self.atlases if _bbox_contains(a.bbox, lat, lon)]
+    candidates = [
+        a for a in self.atlases
+        if _bbox_contains(a.bbox, lat, lon)
+        and (a.validity_bbox is None or _bbox_contains(a.validity_bbox, lat, lon))
+    ]

--- a/packages/data-adapters/src/openwind_data/currents/router.py
-        source_label = _marc_source_label(atlas.name, atlas.resolution_m)
+        source_label = atlas.source_label

--- a/packages/data-adapters/src/openwind_data/currents/narrow_pass.py
-    if source.startswith("shom_c2d_") or source.startswith("marc_"):
-        return "high"
+    # la confiance vient des métadonnées de l'atlas, transmise avec le label
```

Plus un renommage `MarcAtlasRegistry` → `HarmonicAtlasRegistry` avec alias
de compatibilité, et un script de migration des sept `metadata.json` MARC
vers le schéma 3 (ajout de `source`, `zone`, `confidence`, conventions), sans
rebuild. La confiance par point demande de faire circuler `confidence` à
côté de `current_source` dans `SeaPoint`, ou de la déduire du label via une
table lue au chargement ; la seconde option ne change aucun schéma.

Ce qui ne bouge pas : `ShomC2dRegistry` (format à part, séries relatives à
la PM), `harmonic.py`, les tools MCP, l'API REST.

## 9. Roadmap

Priorité = usage réel × force du courant × disponibilité open data × 1/effort.

| Étape | Zone et source | Pourquoi | Effort | Critère de « done » | Passage-test |
|---|---|---|---|---|---|
| **1** | **Allemagne : BSH** (baie allemande 926 m, Elbe 90 m, Frise 926 m) | premier pays d'usage, courants 2 à 4 kt, source sans clé, spike validé. **Publié dans le dataset le 2026-09-20** (quatre atlas du spike, 3 à 5 jours d'archive, M2 K1 M4 M6 résolus, S2 N2 inférés d'ATLNE) : le Space dev répond `bsh_db_926m` à Helgoland et `bsh_ausalt_90m` en rade de Cuxhaven. **Reconstruit le 2026-12-22** sur deux mois d'archive (S2 et N2 résolus, runs de 12 UTC de l'Elbe remis à leur date, voir `spike-bsh.md`). | S (fait) + archive | atlas ≥ 29 jours (S2, N2 résolus) dans le dataset public ; `bsh_cuxbru_90m` répond à Cuxhaven ; ATLNE amputé de la mer du Nord par `validity_bbox` ; ETA Cuxhaven → Helgoland varie de ≥ 1 h selon l'heure de départ | Cuxhaven → Helgoland (26 nm) ; Cuxhaven → Brunsbüttel (16 nm dans le chenal) |
| **2** | **Monde : FES2014 courants** (compte AVISO créé le 2026-09-20, 4,4 Go d'archives téléchargées, `scripts/build_fes_atlas.py`) | remplace SMOC 8 km météo-dépendant par un vrai atlas tidal mondial ; débloque le masque mondial | M (atlas et masque construits en local) | atlas mondial 1/16° dans le dataset public, rang 0 ; ATLNE ne sert plus qu'en Atlantique | Cherbourg → Alderney (raz Blanchard, comparaison SHOM) ; Cook Strait NZ (sanity) |
| **3** | **UK, Irlande, mer du Nord, Manche : CMEMS NWS 1,5 km** (compte Copernicus créé le 2026-09-20, `scripts/build_cmems_atlas.py`). **Publié dans le dataset le 2026-09-20 au soir**, avec IBI et MED. | deuxième bassin d'usage probable ; Solent, Portland, Douvres, Pentland, Irlande à 1,5 km ; couvre aussi les Pays-Bas et le Danemark | M (un an d'archive horaire = 37 Go pour le domaine entier, 3 Go par mois ; un an de baie allemande analysé et validé contre le radar, voir `spike-cmems.md`) | atlas NWS rang 0 (un atlas MARC ou BSH gagne toujours dessus) ; masque Europe recalculé dessus | Cowes → Cherbourg ; Ramsgate → Dunkerque ; Dun Laoghaire → Holyhead |
| **3b** | **Ibérie, Maroc, Canaries : CMEMS IBI 3 km ; Méditerranée jusqu'à Israël : CMEMS MED 4,2 km** (même compte) | ferme la zone objectif au sud et à l'est ; la Méditerranée ne garde que les cellules où la marée dépasse 0,2 kt (Gibraltar, Messine à la maille près, Venise) | M (même chaîne, 47 + 28 Go d'archive) | atlas IBI et MED rang 0 ; Gibraltar répond `cmems_ibi_*` | Tarifa → Ceuta ; Marseille → Porquerolles (doit rester sur SMOC ou vide, marée négligeable) |
| **4** | **Norvège : NorKyst v3 800 m** (`scripts/build_norkyst_atlas.py`, spike du 2026-09-21 dans `spike-norkyst.md`). **Publié dans le dataset le 2026-09-21 au soir** : huit atlas d'un an du Skagerrak au cap Nord (35 Go téléchargés en 8 h 45, 264 000 cellules, 72 Mo, 18 constituants sans inférence, rang 1, `medium`) ; Moskstraumen 3,3 kt, Rystraumen 5,3 kt, Saltstraumen absent de la grille et inscrit comme passe non résolue ; **Danemark : DMI DKSS** (clé gratuite à créer) | courants forts localisés (Lofoten), source sans clé, CC BY 4.0 ; Copernicus NWS s'arrête à 63 N | M (fait : un an par boîte côtière = 3 à 10 Go et 45 min à 2 h 30, 35 Go au total) | atlas 800 m rang 1 en boîtes côtières avec `validity_bbox` (l'emprise descend à 54,3 N sur BSH et la Baltique), `confidence medium` écrite par le builder **et lue par le moteur** (aujourd'hui déduite du suffixe du libellé) ; Saltstraumen documenté comme non résolu (gazetteer) et courant inconnu à moins de 3 km des passes non résolues | Bodø → Lofoten ; Skagen → Göteborg |
| **4b** | **Islande : Copernicus Arctique avec marée, 3 km** (`scripts/build_cmems_arctic_atlas.py`, spike du 2026-09-22 dans `spike-cmems-arctic.md`). **Publié dans le dataset et servi par le Space dev le 2026-09-22 au soir** (Látraröst répond `cmems_iceland_3000m`) ; plus aucune zone de plus de 1,5 kt non couverte dans la zone objectif, seules restent des passes : `CMEMS_ARC_ICELAND`, un an (2025-09-20 au 2026-09-19) en 7 minutes et 2,6 Go, 16 652 cellules, 9,3 Mo, 18 constituants sans inférence, rang 0, `medium` ; Látraröst 3,0 kt reconstruits, hauteur M2 à Reykjavik à −10 % et −1,2° de TICON-4, courant M2 à 1,07 fois FES2014 (médiane) | les deux seules zones rouges de la zone objectif (Westfjords autour de Látrabjarg, cap oriental) ; aucune autre source ouverte plus fine que FES en Islande | S (fait) | atlas publié dans le dataset ; zones islandaises en vert sur la carte ; Breiðafjörður intérieur (terre à 3 km) inscrit au gazetteer comme passe non résolue | Reykjavik → Ísafjörður (par Látrabjarg) |
| **5** | **Amérique du Nord : NOAA OFS + ECCC CIOPS** (`scripts/build_ofs_atlas.py`, spike du 2026-09-21 dans `spike-noaa-ofs.md` : SSCOFS Salish Sea, FVCOM 163 m médian lu par requêtes HTTP Range dans des NetCDF non compressés, 32 jours en 24 minutes, atlas 200 m de 15 Mo, M2 à 0,77 à 1,22 fois les huit stations CO-OPS de la boîte, maxima à 0,84 à 0,97 aux Narrows, Bush Point et Rosario ; FES ne répond pas dans Puget Sound, l'inférence K2/P1 se fait depuis une station CO-OPS) | domaine public, S3 sans clé, archive depuis septembre 2024 pour SSCOFS ; Salish Sea 200 m ; baie de Fundy 700 m par GoMOFS (chemin ROMS écrit et prouvé : 32 jours en 15 minutes, Minas Passage à 8,1 kt reconstruits contre 8 publiés, mais Old Sow et les passes de Passamaquoddy sont fermées à 700 m) | M par système (un an de SSCOFS = 4 h 30 et 45 Go sur le fil ; chemins FVCOM et ROMS écrits, CBOFS et CIOFS lus sur une heure) | atlas par système, rang 2, `confidence medium` ; harcon NOAA en points de contrôle ; Deception Pass et Agate Passage (deux éléments de large) à inscrire comme passes non résolues avec un seuil adapté | Seattle → Victoria (Salish) ; Annapolis → Norfolk (Chesapeake) |
| **6** | Australie : AusTEN (CC BY-SA, à arbitrer) et eReefs | seul atlas de constituants de courant ouvert hors Europe | M | décision licence prise ; atlas rang 1 | Sydney → Newcastle ; Banks Strait |
| **7** | Corée (KHOA), Écosse fine, Pays-Bas (RWS), Irlande fine | Écosse : **SAMS WeStCOMS v3 et NORSCOMS** (FVCOM, 100 m dans Corryvreckan, Kyle Rhea, Pentland ; horaire 2024-2026 sur thredds.sams.ac.uk, sans clé) est techniquement la meilleure source des sounds mais **n'est pas libre d'emploi** : un contrat d'utilisation est publié ([« Model User Licence Agreement with SAMS », v3.1](https://thredds.sams.ac.uk/thredds/catalog/scoats-licence/catalog.html), catalogue lu le 2026-12-23 ; la version précédente de cette page disait à tort qu'il n'y en avait pas). Son texte reste à lire par une personne, le robots.txt du serveur interdit le dossier du PDF aux robots. D'ici là, rien n'est publié à partir de ce modèle ; il faut l'accord écrit de la SAMS ; SSW-RS (OGL) exige une inscription JASMIN (401). Irlande : Marine Institute CONN2D 200 m en CC BY 4.0, mais fenêtre glissante de 8 jours, donc archivage à monter | L (Écosse : S une fois l'accord obtenu, le chemin FVCOM de `build_ofs_atlas.py` existe) | accord écrit de la SAMS ; atlas WeStCOMS rang 2 sur Corryvreckan et le Sound of Jura | Crinan → Tobermory (par le Sound of Luing) |

Trous sans source ouverte, à afficher tels quels dans la carte (couche
« Trous ») : détroit de Messine (CMCC SANIFS injoignable et sans licence le
2026-09-22), Euripe, Gibraltar fin (Puertos bloqué, CMEMS IBI à 2,5 km
seulement), Solent/Portland/Bristol/Tamise/Menai/Strangford plus fins que
1,5 km (UKHO seul), île de Man et Anglo-Normandes côté UK, estuaires
portugais et marocains (rien d'ouvert trouvé), Breiðafjörður intérieur (terre
dans la grille Arctique à 3 km), Nouvelle-Zélande, Japon, Chili, Afrique du
Sud, Chine. Partiels : Pentland Firth et Corryvreckan (NWS 1,5 km ; SAMS
WeStCOMS et NORSCOMS à 100 m, contrat à lire et accord à demander, SSW-RS sur inscription),
Saltstraumen (NorKyst 800 m), Wadden néerlandais (BSH couvre la Frise
orientale, pas Texel ni Vlie), rías galiciennes (MeteoGalicia en CC BY-SA,
même arbitrage qu'AusTEN), Féroé (NWS 1,5 km ; le modèle 0,5 nm de Havstovan
n'est publié qu'en rapport). Le Bosphore et les Dardanelles ont désormais une
source ouverte à 500 m (Copernicus mer Noire, emboîtement Marmara), mais leur
courant n'est pas tidal : c'est une future couche de prévision, pas un atlas.
Détail et dates de lecture dans `spike-cmems-arctic.md`, section 0.

## 10. Archivage des séries (bonus)

`.github/workflows/archive-bsh-currents.yml`, actif dès que la variable du
dépôt `HF_ARCHIVE_DATASET` est posée, sauté tant qu'elle ne l'est pas.
Deux runs par jour à 04:30 et 16:30 UTC, `archive_bsh_currents.py` en
sparse checkout, dépôt dans le HF Dataset public que nomme cette variable,
avec le secret `HF_ARCHIVE_TOKEN` (jeton à portée fine, écriture sur ce seul
dataset ; pas `HF_TOKEN`, qui pousse les Spaces). Le job ne rapatrie que
`manifest.jsonl` : un fichier déjà inscrit au manifeste n'est pas retéléchargé.

Constaté le 2026-10-17 : le FTP refuse désormais `MLSD` (`500 Unknown
command`), le script liste par `NLST` et `SIZE`. Le répertoire `Nordsee` ne
garde que le dernier run (trois jours de prévision d'un seul run), l'Elbe en
garde trois jours ; les deux runs quotidiens du workflow attrapent chaque run
du BSH (publiés vers 08:00 et 20:00 UTC) avant qu'il ne soit remplacé.
Volume mesuré sur le FTP le 2026-09-19 : 55 Mo/jour pour les huit zones
allemandes (22 Mo/jour une fois dédoublonné par le builder), soit 8 Go/an
brut ; 3 minutes de runner par run. Rien n'est écrit dans le dataset privé
MARC. À activer seulement après décision sur le dataset de destination.

Le même schéma vaut pour DMI (48 h de rétention) et pour CIOPS (30 jours) ;
CMEMS et NOAA n'en ont pas besoin (archives en ligne).

## 11. Recommandations

À faire ensuite, dans l'ordre, trois PR maximum :

1. **PR « registry générique + ATLNE amputé »** : les trois changements de
   la section 8, migration des `metadata.json` MARC, `validity_bbox` sur
   ATLNE excluant la mer du Nord (au nord de 51 N et à l'est de 3 E), tests
   de non-régression sur les points français. Sans nouvel atlas, cette PR
   fait déjà passer l'Elbe de « faux avec confiance haute » à « SMOC avec
   confiance moyenne », ce qui est honnête.
2. **PR « Allemagne par BSH »** : activer le workflow d'archivage vers un
   dataset public, attendre 29 jours, rebâtir les atlas avec S2 et N2
   résolus, les publier, les monter dans le Space, brancher le label
   `bsh_*` dans la légende web. Passage-test Cuxhaven → Helgoland avec
   comparaison à la table BSH.
3. **PR « fallback mondial FES2014 »** : demander le compte AVISO+,
   builder `build_fes_atlas.py` (constantes déjà harmoniques, seulement un
   regrid et un mapping de noms), rang 0 mondial, masque mondial pour la
   carte. Ou, si le compte tarde, la variante SMOC `utide/vtide`.

À vérifier en marge, sans PR dédiée : la licence de l'édition SHOM
Courants 2D effectivement utilisée par `build_shom_c2d.py`. Si c'est la
Licence Ouverte 2.0 comme sur data.gouv.fr, les artefacts C2D peuvent
rejoindre le dataset public et le masque France peut en être dérivé.

Ce que je déconseille :

- **Ne pas** chercher à réutiliser `utide` ou `pytides` pour l'analyse :
  la convention V0 diffère de celle du prédicteur, et le module maison
  garantit l'aller-retour exact (test).
- **Ne pas** construire d'atlas harmonique en Baltique ni en Méditerranée :
  la marée y est négligeable, le signal est météo, le format n'apporte
  rien.
- **Ne pas** publier d'atlas dérivé de Puertos del Estado, de TPXO, de
  WebTide ni de FES2022, quelle que soit la facilité d'accès technique.
- **Ne pas** interpoler bilinéairement au runtime pour « lisser » les
  frontières entre atlas : la valeur ajoutée est nulle face à l'erreur de
  modèle, et cela coûterait quatre lectures de tuile par point.
- **Ne pas** activer le workflow d'archivage sans avoir choisi le dataset
  de destination et vérifié qu'il est bien public et distinct du dataset
  MARC.

## Annexe : vérifié / supposé

Vérifié (fichier, page ou mesure, date) : couverture ATLNE en mer du Nord
et valeurs prédites (mesure locale, 2026-09-19) ; structure des GRIB2 BSH
(eccodes, 2026-09-19) ; licence BSH (LICENSE.txt du FTP, README, fiche
GDI-DE) ; licence AVISO Issue 20 (PDF) ; licence Copernicus Marine (page) ;
NorKyst800 (fiche ADC, catalogue THREDDS) ; Marine Institute (fiche
geonetwork) ; COSYNA (attributs ERDDAP) ; Pegelonline (Nutzungsbedingungen) ;
DL-DE-BY-2.0 (GovData) ; TPXO (page inscription) ; EOT20 (SEANOE) ; les
sources hors Europe listées avec URL dans 3.2 ; résultats de validation
(`build/bsh/validation/report.json`, reproductible par
`scripts/validate_bsh_atlas.py`).

Supposé ou non confirmé : résolution DKSS ; open data SMHI/FMI pour les
courants ; pas de temps Marine Institute ; format WebTide ; licence NOC
Atlas of Tides ; licence AIMS eReefs ; les courants publiés dans la
littérature à Cuxhaven (3,5 kt au flot devant Scharhörn, 5 kt par vent
d'ouest, forum et cuxpedia, à confirmer par les tables BSH) ; le volume
exact des archives CMEMS et NOAA.
