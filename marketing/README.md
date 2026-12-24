# Marketing

Supports de communication d'OhMyWind, prêts à imprimer ou à diffuser. Chaque
support vit dans son dossier, avec sa source, ses ressources et ses sorties
générées.

Les brouillons d'audit et de wording plus anciens restent dans
[`../marketing-drafts/`](../marketing-drafts/).

| Support | Source | Sorties | Usage |
|---|---|---|---|
| [Flyer A5 écoles de voile](flyer-ecoles-de-voile/) | `flyer.html` | `pdf/flyer-a4-2-par-page.pdf`, `pdf/flyer-a5.pdf` | À déposer à l'accueil des écoles de voile, clubs et capitaineries |
| [Visuels des stores](store-screenshots/) | `panels.html` | `out/<langue>/play/`, `out/<langue>/ios/` (non versionnés), `preview/` | Captures des fiches Google Play et App Store, en cinq langues. Sur Google Play depuis le 1er décembre 2026 ; pas encore sur l'App Store |
| [Image de partage](share-image/) | `share.html` | `packages/web/public/partage.png` | Ce que montre un lien vers ohmywind.fr dans une messagerie ou un réseau. `build.sh` la rend |

## Flyer A5 écoles de voile

Un recto A5, fond blanc, sans aplat sombre : il se tire sur une imprimante de
bureau sans bord perdu, tout le contenu tient dans une marge de sécurité de
6 mm. Le fichier principal est la version **A4 paysage avec deux exemplaires
côte à côte**, avec deux repères de coupe dans la marge.

### Imprimer

1. Ouvrir `flyer-ecoles-de-voile/pdf/flyer-a4-2-par-page.pdf`.
2. Papier A4, orientation paysage, **échelle 100 % (taille réelle)**, pas de
   « ajuster à la page ». Un papier un peu épais (120 à 160 g) tient mieux sur
   un présentoir.
3. Plier la feuille en deux ou aligner les deux repères, et couper : deux
   flyers de 148 × 210 mm.

Pour un imprimeur qui veut un fichier à l'unité, `pdf/flyer-a5.pdf` est le même
flyer au format A5 seul. Les polices (Inter, JetBrains Mono) sont intégrées
aux PDF.

### Ce qu'il dit

- Titre « Météo marine sans abonnement, par une association de marins. »,
  puis une introduction : les services météo publient leurs prévisions
  gratuitement, OhMyWind les rassemble dans une application gratuite et sans
  compte.
- Quatre écrans côte à côte, chacun avec un titre simple au-dessus et un
  paragraphe dessous (sans gras) : Le vent, Courant et marées, Comparer des
  navs, Comparer des spots.
- Une bulle de BD dont la pointe monte vers l'écran « Comparer des navs » :
  Brest → Camaret par le Goulet, le courant qui s'inverse, et une conclusion
  concrète (6 h si vous êtes du matin, sinon 14 h pour arriver avant la nuit).
- L'appel : un seul QR (`go.ohmywind.fr`), l'adresse ohmywind.fr en clair, les deux
  badges officiels, et un cadre pointillé pour le tampon du club ou de la
  capitainerie.
- Le pied : la recherche de partenaires, le connecteur pour les assistants
  IA (`mcp.ohmywind.fr`, une ligne, ni encart ni QR), les mentions de
  l'association Libramer et la licence.

### Modifier

Le flyer est une page HTML, `flyer-ecoles-de-voile/flyer.html`. Le texte se
change directement dedans, en respectant les règles de copy du projet
(vouvoiement, pas de tiret cadratin). Les polices et les couleurs sont celles
du site, lues dans `packages/web` sans copie. Pour relire : ouvrir
`flyer.html` (une page A5) ou `flyer.html?sheet=a4`.

```sh
cd marketing/flyer-ecoles-de-voile
./build.sh                       # PDF et aperçus, Chrome ou le Chromium de Playwright
CHROME=/chemin/vers/chrome ./build.sh
```

`pdf/` et `preview/` sont versionnés, pour que le flyer soit récupérable sans
rien construire.

### Les écrans

`assets/ecrans/` contient les quatre captures, faites pour ce flyer par
`tools/capture-flyer.cjs` contre le build de production servi en local
(`npx vite preview --port 4319` dans `packages/web`) :

```sh
node tools/capture-flyer.cjs record   # enregistre les prévisions (tools/flyer.har, non versionné)
node tools/capture-flyer.cjs          # rejoue l'enregistrement
```

Téléphone de 430 × 932 points en ×3, pour avoir plus de cases dans les
tableaux, sans la bande de la barre d'état (la barre de l'app reste). Les
scènes :

- **vent** : Groix, à l'heure des 48 prochaines où les modèles divergent le
  plus en direction (choisie d'office dans la ligne « Direction » du
  tableau), sélectionnée pour que les flèches de la carte s'écartent ;
- **courant** : le Goulet de Brest, onglet Courants, heure par heure ;
- **navs** : Brest → Camaret, samedi 5 décembre 2026, « D'autres départs »
  d'heure en heure, la liste commençant à 6 h ;
- **spots** : cinq spots d'expositions différentes (Penthièvre, Carnac,
  Port-Navalo, Arradon, Groix), pour que les cases se distinguent.

**La bulle est écrite pour le samedi 5 décembre 2026.** Ses chiffres sortent
de l'outil (`plan_passage` : 6 h, 2 h 19 ; 9 h, 4 h 04 ; 14 h, 3 h 07,
arrivée 17 h 07 ; `get_marine_forecast` au Goulet : courant contraire jusqu'à
2,4 nœuds vers 11 h). Si les captures sont refaites un autre jour, réécrire la
bulle avec les chiffres du nouvel écran. Ne jamais y mettre un chiffre qui ne
sort pas de l'outil.

### Ressources

- `assets/qr-go.svg` : le seul QR, vers `https://go.ohmywind.fr` (Worker
  `packages/app-link`) : l'App Store sur iPhone, Google Play sur Android, une
  page à trois boutons sinon. Pas `ohmywind.fr/app` : chez qui a déjà ouvert
  ohmywind.fr, le service worker de l'app intercepte la navigation et une
  copie ancienne affiche une 404. L'adresse imprimée reste ohmywind.fr.
  **N'imprimer qu'une fois go.ohmywind.fr en ligne.** Correction M, vérifié
  décodable sur un rendu à 4× ; à refaire si l'adresse change (commande en tête
  de `build.sh`). Ne pas remettre de QR par boutique ou par assistant.
- `assets/app-store-badge-fr.svg` : badge officiel « Télécharger dans l'App
  Store », tel que fourni par Apple. Ne pas le modifier, 9 mm de haut au
  moins, placé avant celui de Google Play.
- `assets/google-play-badge-fr.png` : badge officiel « Disponible sur Google
  Play », tel que fourni par Google, à la même hauteur visible que celui
  d'Apple (le PNG a du vide au-dessus et au-dessous, repris par des marges
  négatives).

Dans le PDF, le QR, l'adresse et les badges sont des liens cliquables.

### Règles de copy propres au flyer

- « Sans abonnement » dans le titre ; pas de promesse « sans publicité » (le
  projet le souhaite, il ne s'y engage pas).
- Mots simples : « le courant rentre, puis ressort », pas « flot » et
  « jusant ».
- Courants : « souvent payants ailleurs. En France et dans une grande partie
  de l'Europe. »
- Un seul « … », sur la liste des modèles.
- L'app ne recommande pas de créneau : la conclusion de la bulle est un
  exemple lu sur l'écran, pas une fonction de l'app.

### Mentions

Le pied porte la recherche de partenaires, l'association porteuse (Libramer,
RNA, date du JO) et la licence (AGPL-3.0). Les mentions de marque des badges
(« Google Play est une marque de Google LLC », « Apple et App Store sont des
marques d'Apple Inc. ») et de la licence ODbL du fond de carte ne sont pas sur
le flyer, à la demande du porteur du projet ; à rouvrir avec lui si un
imprimeur ou une boutique les exige. Le nom et le logo restent couverts par la
[politique de marque](../TRADEMARK.md).

## Visuels des stores

Sept panneaux pour les fiches Google Play et App Store : un titre, une capture
de l'application dans un téléphone, et une carte isobarique en fond qui court
d'un panneau à l'autre. Le dernier panneau dit ce qu'est l'application, sans
téléphone. Cinq langues : français, anglais, allemand, italien, espagnol.

État au 1er décembre 2026 : les sept panneaux remplacent les quatre captures
brutes de la fiche **Google Play** de l'application de production, dans les
cinq langues (envoi par l'API Android Publisher, anciennes captures gardées
hors dépôt). L'**App Store** garde ses captures d'origine : chez Apple elles
sont attachées à une version, les remplacer demande une nouvelle version
soumise à validation. Les panneaux `plan`, `departs` et `troncon` montrent le
plan sur téléphone de la 1.16.1.

### Modifier

Les titres et l'ordre sont dans la table `PANELS` de
`store-screenshots/panels.html`, une entrée par panneau et une clé par langue.
Mêmes règles de copy que le reste : vouvoiement, pas de tiret cadratin, aucune
promesse « sans pub » (gratuit, sans compte, sans traqueur, open source).

Pour relire dans un navigateur : `panels.html?sheet=1` (toute la suite) ou
`panels.html?panel=3&format=ios` (un panneau).

```sh
cd marketing/store-screenshots
./build.sh                          # français : out/fr/play (1080 × 1920), out/fr/ios (1290 × 2796)
LANGS="fr en de it es" ./build.sh   # les cinq langues
```

`out/` n'est pas versionné, `preview/<langue>-play.png` l'est pour relire la
suite sans rien construire.

### Captures

`captures/<langue>/*.png`, prises le 1er décembre 2026 sur le build de dev, à
390 × 844 points en ×3, thème clair, par `tools/capture.cjs` : la première
langue enregistre les prévisions, les autres les rejouent, pour que les cinq
jeux montrent les mêmes chiffres sans redemander la météo (mode d'emploi en
tête du script). Même recette que le flyer (Playwright,
`channel: 'chromium'`, localStorage posé avant la navigation, police emoji
injectée), avec une précision : la marge de la barre d'état est simulée par
`Emulation.setSafeAreaInsetsOverride({ insets: { top: 50 } })` en CDP, pour que
l'en-tête de l'application descende comme sur un vrai téléphone. Le panneau
dessine l'heure et les icônes par-dessus.

- `plan`, `troncon`, `departs` : Lorient vers Le Palais, mercredi 2 décembre 7 h.
- `modeles` : Explorer sur Groix ; `courants` : Port-Navalo.
- `spots` : huit spots entre Groix et Hoëdic.

À reprendre à la prochaine série : une fenêtre météo plus clémente (le plan
porte deux alertes, vent et mer), la liste « D'autres départs », dont les
colonnes vent et mer se touchent à 390 points de large, et des captures de
tablette (la fiche Google Play n'en a aucune).
