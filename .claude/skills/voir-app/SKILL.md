---
name: voir-app
description: Voir et photographier l'app web OhMyWind (build de production, téléphone et ordinateur) pour reproduire un défaut d'interface ou prouver un correctif. À utiliser pour tout changement visible dans `packages/web`.
---

# Voir l'app

```sh
cd packages/web
VITE_API_BASE=https://mcp-dev.ohmywind.fr npm run build
cd ../..
node .github/scripts/shoot.mjs --name avant-reglages --path /config
```

Une image par appareil et par thème arrive dans `/tmp/agent/shots`. **Ouvrir chaque image avec Read et la regarder** : une capture non regardée ne prouve rien. Reconstruire après chaque changement de code.

- Noms : `avant-<sujet>` avant le correctif, `apres-<sujet>` après, même chemin et mêmes gestes.
- `--schemes light,dark` dès que les couleurs bougent, `--lang de` pour une autre langue.
- Les lignes « erreur vue » disent ce que la page a rencontré. Un 429 est le quota Open-Meteo du poste, pas un défaut de l'app.

## Adresses utiles

- `/?center=48.38,-4.49&zoom=11` : carte centrée
- `/plan?wpts=48.38,-4.49;48.28,-4.60&departure=2026-12-23T09:00` : route tracée et calculée d'office. Prendre une date dans les deux jours
- `/comparer`, `/config`, `/a-propos`, `/methodologie`, `/presse`

## Faire un geste avant la photo

`--steps /tmp/steps.mjs`, avec l'API de Playwright :

```js
export default async (page, { device }) => {
  await page.getByRole("button", { name: "Réglages" }).click();
  await page.waitForTimeout(400);
};
```

État de départ, dans `localStorage` (le poser, puis `page.reload()`) :

- `ohmywind_custom_spots` : `[{"name":"Groix","latitude":47.64,"longitude":-3.45}]`
- `ow_last_spot_v1` : même forme, un seul objet, ouvre la fiche météo du spot
- `ow_last_simulation_v1` : à retirer pour que `/plan` recalcule

Mesurer vaut mieux qu'estimer : `page.evaluate` donne tailles, positions et styles calculés. Écrire les mesures dans la preuve.

## Limites

Chromium seulement : ni Safari, ni vrai téléphone, ni clavier virtuel, ni barres système. Le dire dans « non vérifié » quand le défaut en dépend.
