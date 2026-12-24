# Les courants

Cette page complète la [méthodologie](/methodologie) d'OhMyWind. Elle décrit de quoi est fait le courant utilisé pour estimer un passage, d'où viennent les courants de marée, comment la source est choisie à chaque point de la route, ce que chaque source sait voir, et où la couverture s'arrête.

## Sommaire

- [Les trois parts du courant](#les-trois-parts-du-courant)
- [Comment nous choisissons une source](#comment-nous-choisissons-une-source)
- [Sources, priorité et couverture](#sources-priorité-et-couverture)
- [D'où vient la valeur affichée](#doù-vient-la-valeur-affichée)
- [Comment on déduit le courant en un point d'atlas](#comment-on-déduit-le-courant-en-un-point-datlas)

## Les trois parts du courant

Ce qui déplace un bateau en surface, c'est la somme de trois courants :

- **la marée**, qui tourne avec la lune ;
- **le courant général**, qui suit les grands mouvements de l'océan et le vent des derniers jours, comme le long de la Norvège ou à l'entrée de Gibraltar ;
- **la dérive des vagues**, qui pousse la surface dans le sens de la houle.

Partout, OhMyWind fait la même addition :

> courant = marée + A × courant général + B × dérive des vagues

**La marée** vient de la meilleure source connue à cet endroit ([voir plus bas](#sources-priorité-et-couverture)). Elle n'est jamais modifiée. **Les deux autres parts** viennent des modèles de Copernicus : le modèle régional pour le courant général en Méditerranée, le modèle mondial partout ailleurs. Leurs poids, A et B, **changent d'un endroit à l'autre** : au large, de 0,5 à 0,8 environ pour le courant général, de 0 à 0,8 pour les vagues. Ils restent inférieurs à 1 parce que ces modèles placent souvent un tourbillon au mauvais endroit : les compter en entier ajoute plus d'erreurs que cela n'en enlève.

**Près des côtes**, ces deux parts s'effacent. La maille du modèle mondial fait 8 km : elle ne voit ni une rade ni un goulet. Le courant général descend donc à zéro sur les trois derniers kilomètres. Dans une eau fermée, comme la rade de Brest ou le golfe du Morbihan, seule la marée compte. Là où aucun atlas ne répond, comme dans l'Øresund ou les Dardanelles, nous gardons au contraire le courant entier du modèle : la marée n'y est presque rien.

![Carte de la Bretagne. Le courant général compte pour un peu plus de la moitié au large, s'efface le long des côtes, et tombe à zéro dans la rade de Brest et le golfe du Morbihan.](/methodologie/tidal/coefficients-servis.webp)

Sur la carte en haut de cette page, touchez un point en mer : « Voir les composantes » donne chaque part heure par heure, et son poids à cet endroit.

### Comment le modèle du courant général est choisi

Un modèle plus fin n'est pas toujours plus juste. Nous en avons essayé trois de Copernicus, faits pour une seule région, contre le modèle mondial et sur les mêmes bouées à la dérive.

- **En Méditerranée**, le modèle régional à 4 km gagne nettement. Le modèle mondial y dessine des tourbillons de la bonne force, mais souvent au mauvais endroit. Sur 38 bouées qui n'ont pas servi au réglage, l'erreur moyenne passe de 0,37 à 0,31 nœud, et le mauvais sens quand le courant est fort de 15 % à 5 %.
- **En Atlantique, en Manche et en mer du Nord**, les deux modèles régionaux font moins bien que le modèle mondial, malgré leur maille plus fine. Nous gardons donc le modèle mondial.

Entre les deux, à l'ouest de Gibraltar, le passage de l'un à l'autre se fait en douceur.

### Comment ces poids ont été réglés

Des bouées dérivent sur toutes les mers et mesurent le courant qui les emporte. Nous en avons réuni 945 000 heures de mesures, de 2021 à 2026, dans seize régions côtières et au large, puis cherché les poids qui tombent le plus près de ce qu'elles ont vécu. Le résultat est toujours jugé sur des bouées qui n'ont pas servi au réglage.

Le réglage cherche deux cartes, A et B, qui satisfont en même temps deux demandes :

- **coller aux mesures** : l'écart entre le courant calculé et celui des bouées doit être le plus petit possible ;
- **rester continues** : deux points voisins en mer doivent avoir des poids proches. Un endroit sans bouée prend ainsi la valeur de ses voisins. La continuité s'arrête à Gibraltar et aux Dardanelles, là où le modèle du courant général change. À moins de 50 km des côtes, elle est plus lâche, parce que l'eau y change en quelques milles : les bouées restées à l'écart du réglage le confirment.

Loin de toute bouée, comme en mer Noire, les poids reviennent à la moyenne de l'Europe : 0,6 pour le courant général et 0,7 pour les vagues. En Méditerranée, les vagues comptent pour zéro : à côté du modèle régional, les ajouter éloignait le calcul des bouées. La marée, elle, garde partout un poids de 1. Les bouées ne vont presque jamais dans les passes : nous ne les laissons pas affaiblir les atlas là où ceux-ci font référence.

![Deux cartes de l'Europe. Le courant général compte un peu plus en Méditerranée qu'en Atlantique. La dérive des vagues compte le plus à l'ouest de l'Irlande et dans le golfe de Gascogne, et pour zéro en Méditerranée. Les points orange sont les bouées.](/methodologie/tidal/coefficients-europe.webp)

Nous avons fait le même travail avec les 1 402 bouées de surface du monde entier, pour le jour où l'application ira plus loin que l'Europe. Hors d'Europe, les deux poids sont un peu plus forts, autour de 0,75. En Méditerranée, les cartes montrent les poids que l'application utilise, ceux du modèle régional : les vagues y comptent donc pour zéro ici aussi.

![Deux cartes du monde. Le poids le plus juste du courant général va le plus souvent de 0,6 à 0,85, celui de la dérive des vagues de 0,6 à 1, sauf en Méditerranée où il est nul. Les points orange sont les bouées, les hachures les mers sans bouée proche.](/methodologie/tidal/coefficients-monde.webp)

**Ce que cela change**, sur 182 bouées de surface entre le golfe de Gascogne et la Norvège :

| Calcul | Erreur moyenne | Mauvais sens quand le courant est fort |
|---|---|---|
| La marée seule | 0,46 nœud | 22 % |
| Le modèle mondial seul | 0,44 nœud | 8 % |
| L'addition | 0,37 nœud | 4 % |

**Ses limites.** Loin des côtes, le calcul reste prudent : il retrouve les trois quarts de la force des pointes sur ces mêmes bouées, et un peu plus de 60 % en Méditerranée, où le courant général domine. Les bouées passent rarement dans les passes : là, ce sont les atlas de marée et leurs vérifications qui comptent. Quand une nouvelle source de courants arrive, nous refaisons le réglage sur les mêmes bouées. La méthode et les résultats complets sont [publiés avec le code](https://github.com/qdonnars/ohmywind/blob/main/docs/tidal-world/surface-current.md).

Mesures des bouées : « Generated using E.U. Copernicus Marine Service Information », [doi.org/10.48670/moi-00041](https://doi.org/10.48670/moi-00041).

## Comment nous choisissons une source

Il existe souvent plusieurs calculs de la marée pour un même endroit, et ils ne disent pas la même chose. Nous les départageons partout avec les mêmes questions, posées dans cet ordre.

1. **Avons-nous le droit de nous en servir ?** Nous lisons la licence chez le producteur et nous notons la date. Si elle ne permet pas de publier des valeurs tirées de la source, celle-ci peut nous servir à vérifier, jamais à vous répondre.
2. **Voit-elle cette eau-là ?** Dans une passe étroite, il faut un point de calcul tous les 500 m ou mieux. Le long d'une côte, quelques kilomètres suffisent. Au large, quand la marée est faible, celle du modèle mondial suffit.
3. **Que peut-on vérifier ?** Une source vaut ce que valent les preuves que nous avons sur place (voir ci-dessous).
4. **Est-elle juste sur ce qui compte en mer ?** D'abord le sens quand le courant est fort, puis la force des pointes, puis leur heure, et seulement ensuite l'erreur moyenne. Une erreur moyenne seule trompe : une source qui n'annonce presque rien paraît bonne et rate toutes les pointes.

**Les preuves, de la plus forte à la plus faible.**

| Preuve | Ce que c'est |
|---|---|
| Une mesure | Un radar côtier ou un courantomètre a mesuré le courant à cet endroit |
| Un courant et une heure de renverse publiés | Par un service hydrographique ou des instructions nautiques |
| Un courant publié, sans heure | Par un guide, un port ou une étude : la force se vérifie, pas l'heure |
| Aucune | Nous n'avons que la finesse de la source et la réputation de son producteur |

**Là où il y a des mesures**, en 27 lieux aujourd'hui, nous notons toutes les sources que nous pourrions servir. La règle qui les départage est écrite à l'avance, et un changement demande des mesures d'hiver et d'été qui vont dans le même sens. Les notes, lieu par lieu, et les limites de l'exercice sont [publiées avec le code](https://github.com/qdonnars/ohmywind/blob/main/docs/tidal-world/evaluation.md).

**Dans les passes étroites**, un radar ne voit rien : nous comparons au courant publié. Nous attendons une renverse à moins d'une heure de l'heure publiée, et une pointe d'au moins 60 % du courant publié. Sinon, l'application vous prévient ou retire la valeur, comme expliqué [plus bas](#sources-priorité-et-couverture).

**Quand la confiance baisse.** Nous partons de la meilleure source connue à chaque endroit, et nous lui faisons confiance. La confiance ne baisse que dans deux cas :

1. **Une référence officielle dit autre chose** : un service hydrographique, un port, un radar ou un courantomètre.
2. **Deux sources de confiance se contredisent.** Nous comparons l'Ifremer au SHOM, Copernicus à l'Ifremer ou au BSH. Le SHOM ne descend jamais sous « moyenne » à cause d'un autre modèle : c'est la référence en France. Deux atlas issus du même modèle ne comptent pas comme deux avis, et une maille trop grosse pour voir un goulet ne contredit pas une maille fine.

Le BSH publie des prévisions, et nous en tirons la marée : c'est notre calcul que nous notons, face à ses propres prévisions. Un chiffre trouvé sur un site de voile ne corrige ni un service officiel ni deux sources fines qui s'accordent. Il sert encore d'avertissement là où notre source est trop grossière pour voir la passe.

En moyenne, l'Ifremer retrouve bien le SHOM : sur 8 706 points communs où le courant atteint 0,8 nœud, ses pointes valent 93 % de celles du SHOM (médiane). L'écart est faible sur 69 % des points, moyen sur 21 % et fort sur 9 %. Nous l'avons mesuré sur la première quinzaine de mars 2026.

**Presque partout ailleurs, il n'y a pas de preuve locale.** La même règle s'applique, mais personne n'a vérifié le résultat à cet endroit. Nous faisons alors confiance à la source, et la fiche du point dit « pas encore évaluée ». Un avertissement demande une comparaison.

## Sources, priorité et couverture

Pour les passes critiques, OhMyWind ne se contente pas du SMOC à 8 km. Les courants de marée sont servis par une **cascade d'atlas** : chaque atlas est un jeu de constantes harmoniques précalculé, décrit par ses métadonnées (source, licence, résolution, rang de priorité, zone de validité), et le moteur ne connaît que ce format. Ajouter une zone du monde, c'est ajouter un atlas, pas du code.

**Les sources en production.**

**1. SHOM Atlas C2D (Service Hydrographique et Océanographique de la Marine).** L'édition numérique des atlas de courants de marée des côtes de France (Manche et Atlantique). Ce ne sont pas des mesures : d'après la notice du produit (édition 2005), ce sont des sorties de modèles de marée calculés entre 1988 et 2002 (TELEMAC-2D pour la plupart des zones, différences finies pour le Pas de Calais et l'Iroise), moyennées sur la colonne d'eau puis ajustées sur quelques mesures ponctuelles, et rééchantillonnées sur une grille de points plus lâche que le modèle. Le pas de cette grille est inférieur au kilomètre dans quelques cartouches (Golfe du Morbihan 0,55 km, Rade de Brest et Sein 0,6 km, cartouches de Bretagne nord) et de 1,3 à 20 km ailleurs (Ouessant 1,3 km, Iroise et Hague 2,7 km, Pertuis 2,8 km, Bretagne sud 4,5 km, Manche 17 km, Gascogne 20 km). Précision annoncée par le SHOM : écart moyen inférieur à 15 % sur les vitesses maximales à coefficient 95, déphasage de 30 à 60 min selon les zones, non évaluée pour l'Iroise, Ouessant et la Rade de Brest. 9 atlas, environ 13 000 points. Distribué [sur data.gouv.fr](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1) sous Licence Ouverte 2.0, avec la mention « Ne pas utiliser pour la navigation ». À chaque point, deux séries horaires de 13 valeurs U/V, l'une pour les vives-eaux (coefficient 95), l'autre pour les mortes-eaux (coefficient 45), de -6 h à +6 h autour de la pleine mer du port de référence de la zone.

**2. MARC PREVIMER (Modélisation et Analyse pour la Recherche Côtière, Ifremer + SHOM).** Atlas harmoniques continus à grille régulière, issus du modèle MARS 2D sur une bathymétrie récente. Résolutions : 250 m sur le Finistère, la Bretagne sud, la Manche et l'Aquitaine, 700 m sur le plateau de la Manche et du golfe de Gascogne, 2 km sur l'Atlantique nord-est (atlas ATLNE). 17 à 38 constituants harmoniques par cellule, prédicteur Schureman/Cartwright. Validation contre le marégraphe REFMAR de Brest (2008, 8 000 observations horaires) : RMSE 14 cm, r² 0,99 sur la hauteur.

**3. BSH (Bundesamt für Seeschifffahrt und Hydrographie, le service hydrographique allemand).** La baie allemande à 926 m et l'Elbe à 90 m, de l'embouchure à Brunsbüttel. Ce sont des prévisions de courant de surface (0 à 5 m), dont nous extrayons la marée par analyse harmonique. La série analysée va du 21 octobre au 22 décembre 2026 (dès le 19 octobre pour l'Elbe), soit deux mois. Mention : « Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH), CC BY 4.0 », [texte de la licence](https://creativecommons.org/licenses/by/4.0/), données modifiées.

**4. Copernicus Marine, trois modèles régionaux.** Le plateau nord-ouest européen à 1,5 km (NWS), la façade ibérique, Gascogne et Irlande à 3 km (IBI), la Méditerranée à 4,2 km (MED). Nous analysons un an de courants horaires de surface et n'en gardons que la marée. En Méditerranée, nous lisons aussi la prévision deux fois par jour, pour son courant général. Mention : « Generated using E.U. Copernicus Marine Service Information », [NWS, doi.org/10.48670/moi-00054](https://doi.org/10.48670/moi-00054), [IBI, doi.org/10.48670/moi-00027](https://doi.org/10.48670/moi-00027), [MED, doi.org/10.48670/mds-00359](https://doi.org/10.48670/mds-00359), [licence Copernicus Marine](https://marine.copernicus.eu/user-corner/service-commitments-and-licence), données modifiées.

**5. Le modèle mondial SMOC.** Maille de 8 km. Il donne séparément la marée (issue de FES2014), le courant général, vent compris, et la dérive des vagues. Nous lisons ces trois parts deux fois par jour, pour neuf jours. Sa marée sert là où aucun atlas ne répond, ses deux autres parts s'ajoutent partout, sauf en Méditerranée où le courant général vient du modèle régional. Au-delà de ces neuf jours, ou hors d'Europe, nous prenons son courant total, lu par [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Mention : « Generated using E.U. Copernicus Marine Service Information », [modèle global, doi.org/10.48670/moi-00016](https://doi.org/10.48670/moi-00016).

Toutes les licences sont réunies dans le tableau « Sources et licences » de la [méthodologie](/methodologie).

**La règle de priorité.** À chaque point de route, le moteur choisit ainsi la source de la marée :

```
si un point SHOM C2D est à 500 m ou moins           →  SHOM
sinon, parmi les atlas dont la zone de validité      →  l'atlas de rang le plus élevé,
       contient le point                                puis le plus fin (250 m, 700 m, 2 km)
sinon                                                →  la marée du modèle mondial (8 km)
```

Le rang est une décision écrite dans les métadonnées de l'atlas, pas une déduction : 3 estuaire ou passe, 2 côtier, 1 plateau, 0 bassin. À rang égal, la résolution la plus fine gagne. La **zone de validité** permet de confiner un atlas aux eaux où son producteur l'a validé : ATLNE couvre techniquement jusqu'à la mer du Nord, mais PREVIMER ne l'a validé que sur les côtes françaises, et une comparaison à trois ans de radar HF en baie allemande l'a mesuré 21 à 39 % sous les courants observés, avec 8 à 37° de retard de phase. Il est donc confiné au golfe de Gascogne, à la Manche et à la mer Celtique ; ailleurs, le repli global, dont la marée vient d'un modèle mondial validé, est la réponse honnête.

Pourquoi 500 m pour le SHOM et pas « partout où il a un point » : un bench sur 750 points du plateau, 16 passes et 1 500 points tirés au hasard (docs/bench/currents_resolution_2026-09-12_1347.md) a montré que SHOM et MARC s'accordent au large quelle que soit la distance (écart médian 0,15 kt), que MARC retrouve les pics des raz larges et colle mieux aux radars HF du Fromveur, et que SHOM ne garde l'avantage que là où son modèle descendait à 50 ou 150 m, c'est-à-dire les cartouches à pas sub-kilométrique. Le seuil de 500 m couvre ces cartouches presque en entier. Ailleurs, il ne retient que les abords immédiats de chaque point : environ deux points sur trois appartiennent à des cartouches au pas de 1,3 km ou plus.

**Où un atlas ne répond pas.** Un atlas de large (bassin ou plateau : ATLNE, MANGA, BSH à 926 m, Copernicus) ne donne la marée que là où elle est assez forte en vives-eaux : 1 kt pour les modèles d'océan (ATLNE, Copernicus Ibérie et Méditerranée), 0,2 kt pour ceux du plateau (MANGA, BSH, Copernicus mer du Nord). En dessous, la marée du modèle mondial suffit. Les atlas côtiers et de passe gardent toutes leurs cellules : près de la côte, la maille de 8 km ne voit pas la géométrie. Les comparaisons qui suivent ont été faites avec la marée seule, avant que nous y ajoutions les deux autres parts. Le détroit de Gibraltar est retiré des atlas Copernicus : la marée seule y efface l'entrée de l'eau atlantique. Face au radar du détroit, l'atlas ne rend que 39 % des pointes de courant et se trompe de sens 34 % du temps quand le courant est fort, contre 82 % et 8 % pour le modèle global. Même lui reste en dessous au plus fort du détroit, où le courant publié atteint 4 kt et plus : l'application vous le rappelle. Le nord de la Cornouaille répond aussi du modèle global, qui y rend 88 % des pointes contre 74 % pour le meilleur atlas. La Norvège de l'Ouest, de Haugesund au cap Stad, aussi : la marée seule n'y rendait que 22 % des pointes et se trompait de sens 40 % du temps, contre 68 % et 16 % pour le modèle global. Plus au nord, la Norvège, ainsi que l'Islande, répondent du global : des atlas existent, mais ils sortent de notre périmètre, la façade française et ses voisins, et l'atlas norvégien effaçait le courant côtier sans faire mieux que le global.

**Précision.** La maille d'un atlas dit ce qu'il peut voir : à 500 m ou mieux, une passe ; jusqu'à 1 km, un estuaire ; à 2 km, seulement « il y a de la marée ici » ; à 8 km, le large. Sous le tableau des courants d'un spot, une ligne nomme la source et, là où nous l'avons évaluée, la confiance dans la vitesse et dans les horaires.

**Ce qui est couvert, ce qui manque.** La carte en haut de cette page montre le courant au plus fort sur quinze jours, du 1er au 15 mars 2026, qui comptent une vive-eau. C'est la même addition que dans l'application : la marée de la source servie à chaque endroit, une part du courant général et une part de la dérive des vagues. Hors d'Europe, c'est le courant total du modèle mondial. Un bord droit sépare parfois deux couleurs : deux sources de marée s'y touchent sans dire tout à fait la même chose. Les passes et raz connus y sont posés un par un, avec la confiance que nous leur donnons. Une passe demande une grille à 1 km ou plus fine, parce qu'une maille de 3 km ne voit pas un détroit de 3 km de large : elle peut donc être inconnue au milieu d'une zone colorée. Toucher la mer interroge le serveur et donne la source qu'il choisit à cet endroit. La liste des sources, sous la carte, est classée par surface servie et se termine par une adresse pour nous en proposer une : toutes ne sont pas en libre accès, et c'est ce qui rythme l'extension de la couverture.

**Là où nous savons que nous ne savons pas.** Un chiffre faux présenté comme sûr est pire qu'une absence de chiffre. Deux cas retirent donc le courant au lieu de l'afficher. D'abord, une liste de zones documentées, où aucune de nos sources ne décrit le courant réel : la première est la Rance en amont de l'usine marémotrice, dont le niveau et les courants suivent les consignes d'exploitation d'EDF, pas la marée (un atlas y lit une eau morte, l'autre une marée libre, aucun des deux n'est vrai). Chaque zone porte sa raison et sa source, et n'en corrige aucune valeur : elle la retire. Ensuite, à moins de 3 km d'une passe connue que la source ne voit pas : une grille fine dont la carte a mesuré qu'elle rate le courant publié, ou toute grille grossière là où aucune source fine ne sert. Il y a une exception : quand la source tourne à moins d'une heure de l'heure publiée ou, faute d'heure publiée, quand rien n'indique qu'elle se trompe de sens, sa valeur est gardée même trop faible. Sous 60 % du courant publié, l'application vous prévient et donne ce courant (Pentland Firth, Lundy). Une valeur trop faible dans le bon sens vaut mieux que rien, une valeur dans le mauvais sens est dangereuse. Troisième cas, sans nom : l'eau morte d'un atlas côtier, une rivière au-delà du modèle de marée (la Seine en amont de Tancarville), un bassin, une écluse, où l'atlas tient un courant nul. Dans tous ces cas, le tronçon est calculé sans courant, la fiche affiche « inconnu », et un avertissement nomme l'endroit. Une zone à ajouter (écluse, barrage, estuaire dominé par le débit, chenal étroit) se propose par une issue sur le dépôt, avec la source qui la justifie.

## D'où vient la valeur affichée

Ce tableau parle de la marée, à laquelle s'ajoutent [les deux autres parts](#les-trois-parts-du-courant). Une valeur est soit **directement disponible**, soit **calculée à partir** d'autre chose. Directement disponible : c'est le chiffre publié par la source pour cette heure et cette maille, seule l'unité change. Calculée : la source ne donne pas de valeur pour cette heure, et c'est OhMyWind qui l'obtient.

| Source | Origine de la valeur horaire |
|---|---|
| Modèle mondial (Copernicus) | Calculée : ses trois parts, avec leurs poids. Au-delà de neuf jours ou hors d'Europe, son total est directement disponible |
| SHOM | Calculée à partir des tables du SHOM : entre les deux séries de vive-eau et de morte-eau, selon le coefficient du jour, et dans leur prolongement au-delà |
| MARC | Calculée à partir des constantes de marée publiées par l'Ifremer |
| BSH | Calculée à partir de deux mois de prévisions du BSH |
| Copernicus NWS, IBI et MED | Calculée à partir d'un an de courants horaires des modèles Copernicus (onze mois pour IBI, où décembre 2025 manque) |

Le long d'une route, le courant est ensuite interpolé entre deux heures, quelle que soit la source.

## Comment on déduit le courant en un point d'atlas

Tous les atlas de la cascade, sauf le SHOM qui publie des séries horaires, partagent le même format : les amplitudes et phases harmoniques des composantes **U** (est-ouest) et **V** (nord-sud) du courant sont stockées par cellule (90 m à 4,2 km selon l'atlas), une valeur par constituant astronomique. Pour évaluer le courant à un instant $t$ et une position donnée, OhMyWind exécute le prédicteur Schureman/Cartwright séparément sur U et V :

$$
U(t) = \sum_{i=1}^{N} H_i^U \cdot f_i(t) \cdot \cos\bigl(\sigma_i \cdot (t - t_0) + V_{0,i}(t_0) + u_i(t) - G_i^U\bigr)
$$

et symétriquement pour $V(t)$, avec :

- $H_i^{U/V}$ et $G_i^{U/V}$ : amplitude (m/s) et phase Greenwich (degrés) du constituant $i$ pour la composante considérée, lues dans la cellule de l'atlas ;
- $\sigma_i$ : pulsation du constituant $i$ (degrés par heure, par exemple $\sigma_{M_2} = 28{,}9841$ °/h) ;
- $V_{0,i}(t_0)$ : argument astronomique d'équilibre au début du jour de prédiction, calculé à partir des longitudes astronomiques de Cartwright (1985) ;
- $f_i(t),\ u_i(t)$ : corrections nodales (variation lente sur 18,6 ans liées aux mouvements de la lune).

Le résultat est la marée seule, première part du [courant affiché](#les-trois-parts-du-courant). Les atlas MARC publient aussi un courant moyen, hors marée : il n'est pas ajouté, le courant général du jour le remplace.

OhMyWind reconstruit ainsi $U$ et $V$ pour chaque sondage, puis en déduit la **vitesse** et la **direction** du courant de marée :

$$
V_{\text{courant}} = \sqrt{U^2 + V^2}, \qquad \theta_{\text{courant}} = \operatorname{atan2}(U,\ V)
$$

Convention océanographique : $\theta_{\text{courant}}$ donne la direction "vers où" porte le courant, en degrés vrais (0° = Nord, 90° = Est). C'est cette valeur qui est ensuite projetée sur le cap du segment dans le calcul de SOG (étape 6).

Constituants : 17 à 38 pour MARC PREVIMER, 17 pour le BSH et 18 pour Copernicus, que nous analysons nous-mêmes. Pour MARC, le jeu est un sous-ensemble du jeu standard de 60 constituants (dominé par M2, S2, N2, K2, K1, O1, P1 : la marée semi-diurne explique l'essentiel du signal en Atlantique français). Pour Brest, plus de 90 % de la variance du courant horizontal est portée par la composante tidale, ce qui justifie la précision native obtenue (RMSE 14 cm sur la hauteur, ratios comparables sur le courant).

### Quand nous calculons la marée nous-mêmes

Le BSH et Copernicus publient des courants heure par heure, sans les constantes de marée. Nous les calculons, toujours de la même façon.

1. **Partir de la série d'origine.** Aucune valeur n'est retouchée.
2. **Séparer les composantes de la marée** par la méthode des moindres carrés. Plus la série est longue, plus on en distingue : nous ne gardons que celles que sa durée permet de séparer. Il faut au moins 30 jours, et nous visons un an.
3. **Prédire** le courant à l'heure demandée, avec la formule ci-dessus.
4. **Contrôler.** Pour le BSH, nous avons mis de côté huit journées, quatre de vive-eau et quatre de morte-eau, puis comparé le calcul à ses prévisions de ces jours-là : la renverse tombait le plus souvent à moins d'une demi-heure de l'heure prévue, et la pointe était de 3 à 25 % trop faible selon la zone. Les atlas Copernicus sont comparés aux radars, là où il y en a.
5. **Publier** la durée, les dates et le nombre de composantes : ils sont sur cette page.

### Ce que nous nous autorisons à ajuster

Nous ne modifions jamais la vitesse ou la direction d'une marée pour la rapprocher d'un courant publié. Quand une source est trop faible, l'écart se montre, il ne se cache pas. La liste des ajustements permis est fermée.

- **L'unité** (partout). Des mètres par seconde ou des kilomètres par heure vers les nœuds.
- **Le zéro des hauteurs d'eau** (France, atlas MARC). L'atlas ne donne pas le zéro des cartes : nous le recalons sur les niveaux publiés par le SHOM. La hauteur seulement, jamais le courant.
- **Une composante de marée trop proche d'une autre pour la durée de la série** (BSH). Quatre composantes sur dix-sept (K2, P1, 2N2, MK4) sont déduites d'une voisine, avec le rapport lu dans un autre atlas (MARC).
- **La date d'un fichier** (BSH, Elbe). Certains fichiers de l'Elbe sont datés un jour trop tôt, ce que montre la comparaison avec les fichiers voisins. Nous corrigeons la date, pas les valeurs.
