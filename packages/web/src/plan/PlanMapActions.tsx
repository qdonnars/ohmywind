// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { usePlan } from "./session/planContext";
import { ClockIcon, RouteIcon } from "./compare/icons";
import { useT } from "../i18n";

/** Under this height of visible map, the pills keep their icon alone. The
    visible map is what shows between the bar at the top and the drawer: on
    an iPhone the status bar and the search bar hide some 115 px of the map's
    box, and counting the whole box kept the labels on a strip of map. */
export const PILLS_COMPACT_BELOW_PX = 240;
/** The menu of « Comparer »: two 60 px rows and their border. It opens over
    the pill when the map has that much room under the bar, under it (over
    the drawer) otherwise. */
const MENU_PX = 122;
/** Between the menu and the 44 px target of the pill. */
const MENU_GAP_PX = 2;

type MenuPlace = { left: number; top?: number; bottom?: number };

/**
 * The plan's two actions on a phone, as pills in the bottom left corner of
 * the map, the one corner nothing else holds there; the map shrinks as the
 * drawer is pulled up, and the pills follow it, like the locate button on
 * the right.
 *
 * - « Comparer », in the accent, once the plan is computed and the route has
 *   not moved since: a menu of the two comparisons, other departures on this
 *   track or another track at this departure.
 * - « Nouvel itinéraire », always: clears the plan, and the note that
 *   follows offers « Annuler », which brings it back whole. No confirmation
 *   before: the undo is the safety.
 *
 * When the visible map is shorter than `PILLS_COMPACT_BELOW_PX`, both shrink
 * to a round icon, keeping their name for assistive technology and a
 * tooltip. The page mounts them in single mode, from two points on, and
 * never while a variant is drawn. From lg up the panel keeps its own
 * controls instead.
 */
export function PlanMapActions({
  topBarRef,
  rootRef,
}: {
  topBarRef: RefObject<HTMLElement | null>;
  /** The row of pills, for the map: a frame keeps the route above it. */
  rootRef: RefObject<HTMLDivElement | null>;
}) {
  const { t } = useT();
  const { state, actions, notify } = usePlan();
  const compareRef = useRef<HTMLButtonElement>(null);
  const [compact, setCompact] = useState(false);
  const [menu, setMenu] = useState<MenuPlace | null>(null);
  const canCompare = state.passage !== null && !state.isStale;

  // The map's own height, not the drawer's position: the pills live in the
  // map and only the map left visible under the bar decides whether their
  // labels fit. A box not laid out (height 0) keeps the labels. A change of
  // height also closes the menu, which is placed once, against the pill
  // where it was.
  useLayoutEffect(() => {
    const map = rootRef.current?.parentElement;
    if (!map) return;
    let last = -1;
    const measure = () => {
      const box = map.getBoundingClientRect();
      const barBottom = topBarRef.current?.getBoundingClientRect().bottom ?? box.top;
      const visible = box.height > 0 ? box.bottom - Math.max(box.top, barBottom) : 0;
      if (visible === last) return;
      if (last >= 0) setMenu(null);
      last = visible;
      setCompact(box.height > 0 && visible < PILLS_COMPACT_BELOW_PX);
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(map);
    if (topBarRef.current) ro.observe(topBarRef.current);
    return () => ro.disconnect();
  }, [rootRef, topBarRef]);

  // The plan went stale with the menu open: the pill is gone, its menu too.
  if (menu && !canCompare) setMenu(null);

  const closeMenu = useCallback((refocus: boolean) => {
    setMenu(null);
    if (refocus) compareRef.current?.focus();
  }, []);

  const toggleMenu = () => {
    if (menu) {
      setMenu(null);
      return;
    }
    const pill = compareRef.current;
    if (!pill) return;
    const r = pill.getBoundingClientRect();
    const barBottom = topBarRef.current?.getBoundingClientRect().bottom ?? 0;
    const above = r.top - barBottom >= MENU_PX + 2 * MENU_GAP_PX;
    setMenu(
      above
        ? { left: r.left, bottom: window.innerHeight - r.top + MENU_GAP_PX }
        : { left: r.left, top: r.bottom + MENU_GAP_PX },
    );
  };

  const newRoute = () => {
    // The plan as it stands, read before it goes: « Annuler » puts it back.
    const snapshot = state;
    setMenu(null);
    actions.reset();
    notify(t("plan.toast.routeCleared"), () => {
      actions.restorePlan(snapshot);
      notify(t("plan.toast.routeRestored"));
    });
  };

  return (
    <div
      ref={rootRef}
      data-plan-actions=""
      data-compact={compact ? "" : undefined}
      className="ow-plan-actions absolute z-[400] h-12 flex items-center"
      style={{ gap: compact ? 0 : 6 }}
    >
      {canCompare && (
        <button
          ref={compareRef}
          type="button"
          aria-label={t("panel.door.title")}
          title={t("panel.door.title")}
          aria-haspopup="menu"
          aria-expanded={menu !== null}
          onClick={toggleMenu}
          className="h-11 min-w-11 flex items-center justify-center"
        >
          <span
            className="ow-pill font-bold"
            style={{
              padding: compact ? 0 : "0 12px 0 10px",
              background: "var(--ow-accent-strong)",
              color: "var(--ow-on-accent)",
              boxShadow: "var(--ow-shadow-2)",
            }}
          >
            <CompareGlyph />
            <span className="ow-pill-label">
              {t("plan.actions.compare")}
              <svg
                width="9"
                height="9"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
                style={{ transform: menu ? "rotate(180deg)" : "none", transition: "transform 150ms ease" }}
              >
                <path d="M3 10l5-5 5 5" />
              </svg>
            </span>
          </span>
        </button>
      )}
      <button
        type="button"
        aria-label={t("plan.actions.newRoute")}
        title={t("plan.actions.newRoute")}
        onClick={newRoute}
        className="h-11 min-w-11 flex items-center justify-center"
      >
        <span
          className="ow-pill font-semibold"
          style={{
            padding: compact ? 0 : "0 12px 0 9px",
            background: "var(--ow-surface-pop)",
            border: "1px solid var(--ow-line)",
            color: "var(--ow-fg-0)",
            boxShadow: "var(--ow-shadow-2)",
          }}
        >
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="var(--ow-accent)" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true" className="shrink-0">
            <path d="M8 3v10M3 8h10" />
          </svg>
          <span className="ow-pill-label">{t("plan.actions.newRoute")}</span>
        </span>
      </button>
      {menu &&
        createPortal(
          <CompareMenu
            place={menu}
            onClose={closeMenu}
            onSlots={() => {
              setMenu(null);
              actions.openCompare("slots");
            }}
            onTracks={() => {
              setMenu(null);
              actions.openCompare("tracks");
              // What one came for, when there is nothing to compare yet.
              if (state.tracks.length === 0) actions.startVariant();
            }}
          />,
          document.body,
        )}
    </div>
  );
}

/**
 * The menu of « Comparer », fixed where the pill was when it opened (the
 * page closes it as soon as the map changes height). A transparent layer
 * under it takes the tap outside, so that tap closes the menu and does not
 * reach the map, where it would place a waypoint. Escape closes it and gives
 * the focus back to the pill; the arrows move between its two entries.
 *
 * No back-button entry (`useBackDismiss`) on purpose: both entries navigate,
 * and the `history.back()` that closing it would cost lands after the
 * comparison has pushed its own entry, which it would then take away.
 */
function CompareMenu({
  place,
  onClose,
  onSlots,
  onTracks,
}: {
  place: MenuPlace;
  onClose: (refocus: boolean) => void;
  onSlots: () => void;
  onTracks: () => void;
}) {
  const { t } = useT();
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    menuRef.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
  }, []);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const items = Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? []);
    const at = items.indexOf(document.activeElement as HTMLElement);
    if (e.key === "Escape") {
      e.preventDefault();
      onClose(true);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      items[(at + step + items.length) % items.length]?.focus();
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      items[e.key === "Home" ? 0 : items.length - 1]?.focus();
    } else if (e.key === "Tab") {
      onClose(false);
    }
  };

  return (
    <>
      <div aria-hidden="true" className="fixed inset-0 z-[1090]" onClick={() => onClose(false)} />
      <div
        ref={menuRef}
        role="menu"
        aria-label={t("panel.door.title")}
        onKeyDown={onKeyDown}
        className="ow-fade fixed z-[1100] overflow-hidden rounded-[14px]"
        style={{
          left: place.left,
          top: place.top,
          bottom: place.bottom,
          width: "min(270px, calc(100vw - 24px))",
          background: "var(--ow-surface-pop)",
          backdropFilter: "blur(8px)",
          border: "1px solid var(--ow-line-2)",
          boxShadow: "var(--ow-shadow-pop)",
        }}
      >
        <MenuEntry icon={<ClockIcon size={18} />} title={t("panel.door.slots")} sub={t("plan.actions.slotsSub")} onClick={onSlots} divided />
        <MenuEntry icon={<RouteIcon size={18} />} title={t("panel.door.tracks")} sub={t("plan.actions.tracksSub")} onClick={onTracks} />
      </div>
    </>
  );
}

function MenuEntry({
  icon,
  title,
  sub,
  onClick,
  divided,
}: {
  icon: ReactNode;
  title: string;
  sub: string;
  onClick: () => void;
  divided?: boolean;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className="w-full min-h-[60px] flex items-center gap-3 px-3.5 py-2 text-left transition-colors hover:bg-[var(--ow-bg-2)] focus-visible:bg-[var(--ow-bg-2)]"
      style={{ color: "var(--ow-fg-0)", borderBottom: divided ? "1px solid var(--ow-line)" : undefined }}
    >
      <span
        aria-hidden="true"
        className="shrink-0 w-[34px] h-[34px] rounded-full flex items-center justify-center"
        style={{ background: "var(--ow-accent-soft)", color: "var(--ow-accent)" }}
      >
        {icon}
      </span>
      <span className="min-w-0">
        <span className="block text-[14.5px] font-bold">{title}</span>
        <span className="block text-xs mt-px" style={{ color: "var(--ow-fg-1)" }}>
          {sub}
        </span>
      </span>
    </button>
  );
}

/** Two arrows, one each way: two things side by side. */
function CompareGlyph() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
      <path d="M4 8h14M14 4l4 4-4 4" />
      <path d="M20 16H6M10 12l-4 4 4 4" />
    </svg>
  );
}
