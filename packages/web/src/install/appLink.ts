// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * ohmywind.fr/app, the one link (and the one QR code) of every flyer,
 * sticker and post: the App Store on an iPhone, Google Play on Android, the
 * site anywhere else. The redirection itself is a Cloudflare Pages Function
 * (`functions/app.ts`, à la racine du dépôt); the choice lives here so it can be tested.
 *
 * Only the user agent is known on the server. An iPad that presents itself
 * as a Mac lands on the site, which already invites it to install the app
 * (`platform.ts`).
 */

import { STORE_URLS } from "./stores";

/** Where /app sends a visitor with this user agent, from this origin. */
export function appLinkTarget(userAgent: string, origin: string): string {
  if (/Android/i.test(userAgent)) return STORE_URLS.android;
  if (/iPhone|iPad|iPod/i.test(userAgent)) return STORE_URLS.ios;
  return new URL("/", origin).toString();
}
