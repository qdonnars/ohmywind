# Prévoir le courant là où personne ne le mesure

*Libramer, 24 décembre 2026*

Une bouée mesure le courant là où elle passe. Un marin en a besoin partout. Peut-on régler un calcul sur quelques centaines de bouées, puis lui faire confiance là où aucune n'est jamais allée ? Nous avons construit une épreuve pour le savoir, en cherchant à prendre notre propre méthode en défaut.

**En bref**

- Nous avons retiré chaque bouée du réglage, avec toutes ses voisines, avant de prédire ce qu'elle avait mesuré. Même sans aucune bouée à moins de 800 km, l'erreur moyenne reste de **0,34 nœud**, contre 0,39 pour les modèles d'océan pris seuls et 0,43 pour la marée seule.
- Une nouvelle source de marée se branche **sans refaire le réglage** : l'erreur baisse de 13 %, et de 27 % là où la marée est forte.
- Sur des océans que le réglage n'a jamais vus, la méthode fait encore un peu mieux que le modèle mondial.
- Une de nos idées n'a presque rien apporté : faire varier le réglage d'un endroit à l'autre. Nous expliquons pourquoi.

## Le problème

Deux familles de données décrivent le courant, et chacune n'en voit qu'une partie.

**Les atlas de marée** connaissent finement le va-et-vient de la marée près des côtes. Ils ignorent tout le reste : le courant qui longe la Norvège, les tourbillons de la Méditerranée, l'eau poussée par la houle.

**Les modèles d'océan** voient tout cela, mais avec une maille de plusieurs kilomètres. Près des côtes, leur marée est souvent trop faible. Au large, ils dessinent des tourbillons réalistes, parfois au mauvais endroit.

On pourrait choisir l'un ou l'autre selon l'endroit. Mais alors le courant saute d'une valeur à l'autre à la frontière, et il faut une règle particulière pour chaque mer. Nous voulions une seule méthode, la même partout.

## Une seule addition

> courant = marée + A × courant général + B × dérive des vagues

- **La marée** vient de la meilleure source connue à cet endroit. Son poids est toujours de 1 : nous ne corrigeons jamais une donnée de marée.
- **Le courant général** et **la dérive des vagues** viennent des modèles de Copernicus. Leurs poids, A et B, disent quelle part de ces modèles mérite d'être gardée.

Si un modèle place un tourbillon au mauvais endroit, le compter en entier ajoute une erreur. N'en garder que 60 % fait perdre un peu de force, mais rapproche en moyenne de la réalité.

## Régler les poids sur des bouées

Des bouées dérivent sur toutes les mers et mesurent le courant qui les emporte. En Europe, nous en avons gardé 287, qui suivent l'eau de surface comme le fait un bateau, soit 104 000 heures de mesures. Le réglage cherche deux cartes, une pour A et une pour B, qui répondent à trois demandes :

1. **coller aux mesures** des bouées ;
2. **rester continues** : deux points voisins en mer ont des poids proches, si bien qu'un endroit sans bouée prend la valeur de ses voisins ;
3. **revenir à une valeur moyenne** loin de toute bouée.

![Deux cartes de l'Europe. Le courant général compte un peu plus en Méditerranée qu'en Atlantique. La dérive des vagues compte le plus à l'ouest de l'Irlande et pour zéro en Méditerranée. Les points orange sont les bouées.](/methodologie/tidal/coefficients-europe.webp)

## L'épreuve : retirer les bouées

Un réglage a toujours l'air bon sur les données qui l'ont produit. La seule question utile est : aurait-il été bon ailleurs ?

Nous avons donc pris les 287 bouées une par une. Pour chacune, nous l'avons retirée, nous avons refait tout le réglage sans elle, puis nous avons comparé la prédiction à ce qu'elle avait réellement mesuré. En face, deux concurrents : la marée seule, et le modèle d'océan seul, compté en entier (le modèle régional de Copernicus en Méditerranée, le modèle mondial ailleurs). Ensuite nous avons durci l'épreuve en retirant aussi toutes les bouées passées à moins de 50 km de sa route, puis 100, 200, 400 et 800 km.

![Erreur moyenne selon les bouées retirées : 0,336 nœud quand on retire la bouée seule, 0,342 quand on retire toutes ses voisines à moins de 800 km. Le modèle d'océan seul est à 0,387 et la marée seule à 0,425.](#figure-retirees)

L'erreur bouge à peine. **À 800 km de la bouée la plus proche, la méthode garde l'essentiel de son avance** : 12 % d'erreur en moins que le modèle d'océan seul, contre 13 % avec des bouées tout près. Quand le courant est fort, elle se trompe de sens 5 à 6 % du temps, contre 7 % pour le modèle d'océan et 31 % pour la marée seule.

## Ce qui n'a pas marché comme prévu

Nous pensions que l'essentiel du gain viendrait des cartes : des poids ajustés à chaque endroit grâce aux bouées du voisinage. **C'est faux.** Comparées à un simple couple de poids par mer, les cartes ne gagnent que 0,6 %. Et dès que la bouée la plus proche est à 100 km, elles ne gagnent plus rien.

Pour comprendre, nous avons demandé à chaque bouée ses propres poids. La première moitié de son parcours prédit-elle mieux la seconde que nos cartes, qui n'ont jamais vu cette bouée ? À peine : 0,318 nœud d'erreur contre 0,321. Le bon poids n'est donc pas vraiment une propriété du lieu. Il change avec les tourbillons et le temps qu'il fait.

Il y a une autre façon de voir cette limite. Donnons à chaque bouée les poids parfaits, calculés après coup sur ses propres mesures : l'erreur ne descend qu'à 0,31 nœud. **Affiner les poids ne peut donc plus rapporter grand-chose.** Ce qui reste vient d'ailleurs : des tourbillons mal placés, du vent qui pousse la bouée, de détails plus petits que la maille.

Ce résultat décevant est aussi une bonne nouvelle. Une méthode qui tient avec deux nombres par mer n'a pas besoin de bouées partout pour être utilisée ailleurs.

## Brancher une nouvelle marée

De nouvelles données de marée paraissent chaque année. Faut-il tout recommencer à chaque fois ? Nous avons réglé les poids avec la marée du modèle mondial, puis remplacé cette marée par celle des atlas locaux, **sans toucher au réglage**.

![Erreur avant et après le branchement d'une marée locale. Là où la marée locale dépasse un demi-nœud : de 0,49 à 0,36 nœud. Atlas du BSH : de 0,60 à 0,38. Atlas de l'Ifremer : de 0,33 à 0,28. Copernicus nord-ouest : de 0,40 à 0,37.](#figure-branchement)

L'erreur baisse de 13 % partout où un atlas répond, et de 27 % là où sa marée dépasse un demi-nœud. Là, le mauvais sens par courant fort tombe de 3,6 % à 0,2 %. Refaire ensuite tout le réglage ne change rien de mesurable.

C'est la propriété que nous cherchions : **chaque nouvelle source de marée améliore le résultat dès qu'on l'ajoute**, sans dérégler le reste.

## Et les autres océans ?

Nous avons repris l'épreuve avec 1 402 bouées dans dix-sept régions du monde. Cette fois, chaque région est prédite avec un seul couple de poids, réglé sur toutes les autres.

![Écart d'erreur avec le modèle mondial dans dix-sept régions. La méthode fait mieux partout, de 0,5 % au Mozambique à 11 % en Californie. L'écart n'est pas net au Brésil, aux Caraïbes et au Mozambique.](#figure-oceans)

La méthode fait mieux que le modèle mondial dans les dix-sept régions, et l'écart est net dans quatorze. Il reste modeste, 4 % en moyenne hors d'Europe, parce que nous n'y avons encore branché aucune marée locale. C'est là que se trouve le gain suivant.

## Ce que cette épreuve ne prouve pas

- **Elle ne dit rien des passes.** Les bouées n'y vont presque jamais. Dans un raz ou un goulet, tout repose sur l'atlas de marée.
- **La méthode adoucit les courants forts du large.** Elle retrouve 65 % de la force des pointes, contre 91 % pour le modèle d'océan seul. C'est le prix d'une erreur moyenne plus faible.
- **Elle n'est pas toujours la meilleure.** Pour 22 % des bouées, le modèle d'océan seul fait mieux.
- **L'avance se resserre sur les bouées récentes.** En Atlantique et en mer du Nord, réglée sur les bouées d'avant 2024 et jugée sur les suivantes, la méthode garde 5 % d'avance, et 4 % avec 2025 pour limite, un écart qui n'est plus net. Le réglage n'a pas vieilli : ajouter les bouées récentes ne change presque rien. Le modèle mondial a peut-être progressé, nous ne le savons pas encore.
- **Une prévision se trompe davantage.** Nous avons utilisé les archives des modèles, plus justes qu'une prévision à plusieurs jours.
- **Une bouée n'est pas un instrument parfait.** Le vent la pousse un peu, elle aussi.

## La suite

L'épreuve nous dit où chercher. Pas dans des poids plus fins, mais dans **de meilleures marées** et des **courants généraux mieux placés**. En Méditerranée, passer du modèle mondial à un modèle régional a réduit l'erreur de 16 %, bien plus que tout le travail sur les cartes.

Vous produisez ou connaissez des données de marée ou de courant ? Un atlas, des mesures au mouillage, un radar côtier : écrivez-nous à [contact@ohmywind.fr](mailto:contact@ohmywind.fr). La méthode est prête à les recevoir, et nous publierons ce qu'elles changent, en bien ou en mal.

## Refaire l'épreuve

Les bouées et les modèles sont en accès libre chez Copernicus. Les atlas de l'Ifremer se demandent à leur producteur : nous n'avons pas le droit de les redistribuer. Notre calcul est ouvert : [le script de l'épreuve](https://github.com/qdonnars/ohmywind/blob/dev/scripts/validate_surface_current.py), [le réglage des poids](https://github.com/qdonnars/ohmywind/blob/dev/scripts/build_weight_grid.py) et [le détail des mesures](https://github.com/qdonnars/ohmywind/blob/dev/docs/tidal-world/surface-current.md). La page [Les courants](/methodologie/courants) montre le résultat en chaque point.

« Erreur » désigne l'écart moyen, en force et en direction, entre le courant calculé et le courant mesuré. Un écart est dit « net » quand il résiste à un tirage au sort des bouées, dans 95 % des cas. Le mauvais sens est compté sur le quart des heures où le courant est le plus fort.

**Sources.** Bouées, modèle mondial et modèles régionaux : Generated using E.U. Copernicus Marine Service Information. Atlas de marée : Ifremer (MARC, PREVIMER), SHOM et BSH.
