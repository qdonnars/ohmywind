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

## Flyer A5 écoles de voile

Un recto A5, fond blanc, conçu pour l'imprimante de bureau : aucun bord perdu,
tout le contenu tient dans une marge de sécurité de 6 mm. Le fichier principal
est la version **A4 paysage avec deux exemplaires côte à côte**, avec deux
repères de coupe dans la marge (rien au milieu, pour ne rien laisser sur le
bord une fois coupé).

### Imprimer

1. Ouvrir `flyer-ecoles-de-voile/pdf/flyer-a4-2-par-page.pdf`.
2. Papier A4, orientation paysage, **échelle 100 % (taille réelle)**, pas de
   « ajuster à la page ». Un papier un peu épais (120 à 160 g) tient mieux sur
   un présentoir.
3. Plier la feuille en deux ou aligner les deux repères, et couper au massicot
   ou aux ciseaux : deux flyers de 148 × 210 mm.

Pour un imprimeur qui veut un fichier à l'unité, `pdf/flyer-a5.pdf` est le même
flyer au format A5 seul.

Deux variantes, mêmes noms suivis de `-clair` : la version sombre (en-tête
noir) pour l'imprimeur et le PDF à partager, la version **claire** (en-tête
blanc, titre noir, « payer » en teal) pour les clubs et capitaineries qui
impriment eux-mêmes : le noir plein consomme l'encre et bave sur une
imprimante de bureau. `flyer.html?theme=clair` l'ouvre dans le navigateur.

En bas à gauche, un cadre pointillé reçoit le tampon du club ou de la
capitainerie qui affiche le flyer.

### Modifier

Le flyer est une page HTML, `flyer-ecoles-de-voile/flyer.html`. Le texte se
change directement dedans, en respectant les règles de copy du projet :
vouvoiement, pas de tiret cadratin, un seul chiffre par affirmation. Les
polices et les couleurs sont celles du site (Inter, JetBrains Mono, tokens de
`packages/web/src/design/tokens.css`), les polices sont lues dans
`packages/web` sans copie.

Pour relire dans un navigateur : ouvrir `flyer.html` (une page A5) ou
`flyer.html?sheet=a4` (la feuille deux exemplaires).

Pour régénérer les PDF et les aperçus PNG :

```sh
cd marketing/flyer-ecoles-de-voile
./build.sh                       # trouve Chrome ou le Chromium de Playwright
CHROME=/chemin/vers/chrome ./build.sh
```

Le script ne dépend que d'un Chrome headless. Il écrit `pdf/` et `preview/`,
tous deux versionnés pour que le flyer soit récupérable sans rien construire.

### Ressources

Captures prises sur dev.ohmywind.fr le 21 novembre 2026, thème clair, en
français, avec Playwright (`chromium.launch({ channel: 'chromium' })`) et
`colorScheme: light`. L'émulation du MCP Chrome DevTools échoue (erreur de
protocole), et le « headless shell » de Playwright laisse des zones de carte
en basse résolution : prendre le Chromium complet. Dans le
localStorage avant navigation : `ow_lang=fr`, `ohmywind:onboarding-v1=done`,
et `ow_last_simulation_v1` supprimé (sinon `/plan` rouvre le formulaire au lieu
de calculer le deep-link). Ce Chrome n'a pas de police emoji : injecter la
webfont Noto Color Emoji en repli de `--ow-font-ui` avant la capture.

- `assets/capture-previsions-fr.png` : téléphone, 1080 × 2340 (viewport
  360 × 780 en ×3, mobile et tactile), page Explorer sur la passe des Grottes
  (`/?center=43.02,6.17&zoom=11` avec `ow_last_spot_v1` sur ce point).
  C'est le seul écran du flyer (la tablette a été retirée le 2026-12-02 :
  illisible une fois imprimée), dans une colonne à droite, sans annotation.
  Une légende sous le téléphone dit ce qu'il montre (le vent à Porquerolles,
  heure par heure, modèle par modèle). L'encadré « Exemple calculé » est
  séparé, sans date (« ce jour-là »), avec des chiffres sortis d'un vrai
  calcul (serveur de prod, `plan_passage`, cruiser_30ft, Marseille →
  Porquerolles le jeudi 3 décembre 2026 : départ 7 h 14,4 h sans alerte,
  départ 9 h 15,5 h avec « vent faible, passage très lent »). Ne jamais y
  mettre de chiffre qui ne sort pas de l'outil, ni de « départ conseillé » :
  l'app ne recommande pas de créneau. Ne pas le présenter comme ce que montre
  la capture (elle date d'un autre jour).
- La carte des courants est la première, sur fond teal clair : c'est le
  différenciant. Formulation choisie pour ne pas être contestée (des apps de
  courants existent, payantes ou sans prévision en gratuit) : « Ailleurs,
  souvent en option payante », pas « rare ».
- `assets/qr-app.svg` : le seul QR des applications, vers
  `https://ohmywind.fr/app` (Pages Function `functions/app.ts`) : l'App Store
  sur iPhone, Google Play sur Android, le site sur ordinateur. Version 2,
  correction M. L'adresse imprimée en clair reste `ohmywind.fr`, les deux
  badges officiels sont à côté.
- Les assistants IA n'ont ni encart ni QR : une ligne en pied renvoie à
  `mcp.ohmywind.fr`. Le flyer va aux écoles et aux capitaineries, l'appel
  reste l'application (choix du 2026-12-02).
- Un seul QR pour toute la communication : ne pas remettre de QR par
  boutique ou par assistant. Vérifié décodable sur un rendu à 4× ; à refaire
  si l'adresse change (commande en tête de `build.sh`).
- `assets/app-store-badge-fr.svg` : badge officiel « Télécharger dans l'App
  Store », en français, tel que fourni par Apple
  (`tools.applemediaservices.com`). Ne pas le modifier. Apple demande 10 mm
  de haut au moins à l'impression, un quart de sa hauteur en zone de
  dégagement, et de le placer avant les badges des autres boutiques : il est
  à gauche de celui de Google Play, à la même hauteur.
- `assets/google-play-badge-fr.png` : badge officiel « Disponible sur Google
  Play », en français, tel que fourni par Google. Ne pas le modifier, garder
  sa zone de dégagement, et la mention « Google Play est une marque de Google
  LLC » dans le pied.

### Liens cliquables

Dans le PDF, chaque QR code, l'adresse ohmywind.fr et les badges de l'App
Store et de Google Play sont des liens vers la même adresse que le code. Chrome les garde à l'export
(`/URI` dans le PDF) ; ils ne changent rien à l'imprimé.

### Mentions obligatoires

Le pied du flyer porte la licence (AGPL-3.0), l'association porteuse
(Libramer) et, depuis le 1er décembre 2026, une ligne pour les sponsors avec
l'adresse de contact : « Entreprises, clubs, écoles : nous cherchons des
sponsors pour garder cette météo gratuite, et sans publicité. » Elle dit un
souhait, pas une garantie : ne pas la tourner en promesse « sans pub ». Rien
d'autre dans le pied. Les mentions de sources,
d'OpenStreetMap et de Google Play en ont été retirées le 21 novembre 2026 à la
demande du porteur du projet ; la licence ODbL (fond de carte des captures) et
les règles d'usage du badge Google Play demandent pourtant chacune une mention.
Le badge de l'App Store, ajouté le 30 novembre 2026, en demande une aussi
(« Apple, le logo Apple et App Store sont des marques d'Apple Inc. ») : elle
n'est pas sur le flyer non plus, le pied n'ayant pas été rouvert. À trancher
avec le porteur du projet.

Le nom et le logo restent couverts par la [politique de marque](../TRADEMARK.md).

### Règles de copy propres au flyer

- Ne jamais promettre l'absence de publicité : le projet souhaite ne pas en
  mettre, il ne s'y engage pas. Les pastilles se limitent à gratuit, sans
  compte, sans traqueur, open source.
- Sous ohmywind.fr, une seule ligne en gris : « Le site, tout simplement,
  que vous pouvez ajouter à votre écran d'accueil ». À droite, les deux
  boutiques, chacune avec son QR et son badge dessous, sans texte : l'app est
  sur l'App Store depuis le 29 novembre 2026, et la phrase « Sur Apple ?
  L'app arrive sur l'App Store » a disparu. Pas de ligne de gratuité dans
  l'appel : le titre et le chapeau la disent déjà (choix du 21 novembre 2026).
- Le flyer parle aux gens qui paient une app météo : titre « Vous aimez payer
  votre météo ? », données publiques gratuites, association à but non
  lucratif qui les donne. « Gratuit pour de bon » est une promesse voulue ;
  elle ne s'étend pas à l'absence de publicité.
- L'avertissement « aide à la décision » n'est plus sur le flyer : l'app le
  porte déjà partout.
- Le site n'affiche plus de note de difficulté de 1 à 5, seulement des
  alertes : ne pas la réintroduire dans la copy.

### À faire plus tard

- Décliner en anglais si un club accueille beaucoup d'étrangers (l'app est
  déjà traduite en cinq langues).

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
