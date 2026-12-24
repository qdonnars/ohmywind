# Zones où le courant est inconnu

Rédigé le 2026-10-11, à la suite de la revue du chantier des courants de marée.

## La règle

Un chiffre faux avec une étiquette de confiance est pire qu'une absence de chiffre. Le moteur, l'API et le web **retirent** donc le courant (et, si la zone le dit, la hauteur d'eau) dans trois cas :

1. **Une zone documentée** de `packages/data-adapters/src/openwind_data/currents/unknown_zones.geojson`, où aucune source servie ne décrit le courant réel.
2. **À moins de 3 km d'une passe connue que la source ne voit pas** (`tidal_gaps.geojson`) : une grille fine que le constructeur de la carte a mesurée aveugle (`unresolved_by`), ou toute source grossière (plus de 1 km, SMOC) devant une passe de la liste, puisque la liste ne contient que les passes qu'aucune source fine ne sert. Exception : les sources que la passe nomme dans `served_by`, parce que leur courant y tourne à moins d'une heure de l'heure publiée ou, faute d'heure publiée, que rien n'indique un mauvais sens. Leur valeur est gardée, avec un avertissement là où elle a été mesurée sous 60 % du courant publié : la seule erreur dangereuse est le mauvais sens.
3. **À moins de 1 km d'une passe où la source donne moins du quart du courant publié** (`too_weak`, seuil `LEVELS.unknown_ratio` dans `currents/levels.py`), depuis le 2026-12-23. À la barre d'Étel, l'atlas lit 0,1 nœud pour 6 publiés : afficher ce chiffre, même avec un avertissement, ne renseigne personne. Le courant publié prend sa place. La hauteur d'eau reste.

Effet, partout le même :

- **Moteur** : `current_source: "unknown"`, vitesse et direction `None`, confiance `None`. Le tronçon va à la vitesse du bateau, et la notice `currents.unknown` nomme les endroits une fois par passage, avec le courant publié pour une passe du cas 3. Pour ce cas, seule l'eau à moins de 1 km de la passe perd son courant : le reste du tronçon garde le sien.
- **Cascade** (`CompositeMarineAdapter`, donc `get_marine_forecast` et le chemin REST en direct) : dans une zone documentée, les séries listées reviennent `None`.
- **API d'overlay** : `unknown: {"zone", "reason", "fields"}`, avec `source` et `max_spring_kt` pour une passe, pour que le client ne retombe pas sur sa base SMOC. `covered` est faux dans une zone documentée ; à une passe, les hauteurs de l'atlas restent servies. Les raisons sont `managed`, `unresolved`, `non_tidal`, `model_edge` et `too_weak`.
- **MCP** : `get_tidal_stream` et `get_marine_forecast` disent le courant inconnu et donnent le courant publié et les heures de pleine et basse mer. Au cas 2, ils gardent la valeur avec un avertissement.
- **Web** : l'Explorer masque les valeurs et explique pourquoi sous le tableau des courants, et la fiche de tronçon affiche « inconnu ». Le web embarque une copie identique du fichier de zones, et un test serveur garde les deux égales.

Une zone ne corrige aucune valeur : elle la retire et cite pourquoi. C'est la différence avec les boîtes de passes dessinées à la main que `narrow_pass` a abandonnées en 2026-09, qui dégradaient une confiance par intuition.

Entre servir et retirer, il y a un troisième cas : **une source qui répond, mais trop faible** (`underestimated_pass` dans `tidal_gaps.geojson`, mesuré à moins de 500 m, entre le quart et 60 % du courant publié). À moins de 1 km d'une telle passe, l'API, la fiche du spot et le calcul de passage (notice `currents.underestimated`) gardent la valeur, avertissent et donnent le courant publié. Voir « Passes sous-estimées, décision par passe ».

**Partout ailleurs, on fait confiance à la source** (décision du 2026-12-23). Un avertissement demande une comparaison. Jusque-là, `currents.tidal_gap` disait la valeur « probablement trop faible » à moins de 15 km d'une passe, ou « probablement fausse » dans toute zone de plus de 1,5 kt sans atlas à 1 km, d'après la seule taille de la maille : au large du Norfolk, rien n'avait été comparé. Cet avertissement et son masque sont supprimés. La fiche du point dit « pas encore évaluée ».

## Format d'une zone

Chaque entité du GeoJSON porte :

| Champ | Contenu |
|---|---|
| `id` | identifiant court, unique |
| `name` | le nom cité dans les notices, tel qu'un navigateur le dirait |
| `reason` | `managed` (un ouvrage règle le courant), `unresolved` (chenal plus étroit que toute grille servie), `non_tidal` (débit, vent) |
| `fields` | ce qui est retiré : `current`, `tide` |
| `source` | la citation qui justifie la zone ; sans elle, pas de zone |
| `added` | date d'ajout |

## Zones en place

| Zone | Raison | Retiré | Justification |
|---|---|---|---|
| Rance, en amont de l'usine marémotrice | `managed` | courant, hauteur | Contour tracé d'après les cellules mortes de MANW, dilatées de 300 à 500 m, puis le fleuve jusqu'à l'écluse du Châtelier. Le bassin est exploité par les vannes et turbines d'EDF. MARC MANW 250 m y lit une eau morte (M2 nulle de 48,539 à 48,615 N), MARC MANGA 700 m une marée libre. Vérifié sur l'API dev le 2026-10-11 : `covered: true`, hauteur et courant à 0 vers La Richardais, marée de ±2 m à 0,1 kt plus en amont. |
| Vilaine, en amont du barrage d'Arzal | `managed` | courant, hauteur | Mis en eau en 1970 « en empêchant la marée de remonter La Vilaine » ([Eaux & Vilaine](https://www.eaux-et-vilaine.bzh/nos-actions/barrages/arzal/), qui gère l'ouvrage, lu le 2026-12-23 ; le SAGE Vilaine le dit aussi). Les atlas ignorent le barrage. Mesuré le 2026-12-23 : SUDBZH 250 m donne 4 à 5 m de marnage de vives-eaux dans la retenue, MANGA 700 m 3,6 m à La Roche-Bernard et 5,5 m à Redon, avec 0,2 à 0,8 kt de courant. Contour : la retenue et le fleuve jusqu'à Redon (IGN, BD TOPO), élargis de 300 m et coupés à l'axe du barrage. À l'aval, rien ne change. |
| Seine maritime, du pont de Normandie à Rouen | `unresolved` | courant | MARC MANE ne résout pas le chenal : pour 7,6 m de marnage, 0,04 kt de courant de vives-eaux à l'aval de Tancarville, 1,42 kt à Tancarville, 0,2 kt vers Villequier, puis une eau morte de Caudebec à Rouen. Une marée de 7 m ne se propage pas sans courant dans un fleuve chenalisé. Corridor tracé le long du fleuve, méandres compris. |
| Grevelingenmeer | `managed` | courant, hauteur | Bras de mer fermé par le Grevelingendam et, depuis 1971, par le Brouwersdam ([Rijkswaterstaat](https://www.rijkswaterstaat.nl/water/vaarwegenoverzicht/grevelingenmeer), lu le 2026-12-24). MANGA 700 m ignore les barrages : 3,6 m de marnage, 0,5 kt. |
| Veerse Meer | `managed` | courant, hauteur | Lac fermé par le Veerse Gatdam et le Zandkreekdam ([Rijkswaterstaat](https://www.rijkswaterstaat.nl/water/vaarwegenoverzicht/veerse-meer), lu le 2026-12-24). MANGA : 3,5 m, 0,4 kt. |
| Haringvliet, en amont des écluses | `managed` | courant, hauteur | Les vannes du Haringvlietdam règlent le niveau depuis 1970 ([Rijkswaterstaat](https://www.rijkswaterstaat.nl/water/waterbeheer/bescherming-tegen-het-water/waterkeringen/deltawerken/haringvlietsluizen), lu le 2026-12-24). Les marégraphes du bassin mesurent 0,10 à 0,14 m d'amplitude M2 (TICON-4), MANGA en donne 1,02. |

Les trois contours néerlandais viennent d'OpenStreetMap, élargis de 100 m.

### Autres barrages d'estuaire, à documenter

Le dépôt ne connaissait que la Rance. En cherchant autour d'Arzal, d'autres eaux fermées sont apparues, où un atlas servi donne une marée libre (vives-eaux, sondé le 2026-12-23). Aucune source n'a encore été lue pour elles : elles ne sont donc pas des zones, et la valeur reste servie.

| Lieu | Ce que nous servons |
|---|---|
| Baie de Cardiff, derrière son barrage | ATLNE : 10,7 m de marnage, 1,2 kt |
| Lauwersmeer (Pays-Bas) | BSH baie allemande : 2,0 kt |
| Vilaine en amont de Redon | MANGA : 5,5 m, 0,8 kt ; hors de la zone, l'eau n'y est plus maritime |

L'Escaut oriental (Oosterschelde) n'est pas du nombre : son barrage est ouvert en temps normal, la marée y passe.

### Les deux Escaut : ouverts, mais mal vus par MANGA

Depuis le 2026-12-24, MANGA (Ifremer, 700 m) n'y répond plus, Copernicus NWS prend la suite (`serving_policy.py`, boîtes `scheldt`). Mesuré en vives-eaux, MANGA rapporté à NWS :

| Lieu | Courant de MANGA | Hauteur de MANGA, contre le marégraphe |
|---|---|---|
| Vlissingen | 56 % | juste, gardée |
| Terneuzen | 28 à 45 % | -8 %, gardée |
| Hansweert | à contresens de NWS presque tout le temps aux heures fortes | la moitié, retirée |
| Bath | NWS lui-même n'y voit que 7 % du courant mesuré | le tiers, retirée |
| Est de l'Oosterschelde | un quart à un tiers | 0 à 0,3 m d'amplitude M2 pour 1,5, retirée |

NWS n'est pas une mesure. Il est retenu parce qu'il donne à Vlissingen 96 % du courant publié par Rijkswaterstaat. À Hansweert et à Zierikzee, rien ne l'a encore vérifié. À Bath, où un navire de mesure a relevé 3,6 kt le 22 février 2000 ([Rijkswaterstaat](https://www.vliz.be/imisdocs/publications/ocrd/261131.pdf)), le courant est donné « inconnu ».

## Eau morte d'un atlas côtier (règle générique)

Le scan `scripts/scan_dead_cells.py build/marc` montrait des grappes de cellules mortes dans les atlas côtiers MARC (rang 2) : de l'eau que le modèle a coupée de la marée. Depuis le 2026-10-11, une règle générique les traite, sans qu'il faille les lister une à une.

- **La règle.** Dans un atlas côtier (rang 2 ou plus), une cellule dont le courant M2 est sous 1 cm/s (0,02 kt), ou dont la hauteur M2 est sous 5 cm, est morte. Ces seuils vivent dans `serving_policy.py`.
- **Le traitement.**
  1. Si la cellule de courant la plus proche est morte, la cascade cherche une cellule vivante à trois mailles au plus. C'est le cas de la frange côté terre du maillage, où un point de mer a une cellule vivante à 250 m.
  2. À défaut, le courant est retiré : `current_source: "unknown"`, notice `currents.unknown_water` dans le moteur, `unknown` avec la raison `model_edge` dans l'overlay. Une hauteur morte est retirée aussi.
- **Pourquoi pas dans les atlas de large.** Dans la Baltique, une marée quasi nulle est physique. La règle des 0,2 kt confie déjà ces eaux au modèle global.
- **Le cas d'école.** La Seine en amont de Tancarville. MARC MANE y lit 0 kt et 0 m de marnage à Rouen, et le servait avec une confiance haute ; à Caudebec, faute de constantes de courant, la cascade gardait la valeur SMOC sous l'étiquette de MANE.
- **Mesuré sur 5 054 points de mer** des atlas côtiers, de la Manche au Pays basque : 62 sont déclarés morts, presque tous des points de plage ou d'île que le masque de terre à 1 km laisse en mer.

La Rance garde sa zone documentée : MANGA (rang 1) y répond une marée libre, que la règle des cellules mortes ne voit pas.

Autres pistes, sans signal dans les atlas : les détroits où le vent domine (Bonifacio), les estuaires dominés par le débit en crue (Loire, Gironde). Ils entreront comme zones documentées, chacun avec sa source.

## Passes sous-estimées, décision par passe

Appliquée depuis le 2026-12-22, quand le calcul s'est mis à lire le courant tous les demi-milles au lieu du milieu de chaque tronçon : avant, ni la valeur ni le rapport mesuré ne parlaient de la passe.

**Le principe.** Un rapport faible ne suffit pas à retirer une valeur, le mauvais sens oui. On compare donc l'heure de renverse de la source à l'heure publiée (Copernicus NWS 1,5 km sauf mention, sur 29 jours).

**Où cela s'écrit.** Dans `map/gazetteer.geojson`, passe par passe et source par source :

- `served_by: [étiquettes]` : la passe reste dans la liste, mais ces sources y sont servies. Toute autre source grossière y est retirée, modèle global compris ;
- `engine: warn` : la passe n'entre pas dans la liste, rien n'est retiré, elle avertit seulement ;
- ni l'un ni l'autre : une source grossière est retirée.

| Décision | Passes | Pourquoi |
|---|---|---|
| Servir (`served_by`), avertir | Pentland Skerries, Kyle Rhea, Strangford, Kintyre, Ramsey, Bardsey | Renverse à 1 h près de l'heure publiée. À Kyle Rhea et dans d'autres chenaux étroits, l'atlas n'a de cellules que sur une partie du chenal : ailleurs le modèle global répondrait, il est retiré, et le tronçon reste souvent « inconnu ». |
| Idem | Messine (Copernicus MED), Gibraltar (modèle global, meilleur que les atlas, écartés du détroit) | À Messine, les sources publiées se contredisent. À Gibraltar, le courant publié passe de 2 à 4 kt le 2026-12-23, d'après le radar du détroit ([`evaluation.md`](evaluation.md)). |
| Idem, renverse **pas comparée** à une heure publiée (aucune trouvée le 2026-12-22) | Sumburgh, Marsdiep, Shoots, Lavernock Point (canal de Bristol), Westerschelde (Vlissingen) | Deux modèles d'accord entre eux aux Shoots (ATLNE s'oppose à NWS 0,8 h par jour), à Lavernock (2,0 h au nouveau point) et à Vlissingen (MANGA, jamais ; il n'y est plus servi depuis le 2026-12-24). À Lavernock, les deux portent bien vers l'est au flot et l'ouest au jusant, comme le texte. Une seule source à Sumburgh et Marsdiep : aucun contrôle, à faire avec les instructions nautiques. |
| Idem, heure publiée tout près | Lundy (point déplacé le 2026-12-23, il était sur l'île) | L'Amirauté (1891) fait tourner le courant à la pleine et à la basse mer entre Hartland Point et Lundy. NWS tourne 30 min après la pleine mer, ATLNE 50 min après, et les deux portent à l'ENE au flot, comme publié. |
| Avertir, ou « inconnu » sous le quart (`engine: warn`) | Étel, pont Lorois, Adour, Lorient, Saint-Malo, Ferlas, Chausey, Auray, Arcachon, Gironde, Montoir, Cordemais, Sound of Islay, Grey Dogs, Westray, Stronsay, Mull of Galloway | Déjà servies. Sens à mi-marée plausible à Auray, Arcachon et Montoir. À la barre de la Gironde, le flot commence 1,5 h trop tôt dans AQUI. |
| Retirer | Jack Sound, Corryvreckan, Dursey, Cuan | Sens opposé 4,8 h par jour à Jack Sound ; renverse 1,5 h trop tard à Corryvreckan, 2,8 h trop tard à Dursey, 4 h trop tôt à Cuan (ATLNE). |
| Retirer, à revoir | Merry Men of Mey, Holyhead, Rathlin, Torr Head | Renverse décalée de 1 à 2,2 h : plusieurs heures de mauvais sens par jour. |
| Restent inconnues | Menai (7 à 8 nœuds publiés, et non 4,8 : corrigé le 2026-12-23), Falls of Lora, Euripe | Aucun atlas servi n'a de cellule assez près : rien à mesurer. |
| Avertir, à trancher | Bluemull, Eynhallow, Dorus Mor, Sanda | Heures publiées contradictoires à Bluemull ; pas de comparaison pour les trois autres. |

`test_the_passes_the_engine_withholds_change_on_purpose_only` fige cette liste : changer une décision, c'est changer le gazetteer, régénérer (`--write-gaps`), mettre à jour ce tableau et ce test. L'empreinte du 2026-12-23 change parce que le masque est sorti du fichier : aucune passe n'a bougé.

**Points déplacés le 2026-12-24.** Quinze points étaient posés à côté du courant de leur passe : contre un banc, sur une île, hors du goulet. Ils sont maintenant là où le courant servi est le plus fort dans la passe : raz de Sein, Port-Navalo, Teignouse, Ferlas, Lorient, Cap Ferret, barre de la Gironde, Scharhörn, Shingles, Rathlin, Torr Head, Sanda, Dorus Mor, Vlissingen, et le raz Blanchard, à l'est, sur le point du SHOM. Chaque entrée du gazetteer garde l'ancien point dans ses notes. Westerschelde (Bath) est ajoutée : 77 passes au lieu de 76.

### Sous le quart du courant publié

Depuis le 2026-12-23, quatorze passes ne donnent plus de courant à leur point, à la place d'une valeur : barre d'Étel, pont Lorois, Adour, Lorient (chenal de la Citadelle), Saint-Malo (entrée du port), Montoir, Cordemais, Kyle Rhea, The Shoots, Strangford, Eynhallow, Bluemull, Sound of Islay, Grey Dogs. Cette règle s'applique après `served_by` et `engine: warn` : elles décident du rayon de 3 km, celle-ci de l'eau à moins de 1 km. La liste se relit dans `packages/web/public/methodologie/tidal/passes.json`.

**La référence** est la borne haute du courant publié (`max_spring_high_kt`) quand la source donne une plage : la sous-estimation est le côté dangereux. La borne basse n'est gardée que pour une vraie plage (`max_spring_low_kt`). La liste des passes aveugles (`unresolved_by`) reste jugée sur `max_spring_kt`.

**Ferlas, vérifié le 2026-12-22.** MANGA y porte à l'ouest à mi-montante, MANW à l'est. MANGA n'y répond jamais : sur une grille de 100 m, de 6 km en latitude sur 12 km en longitude autour de la passe, la cascade choisit MANW ou les points SHOM de Bréhat, ou déclare l'eau morte. Rien à exclure.

## Ajouter une zone

1. Ouvrir une issue avec le formulaire « Zone où le courant n'est pas la marée » : lieu, emprise, raison, champs, **source**.
2. La zone entre dans `unknown_zones.geojson`, puis dans sa copie web `packages/web/src/domain/unknownZones.json` (`test_the_web_bundles_the_same_file` échoue sinon).
3. Un test de position dans `tests/currents/test_unknown_zones.py`, un point dedans et un point dehors.

Pas de régénération de carte ni de redéploiement du jeu de données : le fichier est dans le code, la zone part au déploiement suivant.
