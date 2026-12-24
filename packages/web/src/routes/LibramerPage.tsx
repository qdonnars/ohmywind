// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { useT, type Lang } from "../i18n";
import libramerFr from "../content/libramer.md?raw";
import libramerEn from "../content/libramer.en.md?raw";
import libramerDe from "../content/libramer.de.md?raw";
import libramerIt from "../content/libramer.it.md?raw";
import libramerEs from "../content/libramer.es.md?raw";
import { LibramerLayout } from "./LibramerLayout";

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
  return (
    <LibramerLayout title={t("config.docs.associationTitle")} back={{ href: "/", name: "OhMyWind" }} label={t("config.docs.association")}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{CONTENT[lang]}</ReactMarkdown>
    </LibramerLayout>
  );
}
