# Le courant de surface : trois parts additionnées

Mesuré le 24 décembre 2026. Code : `currents/surface.py`. Rapport complet :
[`surface-current.json`](surface-current.json).

```
courant = marée + 0,6 × courant général + 0,7 × dérive des vagues
```

- **La marée** est celle de la cascade (SHOM, atlas, sinon le modèle mondial).
  Elle garde toujours un poids de 1 : une donnée brute ne se corrige pas.
- **Le courant général et la dérive des vagues** viennent du modèle mondial SMOC
  (Copernicus, `cmems_mod_glo_phy_anfc_merged-uv_PT1H-i` : `uo`/`vo` et
  `vsdx`/`vsdy`).
- **Près des côtes** : une maille du modèle à terre compte pour zéro ; le courant
  général descend à zéro sur les trois derniers kilomètres ; les deux parts
  s'annulent en eau fermée, c'est-à-dire quand moins de 10 % des directions ont
  20 km d'eau libre (effet complet à partir de 30 %). Rade de Brest : 0. Goulet :
  0,13. Gibraltar : 0,41. Côte droite : 0,5. La grille `currents/shore.npz` vient
  du trait de côte OpenStreetMap (`scripts/build_shore_grid.py`).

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
4. Changer `GENERAL_WEIGHT` ou `WAVES_WEIGHT` seulement si la valeur servie sort de
   l'intervalle à 95 % de l'Europe entière.
5. Refaire les cartes (`scripts/build_coefficient_maps.py`) et les chiffres de la
   page [Les courants](https://ohmywind.fr/methodologie/courants).

Prolonger le jeu dans le temps : relancer le constructeur dans un dossier neuf.

## Résultats, bouées de surface

Poids ajustés avec la marée entière, intervalle à 95 % (tirage des bouées).
Notes : erreur moyenne en nœuds / mauvais sens quand le courant est fort, en % /
force des pointes du jour retrouvée, en %.

| Région | Bouées | Courant général | Vagues | Marée seule | Modèle mondial | Servi |
|---|---|---|---|---|---|---|
| Toutes | 1402 | 0,75 [0,73 ; 0,77] | 0,75 [0,70 ; 0,80] | 0,58 / 44 / 6 | 0,46 / 6 / 87 | 0,44 / 6 / 56 |
| Europe du Nord | 187 | 0,60 [0,53 ; 0,66] | 0,63 [0,51 ; 0,75] | 0,45 / 21 / 36 | 0,43 / 8 / 93 | 0,37 / 5 / 76 |
| Ibérie, Canaries | 77 | 0,59 [0,53 ; 0,65] | 0,70 [0,53 ; 0,87] | 0,38 / 44 / 11 | 0,33 / 6 / 86 | 0,30 / 6 / 55 |
| Méditerranée ouest | 83 | 0,50 [0,41 ; 0,58] | 0,65 [0,38 ; 0,91] | 0,43 / 45 / 1 | 0,43 / 10 / 102 | 0,38 / 10 / 63 |
| Méditerranée est | 70 | 0,68 [0,60 ; 0,77] | 1,04 [0,82 ; 1,27] | 0,53 / 45 / 3 | 0,43 / 5 / 84 | 0,42 / 5 / 53 |
| Gulf Stream | 93 | 0,67 [0,57 ; 0,76] | 0,71 [0,50 ; 0,91] | 0,61 / 46 / 3 | 0,52 / 8 / 91 | 0,48 / 8 / 56 |
| Caraïbes | 107 | 0,74 [0,67 ; 0,80] | 1,05 [0,82 ; 1,28] | 0,58 / 45 / 5 | 0,40 / 3 / 86 | 0,40 / 3 / 54 |
| Californie | 113 | 0,56 [0,50 ; 0,61] | 0,37 [0,25 ; 0,51] | 0,35 / 43 / 12 | 0,35 / 10 / 96 | 0,30 / 10 / 62 |
| Brésil | 93 | 0,74 [0,63 ; 0,82] | 1,20 [1,00 ; 1,43] | 0,55 / 46 / 6 | 0,40 / 4 / 80 | 0,40 / 4 / 50 |
| Aiguilles | 95 | 0,77 [0,72 ; 0,83] | 1,00 [0,83 ; 1,16] | 0,90 / 49 / 3 | 0,62 / 2 / 93 | 0,61 / 2 / 57 |
| Mozambique | 82 | 0,89 [0,83 ; 0,95] | 0,95 [0,70 ; 1,21] | 0,73 / 46 / 7 | 0,46 / 2 / 83 | 0,48 / 2 / 52 |
| Inde | 39 | 0,75 [0,68 ; 0,83] | 0,85 [0,44 ; 1,28] | 0,72 / 48 / 7 | 0,55 / 8 / 87 | 0,53 / 8 / 54 |
| Asie du Sud-Est | 108 | 0,78 [0,71 ; 0,86] | 0,57 [0,31 ; 0,83] | 0,74 / 44 / 4 | 0,57 / 7 / 73 | 0,56 / 7 / 46 |
| Kuroshio | 94 | 0,80 [0,73 ; 0,87] | 0,45 [0,22 ; 0,69] | 0,75 / 44 / 6 | 0,55 / 4 / 79 | 0,55 / 4 / 49 |
| Australie ouest | 60 | 0,70 [0,63 ; 0,78] | 0,65 [0,50 ; 0,82] | 0,55 / 48 / 4 | 0,44 / 12 / 92 | 0,42 / 12 / 59 |
| Australie est | 66 | 0,77 [0,72 ; 0,82] | 0,82 [0,61 ; 1,01] | 0,62 / 45 / 7 | 0,46 / 5 / 83 | 0,45 / 5 / 53 |
| Nouvelle-Zélande | 58 | 0,73 [0,65 ; 0,79] | 0,68 [0,55 ; 0,82] | 0,47 / 35 / 16 | 0,38 / 8 / 87 | 0,36 / 8 / 59 |
| Large, reste du monde | 226 | 0,73 [0,67 ; 0,79] | 0,79 [0,66 ; 0,90] | 0,57 / 43 / 7 | 0,42 / 4 / 88 | 0,41 / 4 / 57 |

## Pourquoi ces valeurs

- **0,6 pour le courant général.** Les 393 bouées de surface d'Europe donnent
  0,60 [0,55 ; 0,64], et le même poids de 0 à 1,5 nœud de courant général. Le reste
  du monde donne 0,75 : à reprendre le jour où l'équation y sera servie.
- **0,7 pour les vagues.** Les mêmes bouées donnent 0,73 [0,64 ; 0,82]. Le vent
  pousse aussi une bouée sans ancre, ce qui pouvait gonfler ce chiffre. Les radars
  côtiers, que le vent ne pousse pas, donnent la même chose : environ 0,7 en valeur
  médiane sur seize radars. À 15 m, le poids tombe à 0,28, comme attendu.
- **Trois kilomètres près de la côte.** Un effacement sur 10 km coûtait cher à
  Gibraltar (mauvais sens 23 % au lieu de 11 % à moins de 5 km de la côte) et ne
  gagnait nettement qu'à Ibiza et à Salerne.
- **Un seul jeu de poids.** Laissés libres de varier en douceur sur le globe, ils
  ne gagnent que 0,9 % d'erreur sur des bouées mises de côté.

## Ce que ce calcul ne fait pas

- **Il adoucit les pointes du large.** Un poids inférieur à 1 réduit l'erreur
  moyenne parce que le modèle place mal ses tourbillons, mais il rend un courant
  plus faible que le vrai là où le courant général domine : 53 à 63 % des pointes
  en Méditerranée, contre 84 à 102 % pour le modèle entier. Le sens, lui, ne change
  pas. À reprendre si un marin le signale.
- **Il ne dit rien des passes.** Les bouées n'y vont presque jamais.
- **Il ne rend pas les 4 nœuds de Gibraltar** : la pointe y reste sous-estimée,
  comme avec le modèle entier.
- **Neuf jours, une zone** (27 à 66 N, 32 O à 42 E). Au-delà : la marée seule sous
  un atlas, le total du modèle ailleurs.
