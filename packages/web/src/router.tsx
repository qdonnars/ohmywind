// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect, useSyncExternalStore } from "react";
import { checkForAppUpdate, flushPendingUpdate } from "./sw";
import { backStack, isLayerEntry } from "./hooks/useBackDismiss";
import { rememberCurrentsReturnPath } from "./config/currentsLinks";
import { getLocation, navigate, subscribe, type AppLocation } from "./navigation";

/**
 * Minimal client-side routing, no dependency.
 *
 * The app used to read `window.location.pathname` once at boot, so every
 * internal link was a full document load: React remounted, and the Leaflet
 * instance was destroyed and rebuilt. Switching between the forecast and the
 * planner went black and back, which reads as leaving the app rather than
 * changing view inside it.
 *
 * Links are intercepted at the document level rather than replaced by a
 * `<Link>` component. Ordinary `<a href="/plan">` markup keeps working, stays
 * middle-clickable and copyable, and still resolves if the script fails.
 *
 * The location itself lives in `navigation.ts`, which every write goes
 * through. This module is the React face of it, plus the click interception.
 */

/** Whether this click should be handled in-app rather than by the browser. */
function isInAppNavigation(e: MouseEvent, anchor: HTMLAnchorElement): boolean {
  // Modified clicks mean "open elsewhere" and must reach the browser.
  if (e.defaultPrevented) return false;
  if (e.button !== 0) return false;
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return false;
  if (anchor.target && anchor.target !== "_self") return false;
  if (anchor.hasAttribute("download")) return false;
  const href = anchor.getAttribute("href");
  // Same-origin absolute paths only. External links, anchors and mailto go
  // to the browser untouched.
  return !!href && href.startsWith("/") && !href.startsWith("//");
}

/**
 * Go to another page of the app, the way a click on one of its links does.
 * For the few places where the way there is a gesture rather than a link
 * (a second tap on a spot of the comparison opens it in Explorer).
 *
 * `replace` is for a page the reader did not walk to from the current one: a
 * launcher shortcut or a link opened from another app. It takes the place of
 * the current entry, so that going back leaves the app, as it would after
 * opening it on that page. When such a link says what to show (a plan, a
 * comparison), it also has to be read by a page that may already be on
 * screen: `/plan` resumed at launch, or left open behind the assistant the
 * link was tapped in.
 */
export function goTo(href: string, options: { replace?: boolean } = {}): void {
  // Re-clicking the current URL should do nothing rather than remount.
  if (href === window.location.pathname + window.location.search) return;
  rememberCurrentsReturnPath(href);
  // Leaving a page with a panel open: the entry that panel pushed is
  // transient state of the page being left, so the navigation takes its
  // place rather than stacking on top of it. Otherwise a back press would
  // land on an entry whose panel is long gone and appear to do nothing.
  navigate(href, {
    replace: options.replace === true || isLayerEntry(window.history.state),
    newVisit: options.replace === true && href.includes("?"),
  });
  backStack.detachAll();
  window.scrollTo(0, 0);
  checkForAppUpdate();
  // Safest occasion to apply an update already found and held back: the
  // reader asked to change view, so a reload here reads as that navigation.
  // Deliberately not on `popstate`: a back press that only dismisses a panel
  // must not reload the page.
  flushPendingUpdate();
}

export function useRouter(): AppLocation {
  const location = useSyncExternalStore(subscribe, getLocation);

  useEffect(() => {
    // Navigations no longer hit the network, so a click is now the only
    // regular occasion to notice a deploy. Throttled and best-effort.
    const onPopState = () => checkForAppUpdate();

    const onClick = (e: MouseEvent) => {
      const target = e.target;
      if (!(target instanceof Element)) return;
      const anchor = target.closest("a");
      if (!anchor || !isInAppNavigation(e, anchor)) return;
      e.preventDefault();
      goTo(anchor.getAttribute("href")!);
    };

    window.addEventListener("popstate", onPopState);
    // Bubble phase, so React's own handlers on the anchor (e.g. remembering
    // the page to return to from /config) have already run.
    document.addEventListener("click", onClick);
    return () => {
      window.removeEventListener("popstate", onPopState);
      document.removeEventListener("click", onClick);
    };
  }, []);

  return location;
}
