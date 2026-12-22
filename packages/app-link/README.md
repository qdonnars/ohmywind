# app-link · go.ohmywind.fr

Le lien unique, et le QR code unique, des flyers et de toute la communication
imprimée.

- **Android** : redirection 302 vers Google Play.
- **iPhone**, et iPad qui se déclare comme tel : redirection 302 vers l'App
  Store.
- **Tout le reste** (ordinateur, iPad qui se présente comme un Mac, navigateur
  inconnu) : une page avec trois boutons, App Store, Google Play et « Ouvrir
  sur ordinateur » vers ohmywind.fr, en français ou en anglais selon le
  navigateur. Un petit script y renvoie quand même un iPad déguisé en Mac vers
  l'App Store ; sans JavaScript, les trois boutons restent des liens.

## L'application déjà installée sur iPhone

Le Worker sert aussi `/.well-known/apple-app-site-association`, qui confie la
racine de go.ohmywind.fr à l'application iOS de prod, et l'application réclame
le domaine (`applinks:go.ohmywind.fr` dans
`packages/mobile/ios/App/App/App.entitlements`). Avec une version qui porte ce
réglage, le scan ouvre l'application au lieu de sa fiche de l'App Store ; sans
l'application, rien ne change. Vérifier après un déploiement :

```sh
curl -s https://go.ohmywind.fr/.well-known/apple-app-site-association
```

## Pourquoi une adresse à part

`ohmywind.fr/app` fait la même chose (Pages Function `functions/app.ts`),
mais un visiteur qui a déjà ouvert ohmywind.fr a le service worker de l'app :
il répond à toutes les navigations de l'origine avec sa copie en cache, avant
que la requête n'atteigne Cloudflare. Une copie antérieure à `/app` affiche sa
404. Aucun service worker n'a jamais été installé sur go.ohmywind.fr : chaque
scan arrive vraiment à ce Worker.

## Tester

```sh
cd packages/app-link
node --test
```

Aucune dépendance, ni wrangler, ni connexion. Un test vérifie que les liens
des boutiques sont ceux de `packages/web/src/install/stores.ts`.

## Déployer

```sh
cd packages/app-link
npx wrangler deploy
```

La route `custom_domain` crée elle-même l'enregistrement DNS et le certificat
de go.ohmywind.fr dans la zone ohmywind.fr. Dans le tableau de bord, c'est
l'équivalent de Workers & Pages → le Worker → Settings → Domains & Routes →
Add → Custom domain.

Vérifier ensuite :

```sh
curl -sI -A "Mozilla/5.0 (Linux; Android 14)" https://go.ohmywind.fr | grep -i location   # Google Play
curl -sI -A "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X)" https://go.ohmywind.fr | grep -i location   # App Store
curl -s  -A "Mozilla/5.0 (Windows NT 10.0)" https://go.ohmywind.fr | grep -c "btn"   # 3 boutons
```

## Vie privée

Le Worker lit les en-têtes User-Agent et Accept-Language, et rien d'autre. Il
n'écrit aucun journal (`observability` désactivé dans `wrangler.toml`) : rien
à déclarer dans la politique de confidentialité. Activer les journaux change
cela, et demande de la mettre à jour dans le même changement.
