// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { useT, type Lang } from "../i18n";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useFavicon } from "../hooks/useFavicon";
import libramerFr from "../content/libramer.md?raw";
import libramerEn from "../content/libramer.en.md?raw";
import libramerDe from "../content/libramer.de.md?raw";
import libramerIt from "../content/libramer.it.md?raw";
import libramerEs from "../content/libramer.es.md?raw";
import "./confidentialite.css";

// Same layout as the terms of use: one file per language, French as the
// reference, all five in this page's chunk.
const CONTENT: Record<Lang, string> = {
  fr: libramerFr,
  en: libramerEn,
  de: libramerDe,
  it: libramerIt,
  es: libramerEs,
};

/** Libramer, l'association qui édite OhMyWind : l'adresse qu'elle donne comme
    site web aux organismes, aux partenaires et à la presse. Même habillage que
    /conditions, dont elle reprend la feuille de style. Le HTML servi porte le
    texte français (plugins/legalPages.ts). */
export function LibramerPage() {
  const { t, lang } = useT();
  useDocumentTitle(t("config.docs.associationTitle"));
  useFavicon("/libramer-favicon.svg");
  return (
    <div className="conf-root min-h-screen ow-page-end">
      <header className="conf-header sticky top-0 z-10 border-b backdrop-blur">
        <div className="max-w-3xl mx-auto px-6 py-4 flex items-center justify-between">
          <a href="/" className="text-sm font-medium opacity-80 hover:opacity-100 transition">
            ← OhMyWind
          </a>
          <span className="text-xs opacity-60">{t("config.docs.association")}</span>
        </div>
      </header>

      <article className="max-w-3xl mx-auto px-6 py-10 prose-conf">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{CONTENT[lang]}</ReactMarkdown>
      </article>
    </div>
  );
}
