// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import ReactMarkdown from "react-markdown";

import indexDe from "../content/recherche/index.de.md?raw";
import indexEn from "../content/recherche/index.en.md?raw";
import indexEs from "../content/recherche/index.es.md?raw";
import indexIt from "../content/recherche/index.it.md?raw";
import indexFr from "../content/recherche/index.md?raw";
import { useT, type Lang } from "../i18n";
import { LibramerLayout } from "./LibramerLayout";

const CONTENT: Record<Lang, string> = { fr: indexFr, en: indexEn, de: indexDe, it: indexIt, es: indexEs };

/** /libramer/recherche: the list of what the association found out, the latest
    first. A new article: its page in `Routes.tsx`, `routeTable.ts` and
    `plugins/legalPages.ts`, its lines at the top of the five lists. */
export function ResearchPage() {
  const { t, lang } = useT();
  return (
    <LibramerLayout title={`${t("config.docs.research")} · Libramer`} back={{ href: "/libramer", name: "Libramer" }} label={t("config.docs.research")}>
      <ReactMarkdown>{CONTENT[lang]}</ReactMarkdown>
    </LibramerLayout>
  );
}
