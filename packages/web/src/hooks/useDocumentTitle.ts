// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect } from "react";
import { t } from "../i18n";
import { subscribe } from "../i18n/store";

/** The title of the routes that set none, in the reader's language. */
let shell = "";

/** Writes that title now, and again when the language changes while it is the
    one shown. index.html carries the French one, for the robots. */
export function followShellTitle(): () => void {
  const write = () => {
    const next = t("common.siteTitle");
    if (shell === "" || document.title === shell) document.title = next;
    shell = next;
  };
  write();
  return subscribe(write);
}

/**
 * The tab's title while the page is shown, the shell's once it is left.
 *
 * /confidentialite, /conditions and /libramer are also served as HTML with their own
 * <title> (plugins/legalPages.ts). Navigation is in-app from there on, so
 * without this the next route would keep that title.
 */
export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = title;
    return () => {
      document.title = t("common.siteTitle");
    };
  }, [title]);
}
