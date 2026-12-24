# Quoi de neuf dans OhMyWind

Toutes les versions d'OhMyWind, de la plus récente à la plus ancienne. Le site ohmywind.fr et le serveur MCP partagent un même numéro de version ; l'application Android garde le sien sur le Play Store.

Chaque version est aussi publiée sur la page [Releases](https://github.com/qdonnars/ohmywind/releases) du dépôt, et l'application affiche ce journal sur sa page « Quoi de neuf ». La marche à suivre pour publier une version est dans [docs/releases.md](docs/releases.md). English version: [CHANGELOG.en.md](CHANGELOG.en.md).

## 1.17.0 · Prochaine version · Des courants plus justes, et la hauteur d'eau au port

### Nouveautés

- Le courant est maintenant complet partout en Europe : à la marée s'ajoutent le courant général de l'océan et la dérive due aux vagues, comme le long de la Norvège, au large de l'Irlande ou en Méditerranée. La part de chacun change d'un endroit à l'autre et se règle sur les mesures de 287 bouées à la dérive. En Méditerranée, le courant général vient d'un modèle régional plus juste que le modèle mondial : trois fois moins de mauvais sens sur les bouées. Dans une eau fermée comme la rade de Brest, seule la marée compte ; dans un détroit que seul le modèle mondial couvre, comme l'Øresund, son courant est gardé entier (#734, #735, #736, #741).
- Sur la page « Les courants », la fiche d'un point donne le courant des 48 prochaines heures, avec sa direction. « Voir les composantes » le décompose heure par heure : la marée, le courant général et les vagues, chacun avec sa source et son poids à cet endroit. La page explique comment ces poids ont été réglés, cartes à l'appui. Dans une passe où notre source donne un courant trop faible, comme le Pentland Firth, la fiche porte le même avertissement que le spot (#734, #738, #740).
- Libramer, l'association qui édite OhMyWind, ouvre une page « Recherche ». Le premier article raconte comment nous avons éprouvé notre calcul du courant : en retirant des bouées, puis en vérifiant qu'il aurait été bon sans elles, limites comprises. Le code et les bouées sont ouverts, avec un carnet à relancer (#739, #742, #743).
- La page « Les courants » est refaite : une carte où la couleur donne la vitesse du courant complet au plus fort, une pastille de confiance sur chaque passe évaluée, et une fiche pour chaque point que vous touchez en mer, avec sa source et la confiance dans la vitesse et dans les horaires. Le modèle mondial y est en couleur lui aussi, et chaque source montre sur une petite carte où elle répond (#720, #721, #737).
- Sous les courants d'un spot, une ligne dit d'où vient la valeur et à quel point s'y fier. La confiance est la plus faible des deux, vitesse ou horaires ; la fiche du point donne le détail. Ce que nous n'avons pas évalué n'est pas noté (#720, #726).
- Nos sources de courant sont choisies sur des mesures : chacune est comparée à des radars et des appareils en mer, en 27 lieux, et les notes sont publiées. La page dit aussi d'où vient chaque valeur, directement disponible ou calculée (#709, #715).
- Votre plan donne la hauteur d'eau au départ et à l'arrivée, et dit si elle monte ou descend. Elle manque encore dans certains ports étrangers, comme Dublin ou Cuxhaven (#687).
- Dans les réglages du bateau, « Éviter la nuit » ajoute aux alertes un départ ou une arrivée de nuit, avec l'heure du lever ou du coucher du soleil. Le réglage est désactivé au départ et ne change pas le calcul (#687).
- Quand la météo annonce des rafales, l'alerte de vent les donne à côté du vent moyen, et une alerte à part vous prévient à partir de 34 nœuds. La difficulté du passage ne change pas (#685).
- Un lien vers un trajet peut ouvrir directement une comparaison de départs ou d'itinéraires. Son adresse la garde : vous la rechargez, l'enregistrez ou l'envoyez, et c'est la même qui s'ouvre (#684).
- Dans Claude et ChatGPT, la carte du trajet est redessinée : les routes et les départs se choisissent en haut, le résultat s'affiche dessous, et un bouton ouvre la même comparaison dans OhMyWind (#686, #698).
- Avant de calculer un trajet, OhMyWind donne à votre assistant la marée aux deux ports, le lever et le coucher du soleil, et ce qu'il vaut la peine de vérifier ou de vous demander : l'accès au port, votre tirant d'eau, la nuit (#692).
- Votre assistant voit pour chaque départ ce qui compte à cette heure : l'eau qui manque au port, l'attente devant une porte, le plus fort courant rencontré, la nuit en mer. Si vous refusez la nuit, la carte s'ouvre sur un départ de jour (#697, #704).
- Chaque hauteur d'eau donnée par votre assistant vient avec un rappel : calculée, elle peut être fausse dans un port, l'annuaire des marées fait foi (#704).
- Sur le site pour les assistants (mcp.ohmywind.fr), une page « Comment ça marche » montre qui fait quoi entre vous, votre assistant et OhMyWind, avec des consignes prêtes à copier (#700).
- La revue de presse accueille l'article de Peter Gustafsson sur BLUR.SE, qui cite OhMyWind parmi les logiciels de voile nés avec l'intelligence artificielle (#702).
- Votre plan reste à l'écran une fois en mer, même sans réseau : l'application indique que l'heure de départ est passée (#749).
- La météo laissée ouverte se met à jour toute seule, « Maint. » suit l'heure et la date de la prévision est toujours lisible (#749).
- Une route plus longue que la prévision de vent est signalée, avec les milles concernés (#750).
- À la première ouverture, un encart dit ce que fait l'application et propose de planifier un trajet ou de voir la météo d'un lieu (#751).
- Le bouton « Planifier » est toujours visible sur la carte (#751).
- Les noms de pays, de mers et de villes s'affichent dans votre langue (#751).
- Au clavier, vous pouvez ouvrir vos spots, parcourir les heures et supprimer un point de route (#751).
- Un lien partagé montre une image et une description de l'application (#751).
- Sous chaque plan, un rappel : l'application aide à décider, le bulletin officiel et vos cartes restent à lire avant de partir (#753).
- Quand le service météo ne répond pas, votre plan utilise la dernière prévision reçue et vous en donne l'heure (#752).

### Corrections

- « Maint. » donne le courant de la minute, et non plus celui de l'heure entamée : près de la renverse, le sens affiché pouvait être l'inverse du vrai (#744).
- Un trajet que le courant empêche de tenir ne se présente plus comme un trajet normal : l'alerte est visible d'emblée, l'étape est marquée et l'heure d'arrivée porte un « ≈ » (#744).
- Dans une étape, « de travers », « portant » ou « contraire » se lit sur la direction du courant, même quand il est plus fort que le bateau. L'alerte de vent contre courant précise que sa valeur est la plus forte rencontrée (#744).
- En Zélande, les courants de l'Escaut viennent maintenant de Copernicus : l'atlas utilisé jusqu'ici en voyait la moitié à Vlissingen, et les donnait à l'envers à Hansweert. À Bath, où aucune source ne voit le courant, l'application dit « inconnu ». Le Grevelingen, le lac de Veere et le Haringvliet, fermés par des barrages, n'annoncent plus de marée (#744).
- Quinze passes étaient mesurées à côté de leur courant, comme Port-Navalo, la Teignouse ou le raz Blanchard. Leur point est maintenant là où il est le plus fort (#744).
- La carte des courants dit qu'elle montre les valeurs les plus fortes du 1er au 15 mars 2026, et ce que veut dire un bord droit. Les tableaux indiquent le fuseau de leurs heures, et les vitesses sont partout en « kn » ou en nœuds (#744).
- Ouvrir l'application pendant une mise à jour du site pouvait laisser une page blanche, qui le restait à chaque visite. Elle se répare maintenant toute seule en quelques secondes, et un fichier manquant n'est plus gardé en mémoire (#724, #732).
- Autour de Saint-Malo et du cap Fréhel, le courant affiché partait parfois dans le mauvais sens en morte-eau. L'heure de la pleine mer qui sert à le calculer est corrigée (#712).
- Les durées de trajet changent. Le vent, la mer et le courant sont ceux de l'heure où vous passez, et le courant est suivi heure par heure : s'il s'inverse en route, la durée en tient compte (#691, #695).
- Le courant est lu tout au long de la route, tous les demi-milles, et plus seulement au milieu de chaque étape. À la sortie du golfe du Morbihan, le calcul voit 6 nœuds là où il en voyait 2,4. Le détail d'une étape donne le courant le plus fort rencontré (#696).
- Un courant qui traverse la route la rallonge : le bateau compense pour rester sur son tracé. S'il est plus fort que le bateau, un avertissement le dit (#693).
- Les courants sont plus proches de la réalité à l'est du détroit de Gibraltar, au nord des Cornouailles, au large du Portugal et de l'Espagne, et devant la Norvège de l'Ouest : le modèle mondial y remplace des atlas de marée qui annonçaient trop peu et se trompaient souvent de sens (#709, #715).
- Dans le canal de Bristol, les courants et les hauteurs d'eau sont beaucoup moins sous-estimés (#681).
- La page d'un spot et la carte du plan montrent enfin les courants fins de la mer du Nord et de l'estuaire de l'Elbe. L'application gardait jusqu'ici ceux du modèle mondial, ou affichait « courant inconnu », comme devant Cuxhaven (#679).
- Dans l'estuaire de l'Elbe et la baie allemande, l'heure de la renverse est plus juste : les courants viennent de deux mois de prévisions allemandes au lieu de cinq jours (#694).
- Dans une passe où notre source donne un courant trop faible, comme au Cap Ferret ou à Chausey, la valeur reste affichée avec un avertissement et le courant le plus fort que publient les documents nautiques. Vingt-trois passes de plus sont suivies (#690, #701, #711, #715, #720).
- Là où notre source voit moins du quart du courant publié, ou se trompe de sens, l'application n'affiche plus de chiffre : une bande hachurée dit « Inconnu », avec le courant publié. C'est le cas de la barre d'Étel, de l'Adour, des entrées de Saint-Malo et de Lorient. La hauteur d'eau y reste affichée (#701, #720).
- L'application ne dit plus « courant probablement faux » là où nous n'avons rien comparé, comme au large du Norfolk. Elle fait confiance à la source, et n'avertit que là où la comparaison montre un courant trop faible (#722).
- La confiance dans un courant ne baisse que si une référence officielle dit autre chose, ou si deux sources sérieuses se contredisent. Un chiffre trouvé sur un site de voile ne suffit plus : l'avertissement disparaît dans la rivière d'Auray, à la Teignouse et à Bréhat. Au large de la France, environ un point sur deux a maintenant une note (#727).
- Au détroit de Gibraltar et dans des passes étrangères comme le Pentland Firth, Ramsey Sound ou le détroit de Messine, l'application donne maintenant un courant au lieu de « inconnu » (#701, #711).
- En amont du barrage d'Arzal, sur la Vilaine, l'application n'annonce plus de marée ni de courant de marée : le barrage les arrête (#720).
- La résolution de chaque source de courant est affichée, dans la liste des sources, sur la fiche d'un point et sous les courants d'un spot : 250 m, 1,5 km ou 8 km ne voient pas les mêmes passes (#726).
- En zoomant sur la carte des courants, les cellules de chaque source apparaissent avec leur contour. La différence entre 250 m et 8 km se voit d'un coup d'œil (#728).
- Sur la carte des courants, la couleur le long des côtes est celle du courant que l'application utilise. Au sud du goulet de Brest et dans les anses de la rade, de grands carrés venus d'une source plus grossière la remplaçaient (#730).
- Sur la carte des courants, l'eau reste sans couleur là où le courant est inconnu, et dans les lacs (#731, #733).
- Sur téléphone, dans la liste des autres départs, le vent et la mer ne se collent plus : « 15–22 » et « 1,3–1,6 » se lisaient comme un seul nombre (#729).
- Les vagues, et le courant quand il vient du modèle mondial, sont lus à l'endroit le plus proche de votre point. Trois fois sur quatre, ils étaient pris plus au sud ou à l'ouest, jusqu'à une dizaine de kilomètres (#714).
- La hauteur d'eau au fond des ports est juste : elle ne change plus de plusieurs mètres quand le point est posé quelques centaines de mètres plus loin, comme à Saint-Malo ou aux Sables-d'Olonne. À Vannes et à Ars-en-Ré, elle vient enfin de l'atlas de marée (#680, #688).
- Le zéro des cartes suit les niveaux publiés par le Shom : dans la plupart des ports français, la hauteur annoncée était trop faible, jusqu'à 40 cm à La Rochelle. Là où elle n'est pas fiable, comme à Rochefort, elle n'est plus affichée (#680).
- Le coefficient de marée suit la définition officielle, bien plus près de l'annuaire (#681, #712).
- La carte du plan n'affiche plus de profondeur sous vos points : la grille était trop grossière, une roche pouvait affleurer là où 10 m étaient annoncés. Pour les fonds, fiez-vous à votre carte marine (#703).
- Le sens du courant est dit du point de vue de votre bateau. Votre assistant reçoit « courant avec vous » ou « contre vous », et pour une passe les heures où il porte dans chaque direction : il lui arrivait de l'annoncer à l'envers (#716, #717).
- Quand votre assistant lit le courant à côté d'un passage, OhMyWind lui signale l'endroit tout proche où il est nettement plus fort, ou la passe voisine dont le courant est inconnu (#719, #720).
- Votre assistant ne peut plus calculer un trajet qui traverse une île ou une presqu'île, comme Groix, Porquerolles ou Quiberon. OhMyWind refuse la route et lui en propose le plus souvent une en mer, à vérifier sur la carte (#710).
- L'alerte « Vent contre courant » précise que le courant est opposé au vent. En allemand, en espagnol et en italien, elle parlait d'un courant contraire, même quand il poussait le bateau (#716).
- Chaque source de courant est créditée, et les courants du SHOM sont présentés pour ce qu'ils sont, des valeurs calculées. Quand nos atlas de marée ne répondent pas, l'application le dit au lieu de changer de source sans prévenir (#689).
- Comparer les départs d'une route que vous venez de modifier n'affiche plus l'ancien passage au retour sur le plan. Dans l'application installée, un lien vers un trajet s'ouvre même quand un plan est déjà à l'écran (#684).
- Si un calcul n'aboutit pas, le plan affiché reste en place, avec un bouton pour réessayer (#749).
- Le vent s'affiche sans attendre les vagues et les marées. Sans réponse, l'application montre la dernière prévision gardée, avec sa date (#749).
- Une panne du service météo est annoncée comme telle, et non plus comme une absence de données (#749).
- Hors de l'heure de Paris, le jour affiché correspond aux heures, et un plan partagé garde son heure de départ d'un fuseau à l'autre (#749).
- Assistants IA : là où le courant d'une passe est inconnu ou sous-estimé (Corryvreckan, les Swellies, Falls of Lora…), la réponse le dit partout de la même façon, avec le courant publié (#750).
- Assistants IA : une comparaison de départs dit combien ont été laissés de côté faute de prévision (#750).
- Assistants IA : une période trop longue ou hors prévision est refusée avec une explication claire (#750).
- En mode sombre, les textes secondaires, les boutons et les tableaux se lisent mieux (#751).
- Quand le courant général et la dérive des vagues manquent, la fiche du courant et le plan disent que seule la marée est comptée (#752).
- Le serveur reste réactif quand plusieurs personnes comparent des départs en même temps (#752).

### Coulisses

- Comparer une semaine de départs est environ cinq fois plus rapide, et le serveur utilise bien moins de mémoire (#673, #713).
- Pour les programmes branchés sur notre serveur d'assistants : `favourable` et `adverse` deviennent `stream_with_you` et `stream_against_you` dans `get_tidal_stream` (#716).
- Le serveur installe exactement les versions que les tests ont vérifiées, et une seule mise en ligne à la fois (#746).
- Le serveur et le site sont contrôlés automatiquement toutes les demi-heures (#746).
- Le sens des courants est vérifié sur les vrais atlas à chaque changement du calcul (#746).
- Une page explique comment signaler une faille en privé (#746).
- La politique de confidentialité décrit ce qu'un assistant IA nous envoie, et le journal du serveur ne permet plus de retrouver une adresse (#753).

## 1.16.3 · 2026-12-22 · La page de l'association

### Nouveautés

- Une page présente Libramer, l'association qui édite OhMyWind : sa mission, son fonctionnement, ses informations légales et comment participer. Vous y accédez depuis « À propos » (#671).

### Corrections

- La page de l'association dit « sans compte ni abonnement », et les conditions d'utilisation en allemand décrivent mieux le statut de Libramer (#675).

### Coulisses

- Le QR code de nos flyers ouvrira directement l'application sur iPhone quand elle est installée, à partir de sa prochaine version (#657).
- Le test automatique sur simulateur iPhone repasse au vert (#659).

## 1.16.2 · 2026-12-02 · Un seul lien vers l'application

### Nouveautés

- ohmywind.fr/app vous mène au bon endroit : l'App Store sur iPhone, Google Play sur Android, le site sur ordinateur (#650).
- Le QR code de nos flyers passe par go.ohmywind.fr, qui fait de même et vous mène au bon endroit même si vous avez déjà ouvert le site sur ce téléphone (#655).

### Coulisses

- Les fiches de l'App Store et de Google Play sont revues : neuf visuels, la route tracée en premier, les courants de marée, la comparaison d'itinéraires et une description plus courte (#652).
- Les applications passent en 2.0.2, pour porter la nouvelle fiche de l'App Store (#651).
- Un nouveau flyer pour les écoles de voile : quatre écrans de l'application, un exemple Brest → Camaret et un seul QR code (#653).

## 1.16.1 · 2026-12-01 · Le plan repensé sur téléphone, et une carte courte dans votre assistant

### Nouveautés

- Sur téléphone, « Comparer » et « Nouvel itinéraire » sont posés sur la carte, et la ligne du départ se résume à l'heure et à « Modifier » (#629).
- Sur téléphone, ouvrir un tronçon agrandit le panneau jusqu'à son détail et cadre la carte dessus ; ses pas se feuillettent en glissant d'une carte à l'autre (#630, #635, #639).
- Sur téléphone, comparer d'autres départs ou un autre itinéraire ne change plus votre plan : vous touchez une option pour la voir, puis « Retenir » pour l'adopter, et « Annuler » y revient (#631, #638).
- Sur téléphone, dès que vous modifiez le tracé, le panneau se replie sur « La route a changé » et son bouton « Recalculer », pour laisser la carte au tracé (#636).
- Ouvert dans le navigateur d'un iPhone ou d'un iPad, le site propose d'installer l'application depuis l'App Store (#644).
- Dans votre assistant, le plan tient en une carte courte : le choix du départ ou de la route, le résumé, l'alerte la plus sérieuse et la carte. « Détail et carte » l'ouvre en plein écran, avec tous les tronçons (#633, #634).

### Corrections

- Dans l'application Android, les boutons du bas de l'écran ne passent plus sous les boutons du téléphone (#640, #641).
- Sur téléphone, la route se cadre au-dessus des boutons de la carte (#637).
- Sous les tronçons du plan, la ligne « Prévisions du … » ne porte plus que leur date ; la mention Open-Meteo et sa licence restent dans le menu (#646).
- Dans votre assistant, la vue du plan dit quand le calcul a échoué au lieu de charger sans fin, et une durée de six heures ne s'affiche plus « 5h60 » (#632).

### Coulisses

- Les applications iPhone et iPad sont construites avec les outils d'iOS 27 (#626, #628).
- Le flyer pour les écoles de voile porte le lien vers l'App Store, où l'application est disponible, et une ligne pour les sponsors (#642, #647).
- Les visuels des fiches de boutique existent en cinq langues (#645).
- Les applications passent en 2.0.1, pour porter de nouvelles captures et une nouvelle description sur l'App Store (#648).

## 1.16.0 · 2026-11-25 · La carte en plein écran, des Réglages refaits, et la route retracée en mer par l'application

### Nouveautés

- La carte prend tout l'écran : plus de bandeau en haut, le menu, la recherche et les réglages flottent sur la carte, dans l'explorateur, le planificateur et la comparaison des spots (#599, #600, #619).
- Dans la comparaison des spots, plus de colonne à droite sur ordinateur : vos spots se choisissent partout par le bouton « Spots » (#619).
- Sur ordinateur, le panneau du planificateur est posé sur la carte, détaché des bords ; les boutons et la recherche se rangent à côté (#603).
- Le menu s'ouvre sur le côté et regroupe tout : Explorer, Planifier, Comparer, Quoi de neuf, Réglages, Méthodologie et À propos (#595).
- Les Réglages s'ouvrent par-dessus la carte, sans quitter la page, avec les mêmes écrans sur téléphone, tablette et ordinateur (#596, #597, #598).
- Le thème peut suivre celui de votre appareil, avec le mode Auto (#594).
- Les balises et amers se règlent une fois pour les deux cartes, dans les Réglages, et sont affichés par défaut (#594, #610).
- Sur téléphone, la recherche s'ouvre en plein écran et propose d'abord vos spots (#599).
- Une route tracée à travers une île ou une presqu'île est retracée en mer avant le calcul, de Lisbonne à Rotterdam et d'Alicante à Naples ; « Revenir à mon tracé » l'annule (#573, #586, #593).
- À la souris, des boutons + et − permettent de zoomer sur les cartes (#470, #587).
- Quand un modèle météo ne couvre pas le lieu choisi, le tableau dit lequel le remplace (#597).

### Corrections

- Les chiffres d'un plan tombent juste : vitesses, distances et durées se recoupent (#532, #583).
- Sur téléphone, le clavier ne cache plus ce que vous saisissez (#569, #584, #608, #609, #612, #614).
- Sans réseau, un message discret vous prévient quand une demande échoue, et le calcul reprend dès que le réseau revient, sans recharger la page (#607, #611).
- Dans le navigateur d'un téléphone, ou depuis l'écran d'accueil, le bas de l'écran n'est plus coupé (#613).
- Un spot enregistré n'est plus entouré d'un carré quand on le touche (#545, #584).
- Dans la comparaison des spots, un point placé à terre n'affiche plus de vagues (#480, #582).
- Dans le planificateur sur téléphone, les boutons de la carte ne se chevauchent plus et la carte reste visible quand le tiroir est monté (#579, #587).
- Les aides de la carte parlent de toucher sur un écran tactile et de cliquer à la souris (#579, #587).
- Les réglages disent vrai sur deux points : vos préférences restent sur l'appareil, et l'ordre des modèles météo compte aussi pour vos plans de passage (#579, #587, #600).
- « Garder l'écran allumé » n'est plus proposé sur ordinateur, où il ne sert pas (#602).
- Sur iPhone, à partir d'iOS 27, la position n'est demandée qu'une fois ; ce correctif arrive avec la prochaine version de l'application (#571, #585).

### Coulisses

- Le tracé des routes se fait sur votre appareil : le serveur ne fournit plus que le trait de côte (#586, #590).
- Les tests automatiques des applications sont plus fiables (#578, #604).

## 1.15.0 · 2026-11-24 · Hors ligne en mer, et de vraies applications mobiles

### Nouveautés

- Sans réseau, l'application rouvre sur ce que vous regardiez : les prévisions du dernier lieu consulté et de vos spots enregistrés restent sur l'appareil et s'affichent avec leur date, et une application installée revient sur le plan en cours (#537, #561).
- Toutes les pages s'ouvrent hors ligne dès que l'application est installée, méthodologie et réglages compris (#561).
- Dans l'assistant, un plan donne la marée au départ et à l'arrivée, et peut se calculer avec la polaire de votre bateau (#542).
- Le lien vers un plan donné par l'assistant porte le moteur et l'efficacité du calcul, et l'application les applique à ce plan sans toucher à vos réglages (#534, #541, #543).
- Les applications mobiles gagnent ce qu'un site ne fait pas : une vibration au dépôt d'un point de route, l'écran qui reste allumé tant qu'un plan est affiché (un réglage permet de le couper), des raccourcis sur l'icône, les liens du site qui ouvrent l'application, et une copie de vos spots et réglages gardée par le téléphone (#557, #563).
- Ouvert sur un téléphone, le site propose d'installer l'application (#560).
- Les pages de méthodologie, de confidentialité et de conditions suivent le thème clair ou sombre de l'application (#557).

### Corrections

- Sur téléphone, le tiroir du plan cède la place au lieu de pousser la page hors de l'écran (#563).
- Dans l'explorateur, les onglets s'effacent en fondu contre le bouton de localisation au lieu d'être coupés net (#558).
- Au retour du réseau, l'explorateur ne reste plus vide pendant une demi-heure (#561).
- Sur un écran tactile large, l'aide de la carte parle d'appui long et non plus de clic droit (#563).
- La page du plan ne remonte plus sous la barre d'état sur un petit écran ou en paysage : seul le contenu du tiroir défile.
- Dans l'application, le retour depuis un plan rouvert au lancement ramène à la carte au lieu de fermer l'application.
- L'application voit quand le téléphone perd le réseau : le bandeau « Hors connexion » s'affiche et la comparaison des spots le dit.

### Coulisses

- La politique de confidentialité dit exactement ce qui quitte votre appareil et ce que le serveur et son relais journalisent (#562, #564).
- Les applications mobiles sont testées sur émulateur et sur simulateur avant chaque mise en production : premier lancement, relance, serveur coupé, page du plan (#557, #563).
- La mise en ligne du serveur attend que la nouvelle version réponde avant de se dire réussie (#553).

## 1.14.0 · 2026-11-21 · Une page pour brancher OhMyWind sur votre assistant

### Nouveautés

- La page mcp.ohmywind.fr s'adresse aux plaisanciers : trois questions de marin jouées sur la carte, un bouton par assistant (Claude, ChatGPT, Vibe), des exemples à copier et une foire aux questions ; la technique se replie dans « Pour les développeurs » (#549, #551, #552).
- Cette page existe en cinq langues, choisies d'après votre navigateur, avec un sélecteur en haut de page (#544).

### Coulisses

- Le communiqué de presse cite l'article de Multicoques Mag, et le flyer pour les écoles de voile est à jour, avec des QR codes pour ChatGPT, Claude et les autres assistants (#550, #554).

## 1.13.0 · 2026-11-11 · Des tableaux harmonisés, un serveur plus rapide et mieux protégé

### Nouveautés

- Tous les tableaux de chiffres parlent la même langue, dans Explorer, Planifier et Comparer ce trajet : le même en-tête d'heures, l'unité dite une fois, et une seule échelle de couleurs pour le vent, en Beaufort adouci, reprise sur le tracé de la route (#522).
- Dans Planifier, un tronçon déplié montre tous ses pas côte à côte (heure et direction du vent, vent, mer, courant, vitesse), et un clic sur une colonne ouvre le détail du pas, réduit à ce que le tableau ne dit pas : la route, la vitesse et ce qui la compose. Sur un panneau large, le détail se place à côté du tableau (#522, #529).
- L'état de la mer se lit avec les mots et les seuils des bulletins marine, les mêmes dans la liste des tronçons, dans les alertes et dans l'assistant : « Mer formée » dès 1,25 m de houle significative, « Mer forte » dès 2,5 m, « Mer très forte » dès 4 m (#523).
- La mer ralentit le bateau dans le calcul des durées : une mer formée de face allonge nettement un passage, une mer arrière presque pas, et la vitesse de chaque pas montre ce que la mer lui retire (#530).
- Dans Comparer ce trajet, une variante terminée recadre la carte sur toutes les routes comparées et ouvre la liste des options (#528).
- Dans Explorer, la direction du vent signale l'écart entre modèles au-delà de 45°, et les courants se lisent comme la mer : « Portant vers » en flèches, puis la vitesse (#522).
- Un nouvel archétype de bateau, l'IMOCA 60 à foils, pour planifier une transat de course ; sa polaire est une estimation (#513).

### Corrections

- Un courant du modèle global n'est plus présenté sous le nom d'un atlas de marée, là où cet atlas donne la hauteur d'eau mais pas le courant (#524).
- Une couleur suit le chiffre affiché : deux cases qui affichent « 1,5 » ne sont plus l'une jaune et l'autre bleue, et un vent affiché « 15 » est qualifié de soutenu comme tout 15 (#527).
- Dans Comparer mes spots, au pas d'une heure, une case redevient lisible : la rafale passe sous la vitesse et la mer garde sa hauteur et sa direction, sans rien de coupé.
- Dans le tableau des pas, les chiffres ne passent plus à gauche des noms de lignes quand on le fait défiler (#529).
- La direction d'un pas se dit « Route » et non plus « Cap » : c'est la ligne tracée sur la carte, sans courant ni dérive, pas un cap à barrer (#531).
- Une route de plus de 1 500 milles est refusée avec un message qui dit comment la découper, au lieu d'occuper le serveur (#516).
- Dans l'assistant, une vitesse ou un seuil de moteur hors bornes est refusé avec la plage acceptée, au lieu de donner une durée absurde (#517).

### Coulisses

- Comparer les départs d'une semaine entière se calcule en un dixième de seconde au lieu de six sur une route type (#515).
- Le serveur MCP se protège : taille des requêtes plafonnée, budget d'appels à Open-Meteo qui s'arrête avant le quota, délai maximal par outil et page d'état (#518).
- Une mise en ligne du serveur échoue si les atlas de marée ne sont pas tous là, au lieu de servir en silence le modèle global dans les passes (#519).
- Le sens du flot et du jusant est vérifié à chaque changement de code sur des passes de référence des atlas ouverts, de l'Elbe à la baie de Fundy (#520).
- L'application garde moins de prévisions en mémoire sur téléphone, et demande les courants de marée d'une route en même temps que l'état de la mer (#521).

## 1.12.0 · 2026-11-03 · OhMyWind dans l'annuaire officiel de Claude

### Nouveautés

- OhMyWind est référencé dans l'annuaire officiel des connecteurs de Claude : la page du serveur MCP s'ouvre sur un bouton « Add to Claude », qui l'ajoute en un clic, sans compte ni réglage (#510).
- La revue de presse accueille l'article d'Emmanuel van Deth dans Multicoques Mag et Multihulls World, et le communiqué renvoie à l'annuaire de Claude (#510).

### Coulisses

- Dans l'assistant, la description des outils dit ce qu'ils font et ce qu'ils renvoient, sans plus dicter la forme de la réponse (#505).
- La politique de confidentialité et les conditions d'utilisation se lisent aussi sans JavaScript, comme les lisent les vérificateurs des annuaires d'applications (#509).
- Le serveur MCP annonce sa propre version, celle du site, au lieu de celle de sa bibliothèque (#510).
- La description du site dans les moteurs de recherche et les aperçus de liens ne se limite plus aux côtes françaises (#510).

## 1.11.0 · 2026-10-21 · Les sources de chaque point, et OhMyWind en vidéo

### Nouveautés

- Sur la carte des courants de marée, la fiche d'un point liste ses sources : celle qui est utilisée, celles en secours, celles qui manquent et pourquoi, avec un renvoi au registre. Au détroit de Messine, elle signale les courants publiés par l'Istituto Idrografico della Marina (#489).
- OhMyWind a sa chaîne YouTube, à l'adresse ohmywind.fr/youtube, et la page du serveur MCP montre la vidéo de démonstration (#488).
- Le communiqué de presse se lit en français, anglais, allemand, italien et espagnol, avec les nouveautés de l'assistant et la candidature au concours Cap Innovation du Paris Nautic Show (#490).

### Corrections

- Un point à terre n'affiche plus ni vagues, ni courant, ni marée : la mer la plus proche répondait jusqu'à une dizaine de kilomètres dans les terres (#482).
- Dans les anses et les rivières que résout un atlas fin, comme l'anse de Locquirec, le courant n'est plus caché par le masque de terre (#483).
- Dans l'assistant, la marée d'une passe que la source décrit mal, comme le détroit de Messine, est accompagnée d'un avertissement, comme dans le plan et sur la carte (#487).
- Dans l'assistant, le lien vers ohmywind.fr dit que vous pouvez y modifier le tracé ou l'heure de départ (#484).
- Le sommaire de la méthodologie mène directement à la page Courants de marée (#486).

### Coulisses

- L'archivage des prévisions de courant du BSH (baie allemande, Elbe) est prêt à tourner, pour affiner ensuite les atlas de cette zone (#485).
- La synchronisation du serveur prend aussi en charge les images (#492).

## 1.10.0 · 2026-10-17 · Le serveur MCP répond aux questions de marins

### Nouveautés

- Dans votre assistant, un trajet tient en une seule vue : la liste des départs en tête, puis la route sur une carte et le détail par tronçon du départ choisi (#455).
- L'assistant répond aux questions sur une passe ou une entrée de port sans calculer de trajet : heure de l'étale, force et sens du courant, pleines et basses mers, coefficient (#478).
- Deux façons d'y aller, par le nord ou le sud d'une île ou vers deux destinations, se comparent en une seule demande, départ par départ (#478).
- Les réponses de l'assistant sont données dans votre heure locale, avec le jour de la semaine, et sont plus courtes, donc plus rapides (#478).
- Une route qui coupe la terre est refusée avant tout calcul, et l'assistant est invité à la redessiner en mer (#478).

### Corrections

- Dans les zones des atlas SHOM, le courant ne reste plus figé autour de la basse mer avant de s'inverser d'un coup : il tourne progressivement et passe par l'étale, dans l'application comme dans l'assistant (#479).
- Dans l'assistant, un plan à plus de deux jours commence par le modèle météo qui couvre la date, ce qui évite des dizaines de requêtes inutiles (#478).

## 1.9.0 · 2026-10-12 · Voile-aviron et page Quoi de neuf

### Nouveautés

- Un nouveau bateau type, voile-aviron (environ 5 m), couvre les petits voiliers ouverts sans cabine (#447).
- Une page Quoi de neuf retrace les versions d'OhMyWind. Un point discret sur le bouton « i » signale une nouvelle version (#466, #469).
- Le bouton « i » ouvre une page À propos, avec le retour en haut à gauche comme sur les autres pages, au lieu d'une fenêtre à fermer. Quoi de neuf en est une sous-page (#474).
- Le communiqué de presse d'octobre 2026 se lit sur /presse/communique, en tête de la revue de presse (#464).

### Corrections

- Un plan au-delà des sept jours de prévisions, ou une comparaison restaurée dans le passé, est calculé par le serveur au lieu d'échouer, et GFS reste toujours disponible en dernier recours (#462).
- Les spots s'attrapent plus facilement au doigt, les pastilles d'Explorer sont lisibles en thème clair, « Ajouter un spot » se voit sur Comparer et la bande des pas tient dans la largeur de l'écran (#463).
- La méthodologie renvoie à l'onglet Bateau pour les polaires et distingue l'application web, l'API et le serveur MCP (#460).
- Les tableaux horaires d'Explorer se calent sur la colonne des modèles : plus de colonne ni d'étiquette de jour à moitié cachée après un défilement, et le trait entre deux jours garde la même couleur sur toutes les lignes ; le choix du bateau dans le plan affiche des noms lisibles (#465).
- Sur Comparer, la recherche de lieu mesure ses distances depuis vos spots ; un départ d'hier s'affiche « Hier » et non « Aujourd'hui » ; une arrivée le lendemain affiche son jour (#467).
- Le bouton du choix du bateau affiche le nom du bateau et non son identifiant, et la liste dit « monocoque » ; après « Annuler » sur un itinéraire en cours de tracé, le bouton retour ferme la comparaison sans quitter le plan (#469).
- « Ajuster » ouvre directement le calendrier du départ ; sur Comparer, « Ajouter un spot » passe dans le panneau « Spots », dont la pastille se remplit tant qu'il est ouvert ; un fondu en bas de sa liste montre qu'il reste des spots à faire défiler (#473, #476).
- Sur Comparer, un second tap sur le spot sélectionné, dans le tableau ou sur la carte, l'ouvre dans Explorer ; la ligne sélectionnée l'indique d'un « Explorer › » (#477).

### Coulisses

- Le code mort est détecté en intégration continue et les en-têtes de licence manquants sont ajoutés (#461).
- Les agents GitHub ont plus de marge pour mener un correctif à son terme (#448).

## 1.8.0 · 2026-10-11 · Courants de marée : la bonne source, ou « inconnu »

### Nouveautés

- Le courant de marée vient d'une cascade d'atlas qui dépasse la France : BSH en baie allemande, Copernicus en mer du Nord, sur la façade ibérique et en Méditerranée (#426, #428, #430).
- Quand aucune source fiable ne connaît le courant (Rance, Seine maritime, bord d'un atlas, passe trop étroite pour la source), le plan affiche « courant inconnu » plutôt qu'un chiffre faux (#450, #454).
- Au large, là où la marée est faible, ce sont les courants généraux du modèle global Copernicus qui répondent (#453).
- Un avertissement signale les zones de forts courants que la source utilisée décrit mal (#426, #435, #436).
- La méthodologie gagne une sous-page Courants de marée, avec une carte plein écran de ce que l'application utilise en chaque point et le registre des sources (#438, #440, #441, #442).
- Sur cette carte, la fiche d'un point montre la décision exacte du serveur et les sources écartées (#433, #456).

### Corrections

- Un trajet hors de la zone AROME, à Gibraltar, au Portugal ou dans le détroit de Messine, n'échoue plus sur une erreur de requête (#429).
- Un point à terre est signalé comme tel au lieu de recevoir un courant (#434).
- La fiche de la carte des marées est lisible sur téléphone (#427).
- La carte de la méthodologie montre exactement ce que sert le serveur, zones de courant inconnu comprises (#452, #458).

### Coulisses

- Les courants calculés sont confrontés à des observations réelles, radars HF et courantomètres (#457).
- La Norvège et l'Islande ont été explorées puis laissées hors du périmètre servi, et Gibraltar est découpé hors des atlas Copernicus (#437, #439, #451).

## 1.7.0 · 2026-09-18 · Comparer ce trajet

### Nouveautés

- En bas des résultats, « Comparer ce trajet » essaie d'autres heures de départ ou jusqu'à trois itinéraires entre les mêmes points (#406, #407, #408, #410).
- Une carte de découverte présente ces deux comparaisons après votre premier plan (#410, #416).
- Quand le quota gratuit d'Open-Meteo est épuisé, le message dit quel compteur est atteint et à quelle heure il revient (#405).
- Une page Presse rassemble les articles parus sur OhMyWind, et le panneau À propos est réorganisé (#403, #404).

### Corrections

- Les avertissements du calcul sont traduits dans les cinq langues (#414).
- Renommer un spot ne recharge plus la page, et le jour affiché dans le tableau d'Explorer n'est plus en retard (#414).
- Le détail de la vitesse d'un pas ne fait plus passer le louvoyage pour un effet de la mer (#415).
- Le retour depuis une comparaison ramène au plan sans étape inutile (#417).

## 1.6.0 · 2026-09-12 · Un menu, Comparer mes spots et des résultats plus clairs

### Nouveautés

- Un menu en haut à gauche mène à Explorer, à Planifier et à la nouvelle page Comparer mes spots, qui met vos favoris côte à côte (#379).
- Les résultats du plan sont redessinés : distance, durée et arrivée en tête du tiroir, et la carte dégagée après le calcul (#397).
- Sur téléphone, la carte du plan répond mieux au doigt : un appui accidentel n'ajoute plus de point, un point retiré se rétablit d'un tap et un point se déplace après une courte prise (#401).
- Près de la côte atlantique, l'atlas du SHOM ne sert qu'à moins de 500 m de ses points, MARC prend le relais ensuite, et la source est indiquée sous le tableau des courants (#399).
- L'application Android passe en version 1.1.0, avec une icône monochrome pour les thèmes d'Android 13 et des raccourcis vers le planificateur et les réglages (#305, #306, #307, #347, #386).

### Corrections

- Le graphique de marée a un fond opaque, des pleines et basses mers à la minute et une légende du zéro (#394).

### Coulisses

- La politique de confidentialité désigne l'association Libramer comme responsable du traitement (#396).

## 1.5.0 · 2026-09-06 · Cinq langues, et l'écran du téléphone bien cadré

### Nouveautés

- L'interface parle français, anglais, allemand, italien et espagnol, au choix dans la page Configuration (#368, #369, #374).
- La politique de confidentialité est traduite dans les cinq langues, la méthodologie en anglais, et les nombres suivent les conventions de la langue choisie (#369, #372).
- Quand le serveur météo se réveille, le calcul repart tout seul (#376).
- Les notes de convention sous les tableaux et dans le plan laissent la place aux données, la convention restant expliquée dans la méthodologie (#367).
- La frise du temps se fait glisser à la souris comme au doigt (#375).

### Corrections

- Sur iPhone, la barre de recherche ne passe plus sous la caméra, la barre d'état prend la couleur du thème et le bas de l'écran n'a plus de bande vide (#377, #378, #380, #381, #382).
- L'icône d'écran d'accueil sur iOS est nette (#371).
- Au moteur, le détail de la vitesse montre le moteur et non « polaire + mer » (#373).
- Saisir un angle de près ne change plus la valeur en cours de frappe, et les tableaux ne sont plus coupés en bas sous Firefox sur Mac (#375).
- Les cinq langues tiennent sur une ligne dans le sélecteur, en abrégé sur petit écran (#383).

## 1.4.0 · 2026-09-03 · Les pas d'un tronçon, et la carte hors ligne

### Nouveautés

- Un tronçon se déplie en pas, en moyenne ou en détail, dans le panneau comme sur la carte (#351).
- Le compas moyen d'un tronçon porte un anneau pour le vent et un autre pour le courant, et les alertes d'un pas remontent sur la moyenne (#362, #363, #364, #365).
- Hors ligne, l'application le signale et garde le fond de carte déjà parcouru (#349).
- L'installation sur l'écran d'accueil montre des captures de l'application, et la page se zoome de nouveau (#352, #357).
- L'onglet Vent rappelle la convention des flèches (#358).

### Corrections

- Un brouillon de route s'efface quand vous ouvrez le lien d'une autre route (#359).

### Coulisses

- Les requêtes de passage partent compressées, et un seul appel couvre les courants MARC de tout le corridor (#354, #355, #360, #361).
- Le relais devant le serveur MCP renvoie une erreur lisible quand le serveur dort, avec un cache et des mesures (#350).
- Les couleurs de l'interface s'appuient sur les jetons de design (#356).

## 1.3.3 · 2026-09-02 · Plus rapide, et le bouton retour ferme les panneaux

### Corrections

- Le bouton retour d'Android ferme le panneau ouvert au lieu de quitter l'application (#314).
- Une mise à jour de l'application ne recharge plus la page pendant que vous l'utilisez (#316).
- Le décalage horaire affiché est celui de la date prévue, et non celui du jour (#310).
- La demande automatique de position échoue en silence au lieu d'afficher une erreur (#308).
- Une adresse inconnue affiche une page « introuvable » au lieu de la carte (#344).
- Le champ de recherche est annoncé correctement par les lecteurs d'écran (#328).

### Coulisses

- Le calcul d'un passage demande moins de requêtes, les polices sont servies par OhMyWind et les pages de documentation se chargent à la demande (#311, #312, #315, #318, #320, #321).
- L'API REST devient un paquet à part entière, avec un seul adaptateur marin pour le REST et le MCP, un journal structuré et des coûts de requête bornés (#317, #329, #331, #334, #337, #338).
- Le moteur de passage est réorganisé et la prédiction des courants SHOM est vectorisée (#335, #341, #345).

## 1.3.2 · 2026-09-01 · L'application rouvre sur votre dernier spot

### Corrections

- L'application rouvre sur le dernier spot consulté au lieu du premier favori (#302).
- L'avertissement d'usage quitte le bas du plan pour la fenêtre À propos, où il ne prend plus la place des résultats (#299).

### Coulisses

- Les commits sont signés automatiquement pour le DCO (#304).

## 1.3.1 · 2026-08-27 · Nouveau fond de carte OpenFreeMap

### Nouveautés

- Un avertissement rappelle sous chaque plan qu'OhMyWind aide à décider sans remplacer les instruments de navigation (#292).

### Corrections

- Le fond de carte passe à OpenFreeMap, sans clé ni quota, depuis que CARTO barre ses tuiles d'un filigrane pour les usages anonymes (#295).
- En thème sombre, les limites maritimes ne sont plus tracées en pleine mer (#296).
- Après un déploiement, l'application passe bien à la nouvelle version au lieu de rester sur l'ancienne (#294).

### Coulisses

- Les outils MCP rappellent aux assistants que les points de route doivent rester dans l'eau, et chaque plan transmis porte l'avertissement d'usage (#287, #292).
- Le coût d'une comparaison de fenêtres est borné : au-delà, le pas s'élargit au lieu de refuser (#293).
- La page d'accueil du serveur MCP montre une vraie session en vidéo (#288, #290, #291).

## 1.3.0 · 2026-08-20 · Carte marine, louvoyage et licence AGPL

### Nouveautés

- Une couche carte marine affiche les amers d'OpenSeaMap, et chaque point de route indique la profondeur d'après EMODnet (#274).
- Une étape plus serrée que l'angle de remontée de votre bateau s'affiche « Près (louvoyage) » (#280, #282).
- La météo est lue le long de la route au rythme de la vitesse du bateau, et non plus d'une vitesse fixe de 6 nœuds (#267).
- La vitesse au moteur peut aller jusqu'à 30 nœuds, et une valeur hors bornes est ramenée de façon visible au lieu d'être ignorée (#265).
- L'application Android passe en version 1.0.2, construite pour les versions récentes d'Android (#261, #273).

### Corrections

- Le seuil d'affalage du spi se saisit librement, sans zéro parasite (#270, #284).
- La poignée du tiroir de plan s'attrape au doigt (#283).
- L'aide au réordonnancement des modèles vous vouvoie aussi (#285).

### Coulisses

- Le projet passe sous licence AGPL-3.0-or-later, et les contributions se font sous DCO (#263, #264).
- Les agents de tri et de correctif voient les images jointes aux tickets (#271).

## 1.2.0 · 2026-08-14 · Plan mobile plus direct, polaire personnalisée en tête

### Nouveautés

- Sur mobile, le panneau du plan s'ouvre directement sur les résultats, les actions repliées au-dessus (#259).
- Votre polaire personnalisée apparaît en tête du sélecteur de bateau (#258).
- Le diagramme de polaire s'étend jusqu'au vent arrière, à 180° (#254).
- Le coefficient de performance du bateau est affiché sur la page du plan, avec une valeur par défaut revue (#248, #250).

### Corrections

- Les points sont centrés dans la partie visible de la carte, et le vent s'affiche dès que votre position est connue (#256, #257).
- Le bateau d'une polaire personnalisée l'emporte sur celui mémorisé dans l'adresse du plan (#252).
- Le bouton de changement de page rétrécit sur les petits téléphones (#244).
- Toute l'interface vous vouvoie (#253).
- Les icônes ont des coins transparents, avec une icône adaptative dédiée pour Android (#249).

### Coulisses

- Les empreintes de signature de l'application Android sont à jour (#251, #255).

## 1.1.1 · 2026-08-13 · Application en plein écran, licence et marque

### Corrections

- L'application Android installée depuis le Play Store s'ouvre en plein écran, sans barre d'adresse (#223).
- Un appui long sur une valeur du tableau de prévisions ne fait plus sortir de l'application vers la recherche Google (#226).
- Les spots et réglages enregistrés du temps d'OpenWind sont repris automatiquement (#239).
- Le bandeau qui annonçait le changement de nom disparaît (#221).

### Coulisses

- La licence MIT est rendue explicite et une politique d'usage encadre la marque OhMyWind (#221).
- Un agent automatique trie les nouveaux tickets GitHub et propose un correctif quand on le lui demande (#229, #233, #235, #237, #240, #245).

## 1.1.0 · 2026-08-07 · Importez la polaire de votre bateau

### Nouveautés

- Vous pouvez importer la polaire de votre bateau depuis un fichier, et télécharger un fichier d'exemple pour en voir le format (#215, #217).
- Le récapitulatif du plan indique le nom du bateau et d'où vient sa polaire (#217).

### Corrections

- Sur mobile, le bas de l'écran n'est plus masqué par la barre d'adresse, pincer hors de la carte ne zoome plus toute la page et tirer vers le bas ne recharge plus l'application (#213).
- La visite guidée parle de compas et non plus de boussole (#216).

## 1.0.2 · 2026-08-06 · Modèles météo réordonnables au doigt

### Nouveautés

- Une page Confidentialité détaille les données traitées par l'application, comme l'exige le Play Store (#212).

### Corrections

- Les modèles météo se réordonnent au doigt dans la page Configuration, y compris sur Firefox Android, par la poignée ou par un appui maintenu sur la ligne (#206, #209).
- Une application installée voit un nouveau déploiement dès son lancement suivant, au lieu de garder l'ancienne version jusqu'à quatre heures (#208).

### Coulisses

- L'application Android déclare ses empreintes de signature en vue du Play Store (#212).

## 1.0.1 · 2026-08-02 · OhMyWind au registre officiel des serveurs MCP

### Nouveautés

- OhMyWind est inscrit au registre officiel des serveurs MCP sous le nom fr.ohmywind/sailing-planner (#200).
- La description annonce une couverture mondiale grâce à ECMWF et GFS, la précision des atlas français venant en plus (#202).
- Le guide d'installation couvre les clients qui ne parlent que stdio, via mcp-remote, et propose trois exemples de questions (#198).
- Les outils MCP sont annotés comme ne faisant que lire, ce qui aide les assistants à les présenter (#198).

### Coulisses

- L'outil feedback, seul point d'écriture public du serveur, est retiré (#198).

## 1.0.0 · 2026-08-01 · Première version publique d'OhMyWind

### Nouveautés

- Tracez une route sur la carte, choisissez un bateau type ou réglez sa polaire, et OhMyWind estime la durée de chaque tronçon et sa difficulté de 1 à 5, avec la possibilité de comparer plusieurs heures de départ.
- Pour chaque point de la carte, Explorer affiche le vent, les vagues, la marée et les courants, avec AROME par défaut et d'autres modèles météo à classer dans la page Configuration.
- Sur la côte atlantique française, les courants viennent des atlas du SHOM et de MARC plutôt que du modèle global.
- Le serveur MCP permet de demander un plan à votre assistant (Claude, Le Chat et d'autres) en langage courant, sans compte ni clé.
- La recherche de lieux privilégie ce qui est proche de la carte et trouve les noms marins comme le Raz de Sein ou le Goulet de Brest (#178).
- Un bouton « centrer sur moi » arrive sur les cartes Explorer et Plan, et votre choix de géolocalisation est mémorisé (#177, #180).
- Passer d'Explorer à Plan garde la vue de la carte et se fait sans rechargement (#182, #183).

### Corrections

- Après trop de requêtes, le message donne le vrai délai d'attente, et une limite atteinte chez Open-Meteo n'apparaît plus comme une panne du serveur (#186, #194).
- Le bandeau du plan répond de nouveau au toucher (#187).

### Coulisses

- OpenWind devient OhMyWind (#185, #193).
- Le serveur public est durci : limitation de débit, coordonnées bornées et en-têtes de sécurité (#181, #187, #195).
- Un Worker Cloudflare sert le serveur MCP sous mcp.ohmywind.fr (#192).
