// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { ComponentProps } from "react";
import ReactMarkdown from "react-markdown";
import rehypeSlug from "rehype-slug";
import remarkGfm from "remark-gfm";

import textEn from "../content/recherche/courant-sans-bouee.en.md?raw";
import found from "../content/recherche/courant-sans-bouee.json";
import textFr from "../content/recherche/courant-sans-bouee.md?raw";
import { useT } from "../i18n";
import { DotRows } from "../research/DotRows";
import { LibramerLayout } from "./LibramerLayout";

// An article is written in French and in English, which the other languages
// read, as for the methodology: its words are here, not in the dictionaries.
const WORDS = {
  fr: {
    title: "Calculer le courant là où aucune bouée n'est passée",
    knots: "nd",
    removed: {
      title: "Erreur moyenne en nœuds, selon les bouées retirées du réglage (l'axe ne part pas de zéro)",
      ours: "notre méthode",
      scaled: "modèle adouci",
      model: "modèle d'océan",
      tide: "marée seule",
      alone: "La bouée seule",
      within: (km: number) => `Toutes à moins de ${km} km`,
    },
    plugged: {
      title: "Erreur moyenne avant et après le branchement d'une marée locale (l'axe ne part pas de zéro)",
      before: "marée du modèle mondial",
      after: "marée locale, même réglage",
      rows: { strong: "Marée de plus d'un demi-nœud", bsh: "BSH", marc: "Ifremer", cmems_nws: "Copernicus nord-ouest" },
      buoys: (n: number) => `${n} bouées`,
    },
    oceans: {
      title: "Écart d'erreur avec le modèle mondial, sur des mers absentes du réglage",
      ours: "notre méthode, et son intervalle à 95 %",
      model: "modèle mondial",
      rows: {
        californie: "Californie", mediterranee_ouest: "Méditerranée ouest", iberie_canaries: "Ibérie, Canaries", gulf_stream: "Gulf Stream",
        europe_nord: "Europe du Nord", nouvelle_zelande: "Nouvelle-Zélande", australie_ouest: "Australie ouest", inde: "Inde", large: "Large, autres océans",
        aiguilles: "Aiguilles", kuroshio: "Kuroshio", mediterranee_est: "Méditerranée est", asie_sud_est: "Asie du Sud-Est", australie_est: "Australie est",
        caraibes: "Caraïbes", bresil: "Brésil", mozambique: "Mozambique",
      },
    },
  },
  en: {
    title: "Working out the current where no buoy has been",
    knots: "kn",
    removed: {
      title: "Mean error in knots, by buoys removed from the tuning (the axis does not start at zero)",
      ours: "our method",
      scaled: "toned down model",
      model: "ocean model",
      tide: "tide alone",
      alone: "The buoy alone",
      within: (km: number) => `All those within ${km} km`,
    },
    plugged: {
      title: "Mean error before and after plugging in a local tide (the axis does not start at zero)",
      before: "tide of the global model",
      after: "local tide, same tuning",
      rows: { strong: "Tide above half a knot", bsh: "BSH", marc: "Ifremer", cmems_nws: "Copernicus north-west" },
      buoys: (n: number) => `${n} buoys`,
    },
    oceans: {
      title: "Difference in error with the global model, on seas left out of the tuning",
      ours: "our method, with its 95% interval",
      model: "global model",
      rows: {
        californie: "California", mediterranee_ouest: "Western Mediterranean", iberie_canaries: "Iberia, Canaries", gulf_stream: "Gulf Stream",
        europe_nord: "Northern Europe", nouvelle_zelande: "New Zealand", australie_ouest: "Western Australia", inde: "India", large: "Offshore, other oceans",
        aiguilles: "Agulhas", kuroshio: "Kuroshio", mediterranee_est: "Eastern Mediterranean", asie_sud_est: "South-East Asia", australie_est: "Eastern Australia",
        caraibes: "Caribbean", bresil: "Brazil", mozambique: "Mozambique",
      },
    },
  },
} as const;

type Edition = keyof typeof WORDS;

const figures = (lang: Edition) => {
  const w = WORDS[lang];
  const number = (v: number, digits: number) => v.toLocaleString(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const percent = (v: number) => `${v > 0 ? "+" : "−"}${number(Math.abs(v), 1)}${lang === "fr" ? "\u00a0" : ""}%`;
  const named = (name: string, v: number) => `${name}, ${number(v, 3)}`;
  const { removed, plugged, oceans } = found;
  return {
    "#figure-retirees": (alt: string) => (
      <DotRows
        alt={alt}
        title={w.removed.title}
        domain={[0.3, 0.44]}
        marks={[
          { at: removed.rows[0].scaled_model.error, name: named(w.removed.scaled, removed.rows[0].scaled_model.error) },
          { at: removed.global_model.error, name: named(w.removed.model, removed.global_model.error) },
          { at: removed.tide_alone.error, name: named(w.removed.tide, removed.tide_alone.error) },
        ]}
        legend={{ value: w.removed.ours }}
        rows={removed.rows.map(({ km, error }) => ({
          label: km ? w.removed.within(km) : w.removed.alone,
          value: error,
          text: `${number(error, 3)} ${w.knots}`,
        }))}
      />
    ),
    "#figure-branchement": (alt: string) => (
      <DotRows
        alt={alt}
        title={w.plugged.title}
        domain={[0.2, 0.65]}
        legend={{ before: w.plugged.before, value: w.plugged.after }}
        rows={(["strong", "bsh", "marc", "cmems_nws"] as const).map((k) => ({
          label: `${w.plugged.rows[k]}, ${w.plugged.buoys(plugged[k].buoys)}`,
          before: plugged[k].before.error,
          value: plugged[k].after.error,
          text: percent(plugged[k].after.change),
        }))}
      />
    ),
    "#figure-oceans": (alt: string) => (
      <DotRows
        alt={alt}
        title={w.oceans.title}
        domain={[-14, 5]}
        marks={[{ at: 0, name: w.oceans.model }]}
        legend={{ value: w.oceans.ours }}
        rows={(Object.keys(w.oceans.rows) as (keyof typeof w.oceans.rows)[])
          .map((k) => ({ label: w.oceans.rows[k], value: oceans[k].change, range: oceans[k].change95, text: percent(oceans[k].change) }))
          .sort((a, b) => a.value - b.value)}
      />
    ),
  };
};

/** /libramer/recherche/courant-sans-bouee. The figures are drawn from the report
    of `scripts/validate_surface_current.py`. */
export function ResearchBuoysPage() {
  const { t, lang } = useT();
  const edition: Edition = lang === "fr" ? "fr" : "en";
  const drawn: Partial<Record<string, (alt: string) => React.JSX.Element>> = figures(edition);
  const components = {
    img: ({ src, alt = "" }: ComponentProps<"img">) => drawn[String(src)]?.(alt) ?? <img src={src} alt={alt} loading="lazy" />,
    // An image alone on its line comes in a paragraph, where no figure may stand.
    p: ({ node, ...props }: ComponentProps<"p"> & { node?: { children: { type: string; tagName?: string }[] } }) =>
      node?.children[0]?.tagName === "img" ? <>{props.children}</> : <p {...props} />,
  };
  return (
    <LibramerLayout title={`${WORDS[edition].title} · Libramer`} back={{ href: "/libramer/recherche", name: t("config.docs.research") }} label="Libramer">
      <div lang={edition}>
        <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSlug]} components={components}>
          {edition === "fr" ? textFr : textEn}
        </ReactMarkdown>
      </div>
    </LibramerLayout>
  );
}
