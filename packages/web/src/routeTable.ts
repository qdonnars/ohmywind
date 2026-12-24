// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Which page a path resolves to.
 *
 * A plain function rather than a table inside `Routes.tsx`, so the routing
 * rules can be read and tested without mounting an application that pulls in
 * Leaflet and MapLibre. It is also where "no route matched" became a case of
 * its own: until now the explore page was the fallback, so a typo in a URL, a
 * stale bookmark or a crawler on `/plans` got the map under the wrong address,
 * with nothing saying so.
 */

export type RouteName =
  | "explore"
  | "plan"
  | "compare"
  | "config"
  | "methodologie"
  | "methodologie-courants"
  | "current-report"
  | "confidentialite"
  | "conditions"
  | "libramer"
  | "research"
  | "research-buoys"
  | "press"
  | "about"
  | "whats-new"
  | "press-release"
  | "transfer"
  | "not-found";

// A Map rather than an object literal: a path is untrusted input, and an
// object lookup answers "/constructor" with a function from the prototype
// chain. The leading slash makes that unreachable in practice, which is
// exactly the kind of reasoning a Map spares the next reader.
const ROUTES = new Map<string, RouteName>([
  ["/", "explore"],
  ["/plan", "plan"],
  ["/comparer", "compare"],
  ["/config", "config"],
  ["/methodologie", "methodologie"],
  ["/methodologie/courants", "methodologie-courants"],
  // Opened from the page of the currents, with the point: ?lat=&lon=&nom=.
  ["/courants/retour", "current-report"],
  ["/confidentialite", "confidentialite"],
  ["/conditions", "conditions"],
  // English alias, the address a reviewer of the ChatGPT app directory types.
  ["/terms", "conditions"],
  // The association's own website address, given to third parties: keep it.
  ["/libramer", "libramer"],
  ["/libramer/recherche", "research"],
  ["/libramer/recherche/courant-sans-bouee", "research-buoys"],
  ["/presse", "press"],
  ["/a-propos", "about"],
  ["/a-propos/nouveautes", "whats-new"],
  // The release log's first address, kept so a link to it still lands.
  ["/nouveautes", "whats-new"],
  ["/presse/communique", "press-release"],
  // Opened by the native app in a Custom Tab, never linked from the site:
  // hands the browser's storage back to the app (see native/shellImport.ts).
  ["/transfert", "transfer"],
]);

/** `path` is expected already normalised (see `navigation.normalisePath`). */
export function matchRoute(path: string): RouteName {
  return ROUTES.get(path) ?? "not-found";
}
