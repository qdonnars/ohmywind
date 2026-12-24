# Le courant de surface : trois parts additionnées

Mesuré le 24 décembre 2026. Code : `currents/surface.py`. Rapport complet :
[`surface-current.json`](surface-current.json) (poids par région),
[`surface-weights.json`](surface-weights.json) (cartes de poids, bouées mises de côté).

```
courant = marée + A × courant général + B × dérive des vagues
```

**A et B changent d'un endroit à l'autre** : deux cartes, `currents/weights.npz`
(`scripts/build_weight_grid.py`). Au large, A va de 0,5 à 0,8 et B de 0 à
0,8 ; près de quelques côtes, les deux vont de 0 à 1.

- **La marée** est celle de la cascade (SHOM, atlas, sinon le modèle mondial).
  Elle garde toujours un poids de 1 : une donnée brute ne se corrige pas.
  Laissées libres de choisir aussi ce poids, les bouées donneraient 0,75 au Raz de
  Sein, où presque aucune ne passe, pour 0,3 à 1 % d'erreur en moins dans le nord
  de l'Europe et des pointes plus faibles (73 % au lieu de 78 %). Écarté.
- **La dérive des vagues** vient du modèle mondial SMOC
  (Copernicus, `cmems_mod_glo_phy_anfc_merged-uv_PT1H-i`, `vsdx`/`vsdy`).
- **Le courant général** vient du modèle que les bouées préfèrent dans chaque mer :
  le modèle régional de Copernicus en Méditerranée, SMOC (`uo`/`vo`) ailleurs
  (voir plus bas). Le calcul ne change pas, seule la source change.
- **Près des côtes, sous un atlas** : une maille du modèle à terre compte pour zéro ; le courant
  général descend à zéro sur les trois derniers kilomètres ; les deux parts
  s'annulent en eau fermée, c'est-à-dire quand moins de 10 % des directions ont
  20 km d'eau libre (effet complet à partir de 30 %). Rade de Brest : 0. Goulet :
  0,13. Gibraltar : 0,41. Côte droite : 0,5. La grille `currents/shore.npz` vient
  du trait de côte OpenStreetMap (`scripts/build_shore_grid.py`).
- **Là où aucun atlas ne répond, rien ne s'efface.** La marée est alors celle du
  modèle, et seule elle trompe : dans l'Øresund ou les Dardanelles, le courant est
  presque tout entier du courant général. Plus l'eau est resserrée, plus les deux
  poids remontent vers 1, le total du modèle. Avant cette règle (24 décembre 2026),
  122 cellules côtières d'Europe allaient au moins une heure à contresens du
  modèle, 39 heures sur 96 devant Helsingborg ; il en reste 18, trois heures sur
  192 au pire. Le prix, sur 35 bouées à moins de 10 km d'une côte : 0,284 → 0,306 nd,
  contre 0,370 pour le modèle entier, sans plus de mauvais sens.
- **Un modèle régional sous un atlas** : son courant général est son courant moins
  la marée *de l'atlas*. Lui retirer celle de SMOC laissait l'écart entre les deux
  marées dans la somme (golfe de Gabès : 1,35 nd servi pour 0,84 au modèle).
- **À la fin du fichier**, les parts ajoutées à un atlas s'effacent sur 24 heures. Un
  téléchargement plus court que le fichier en place est refusé, puis retenté.

## Le choix du courant général

La méthode est la même partout : la meilleure marée du lieu (organisme, puis
maille), le meilleur courant général du lieu, puis une seule addition avec des
poids réglés sur les bouées. Un modèle plus fin n'est pas forcément meilleur :
trois modèles régionaux de Copernicus ont été essayés contre SMOC, sur les mêmes
bouées et les mêmes heures (depuis novembre 2024).

| Modèle | Maille | Erreur contre SMOC | Retenu |
|---|---|---|---|
| Méditerranée (`cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m`) | 4,2 km | -12 % | oui |
| Plateau nord-ouest (NWS) | 1,5 km | +4 à +7 % | non |
| Ibérie, Gascogne, Irlande (IBI) | 3 km | +6 à +11 % | non |

En Méditerranée, sur 38 bouées mises de côté (21 355 heures), poids refaits compris :

| Calcul | Erreur | Mauvais sens | Pointes |
|---|---|---|---|
| Marée seule | 0,413 nd | 44 % | 1 % |
| Modèle mondial entier | 0,423 | 15 % | 93 % |
| Addition avec SMOC (réglage précédent) | 0,372 | 15 % | 46 % |
| **Addition avec le modèle régional** | **0,311 (-16 % [-21 ; -12])** | **5 %** | **62 %** |

Le modèle mondial y dessine des tourbillons de la bonne force, au mauvais endroit.
Dix radars côtiers disent la même chose : erreur égale ou plus faible presque partout
(Gibraltar 1,06 → 0,99 nd, Ibiza 0,44 → 0,40, Salerne 0,40 → 0,42), pointes plus
fortes partout.

Comment il est lu (`hf-space/fetch_global_parts.py`, `REGIONAL`) : son courant
horaire, moins la marée de SMOC, ramené sur la grille de 1/12° par une moyenne. Il
passe la main au modèle mondial en douceur, de 6,5° à 5,9° O à l'ouest de
Gibraltar et sur les 24 dernières heures de sa prévision. S'il manque, la version
précédente du fichier reste en place. La mer Noire, la Marmara et la Baltique
gardent SMOC : aucune bouée ne permet d'y comparer.

**Les vagues comptent pour zéro en Méditerranée.** Laissées libres, les bouées
donnent -0,15 à la dérive des vagues à côté du modèle régional. Un poids négatif n'a
pas de sens : il est mis à zéro. Explication probable, non vérifiée : la première
couche de ce modèle, plus mince, porte déjà la poussée du vent.

## Les cartes de poids

On cherche d'un coup les deux cartes, sur une grille d'un demi-degré, avec 287 bouées
de surface d'Europe : toutes celles de l'Atlantique et du nord, et en Méditerranée
celles d'après novembre 2024, quand commence l'archive du modèle régional. Elles rendent le plus petit possible la somme de :

1. **le résidu** au carré, chaque bouée comptant pour la racine de ses heures ;
2. **la continuité** : l'écart au carré entre deux cases voisines, en mer seulement
   (`SMOOTH = 10`). À moins de 50 km d'une côte elle ne compte plus que pour 3 %
   (`LOOSE`, `LOOSE_KM`) : l'eau y change en quelques milles. La continuité est coupée à Gibraltar et aux Dardanelles, où le
   courant général change de modèle : un poids appartient au modèle sur lequel il a
   été réglé ;
3. **le retour à la valeur par défaut** sur `RETURN_KM = 600` km : une case sans bouée
   prend la valeur de ses voisines, et loin de toute bouée la valeur sûre de sa mer,
   0,6 et 0,7 (mer Noire, Baltique) ou 0,71 et 0 (Méditerranée).

Jugées sur des bouées qui n'ont pas servi, contre une seule paire de poids par mer :

| Région | Bouées | Erreur | Mauvais sens | Pointes |
|---|---|---|---|---|
| Europe | 287 | 0,338 → 0,336 nd (-0,4 % [-0,8 ; -0,1]) | 5,3 → 5,1 % | 64 → 65 % |
| Europe du Nord | 182 | 0,372 → 0,368 (-1,1 % [-1,7 ; -0,6]) | 4,8 → 4,4 % | 75 → 77 % |
| Ibérie, Canaries | 73 | 0,300 → 0,300 (-0,1 %) | 6,4 → 6,2 % | 56 → 56 % |
| Méditerranée ouest | 16 | 0,325 → 0,328 (+0,8 % [-0,8 ; 2,3]) | 3,2 → 3,2 % | 63 → 65 % |
| Méditerranée est | 24 | 0,300 → 0,301 (+0,3 % [-0,2 ; 1,0]) | 7,2 → 7,2 % | 60 → 62 % |

Une fois le bon modèle choisi, faire varier les poids à l'intérieur d'une mer change
peu de chose : le gain n'est mesurable que dans le nord. Le choix du courant général
compte bien plus que la forme des cartes.

Relâcher la continuité près des côtes a été jugé à part, sur les heures passées à
chaque distance du rivage, contre la même continuité partout :

| Distance à la côte | Bouées | Erreur | Mauvais sens |
|---|---|---|---|
| 0 à 20 km | 66 | -0,2 % [-0,9 ; 0,5] | 4,2 → 4,3 % |
| 20 à 50 km | 96 | -1,1 % [-1,8 ; -0,5] | 3,9 → 3,3 % |
| 50 à 100 km | 109 | +0,2 % [-0,2 ; 0,7] | 4,1 → 3,9 % |
| plus de 100 km | 222 | 0,0 % | 5,7 → 5,7 % |

Une grille deux fois plus fine donne la même chose.

## Le jeu d'évaluation

`scripts/build_buoy_benchmark.py` le construit et reprend où il s'est arrêté.

- Bouées dérivantes de Copernicus (INSITU_GLO_PHY_UV_DISCRETE_NRT_013_048),
  fichiers mensuels depuis 2021, tirés au sort dans seize régions côtières et par
  carrés de dix degrés au large, pour qu'aucun océan n'écrase les autres.
- 945 287 heures, 5 000 morceaux de dix jours au plus. À chaque heure : la
  vitesse mesurée, et les trois parts du modèle mondial au même endroit.
- **Aucune valeur d'atlas dedans.** Une source se juge en calculant sa marée à ces
  lignes : le jeu sert donc tel quel pour toutes les sources à venir.
- Le fichier `buoys.parquet` (16 Mo) est gardé hors du dépôt, dans
  `build/bouees/`.

- **Régions renommées le 24 décembre.** L'index du produit donne de mauvaises bornes aux
  bouées qui passent le 180e méridien : 54 bouées du Pacifique étaient rangées en Europe.
  La région vient maintenant des positions mêmes. Les cartes servies n'ont pas changé.
  Reste à faire à la prochaine construction : le tirage au sort lit encore ces bornes.

Deux familles sont toujours séparées : les bouées qui ont perdu leur ancre
flottante suivent la **surface**, comme un bateau ; les autres suivent l'eau à
15 m, où la dérive des vagues n'arrive presque plus.

## Refaire le réglage quand une source arrive

1. Mettre le nouvel atlas dans le dossier que lit le serveur.
2. Lancer :

   ```
   python scripts/fit_current_weights.py build/bouees/buoys.parquet \
       --atlases <dossier des atlas> --out docs/tidal-world/surface-current.json
   ```

3. Lire d'abord les régions que la source couvre : l'erreur et le mauvais sens de
   « served » doivent baisser par rapport au rapport précédent.
4. Refaire les cartes de poids, qui dépendent de la marée et du courant général servis :

   ```
   python scripts/add_regional_current.py build/bouees/buoys.parquet \
       --out build/bouees/buoys-served.parquet
   python scripts/build_weight_grid.py build/bouees/buoys-served.parquet \
       --atlases <dossier des atlas> --ocean build/natural_earth/ne_10m_ocean.geojson \
       --out packages/data-adapters/src/openwind_data/currents/weights.npz \
       --report docs/tidal-world/surface-weights.json
   ```

   Changer les valeurs par défaut (`GENERAL_WEIGHT`, `WAVES_WEIGHT`, et `DEFAULTS` du
   script) seulement si elles sortent de l'intervalle à 95 % de l'Europe entière.
5. Refaire les cartes (`scripts/build_coefficient_maps.py`) et les chiffres de la
   page [Les courants](https://ohmywind.fr/methodologie/courants).

Pour essayer un autre modèle de courant général : l'ajouter à `REGIONAL`, lancer les
deux commandes du point 4, et comparer sur les mêmes bouées. Aucun modèle n'entre
sans gagner cette comparaison.

Prolonger le jeu dans le temps : relancer le constructeur dans un dossier neuf.

## Résultats, bouées de surface

Poids ajustés avec la marée entière, intervalle à 95 % (tirage des bouées).
« Servi » est ici calculé avec SMOC et les valeurs par défaut, 0,6 et 0,7, partout,
Méditerranée comprise : les chiffres réellement servis y sont ceux du haut de la page.
Notes : erreur moyenne en nœuds / mauvais sens quand le courant est fort, en % /
force des pointes du jour retrouvée, en %.

| Région | Bouées | Courant général | Vagues | Marée seule | Modèle mondial | Servi |
|---|---|---|---|---|---|---|
| Toutes | 1402 | 0,75 [0,73 ; 0,77] | 0,75 [0,70 ; 0,80] | 0,58 / 44 / 6 | 0,46 / 6 / 87 | 0,44 / 6 / 56 |
| Europe du Nord | 182 | 0,61 [0,54 ; 0,67] | 0,66 [0,53 ; 0,78] | 0,46 / 22 / 35 | 0,43 / 8 / 92 | 0,37 / 5 / 75 |
| Ibérie, Canaries | 73 | 0,58 [0,52 ; 0,64] | 0,68 [0,50 ; 0,85] | 0,37 / 43 / 11 | 0,33 / 7 / 86 | 0,30 / 6 / 56 |
| Méditerranée ouest | 76 | 0,43 [0,34 ; 0,51] | 0,30 [0,15 ; 0,45] | 0,39 / 42 / 1 | 0,44 / 15 / 107 | 0,37 / 15 / 65 |
| Méditerranée est | 46 | 0,48 [0,41 ; 0,57] | 0,46 [0,22 ; 0,72] | 0,43 / 43 / 1 | 0,45 / 18 / 96 | 0,40 / 18 / 60 |
| Gulf Stream | 89 | 0,67 [0,58 ; 0,76] | 0,69 [0,49 ; 0,90] | 0,61 / 46 / 3 | 0,52 / 8 / 91 | 0,48 / 8 / 57 |
| Caraïbes | 75 | 0,65 [0,56 ; 0,72] | 0,83 [0,57 ; 1,11] | 0,52 / 46 / 5 | 0,43 / 7 / 91 | 0,40 / 7 / 57 |
| Californie | 113 | 0,56 [0,50 ; 0,61] | 0,37 [0,25 ; 0,50] | 0,35 / 43 / 12 | 0,35 / 10 / 96 | 0,30 / 10 / 62 |
| Brésil | 81 | 0,74 [0,64 ; 0,83] | 1,19 [0,99 ; 1,44] | 0,56 / 47 / 6 | 0,41 / 4 / 81 | 0,41 / 4 / 51 |
| Aiguilles | 93 | 0,77 [0,72 ; 0,82] | 1,02 [0,85 ; 1,18] | 0,92 / 49 / 3 | 0,63 / 3 / 93 | 0,62 / 3 / 57 |
| Mozambique | 79 | 0,89 [0,83 ; 0,95] | 0,97 [0,73 ; 1,24] | 0,74 / 46 / 7 | 0,46 / 2 / 82 | 0,48 / 2 / 51 |
| Inde | 39 | 0,75 [0,68 ; 0,82] | 0,87 [0,46 ; 1,28] | 0,73 / 48 / 7 | 0,55 / 7 / 88 | 0,53 / 8 / 54 |
| Asie du Sud-Est | 97 | 0,83 [0,76 ; 0,90] | 0,59 [0,34 ; 0,87] | 0,74 / 44 / 4 | 0,56 / 7 / 71 | 0,56 / 7 / 45 |
| Kuroshio | 97 | 0,80 [0,73 ; 0,86] | 0,47 [0,24 ; 0,69] | 0,74 / 44 / 6 | 0,55 / 4 / 79 | 0,55 / 4 / 49 |
| Australie ouest | 60 | 0,70 [0,63 ; 0,78] | 0,65 [0,50 ; 0,82] | 0,56 / 48 / 4 | 0,44 / 12 / 92 | 0,42 / 12 / 59 |
| Australie est | 62 | 0,77 [0,72 ; 0,82] | 0,85 [0,62 ; 1,08] | 0,64 / 45 / 7 | 0,47 / 5 / 82 | 0,46 / 5 / 52 |
| Nouvelle-Zélande | 64 | 0,73 [0,67 ; 0,80] | 0,67 [0,55 ; 0,80] | 0,47 / 35 / 16 | 0,38 / 7 / 88 | 0,36 / 7 / 60 |
| Large, reste du monde | 265 | 0,78 [0,73 ; 0,83] | 0,94 [0,82 ; 1,05] | 0,61 / 44 / 5 | 0,40 / 2 / 83 | 0,41 / 2 / 53 |

## L'épreuve des bouées retirées

`scripts/validate_surface_current.py` demande si le calcul aurait été bon là où aucune
bouée n'est passée. Il écrit les chiffres de l'article
[Calculer le courant là où aucune bouée n'est passée](https://ohmywind.fr/libramer/recherche/courant-sans-bouee) :

```
python scripts/validate_surface_current.py build/bouees/buoys-served.parquet \
    --world build/bouees/buoys.parquet --atlases <dossier des atlas> \
    --ocean build/natural_earth/ne_10m_ocean.geojson \
    --out packages/web/src/content/recherche/courant-sans-bouee.json
```

- **Retirer une bouée et toutes ses voisines** : 0,336 nd seule, 0,340 nd sans aucune
  autre bouée à moins de 800 km, contre 0,377 pour le modèle d'océan entier et 0,425
  pour la marée seule. Les valeurs par défaut sont recalculées elles aussi. Le concurrent
  de Méditerranée est le modèle régional tel que Copernicus le publie, sans vagues.
- **Contre le même modèle multiplié par un seul facteur** (0,354 nd) : -5 % en Europe,
  0 % en Méditerranée et 0 % sur les autres océans. Sans marée locale, l'addition ne fait
  qu'adoucir le modèle.
- **Selon la force du courant mesuré** : -19 % sous un demi-nœud, rien de net au-dessus.
- **Les cartes par endroit n'apportent presque rien** : -0,6 % contre un couple de poids
  par mer, et rien dès que la bouée la plus proche est à 100 km. Des poids parfaits, réglés
  sur la bouée elle-même, ne descendraient qu'à 0,306 nd. Chercher le prochain gain dans
  la marée et le courant général, pas dans les poids.
- **Une marée se branche sans refaire le réglage** : -13 % partout où un atlas répond,
  -27 % là où sa marée dépasse un demi-nœud ; refaire le réglage ensuite ne change rien.
- **À surveiller** : l'avance se resserre sur les bouées récentes (-5 % depuis 2024,
  -4 % [-10 ; +1] depuis 2025), cause inconnue. Le poids des vagues passe de 0,56 à 0,89
  entre les bouées d'avant 2024 et les suivantes (Atlantique et nord).

Après une nouvelle source : relancer, relire l'article. Un test compare ses chiffres au rapport.

**Le carnet** ([`docs/recherche`](../recherche/courant-sans-bouee.ipynb), français et anglais)
refait l'essentiel en moins d'une minute, avec deux poids par mer. Il lit un jeu sans
aucune valeur des atlas de l'Ifremer ni du SHOM, publié sur
[Hugging Face](https://huggingface.co/datasets/Qdonnars/ohmywind-buoys) :

```
python scripts/build_public_buoys.py build/bouees/buoys.parquet \
    --served build/bouees/buoys-served.parquet --atlases <dossier des atlas> \
    --out build/bouees/buoys-public.parquet
python scripts/build_research_notebook.py --out docs/recherche
```

## Pourquoi ces valeurs

- **0,6 par défaut pour le courant général.** Cette valeur sert là où SMOC sert, donc hors
  Méditerranée : les bouées de l'Atlantique et du nord y donnent 0,61. Le reste du monde
  donne 0,77 [0,74 ; 0,79] : à reprendre le jour où l'équation y sera servie.
- **0,7 par défaut pour les vagues.** Les mêmes bouées donnent 0,69. Le vent
  pousse aussi une bouée sans ancre, ce qui pouvait gonfler ce chiffre. Les radars
  côtiers, que le vent ne pousse pas, donnent la même chose : environ 0,7 en valeur
  médiane sur seize radars. À 15 m, le poids tombe à 0,28, comme attendu.
- **Trois kilomètres près de la côte.** Un effacement sur 10 km coûtait cher à
  Gibraltar (mauvais sens 23 % au lieu de 11 % à moins de 5 km de la côte) et ne
  gagnait nettement qu'à Ibiza et à Salerne.

## Ce que ce calcul ne fait pas

- **Il adoucit les pointes du large.** Un poids inférieur à 1 réduit l'erreur
  moyenne parce que le modèle place mal ses tourbillons, mais il rend un courant
  plus faible que le vrai là où le courant général domine : 62 % de la force des
  pointes en Méditerranée, contre 93 % pour le modèle mondial entier. Le sens, lui, ne change
  pas. À reprendre si un marin le signale.
- **Il ne dit rien des passes.** Les bouées n'y vont presque jamais.
- **Il ne rend pas les 4 nœuds de Gibraltar** : la pointe y reste sous-estimée,
  comme avec le modèle entier.
- **Neuf jours, une zone** (27 à 66 N, 32 O à 42 E). Au-delà : la marée seule sous
  un atlas, le total du modèle ailleurs.
