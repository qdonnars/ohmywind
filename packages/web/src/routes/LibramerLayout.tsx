// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { ReactNode } from "react";

import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useFavicon } from "../hooks/useFavicon";
import "./confidentialite.css";

interface LibramerLayoutProps {
  /** The tab's title. */
  title: string;
  back: { href: string; name: string };
  /** What the page is, at the right of the header. */
  label: string;
  children: ReactNode;
}

/** The pages of the association: its icon in the tab, a text to read. */
export function LibramerLayout({ title, back, label, children }: LibramerLayoutProps) {
  useDocumentTitle(title);
  useFavicon("/libramer-favicon.svg");
  return (
    <div className="conf-root min-h-screen ow-page-end">
      <header className="conf-header sticky top-0 z-10 border-b backdrop-blur">
        <div className="max-w-3xl mx-auto px-6 py-4 flex items-center justify-between">
          <a href={back.href} className="text-sm font-medium opacity-80 hover:opacity-100 transition">
            ← {back.name}
          </a>
          <span className="text-xs opacity-60">{label}</span>
        </div>
      </header>

      <article className="max-w-3xl mx-auto px-6 py-10 prose-conf">{children}</article>
    </div>
  );
}
