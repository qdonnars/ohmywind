# Calculer le courant là où aucune bouée n’est passée

*Libramer, 24 décembre 2026*

Une bouée mesure le courant là où elle passe. Un marin en a besoin partout. Peut-on régler un calcul sur quelques centaines de bouées, puis lui faire confiance là où aucune n'est jamais allée ? Nous avons construit une épreuve pour le savoir, en cherchant à prendre notre propre méthode en défaut.

**En bref**

- Nous avons retiré chaque bouée du réglage, avec toutes ses voisines, avant de prédire ce qu'elle avait mesuré. Sans aucune autre bouée à moins de 800 km, l'erreur moyenne reste de **0,34 nœud**, contre 0,38 pour le modèle d'océan et 0,43 pour la marée seule.
- **L'avance vient de deux choses simples** : une meilleure marée près des côtes, et un modèle d'océan que l'on adoucit. Là où nous n'avons pas de meilleure marée, multiplier le modèle par un seul nombre fait aussi bien que notre méthode.
- Une nouvelle marée se branche **sans refaire le réglage** : l'erreur baisse de 13 %, et de 27 % là où la marée est forte.
- **L'avance se réduit** : 20 % sur les mesures de 2021, 5 % sur celles de 2026.
- [Le code et un carnet à relancer](#refaire-lépreuve) sont en ligne.

*Ceci est une étude, pas un document nautique. Pour naviguer, les documents officiels et l'observation font foi.*

## Le problème

Deux familles de données décrivent le courant, et chacune n'en voit qu'une partie.

**Les atlas de marée** connaissent finement le va-et-vient de la marée près des côtes. Ils ignorent tout le reste : le courant qui longe la Norvège, les tourbillons de la Méditerranée, l'eau poussée par la houle.

**Les modèles d'océan** voient tout cela, mais avec une maille de plusieurs kilomètres. Près des côtes, leur marée est souvent trop faible. Au large, ils dessinent des tourbillons réalistes, parfois au mauvais endroit.

On pourrait choisir l'un ou l'autre selon l'endroit. Mais alors le courant saute d'une valeur à l'autre à la frontière, et il faut une règle particulière pour chaque mer. Nous voulions une seule méthode, la même partout.

## Une seule addition

> courant = marée + A × courant général + B × dérive des vagues

L'idée d'additionner ces trois parts n'est pas de nous. Mercator Ocean la publie déjà pour le monde entier : c'est le modèle mondial de Copernicus que nous utilisons ici, avec un poids de 1 pour chacune. Nous y changeons deux choses.

- **La marée** vient de la meilleure source connue à cet endroit. Son poids reste de 1 : nous ne corrigeons jamais une donnée de marée.
- **Le courant général** et **la dérive des vagues** gardent leur source, mais reçoivent des poids, A et B, qui disent quelle part mérite d'être gardée.

Si un modèle place un tourbillon au mauvais endroit, le compter en entier ajoute une erreur. N'en garder que 60 % fait perdre de la force, mais rapproche en moyenne de la réalité.

## Régler les poids sur des bouées

Des bouées dérivent sur toutes les mers. En Europe, nous en avons gardé 287, soit 104 000 heures de mesures, dont la moitié à plus de 180 km des côtes. Toutes ont perdu l'ancre flottante qui les tenait à 15 m : elles suivent l'eau de surface, comme un bateau, et le vent les pousse un peu. Le courant qu'elles mesurent vaut 0,47 nœud en moyenne.

Le réglage cherche deux cartes, une pour A et une pour B, qui répondent à trois demandes :

1. **coller aux mesures** des bouées ;
2. **rester continues** : deux points voisins en mer ont des poids proches, si bien qu'un endroit sans bouée prend la valeur de ses voisins ;
3. **revenir à une valeur moyenne** loin de toute bouée.

![Deux cartes de l'Europe. Le courant général compte un peu plus en Méditerranée qu'en Atlantique. La dérive des vagues compte le plus à l'ouest de l'Irlande et pour zéro en Méditerranée. Les points orange sont les bouées.](/methodologie/tidal/coefficients-europe.webp)

En Méditerranée, le courant général vient d'un modèle régional de Copernicus, plus juste que le modèle mondial : changer de modèle y a réduit l'erreur de 16 %. À côté de lui, les bouées ne demandent aucune dérive des vagues, d'où le zéro de la carte. Peut-être ce modèle en porte-t-il déjà l'effet ; nous ne l'avons pas vérifié.

## L'épreuve : retirer les bouées

Un réglage a toujours l'air bon sur les données qui l'ont produit. La seule question utile est : aurait-il été bon ailleurs ?

Nous avons donc pris les 287 bouées une par une. Pour chacune, nous l'avons retirée, nous avons refait tout le réglage sans elle, puis nous avons comparé la prédiction à ce qu'elle avait mesuré. Ensuite nous avons durci l'épreuve en retirant aussi toutes les bouées passées à moins de 50 km de sa route, puis 100, 200, 400 et 800 km.

En face, trois concurrents :

- **la marée seule** ;
- **le modèle d'océan**, tel que Copernicus le publie : le modèle régional en Méditerranée, le modèle mondial ailleurs ;
- **ce même modèle adouci**, c'est-à-dire multiplié par un seul nombre, réglé lui aussi sur les autres bouées. C'est le concurrent le plus gênant : s'il fait aussi bien que nous, notre méthode ne sert à rien.

![Erreur moyenne selon les bouées retirées : 0,336 nœud quand on retire la bouée seule, 0,340 quand on retire toutes ses voisines à moins de 800 km. Le modèle adouci est à 0,354, le modèle d'océan à 0,377 et la marée seule à 0,425.](#figure-retirees)

L'erreur bouge à peine quand les bouées s'éloignent : 11 % de moins que le modèle d'océan avec des bouées tout près, 10 % sans aucune à moins de 800 km. Quand le courant est fort, notre calcul se trompe de sens 5 % du temps, contre 7 % pour le modèle d'océan et 31 % pour la marée seule.

Il ne faut pas trop s'en féliciter. Tenir à 800 km est facile quand presque tous les poids raisonnables battent le modèle : le modèle adouci tient aussi bien. La vraie mesure de notre travail est l'écart avec lui, **5 % d'erreur en moins**, et 4 % à 800 km.

## D'où vient l'avance

**De la marée.** En Atlantique et en mer du Nord, où des atlas locaux répondent, nous faisons 12 % de mieux que le modèle d'océan, contre 6,5 % pour le modèle adouci. En Méditerranée, presque sans marée, les deux font exactement pareil : 5 %.

**Des courants faibles.** Sous un demi-nœud, l'erreur baisse de 19 %. Au-dessus, nous faisons jeu égal avec le modèle d'océan. Adoucir un modèle évite de grosses erreurs quand il invente un courant, mais n'aide pas quand le courant est bien là.

**Pas des cartes.** Nous pensions que l'essentiel du gain viendrait de poids ajustés à chaque endroit. C'est faux. Comparées à un simple couple de poids par mer, les cartes ne gagnent que 0,6 %, et plus rien dès que la bouée la plus proche est à 100 km.

Pour comprendre, nous avons demandé à chaque bouée ses propres poids. La première moitié de son parcours prédit-elle mieux la seconde que nos cartes, qui n'ont jamais vu cette bouée ? À peine : 0,318 nœud d'erreur contre 0,321. Le bon poids n'est donc pas vraiment une propriété du lieu. Même avec des poids parfaits, calculés après coup sur ses propres mesures, l'erreur ne descend qu'à 0,31 nœud. **Affiner les poids ne peut plus rapporter grand-chose.**

## Brancher une nouvelle marée

De nouvelles données de marée paraissent chaque année. Faut-il tout recommencer à chaque fois ? Nous avons réglé les poids avec la marée du modèle mondial, puis remplacé cette marée par celle des atlas locaux, **sans toucher au réglage**.

![Erreur avant et après le branchement d'une marée locale. Là où la marée locale dépasse un demi-nœud : de 0,49 à 0,36 nœud. BSH, 17 bouées : de 0,60 à 0,38. Ifremer, 21 bouées : de 0,33 à 0,28. Copernicus nord-ouest, 113 bouées : de 0,40 à 0,37.](#figure-branchement)

L'erreur baisse de 13 % partout où un atlas répond, et de 27 % là où sa marée dépasse un demi-nœud. Refaire ensuite tout le réglage ne change rien de mesurable. C'est la propriété que nous cherchions : **une meilleure marée améliore le résultat dès qu'on l'ajoute**, sans dérégler le reste.

Trois sources ont été éprouvées ainsi. Deux d'entre elles, le BSH et Copernicus, publient des prévisions dont nous avons extrait la marée nous-mêmes : leur résultat juge aussi cette analyse. Pour les atlas du SHOM, 13 bouées et 332 heures ne suffisent pas à conclure.

## Et les autres océans ?

Nous avons repris l'épreuve avec 1 402 bouées dans dix-sept régions du monde. Cette fois, chaque région est prédite avec un seul couple de poids, réglé sur toutes les autres.

![Écart d'erreur avec le modèle mondial dans dix-sept régions. L'erreur baisse partout, de 0,3 % au Mozambique à 11 % en Californie. L'écart n'est pas net au Brésil, au Mozambique et au large.](#figure-oceans)

L'erreur baisse dans les dix-sept régions, de 4 % en moyenne hors d'Europe. Mais **le modèle adouci fait exactement aussi bien**. Sans marée locale, notre méthode n'apporte rien de plus que ce coup de frein. Ce résultat dit où aller : ailleurs aussi, le gain viendra des atlas de marée.

## Ce que cette épreuve ne prouve pas

- **Elle ne dit rien des passes.** Les bouées n'y vont presque jamais. Dans un raz ou un goulet, tout repose sur l'atlas de marée.
- **L'avance se réduit avec les années.** Réglée sur les bouées d'avant 2024 et jugée sur les suivantes, la méthode garde 5 % d'avance en Atlantique et en mer du Nord. Avec 2025 pour limite, il reste 4 %, un écart qui n'est plus net. Les poids bougent aussi : celui de la dérive des vagues vaut 0,56 sur les bouées d'avant 2024 et 0,89 sur les suivantes. Le modèle mondial a peut-être progressé ; nous ne le savons pas.
- **La méthode affaiblit les courants du large.** Elle retrouve 65 % de la force des pointes, contre 89 % pour le modèle d'océan. C'est le prix d'une erreur moyenne plus faible, et un marin peut préférer l'autre choix.
- **Elle n'est pas toujours la meilleure.** Pour 23 % des bouées, le modèle d'océan fait mieux.
- **Une prévision se trompe davantage.** Nous avons utilisé les archives des modèles. Dans l'application, à plusieurs jours, l'erreur sera plus grande.
- **Une bouée n'est pas un instrument parfait.** Le vent la pousse dans le même sens que les vagues : le poids de la dérive des vagues compte sans doute une part de cet effet.

## La suite

L'épreuve nous dit où chercher : pas dans des poids plus fins, mais dans **de meilleures marées** et des **courants généraux mieux placés**.

Vous produisez ou connaissez des données de marée ou de courant ? Un atlas, des mesures au mouillage, un radar côtier : écrivez-nous à [contact@ohmywind.fr](mailto:contact@ohmywind.fr). La méthode est prête à les recevoir, et nous publierons ce qu'elles changent, en bien ou en mal.

## Refaire l'épreuve

Le cœur du calcul tient en quelques lignes :

```python
# Une ligne par heure, à l'est
# puis au nord, en nœuds.
parts = np.column_stack(
    [general, vagues])

# Une bouée compte pour la
# racine de ses heures.
p = heures_de_la_bouee ** -0.25
A, B = np.linalg.lstsq(
    p[:, None] * parts,
    p * (mesure - maree),
)[0]

courant = (maree + A * general
           + B * vagues)
```

**[Ouvrir le carnet](https://github.com/qdonnars/ohmywind/blob/dev/docs/recherche/courant-sans-bouee.ipynb)**

Le carnet reprend le réglage, les bouées retirées, le modèle adouci, le branchement d'une marée et les autres océans, avec le code et les résultats côte à côte. Il se relance en moins d'une minute sur un ordinateur ordinaire, et une section attend votre propre source de marée.

Rien à installer : vous pouvez aussi [le lancer en ligne](https://colab.research.google.com/github/qdonnars/ohmywind/blob/dev/docs/recherche/courant-sans-bouee.ipynb), avec un compte Google.

Il lit [le jeu de bouées](https://huggingface.co/datasets/Qdonnars/ohmywind-buoys), en téléchargement libre : 1 402 bouées de surface, avec les trois parts du modèle à chaque heure. Les atlas de l'Ifremer n'y sont pas, car nous n'avons pas le droit de les redistribuer, et ceux du SHOM non plus. Ses chiffres sont donc proches de ceux de cet article, pas identiques.

Pour tout refaire depuis les données d'origine :

- [construire le jeu de bouées](https://github.com/qdonnars/ohmywind/blob/dev/scripts/build_buoy_benchmark.py), avec un compte Copernicus gratuit ;
- [régler les cartes de poids](https://github.com/qdonnars/ohmywind/blob/dev/scripts/build_weight_grid.py) ;
- [passer l'épreuve complète](https://github.com/qdonnars/ohmywind/blob/dev/scripts/validate_surface_current.py), qui écrit tous les chiffres de cet article ;
- [lire le détail des mesures](https://github.com/qdonnars/ohmywind/blob/dev/docs/tidal-world/surface-current.md).

La page [Les courants](/methodologie/courants) montre le résultat en chaque point.

**Les mots employés.** « Erreur » : la longueur moyenne de l'écart entre la flèche calculée et la flèche mesurée. « Net » : qui résiste à un tirage au sort des bouées, dans 95 % des cas. « Mauvais sens » : plus de 90° d'écart, compté sur le quart des heures où le courant est le plus fort.

**Sources.** Bouées dérivantes ([10.48670/moi-00041](https://doi.org/10.48670/moi-00041)), modèle mondial ([10.48670/moi-00016](https://doi.org/10.48670/moi-00016)), modèles régionaux de la Méditerranée ([10.48670/mds-00359](https://doi.org/10.48670/mds-00359)) et du plateau nord-ouest ([10.48670/moi-00054](https://doi.org/10.48670/moi-00054)) : Generated using E.U. Copernicus Marine Service Information. Atlas de marée : Ifremer (MARC, PREVIMER) ; SHOM, Licence Ouverte 2.0 ; BSH, CC BY 4.0, analysés et modifiés par nos soins. Aucun de ces organismes n'a relu ce travail.
