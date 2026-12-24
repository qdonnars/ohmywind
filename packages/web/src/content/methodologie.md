# Méthodologie

OhMyWind est un planificateur de navigation à la voile open source, utilisable partout dans le monde, avec une précision renforcée sur les côtes atlantiques françaises. Cette page explique d'où viennent les données, comment on estime un passage, et ce que l'outil ne sait volontairement pas faire.

## Sommaire

- [Les sources de données](#les-sources-de-données)
  - [Vent : cascade multi-modèles](#vent--cascade-multi-modèles)
  - [Vagues et niveau de la mer](#vagues-et-niveau-de-la-mer)
  - [Courants : trois parts additionnées](#courants--trois-parts-additionnées)
  - [Courants de marée](/methodologie/courants) (page dédiée)
- [Comment on estime un passage](#comment-on-estime-un-passage)
  - [1. Choix du voilier-type](#1-choix-du-voilier-type)
  - [2. Découpage de la route](#2-découpage-de-la-route)
  - [3. Vent au milieu de chaque sous-segment](#3-vent-au-milieu-de-chaque-sous-segment)
  - [4. Polaire, angle au vent et tactique au près](#4-polaire-angle-au-vent-et-tactique-au-près)
  - [5. Vitesse à l'eau (STW)](#5-vitesse-à-leau-stw--efficacité-et-réduction-par-les-vagues)
  - [6. Vitesse au sol (SOG), courant et durée](#6-vitesse-au-sol-sog-courant-et-durée)
- [Comment on note la complexité](#comment-on-note-la-complexité)
- [Les conventions du domaine](#les-conventions-du-domaine)
- [Ce qu'OhMyWind ne fait pas](#ce-quohmywind-ne-fait-pas)
- [Sources et licences](#sources-et-licences)
- [Hébergement](#hébergement)
- [Code et contributions](#code-et-contributions)

## Les sources de données

### Vent : cascade multi-modèles

Toutes les prévisions vent passent par **Open-Meteo Forecast API** (API = Application Programming Interface, interface de programmation), sans clé d'accès, avec une cascade par horizon :

- **AROME** (Application of Research to Operations at Mesoscale, Météo-France, 1.3 km), modèle haute résolution sur l'Atlantique français et la Méditerranée, environ 48 h. C'est lui qui capture les thermiques, les renforcements de cap et les vents locaux.
- **ICON-EU** (Icosahedral Nonhydrostatic, DWD = Deutscher Wetterdienst, le service météo allemand, 7 km) prend le relais jusqu'à 5 jours.
- **ECMWF IFS** (European Centre for Medium-Range Weather Forecasts, Integrated Forecasting System, 25 km) couvre l'horizon 10 jours.
- **GFS** (Global Forecast System, NOAA = National Oceanic and Atmospheric Administration, l'agence océanographique américaine, 25 km) sert de filet de sécurité jusqu'à 16 jours.

Quand Open-Meteo ne répond plus, la dernière prévision reçue sert encore pendant six heures au plus, et un avertissement en donne l'heure.

Vitesses toujours en nœuds. Directions toujours en convention météo **TWD** (True Wind Direction, "d'où vient le vent").

### Vagues et niveau de la mer

**Open-Meteo Marine API**, redistribution sans clé de modèles de vagues (dont celui de Météo-France, distribué par Copernicus) et du modèle Copernicus pour le niveau de la mer :

- Hauteur, période et direction des vagues totales, plus la décomposition en vagues de vent et houle.
- Niveau de la mer relatif au MSL (Mean Sea Level), valeurs signées.

Suffisant pour la planification en eau libre et pour l'essentiel de la Méditerranée.

### Courants : trois parts additionnées

Le courant est la somme de trois parts : la marée, le courant général et la dérive des vagues. La marée vient de la meilleure source connue à chaque endroit. Les deux autres viennent du **produit SMOC** (Surface Merged Ocean Currents, courants de surface fusionnés) distribué par le Copernicus Marine Service. En Méditerranée, le courant général vient d'un modèle régional de Copernicus, plus juste. Ces deux parts comptent selon des poids réglés sur des bouées à la dérive, qui changent d'un endroit à l'autre, et s'effacent près des côtes et dans les eaux fermées. Le calcul et ses preuves sont décrits dans la page **[Les courants](/methodologie/courants#les-trois-parts-du-courant)**. SMOC donne ses parts à 1/12° de résolution (environ 8 km) :

- Le courant de marée prédit par modélisation harmonique.
- La circulation générale, vent compris (issue du modèle global Mercator NEMO = Nucleus for European Modelling of the Ocean, à 1/12°, assimilé sur SST satellite (Sea Surface Temperature, température de surface de la mer), altimétrie et profileurs Argo).
- La dérive de Stokes induite par les vagues.

Référence académique : **Lellouche, J.-M. et al. (2018)**. *Recent updates to the Copernicus Marine Service global ocean monitoring and forecasting real-time 1/12° high-resolution system*. Ocean Science, 14, 1093 à 1126. [doi.org/10.5194/os-14-1093-2018](https://doi.org/10.5194/os-14-1093-2018)

Limite assumée : 8 km est suffisant au large mais reste trop grossier pour les passes étroites de l'Atlantique français, où la marée vient des atlas décrits dans la page [Les courants](/methodologie/courants).

### Courants de marée

Près des côtes, le SMOC à 8 km ne suffit pas : OhMyWind sert les courants de marée depuis une cascade d'atlas harmoniques (SHOM, MARC, BSH, Copernicus), choisie point par point. Les sources, la règle de priorité, la précision de chacune, la carte de couverture et le calcul du courant en un point sont décrits dans une page dédiée : **[Les courants](/methodologie/courants)**.

## Comment on estime un passage

Quand on demande "combien de temps pour aller de Marseille à Porquerolles avec un croiseur de 40 pieds", OhMyWind procède en six temps.

### 1. Choix du voilier-type

On commence par associer le bateau à un **archétype** standard. Chaque archétype porte un polaire **ORC** (Offshore Racing Congress, l'organisme international de jauge) théorique, c'est-à-dire la vitesse du bateau pour chaque combinaison de **TWS** (True Wind Speed, vitesse réelle du vent) et **TWA** (True Wind Angle, angle entre le vent réel et le cap du bateau). OhMyWind n'associe pas un modèle commercial à un archétype côté serveur : la correspondance se fait à partir des descriptions textuelles publiées pour chaque archétype.

Les polaires de chaque voilier-type se consultent dans l'application, page [Configuration](/config) (l'engrenage en haut de l'écran), onglet **Bateau** : la tuile **Polaire résultante** trace celle du bateau choisi dans « Mon bateau », coefficient de performance appliqué. Le diagramme est tracé en demi-cercle (côté droit) : la vitesse du bateau est la distance au centre (en nœuds), l'angle au vent TWA est lu autour de la circonférence (0° = vent debout en haut, 90° = travers à droite, 180° = vent arrière en bas). Une courbe par valeur de TWS, celle choisie au-dessus du diagramme mise en avant.

> **Note de lecture.** Les polaires ne descendent pas jusqu'à TWA = 0°. Par convention, les tableaux ORC ne définissent la vitesse qu'à partir de l'angle minimal de remontée du bateau (typiquement 40° à 45°). Dans la zone "interdite" plus serrée que cet angle, OhMyWind ne lit pas un zéro dans la polaire (qui annulerait la vitesse de planification) : on bascule sur le calcul de louvoyage par projection VMG décrit à l'[étape 4 ci-dessous](#4-polaire-angle-au-vent-et-tactique-au-près). C'est pour cette raison que les courbes s'arrêtent avant le haut du diagramme, au bord d'une zone grisée.

Les fichiers source (JSON) sont dans le dépôt sous [`packages/data-adapters/src/openwind_data/routing/polars/`](https://github.com/qdonnars/ohmywind/tree/main/packages/data-adapters/src/openwind_data/routing/polars). Chaque fichier contient le tableau brut TWS x TWA, la classe de performance et les exemples de bateaux.

### 2. Découpage de la route

La route est une polyligne de points de route (point de départ, escales, arrivée). Pour chaque **tronçon** (paire de points de route consécutifs) de longueur $d$, OhMyWind calcule un nombre de sous-segments :

$$
n = \max\bigl(1,\ \lceil d / L \rceil\bigr)
$$

avec $L$ la longueur cible d'un sous-segment (10 milles par défaut, étirée jusqu'à 30 milles si la route entière dépasserait 10 points d'échantillonnage). Le tronçon est ensuite découpé en $n$ sous-segments d'égale longueur sur le grand cercle.

Conséquence concrète : un tronçon de 8 milles reste entier (1 segment, vent pris au milieu). Un tronçon de 25 milles est coupé en 3 segments d'environ 8 milles. Une route de 200 milles voit `L` étiré à 20 milles, pour ne pas saturer le serveur Open-Meteo.

![Découpage d'une route en sous-segments : un tronçon court reste entier, un tronçon moyen est coupé en trois, une route longue voit L étiré pour rester sous 10 segments.](./segmentation.svg)

### 3. Vent au milieu de chaque sous-segment

Pour chaque sous-segment, on lit le vent et la mer **au milieu géographique** (point médian sur le grand cercle) et **à l'heure où le bateau y passe**. Puis on calcule la vitesse réelle via le polaire interpolé. Le courant, lui, change en moins d'un mille dans un raz : là où un atlas de marée répond, il est lu **tous les demi-milles le long de la route**, à l'heure où le bateau s'y trouve. Sur une très longue route, les lectures s'espacent. Ailleurs, c'est celui du modèle global au milieu du sous-segment.

Cette heure dépend de la durée du sous-segment, qui dépend elle-même du vent et du courant du moment. OhMyWind avance donc sous-segment par sous-segment : il calcule la durée avec le vent d'une heure supposée, en déduit l'heure de passage, et recommence si le vent de cette heure-là n'est pas le même. Le sous-segment suivant part de l'heure ainsi obtenue, si bien que l'écart ne s'accumule pas le long de la route. Pour une arrivée choisie, le même calcul remonte de l'arrivée vers le départ.

Le vent et les vagues sont ceux de l'heure la plus proche dans la prévision. Le courant, lui, peut s'inverser en une heure dans un raz : il est suivi heure par heure tout au long du sous-segment (voir l'[étape 6](#6-vitesse-au-sol-sog-courant-et-durée)). Si le trajet dure plus longtemps que la prévision du modèle de vent, ses dernières heures sont conservées pour la fin de la route.

### 4. Polaire, angle au vent et tactique au près

Pour chaque sous-segment, on calcule d'abord l'**angle au vent** TWA à partir de la direction du vent TWD et du cap du segment :

$$
\text{TWA} = \bigl|\,\bigl((\text{TWD} - \text{cap} + 540) \bmod 360\bigr) - 180\,\bigr|
$$

soit la valeur absolue de l'écart angulaire ramenée dans $[0,\ 180]$. Les polaires sont symétriques babord/tribord en V1 (pas de gestion explicite de l'amure).

On lit ensuite la vitesse polaire $v_{\text{polaire}} = \text{polar}(\text{TWS},\ \text{TWA})$ par interpolation bilinéaire dans le tableau JSON de l'archétype.

**Cas du près serré.** Si l'angle au vent demandé est plus serré que l'angle optimal de remontée du polaire (typiquement $\text{TWA} < 40\degree$ à $45\degree$), le bateau ne peut pas tenir directement le cap : il faut tirer des bords. OhMyWind balaye TWA dans $[30\degree,\ 90\degree]$ pour trouver l'angle qui maximise le **VMG** (Velocity Made Good, projection de la vitesse polaire sur l'axe du vent : $v \cdot \cos(\text{TWA})$), puis projette la vitesse polaire à cet angle optimal sur le cap réel :

$$
v_{\text{eff}} = v_{\text{polaire}}(\text{TWA}_{\text{opt}}) \cdot \cos(\text{TWA}_{\text{opt}} - \text{TWA})
$$

Cette correction tient compte du surcroît de distance parcourue en louvoyant.

### 5. Vitesse à l'eau (STW) : efficacité et réduction par les vagues

La vitesse à l'eau (**STW** = Speed Through Water, vitesse par rapport à la masse d'eau) combine trois facteurs :

$$
\text{STW} = v_{\text{eff}} \cdot \eta \cdot k_{\text{vagues}}
$$

avec :

- **`η` (efficacité)** : facteur multiplicatif qui ramène le polaire ORC théorique à la voile réelle. **OhMyWind utilise la valeur 0.75 par défaut**, côté serveur comme dans l'interface web : c'est le « coefficient de performance » réglable de 50 à 100 % dans l'onglet Bateau, et le plan affiche la valeur utilisée à côté du nom du bateau. Valeurs de référence pour l'ajuster :
  - `0.85` régate (carène propre, voiles fraîches, équipage attentif)
  - `0.75` croisière (réglages standards, marges de confort, défaut OhMyWind)
  - `0.65` croisière chargée en famille (eau, gasoil, équipement, carène salie)
  - `0.55` mer formée, carène négligée, équipage réduit

- **$k_{\text{vagues}}$** : facteur de réduction multiplicatif en présence de mer formée, paramétré par la hauteur significative $H_s$ et l'angle au vent :

$$
k_{\text{vagues}} = \max\!\left(0{,}5,\ 1 - 0{,}05 \cdot H_s^{1{,}75} \cdot \cos^2\!\left(\frac{\text{TWA}}{2}\right)\right)
$$

Trois mécanismes derrière cette équation :

1. **Loi de puissance $H_s^{1{,}75}$**. L'énergie portée par la houle croît comme $H_s^2$ mais la perte de vitesse sature (un bateau ne s'arrête pas linéairement) : un exposant $1{,}75$ calibré empiriquement reproduit bien les essais en mer.
2. **Pondération angulaire $\cos^2(\text{TWA}/2)$**. Vaut $1$ par mer de face ($\text{TWA} = 0$, impact maximal : tape, ralentissement franc), vaut $0$ par mer arrière ($\text{TWA} = 180\degree$, surf possible, impact négligeable).
3. **Plancher $0{,}5$**. Dans la pratique, sous des conditions extrêmes le navigateur réduit la voilure ou se met à la cape ; on ne descend pas en dessous de 50 % de la vitesse polaire.

L'angle retenu est celui que le bateau navigue : au louvoyage, c'est son angle de VMG optimal (environ 45° du vent), pas l'angle de la route. Le sens de la mer est pris égal à celui du vent.

Exemple numérique : $H_s = 2\text{ m}$ au près strict ($\text{TWA} = 40\degree$) donne $k_{\text{vagues}} = 1 - 0{,}05 \cdot 2^{1{,}75} \cdot \cos^2(20\degree) \approx 1 - 0{,}05 \cdot 3{,}36 \cdot 0{,}883 \approx 0{,}85$, soit environ 15 % de vitesse en moins.

**Cas du moteur (optionnel).** Depuis la page **Config**, l'utilisateur peut renseigner deux valeurs pour son bateau :

- une **vitesse seuil d'allumage** (par exemple $2$ nœuds), sous laquelle on bascule au moteur ;
- une **vitesse au moteur** (par exemple $5$ nœuds), la vitesse appliquée tant que le moteur tourne.

Les deux champs doivent être remplis ensemble pour que la bascule s'active ; sinon la simulation reste 100 % voile (comportement par défaut). À chaque sous-segment, on calcule d'abord la STW à la voile avec la formule ci-dessus ; si cette STW tombe sous le seuil, on remplace la vitesse à l'eau par la vitesse au moteur. Dans ce cas, l'efficacité $\eta$ et le facteur de vagues $k_{\text{vagues}}$ ne s'appliquent plus : ce sont des proxys de réglage voile et de gîte/tapage qui n'ont pas de sens pour un moteur qui tourne à régime constant. **En revanche le courant continue d'être pris en compte** dans l'étape suivante (SOG) : un courant contraire annule la vitesse moteur tout autant qu'il annulerait la vitesse voile.

Côté affichage, l'allure du leg (Près / Travers / Largue / Arrière) est remplacée par **Moteur** dès que plus de la moitié de la distance du leg a été parcourue moteur en route. Sous ce seuil, l'allure voile prévaut même si quelques sous-segments ont basculé.

Cette modélisation est volontairement simple : pas de gestion de carburant, pas de seuil par angle au vent, pas de modulation du moteur par la mer. L'objectif est de rendre les estimations réalistes en zone de vent faible (typiquement Méditerranée d'été) sans transformer OhMyWind en gestionnaire de bord.

### 6. Vitesse au sol (SOG), courant et durée

La vitesse au sol (**SOG** = Speed Over Ground, vitesse par rapport au fond) vient du triangle des courants. Le courant a deux effets : une part porte dans l'axe de la route, l'autre en travers. Pour rester sur la route tracée, le bateau compense la part en travers en corrigeant son cap, et ce qu'il y consacre ne le fait plus avancer :

$$
\text{SOG} = \sqrt{\text{STW}^2 - V_{\text{travers}}^2} + V_{\text{axe}}
$$

$$
V_{\text{axe}} = V_{\text{courant}} \cdot \cos(\text{route} - \theta_{\text{courant}})
$$

$$
V_{\text{travers}} = V_{\text{courant}} \cdot \sin(\text{route} - \theta_{\text{courant}})
$$

La direction du courant $\theta_{\text{courant}}$ est en convention océanographique ("vers où il porte") : un courant dans le sens de la route s'ajoute, un courant opposé se retranche, un courant de travers ralentit toujours. À $5$ nœuds dans l'eau, $3$ nœuds de courant plein travers laissent $4$ nœuds sur le fond.

- **Au louvoyage**, le bateau va plus vite dans l'eau qu'il ne progresse vers sa destination. Il compense le travers en allongeant un bord et en raccourcissant l'autre, sans perte de temps, jusqu'à la limite de ce que ses bords permettent.
- **Au moteur**, la vitesse dans l'eau est la vitesse moteur que vous avez réglée.
- **Si le courant est plus fort que le bateau**, aucun cap ne permet de tenir la route tracée. Un avertissement le dit, avec les chiffres. La durée y est approximative : la SOG est celle que donne le courant dans l'axe, avec un minimum de $0{,}5$ nœud pour éviter une durée infinie.

Le courant change pendant que le bateau avance. OhMyWind parcourt donc le sous-segment par pas d'une heure, chacun avec le courant du moment, interpolé entre deux heures de prévision, jusqu'à ce que la distance soit couverte. Un courant contraire qui s'inverse en route ralentit le bateau, puis l'aide. La durée du sous-segment est la somme de ces pas, tels que :

$$
\sum \text{SOG}(t) \cdot \Delta t = \text{distance}
$$

**La durée est prudente quand le courant de travers s'inverse en route.** Le calcul suppose que le bateau reste sur la route à tout instant, et compense donc le courant dans un sens, puis dans l'autre. Sur une longue traversée, un équipage peut se laisser dériver et laisser les deux marées se compenser : il arrive alors plus tôt, en s'écartant de la route tracée.

La vitesse sur le fond affichée est la moyenne sur le sous-segment, le courant affiché est celui du milieu du passage. Les avertissements, eux, tiennent compte du courant le plus fort rencontré en route. La durée totale du passage est la somme des durées des sous-segments.

## Comment on note la complexité

La complexité d'un passage est lue sur **deux axes indépendants** :

- **Vent** : TWS maximum sur les segments, classé en 5 paliers de "calme" à "très fort".
- **Mer** : **Hs** (hauteur significative, soit la moyenne du tiers supérieur des vagues observées sur une fenêtre donnée) maximum, classée en 5 paliers aux seuils de l'échelle de Douglas des bulletins marine : plate (moins de 0,5 m), peu agitée (0,5 à 1,25 m), formée (1,25 à 2,5 m), forte (2,5 à 4 m), très forte (4 m et plus). À partir de "formée", la mer fait l'objet d'un avertissement. Ce sont les mots du bulletin, sauf "formée", le mot du bord, là où le bulletin dit "agitée".

Le niveau du passage est `max(niveau_vent, niveau_mer)`. Pas de moyenne magique, pas de score composite. C'est l'axe le plus dur qui dicte la difficulté.

| Niveau | Étiquette  |
|--------|------------|
| 1      | facile     |
| 2      | modéré     |
| 3      | soutenu    |
| 4      | exigeant   |
| 5      | dangereux  |

Deux signaux distincts viennent ensuite **incrémenter le niveau de +1** (plafonné à 5) quand la mer est cassée :

- **Vent contre courant** : courant ≥ 1.5 kt opposé au vent par ≥ 120° (typique des passes tidales atlantiques : Goulet de Brest, Raz de Sein, Raz Blanchard).
- **Clapot court** : cambrure $H_s / T_p^2 > 0{,}05$ avec $H_s \geq 0{,}8$ m. Détecte une mer du vent levée à courte période : Hs 1,2 m à Tp 4,5 s par exemple. Une longue houle au même Hs (Hs 1,8 m à Tp 11 s, cambrure ≈ 0,015) **ne déclenche pas** ce bump et garde son label "mer formée" : grosse, mais confortable. Quand **tous** les segments concernés sont au vent arrière ($|TWA| \geq 120°$), on parle de "clapot suiveur" : le warning reste émis (risque de départ au lof, d'empannage involontaire) mais on **n'applique pas** le +1 : le bateau marche avec la lame plutôt que dedans.

Les deux signaux peuvent coexister sur un même passage, mais **partagent un seul bump** (+1 total) : ils décrivent le même phénomène physique de mer cassée et ne se cumulent pas.

**Les rafales** sont dites, pas notées : le palier de vent reste celui du vent moyen. Quand la prévision en donne et qu'elles dépassent le vent moyen, elles figurent dans l'avertissement de vent, et à partir de 34 nœuds (force 8) elles font l'objet d'un avertissement à part, quelle que soit la taille du bateau.

Les avertissements (vent fort, fortes rafales, mer formée, vent contre courant, clapot court) sont rattachés à la portion de route concernée et restitués tels quels. L'état de mer de chaque pas de la route (son palier, un clapot, un vent contre courant) est décidé une seule fois, par le serveur : l'application et l'assistant lisent la même décision, avec les mêmes mots.

## Les conventions du domaine

Les directions sont mixtes par phénomène, c'est le standard métier :

- **Vent et houle** : "d'où" vient (TWD = True Wind Direction et TWA = True Wind Angle, convention météo).
- **Courant** : "vers où" porte (convention océanographique).

Le serveur normalise explicitement quand il compare vent et courant (détection de vent contre courant pour la complexité).

Côté niveaux de mer :

- En Méditerranée et au large, l'affichage reste en MSL.
- En zone MARC (Atlantique, Manche), la hauteur d'eau est donnée au-dessus du **zéro des cartes**. L'atlas en donne une première valeur (la plus basse mer prédite sur 19 ans), recalée sur les niveaux que le Shom publie port par port. Hors de portée de ces ports, la valeur de l'atlas reste telle quelle.
- Au fond d'un port, les mailles de l'atlas qui découvrent ont une marée coupée. La hauteur est alors lue dans la maille la plus proche dont la marée est entière, à 5 km au plus. S'il n'y en a pas, OhMyWind répond que la hauteur est inconnue. Le courant, lui, reste lu au plus près.
- Il faut compter environ 30 cm d'écart avec un annuaire des marées, et davantage dans le bassin d'Arcachon et en Gironde, où l'atlas sous-estime le marnage. Le vent et la pression, qui font monter ou baisser la mer, ne sont pas compris.

## Ce qu'OhMyWind ne fait pas

Par choix de conception :

- **Pas de routeur d'optimisation**. OhMyWind ne cherche pas la "meilleure route" ni la "meilleure fenêtre". Il restitue les données brutes ; l'interprétation revient au marin.
- **Une réparation de route, pas un routage**. Sur les côtes de France et des pays voisins (de Lisbonne à Rotterdam avec le sud de l'Angleterre, d'Alicante à Naples avec les Baléares, la Corse et la Sardaigne), une route qui coupe la terre est retracée en mer sur un trait de côte OpenStreetMap à environ 45 m, et un départ ou une arrivée placés à terre sont ramenés à l'eau la plus proche. Ce tracé évite la terre, rien de plus : il ne lit ni carte marine, ni roches, ni profondeurs, et l'eau la plus proche n'est pas toujours le port. L'application fait ce calcul dans votre navigateur, dit ce qui a changé et permet de revenir à votre tracé.
- **Pas un substitut à un atlas SHOM ou à une carte papier** dans une passe étroite. C'est un outil de planification, pas de pilotage.

Limites assumées des données :

- **MARC ne capture que la marée** : le courant général et la dérive des vagues viennent d'autres modèles. Il sert sur les passes critiques de l'Atlantique français (Manche, Finistère, Sud Bretagne, Aquitaine) où les marnages dépassent souvent 5 m et les courants peuvent excéder 5 nœuds dans les passes étroites. C'est cette donnée de marée haute précision qui justifie la cascade MARC → SMOC. Une surcote de tempête (composante atmosphérique non périodique) ne sera pas modélisée.
- **Open-Meteo SMOC à 8 km** est insuffisant dans les passes étroites de l'Atlantique. C'est explicitement signalé en sortie.
- **Atlas MARC figés en 2013**. Les amplitudes harmoniques sont stables dans le temps (variation millimétrique sur 10 ans), mais aucune actualisation n'est faite.

## Sources et licences

<div class="methodo-credits">

| Source | Licence | Mention et lien |
|---|---|---|
| Open-Meteo (vent, vagues, niveau de la mer, courants du modèle global) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [Weather data by Open-Meteo.com](https://open-meteo.com/) |
| AROME (via Open-Meteo) | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence) | Météo-France |
| SHOM Atlas C2D, édition 2005 | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence) | SHOM, [Courants de marée des côtes de France, produit numérique](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1). Données modifiées par OhMyWind : interpolées dans le temps et selon le coefficient. Ne pas utiliser pour la navigation. |
| Références altimétriques maritimes (niveaux des ports) | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence) | Shom, 2025, [doi.org/10.17183/MAREE_COURANTS_RAM](https://doi.org/10.17183/MAREE_COURANTS_RAM) |
| MARC PREVIMER (Ifremer, SHOM) | Redistribution des fichiers d'origine interdite | [Pineau-Guillou (2013)](http://archimer.ifremer.fr/doc/00157/26801/) |
| BSH, prévisions de courant (baie allemande, Elbe) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH), CC BY 4.0. Données modifiées par OhMyWind : analyse harmonique des prévisions, seule la marée est gardée. |
| Copernicus Marine, modèles régionaux de courant | [Licence Copernicus Marine](https://marine.copernicus.eu/user-corner/service-commitments-and-licence) | Generated using E.U. Copernicus Marine Service Information : plateau nord-ouest européen (NWS) [doi.org/10.48670/moi-00054](https://doi.org/10.48670/moi-00054), façade ibérique, Gascogne et Irlande (IBI) [doi.org/10.48670/moi-00027](https://doi.org/10.48670/moi-00027), Méditerranée (MED) [doi.org/10.48670/mds-00359](https://doi.org/10.48670/mds-00359). Données modifiées par OhMyWind : analyse harmonique, seule la marée est gardée ; en Méditerranée, le courant général est aussi calculé, prévision moins marée. |
| Copernicus Marine, modèles globaux (via Open-Meteo) | [Licence Copernicus Marine](https://marine.copernicus.eu/user-corner/service-commitments-and-licence) | Generated using E.U. Copernicus Marine Service Information : courants et niveau de la mer [doi.org/10.48670/moi-00016](https://doi.org/10.48670/moi-00016), vagues [doi.org/10.48670/moi-00017](https://doi.org/10.48670/moi-00017) |
| Marégraphes REFMAR (validation) | Libre, source obligatoire | REFMAR, [doi.org/10.17183/REFMAR#RONIM](https://doi.org/10.17183/REFMAR#RONIM) |
| Trait de côte (réparation des routes) | ODbL 1.0 | © les contributeurs d'OpenStreetMap |
| Code OhMyWind | AGPL-3.0-or-later, hors nom et identité visuelle | [TRADEMARK.md](https://github.com/qdonnars/ohmywind/blob/main/TRADEMARK.md) |

</div>


Référence académique pour MARC : Pineau-Guillou Lucia (2013). PREVIMER, Validation des atlas de composantes harmoniques de hauteurs et courants de marée. Rapport Ifremer, 89 p. [archimer.ifremer.fr/doc/00157/26801](http://archimer.ifremer.fr/doc/00157/26801/)

## Hébergement

OhMyWind est open source et tourne intégralement sur des plateformes gratuites. Il se compose de trois briques distinctes :

- **L'application web** [ohmywind.fr](https://ohmywind.fr) est un site statique servi par **Cloudflare Pages**, qui héberge gratuitement les pages publiques d'un dépôt open source, avec HTTPS et domaine personnalisé inclus. Les tableaux de prévision sont demandés par votre navigateur directement à Open-Meteo ; les estimations de passage et les courants de marée passent par l'API ci-dessous.
- **L'API REST** (`/api/v1/`) est le service que l'application web appelle pour estimer un passage, lister les voilier-types et lire les atlas de courants de marée.
- **Le serveur MCP** (`https://mcp.ohmywind.fr/mcp`) est le point d'entrée des assistants conversationnels compatibles MCP (Model Context Protocol) : il expose les mêmes calculs sous forme d'outils que l'assistant appelle pour répondre à une demande formulée en langage naturel.

L'API et le serveur MCP sont deux portes d'un même service : ils partagent le moteur de calcul et tournent dans un seul conteneur Docker sur **Hugging Face Spaces**, qui fournit gratuitement un conteneur Linux public, le HTTPS et un Dataset privé pour les atlas de courants de marée pré-calculés, tirés au moment de la construction de l'image. Tous deux sont joignables sous le domaine `mcp.ohmywind.fr`, qu'un Worker **Cloudflare** relaie vers le Space : changer d'hébergeur ne changerait pas l'adresse enregistrée dans les clients MCP.

Faire vivre un planificateur météo-marine open source, gratuit et sans compte serait significativement plus coûteux sans ces infrastructures. Merci à Cloudflare et à Hugging Face de les rendre accessibles à tous.

## Code et contributions

Le code d'OhMyWind est intégralement open source, sous licence AGPL-3.0-or-later : le fork et la redistribution restent libres, et toute instance modifiée exposée sur le réseau doit publier ses sources. Le code, les polaires, le prédicteur harmonique et la cascade de routage sont sur le dépôt GitHub. Les contributions sont bienvenues, en particulier sur les polaires de nouveaux archétypes et sur l'extension de la couverture MARC.

Deux choses ne sont pas couvertes par la licence AGPL : le nom « OhMyWind », qui fait l'objet d'un dépôt de marque à l'INPI, et l'identité visuelle (logo, icônes), qui reste protégée par le droit d'auteur. Vous pouvez forker le projet et le republier librement, sous votre propre nom et vos propres icônes. Le détail est dans la [politique de marque](https://github.com/qdonnars/ohmywind/blob/main/TRADEMARK.md).
