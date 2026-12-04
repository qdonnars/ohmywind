// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** La page `/presse` : notre communiqué (`/presse/communique`), les articles
    que la presse nautique a consacrés au projet, et à qui écrire pour le
    prochain. Titres et chapôs des articles
    sont cités tels que publiés, ils ne passent pas par le dictionnaire. */
export const press = {
  "press.header.title": "Presse",
  "press.eyebrow": "Revue de presse",
  "press.title": "Ils parlent d'OhMyWind",
  "press.intro":
    "Les articles que la presse nautique a consacrés à OhMyWind. Chaque fiche renvoie à l'édition en anglais quand elle existe ; les autres éditions sont indiquées dessous.",

  // Communiqué
  "press.release.label": "Communiqué de presse",
  "press.release.read": "Lire le communiqué",

  // Fiche article
  "press.article.read": "Lire l'article sur {site}",
  "press.article.editions": "Autres éditions",

  // Contact
  "press.contact.title": "Contact presse",
  "press.contact.body":
    "Vous préparez un sujet sur OhMyWind ? Écrivez à <a>contact@ohmywind.fr</a>. Le code, la méthodologie et les captures d'écran sont publics : tout peut être cité.",
  "press.contact.methodology": "Lire la méthodologie",
  "press.contact.github": "Voir le code source",

  // Badges des boutiques (textes officiels d'Apple et de Google)
  "press.stores.label": "Télécharger l'application",
  "press.stores.ios": "Télécharger dans l'App Store",
  "press.stores.android": "Disponible sur Google Play",
} as const;
