// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The departure axis: one line per slot, grouped by day.
 *
 * A slot is a line, never a card, and the lines are columns: departure,
 * arrival, duration, point of sail, wind, sea, read from top to bottom with
 * tabular figures, the units said once in the header above them. What only
 * some slots have (alerts, an engine share) goes on a sub-line under the
 * arrival, so the columns stay level. The date moves to a day header instead
 * of being repeated on every row. No ranking and no complexity index: the
 * figures are aligned, and the reader judges.
 *
 * Tapping a line opens that slot in the plan; that is the way back, there is
 * no separate link.
 *
 * On a phone (below lg) a tap no longer opens the slot: it selects it, the
 * same gesture as the route axis. A radio button says which slot is
 * selected, « dans le plan » marks the plan's own departure, and the slot
 * touched says « sélectionné » and how much shorter or longer it sails. The
 * foot (`SlotFoot`) holds « Retour au plan » and « Retenir 12:00 », which
 * makes that departure the plan's and goes back to the plan with « Annuler »
 * in the note. What goes: reading a slot's legs in the plan before keeping
 * it, which the return banner over the map allowed.
 */

import { Fragment, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import type { PassageWindow } from "../types";
import { usePlan } from "../session/planContext";
import { useAvoidNight } from "../useAvoidNight";
import { AlertChip } from "../../components/AlertChip";
import { noticeText } from "../notices";
import { StalePlaceholder } from "../sidebar/parts";
import { fmtSpanSafe, numFixed } from "../format";
import { fmtClock, fmtDay } from "../../domain/datetime";
import { LG_MEDIA_QUERY, useMediaQuery } from "../../hooks/useMediaQuery";
import { ChoiceFoot, ChoiceRadio, RADIO_PX } from "./choice";
import { deltaTime } from "./delta";
import { RouteIcon } from "./icons";
import { beaufortLevel, windSoftVar } from "../../domain/thresholds";
import { t, useT, type Key } from "../../i18n";
import {
  alertCount,
  groupByDay,
  isPlanDeparture,
  motorShare,
  sortWindows,
  type SlotSort,
} from "./slots";
import { ComputingNotice } from "../sidebar/ComputeNotice";
import { ChevronIcon } from "./icons";
import { ColumnHeader, ColumnLabel, DurationPill } from "./rowParts";

const MONO = { fontFamily: "var(--ow-font-mono)" } as const;

/** Departure · arrival · duration · point of sail · wind · sea · chevron.
    The fixed tracks hold their widest value (« 0,4–1,4 », « 13–26 » and
    its dot, the duration pill); the point of sail takes what is left and wraps, never narrower
    than its longest word that cannot be hyphenated (« Portant » came out
    « Por-tant », `.ow-sail-cell`). */
const SLOT_GRID: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "42px 50px 62px minmax(min-content,1fr) 50px 46px 8px",
  columnGap: 5,
};

/** The sub-line starts under the arrival: the departure column and its gap. */
const SUB_LINE_INDENT = 42 + 5;

/** On a phone the radio button takes the chevron's place, on the left: the
    columns tighten a little to leave the point of sail some width. On the
    narrowest the duration drops its clock too (`--ow-slot-duration`). */
const PHONE_SLOT_GRID: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "42px 48px var(--ow-slot-duration) minmax(min-content,1fr) 48px 44px",
  columnGap: 4,
};
const PHONE_RADIO_GAP = 8;
/** Phone: the sub-line starts past the radio button, under the departure. */
const PHONE_SUB_INDENT = RADIO_PX + PHONE_RADIO_GAP;

/** The plan's own departure: the app's one mark for "selected", a 3 px
    accent rule on the left over the soft accent fill. */
const PLAN_ROW: CSSProperties = {
  background: "var(--ow-accent-soft)",
  boxShadow: "inset 3px 0 0 var(--ow-accent)",
};

// The server's own sail-angle buckets, keyed by the value it sends. A bucket
// we do not know about is shown as the server spelt it.
const SAIL_KEYS: Record<string, Key> = {
  pres: "panel.compare.sailUpwind",
  travers: "panel.compare.sailBeamReach",
  largue: "panel.compare.sailBroadReach",
  portant: "panel.compare.sailDownwind",
};

/** "12–14", "1,1–1,4": a range in the reader's decimals, collapsed when the
    two ends agree, "—" when the server sent neither. */
function fmtRange(min: number | null | undefined, max: number | null | undefined, decimals: number): string {
  if (min == null && max == null) return "—";
  if (min == null) return numFixed(max!, decimals);
  if (max == null) return numFixed(min, decimals);
  const a = numFixed(min, decimals);
  const b = numFixed(max, decimals);
  return a === b ? a : `${a}–${b}`;
}

function fmtTimeSafe(iso: string | null | undefined): string {
  return iso ? fmtClock(iso) : "—";
}

const SORTS: readonly SlotSort[] = ["departure", "duration", "sea"];
const SORT_KEYS: Record<SlotSort, Key> = {
  departure: "panel.compare.sort.departure",
  duration: "panel.compare.sort.duration",
  sea: "panel.compare.sort.sea",
};

/** The sort as chips: replaces the clickable column headers of the table. */
function SortRow({
  value,
  onChange,
  count,
}: {
  value: SlotSort;
  onChange: (s: SlotSort) => void;
  count: string;
}) {
  const { t } = useT();
  return (
    <div className="flex items-center gap-1.5 px-4 pt-2 pb-2.5" role="group" aria-label={t("panel.compare.sort.label")}>
      <span className="text-[10.5px] mr-0.5" style={{ color: "var(--ow-fg-3)" }}>{t("panel.compare.sort.label")}</span>
      {SORTS.map((s) => {
        const on = s === value;
        return (
          <button
            key={s}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(s)}
            className="flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold transition-colors"
            style={{
              background: on ? "var(--ow-accent-soft)" : "var(--ow-bg-2)",
              color: on ? "var(--ow-accent)" : "var(--ow-fg-2)",
              border: `1px solid ${on ? "var(--ow-accent-line)" : "var(--ow-line)"}`,
            }}
          >
            {t(SORT_KEYS[s])}
            {on && <span className="text-[9px]" style={MONO}>↑</span>}
          </button>
        );
      })}
      <span className="ml-auto text-[10px] tabular-nums" style={{ ...MONO, color: "var(--ow-fg-3)" }}>{count}</span>
    </div>
  );
}

/** The day header, « JEU. 3 SEPT. »: what frees the departure column from
    the date. The capitals are the stylesheet's, so a screen reader hears
    the day as the formatter wrote it. */
function DayHeader({ label, right }: { label: string; right: string }) {
  return (
    <div
      className="flex items-center gap-2 px-4 py-1.5"
      style={{ background: "var(--ow-bg-1)", borderTop: "1px solid var(--ow-line)" }}
    >
      <span className="text-[10px] font-bold uppercase tracking-[0.1em]" style={{ color: "var(--ow-fg-1)" }}>
        {label}
      </span>
      <span className="ml-auto text-[10px] tabular-nums" style={{ color: "var(--ow-fg-2)" }}>{right}</span>
    </div>
  );
}

/** The column header over every day: the units live here, not in the cells. */
function SlotColumns({ phone = false }: { phone?: boolean }) {
  const { t } = useT();
  return (
    <ColumnHeader
      grid={phone ? PHONE_SLOT_GRID : SLOT_GRID}
      // Phone: past the row's padding and its radio button (12 + 22 + 8).
      className={phone ? "pl-[42px] pr-3 pt-2.5 pb-1.5" : "px-4 pt-2.5 pb-1.5"}
    >
      <ColumnLabel>{t("panel.compare.col.departure")}</ColumnLabel>
      <ColumnLabel>{t("panel.compare.col.arrival")}</ColumnLabel>
      <ColumnLabel>{t("panel.compare.col.duration")}</ColumnLabel>
      <ColumnLabel>{t("panel.compare.col.sail")}</ColumnLabel>
      <ColumnLabel unit="kn">{t("panel.compare.col.wind")}</ColumnLabel>
      <ColumnLabel unit="m">{t("panel.compare.col.sea")}</ColumnLabel>
      {!phone && <span />}
    </ColumnHeader>
  );
}

function SlotRow({
  w,
  active,
  onOpen,
  phone = false,
  checked = false,
  status = null,
  avoidNight,
}: {
  w: PassageWindow;
  /** The plan's own departure, already on screen. */
  active: boolean;
  onOpen: () => void;
  /** Below lg: a radio button, and a tap selects without opening. */
  phone?: boolean;
  /** Phone: the slot selected, the plan's own until another is touched. */
  checked?: boolean;
  /** Phone: « dans le plan », or « sélectionné · 23 mn de moins ». */
  status?: { text: string; tone: "plan" | "pending" } | null;
  /** The reader avoids the night: it counts among the alerts. */
  avoidNight: boolean;
}) {
  const { t, tn } = useT();
  // Defensive reads: an older deployment may omit fields newer types declare.
  const cs = w.conditions_summary ?? ({} as Partial<PassageWindow["conditions_summary"]>);
  const sail = cs.predominant_sail_angle;
  const sailText = sail ? (SAIL_KEYS[sail] ? t(SAIL_KEYS[sail]) : sail) : "—";
  const motor = motorShare(w.passage);
  // An engine that never ran says nothing a sailing passage does not.
  const motorText = motor !== null && motor > 0 ? t("panel.compare.row.motor", { pct: motor }) : null;
  const alerts = alertCount(w, avoidNight);
  const alertsText = alerts > 0 ? tn("panel.compare.row.alerts", alerts) : null;
  const time = fmtClock(w.departure);
  const arrival = fmtTimeSafe(w.arrival);
  // Read on the two clocks beside it, not on `duration_h`, which the
  // server rounds to the hundredth of an hour (see `displayRounding`).
  const duration = fmtSpanSafe(w.departure, w.arrival);
  const wind = fmtRange(cs.tws_min_kn, cs.tws_max_kn, 0);
  const sea = fmtRange(cs.hs_min_m, cs.hs_max_m, 1);
  // The columns are spans without headers of their own: the name says each
  // figure with its word and its unit, as the old sentence did.
  const label = [
    t("panel.compare.row.aria", { departure: time, arrival, duration }),
    sailText,
    t("panel.compare.row.wind", { range: wind }),
    t("panel.compare.row.sea", { range: sea }),
    alertsText,
    motorText,
  ]
    .filter(Boolean)
    .join(", ");
  const figures: ReactNode = (
    <>
      <span className="text-[13.5px] font-bold tabular-nums whitespace-nowrap" style={{ color: "var(--ow-fg-0)" }}>
        {time}
      </span>
      <span className="text-xs tabular-nums whitespace-nowrap overflow-hidden" style={{ color: "var(--ow-fg-1)" }}>
        <span className="mr-0.5" style={{ color: "var(--ow-fg-2)" }}>→</span>
        {arrival}
      </span>
      <DurationPill>{duration}</DurationPill>
      <span className="ow-sail-cell min-w-0 text-xs leading-tight" style={{ color: "var(--ow-fg-1)" }}>
        {sailText}
      </span>
      <span className="flex items-center gap-[3px] text-xs font-semibold tabular-nums whitespace-nowrap" style={{ color: "var(--ow-fg-0)" }}>
        {cs.tws_max_kn != null && (
          <span
            aria-hidden="true"
            className="shrink-0 rounded-full"
            style={{ width: 6, height: 6, background: windSoftVar(beaufortLevel(cs.tws_max_kn)) }}
          />
        )}
        {wind}
      </span>
      <span className="text-xs font-semibold tabular-nums whitespace-nowrap" style={{ color: "var(--ow-fg-0)" }}>
        {sea}
      </span>
    </>
  );
  const subLine = (alertsText || motorText || status) && (
    <span
      className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1"
      style={{ paddingLeft: phone ? PHONE_SUB_INDENT : SUB_LINE_INDENT }}
    >
      {alertsText && <AlertChip size="s">{alertsText}</AlertChip>}
      {motorText && (
        <span className="text-[10.5px] tabular-nums" style={{ color: "var(--ow-fg-2)" }}>{motorText}</span>
      )}
      {status && (
        <span
          className="text-[11.5px] font-semibold"
          style={{ color: status.tone === "plan" ? "var(--ow-accent)" : "var(--ow-warn-ink)" }}
        >
          {status.text}
        </span>
      )}
    </span>
  );

  if (phone) {
    return (
      <button
        type="button"
        role="radio"
        aria-checked={checked}
        onClick={onOpen}
        aria-label={status ? `${label}, ${status.text}` : label}
        data-plan-slot={active ? "" : undefined}
        className="block w-full text-left pl-3 pr-3 py-[9px]"
        style={{ borderTop: "1px solid var(--ow-line)", ...(checked ? PLAN_ROW : null) }}
      >
        <span className="flex items-center" style={{ gap: PHONE_RADIO_GAP }}>
          <ChoiceRadio checked={checked} />
          <span className="ow-slot-phone flex-1 min-w-0 items-center" style={PHONE_SLOT_GRID}>
            {figures}
          </span>
        </span>
        {subLine}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`${label}. ${t("panel.compare.row.open")}`}
      aria-current={active ? "true" : undefined}
      data-plan-slot={active ? "" : undefined}
      title={t("panel.compare.row.open")}
      className="block w-full text-left px-4 py-[9px] transition-colors hover:bg-[var(--ow-bg-2)]"
      style={{ borderTop: "1px solid var(--ow-line)", ...(active ? PLAN_ROW : null) }}
    >
      <span className="items-center" style={SLOT_GRID}>
        {figures}
        <span className="justify-self-end flex" style={{ color: "var(--ow-fg-3)" }}>
          <ChevronIcon direction="right" size={12} />
        </span>
      </span>
      {subLine}
    </button>
  );
}

/** « Recalculer » under a placeholder: the list is gone until the sweep runs
    again on the plan as it stands. */
function RecomputeRow({ children, onClick }: { children: string; onClick: () => void }) {
  const { t } = useT();
  return (
    <div>
      <StalePlaceholder>{children}</StalePlaceholder>
      <div className="px-4 py-3">
        <button
          type="button"
          onClick={onClick}
          className="w-full rounded-xl px-4 py-2.5 text-sm font-bold"
          style={{ background: "var(--ow-accent-strong)", color: "var(--ow-on-accent)" }}
        >
          {t("panel.parts.recompute")}
        </button>
      </div>
    </div>
  );
}

/** How a slot differs from the plan's departure, in the time it sails:
    « 23 mn de moins », « 1h05 de plus », nothing when the same. */
function durationDelta(w: PassageWindow, planMinutes: number | null): string | null {
  if (planMinutes === null) return null;
  const minutes = Math.round((Date.parse(w.arrival) - Date.parse(w.departure)) / 60_000);
  if (!Number.isFinite(minutes)) return null;
  const d = minutes - planMinutes;
  if (d === 0) return null;
  return t(d < 0 ? "plan.departures.shorter" : "plan.departures.longer", { time: deltaTime(Math.abs(d)) });
}

/** Phone: what the departure axis keeps frozen, « Itinéraire figé · 22,8 nm
    · 1 tronçon », right under the head (`CompareScreen`), in the shape of
    the route axis's frozen departure, with nothing to do about it here. */
export function FrozenRoute() {
  const { t, tn } = useT();
  const { state } = usePlan();
  const { windows, passage, waypoints } = state;
  const nm = windows?.[0]?.distance_nm ?? passage?.distance_nm ?? null;
  const legs = Math.max(1, waypoints.length - 1);
  const value = [nm !== null ? `${numFixed(nm, 1)} nm` : null, tn("plan.departures.legs", legs)]
    .filter(Boolean)
    .join(" · ");
  return (
    <div
      className="flex items-center gap-2 px-4 min-h-10 py-2"
      style={{ background: "var(--ow-bg-2)", borderTop: "1px solid var(--ow-line)" }}
    >
      <span className="shrink-0 flex" style={{ color: "var(--ow-accent)" }}><RouteIcon size={14} /></span>
      <span className="min-w-0 flex-1 flex items-baseline gap-1.5 text-[11.5px]">
        <span className="shrink-0" style={{ color: "var(--ow-fg-2)" }}>{t("plan.departures.frozenRoute")}</span>
        <span className="truncate font-semibold tabular-nums" style={{ color: "var(--ow-fg-0)", ...MONO }}>
          {value}
        </span>
      </span>
    </div>
  );
}

export function SlotList() {
  const { t, tn } = useT();
  const { state, actions, computeWindows } = usePlan();
  const { windows, isStale, metaWarnings, departure, passage, pendingWindowAt } = state;
  const phone = !useMediaQuery(LG_MEDIA_QUERY);
  const [sort, setSort] = useState<SlotSort>("departure");
  const avoidNight = useAvoidNight();

  const sorted = useMemo(() => (windows ? sortWindows(windows, sort) : []), [windows, sort]);
  const groups = useMemo(() => groupByDay(sorted), [sorted]);
  // Slots per calendar day, whatever the sort put next to each other.
  const perDay = useMemo(() => {
    const counts = new Map<string, number>();
    for (const g of groupByDay(sortWindows(windows ?? [], "departure"))) {
      counts.set(g.key, g.windows.length);
    }
    return counts;
  }, [windows]);

  // The sweep is running: the list, and only the list, waits.
  if (state.pending?.kind === "sweep") {
    return (
      <div className="p-4 space-y-2 animate-fade-in" aria-busy="true">
        <ComputingNotice key={state.pending.id} />
        {[0, 1, 2, 3, 4].map((i) => <div key={i} className="skeleton h-12 rounded-lg" />)}
      </div>
    );
  }
  // The route moved since the sweep: the windows describe the old itinerary,
  // and opening one would draw a route that no longer matches the map (#152).
  if (isStale) return <RecomputeRow onClick={computeWindows}>{t("panel.compare.stale")}</RecomputeRow>;
  if (!windows || windows.length === 0) {
    return <RecomputeRow onClick={computeWindows}>{t("panel.compare.empty")}</RecomputeRow>;
  }

  // Phone: the plan's sailing time, which a selected slot is told against.
  const planMinutes =
    passage !== null
      ? Math.round((Date.parse(passage.arrival_time) - Date.parse(passage.departure_time)) / 60_000)
      : null;

  return (
    <div>
      <SortRow value={sort} onChange={setSort} count={tn("panel.compare.slots", windows.length)} />
      {metaWarnings.length > 0 && (
        <div className="px-4 pb-2.5 flex flex-col items-start gap-1.5">
          {metaWarnings.map((n, i) => <AlertChip key={i}>{noticeText(n)}</AlertChip>)}
        </div>
      )}
      <SlotColumns phone={phone} />
      <div role={phone ? "radiogroup" : undefined} aria-label={phone ? t("panel.door.slots") : undefined}>
        {groups.map((g, i) => (
          <Fragment key={`${g.key}-${i}`}>
            <DayHeader
              label={fmtDay(g.sample)}
              right={tn("panel.compare.slots", perDay.get(g.key) ?? g.windows.length)}
            />
            {g.windows.map((w) => {
              const inPlan = isPlanDeparture(w, departure);
              const checked = pendingWindowAt !== null ? w.departure === pendingWindowAt : inPlan;
              let status: { text: string; tone: "plan" | "pending" } | null = null;
              if (phone && inPlan) status = { text: t("panel.tracks.row.inPlan"), tone: "plan" };
              else if (phone && checked) {
                const delta = durationDelta(w, planMinutes);
                status = {
                  text: delta ? `${t("plan.departures.pending")} · ${delta}` : t("plan.departures.pending"),
                  tone: "pending",
                };
              }
              return (
                <SlotRow
                  key={w.departure}
                  w={w}
                  active={inPlan}
                  onOpen={() => (phone ? actions.pickWindow(w.departure) : actions.selectWindow(w))}
                  phone={phone}
                  checked={checked}
                  status={status}
                  avoidNight={avoidNight}
                />
              );
            })}
          </Fragment>
        ))}
      </div>
    </div>
  );
}

/**
 * The foot of the departure axis on a phone (`ChoiceFoot`). « Retenir 12:00 »
 * opens the slot selected in the plan and keeps it there (`WINDOW_SELECTED`
 * then `PLAN_KEPT`), which closes the comparison; the note that says so
 * offers the plan as it was, departure, passage and all.
 */
export function SlotFoot() {
  const { t } = useT();
  const { state, actions, notify } = usePlan();
  const { windows, pendingWindowAt, isStale } = state;
  const pending =
    pendingWindowAt === null || isStale ? null : (windows ?? []).find((w) => w.departure === pendingWindowAt) ?? null;
  const retain = () => {
    if (!pending) return;
    // The plan as it stands, read before it changes, back in the plan view.
    const before = { ...state, mode: "single" as const, pendingWindowAt: null, returnTo: null };
    actions.selectWindow(pending);
    actions.keepPlan();
    notify(t("plan.toast.departureKept", { time: fmtClock(pending.departure) }), () => {
      actions.restorePlan(before);
      notify(t("plan.toast.departureRestored"));
    });
  };
  return (
    <ChoiceFoot
      retain={
        pending ? { label: t("plan.departures.retain", { time: fmtClock(pending.departure) }), onClick: retain } : null
      }
    />
  );
}
