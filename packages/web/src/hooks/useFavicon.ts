// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect } from "react";

/** The icon of index.html, the one every other route shows. */
const SHELL_ICON = "/favicon.svg";

function setIcon(href: string): void {
  document.querySelector('link[rel="icon"]')?.setAttribute("href", href);
}

/**
 * The tab's icon while the page is shown, the shell's once it is left.
 *
 * /libramer carries the association's icon, not the app's. Its served HTML
 * already links it (plugins/legalPages.ts); this covers in-app navigation,
 * both ways.
 */
export function useFavicon(href: string): void {
  useEffect(() => {
    setIcon(href);
    return () => setIcon(SHELL_ICON);
  }, [href]);
}
