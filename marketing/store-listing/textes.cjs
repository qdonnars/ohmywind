// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars
//
// Régénère TEXTES.md, tous les textes des fiches à relire d'un coup :
//   node marketing/store-listing/textes.cjs
process.chdir(__dirname + "/..");
const fs = require("fs");
const A = JSON.parse(fs.readFileSync("store-listing/app-store.json", "utf8"));
const D = JSON.parse(fs.readFileSync("store-listing/descriptions.json", "utf8"));
const P = JSON.parse(fs.readFileSync("store-listing/google-play.json", "utf8"));
const html = fs.readFileSync("store-screenshots/panels.html", "utf8");
const i0 = html.indexOf("const PANELS = [") + "const PANELS = ".length;
const src = html.slice(i0, html.indexOf("];\n", i0) + 1);
const PANELS = eval("(" + src + ")");
const NAMES = { fr: "Français", en: "English", de: "Deutsch", it: "Italiano", es: "Español" };
let out = "<!-- Généré depuis app-store.json, descriptions.json, google-play.json et panels.html : ne pas éditer à la main. -->\n\n# Textes des fiches App Store et Google Play\n\n";
out += "Panneaux : 9 sur l'App Store, 8 sur Google Play (le panneau marqué « App Store seulement » n'y va pas).\n\n";
for (const [loc, a] of Object.entries(A)) {
  const k = a.k;
  out += `## ${NAMES[k]} (${loc})\n\n### Les deux boutiques\n\n- **Nom** : ${a.name}\n\n**Description**\n\n${D[k].split("\n").map((l) => (l ? "> " + l : ">")).join("\n")}\n\n`;
  out += `### App Store\n\n- **Sous-titre** (${a.subtitle.length}/30) : ${a.subtitle}\n- **Texte promotionnel** (${a.promotionalText.length}/170) : ${a.promotionalText}\n- **Mots-clés** (${a.keywords.length}/100) : ${a.keywords}\n- **Nouveautés** : ${a.whatsNew}\n\n`;
  out += `### Google Play\n\n- **Description courte** (${P[loc].shortDescription.length}/80) : ${P[loc].shortDescription}\n\n### Panneaux\n\n`;
  PANELS.forEach((p, i) => {
    const [t0, sub, badge] = p[k];
    const t = p.creed ? t0 : t0.replaceAll("|", " ");
    if (p.creed) out += `${i + 1}. **${t.join(" / ")}** · ${sub}\n`;
    else out += `${i + 1}. **${t}**${badge ? ` · pastille « ${badge} »` : ""} · ${sub}${p.skip ? " *(App Store seulement)*" : ""}\n`;
  });
  out += "\n";
}
fs.writeFileSync("store-listing/TEXTES.md", out);
console.log("store-listing/TEXTES.md");
