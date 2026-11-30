// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The track axis: one line per option, in columns like a slot.
 *
 * A track is a line too: the colour swatch and the option's name, then the
 * arrival, the duration, the distance and the highest sea, aligned under a
 * header that says the units once. Two or three options are read in the
 * order they were drawn, so there is no sort here. Tapping the line chooses
 * that option as the plan's route without leaving the comparison, which is
 * also what the departure axis then compares on. Under the figures, a
 * sub-row says the option's alerts on the left and holds its two actions on
 * the right: « Voir sur la carte » opens it in the plan, and every option
 * but the plan's own can be removed. Under the lines, « Tracer une
 * variante » opens the map for a new option between the plan's ends; while
 * one is being drawn, the list gives way to what the drawing needs (how many
 * points, cancel, finish).
 *
 * On a phone (below lg) a tap no longer changes the plan: it selects the
 * option, a radio button says which, the map draws it full and a line says
 * how it differs from the plan. A foot that stays at the bottom of the
 * drawer holds « Retour au plan » and, once another option than the plan's
 * is selected, « Retenir l'option n », which makes it the plan's route and
 * goes back to the plan, with « Annuler » in the note that says so.
 */

import type { CSSProperties, ReactNode } from "react";
import { usePlan } from "../session/planContext";
import { StalePlaceholder } from "../sidebar/parts";
import { AlertChip } from "../../components/AlertChip";
import { fmtMinutes, fmtSpanSafe, num1 } from "../format";
import { fmtClock } from "../../domain/datetime";
import { rich, t, useT } from "../../i18n";
import { usePointerWording } from "../../hooks/usePointerWording";
import {
  isVariantComplete,
  planAsTrack,
  summariseTrack,
  trackAlerts,
  trackColorToken,
  MAX_TRACKS,
  type Track,
} from "./tracks";
import { waypointsEqual } from "../lastSimulation";
import { ColumnHeader, ColumnLabel, DurationPill } from "./rowParts";
import { LG_MEDIA_QUERY, useMediaQuery } from "../../hooks/useMediaQuery";
import type { TrackSummary } from "./tracks";

const MONO = { fontFamily: "var(--ow-font-mono)" } as const;

/** Option · arrival · duration · distance · highest sea. The name takes
    what the figures leave. */
const TRACK_GRID: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "minmax(0,1fr) 48px 62px 40px 56px",
  columnGap: 6,
};

const SWATCH_W = 14;
const SWATCH_GAP = 8;
/** The row's side padding: the sub-row's text lines up under the name. */
const ROW_PAD = 16;

/** The plan's own option: the app's one mark for "selected", a 3 px accent
    rule on the left over the soft accent fill. */
const PLAN_ROW: CSSProperties = {
  background: "var(--ow-accent-soft)",
  boxShadow: "inset 3px 0 0 var(--ow-accent)",
};

/** On a phone the name column gives up width to the radio button: the
    figures keep theirs, a little narrower. */
const PHONE_GRID: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "minmax(0,1fr) 44px 64px 38px 40px",
  columnGap: 5,
};
const RADIO_PX = 22;
/** The sub-rows line up under the swatch, past the radio button. */
const PHONE_SUB_PAD = 12 + RADIO_PX + SWATCH_GAP;

/** The radio button of an option on a phone: drawn only, the row's button
    is the radio for assistive technology. */
function Radio({ checked }: { checked: boolean }) {
  return (
    <span
      aria-hidden="true"
      className="shrink-0 rounded-full flex items-center justify-center"
      style={{
        width: RADIO_PX,
        height: RADIO_PX,
        border: `2px solid ${checked ? "var(--ow-accent)" : "var(--ow-fg-3)"}`,
        background: "var(--ow-bg-1)",
      }}
    >
      {checked && <span className="block rounded-full" style={{ width: 10, height: 10, background: "var(--ow-accent)" }} />}
    </span>
  );
}

/** « 9 mn plus tôt · +0,5 nm · mer +0,1 m »: how an option differs from
    the plan's, each figure left out when it rounds to nothing, the whole
    line when they all do. The time, in accent when the option arrives
    earlier. */
function signed1(n: number): string {
  return `${n > 0 ? "+" : "−"}${num1(Math.abs(n))}`;
}

/** « 9 mn » under the hour, as the legs say it; « 12h52 » past it. */
function deltaTime(minutes: number): string {
  return minutes < 60 ? t("panel.legs.durationMinutes", { minutes }) : fmtMinutes(minutes);
}

function deltaParts(option: TrackSummary, plan: TrackSummary): ReactNode[] {
  const minutes = Math.round((Date.parse(option.arrival) - Date.parse(plan.arrival)) / 60_000);
  const parts: ReactNode[] = [];
  if (minutes !== 0) {
    parts.push(
      <span key="t" style={{ color: minutes < 0 ? "var(--ow-accent)" : "var(--ow-fg-1)" }}>
        {t(minutes < 0 ? "plan.tracks.earlier" : "plan.tracks.later", { time: deltaTime(Math.abs(minutes)) })}
      </span>,
    );
  }
  const nm = option.distanceNm - plan.distanceNm;
  if (Math.abs(nm) >= 0.05) parts.push(<span key="d">{`${signed1(nm)} nm`}</span>);
  if (option.hsMaxM !== null && plan.hsMaxM !== null && Math.abs(option.hsMaxM - plan.hsMaxM) >= 0.05) {
    parts.push(<span key="s">{t("panel.compare.row.sea", { range: signed1(option.hsMaxM - plan.hsMaxM) })}</span>);
  }
  return parts;
}

function DeltaLine({ parts }: { parts: ReactNode[] }) {
  const { t } = useT();
  return (
    <>
      {t("plan.tracks.vsPlan")}{" "}
      {parts.map((p, i) => (
        <span key={i}>
          {i > 0 && " · "}
          {p}
        </span>
      ))}
    </>
  );
}

/** The option's colour on the map, as a short stroke of the line itself. */
function Swatch({ index }: { index: number }) {
  return (
    <span
      aria-hidden="true"
      className="shrink-0 self-center rounded-[2px]"
      style={{ width: SWATCH_W, height: 4, background: `var(${trackColorToken(index)})` }}
    />
  );
}

function TrackColumns({ phone = false }: { phone?: boolean }) {
  const { t } = useT();
  return (
    <ColumnHeader grid={phone ? PHONE_GRID : TRACK_GRID} className={phone ? "pl-3 pr-4 pt-2 pb-1.5" : "px-4 pt-2 pb-1.5"}>
      <span className="min-w-0" style={phone ? { paddingLeft: RADIO_PX + SWATCH_GAP } : undefined}>
        <ColumnLabel>{t("panel.compare.col.option")}</ColumnLabel>
      </span>
      <ColumnLabel>{t("panel.compare.col.arrival")}</ColumnLabel>
      <ColumnLabel>{t("panel.compare.col.duration")}</ColumnLabel>
      <ColumnLabel unit="nm">{t("panel.compare.col.distance")}</ColumnLabel>
      <ColumnLabel unit="m">{t("panel.compare.col.seaMax")}</ColumnLabel>
    </ColumnHeader>
  );
}

/** A real button of the sub-row: text-sized, but a 32 px target. */
const SUB_BUTTON =
  "shrink-0 inline-flex items-center gap-0.5 min-h-8 px-2 rounded-md text-[11px] transition-colors enabled:hover:bg-[var(--ow-bg-2)] disabled:opacity-40 disabled:cursor-default";

function TrackRow({
  track,
  index,
  selected,
  highlighted,
  computing,
  removable,
  onSelect,
  onRemove,
  onRetry,
  onPoint,
  phone = false,
  checked = false,
  delta = null,
}: {
  track: Track;
  /** Position among the options: names it and colours it. */
  index: number;
  /** The plan's route, hence the one the departure axis is about. */
  selected: boolean;
  /** Pointed at: drawn full on the map. */
  highlighted: boolean;
  computing: boolean;
  removable: boolean;
  onSelect: () => void;
  onRemove: () => void;
  /** Compute this option again, after it failed. */
  onRetry: () => void;
  onPoint: (on: boolean) => void;
  /** Below lg: a radio button, and a tap selects without changing the plan. */
  phone?: boolean;
  /** Phone: the option selected in the list, the plan's when nothing else is. */
  checked?: boolean;
  /** Phone: how this option differs from the plan's, under its figures. */
  delta?: ReactNode;
}) {
  const { t, tn } = useT();
  const name = t("panel.tracks.option", { n: index + 1 });
  const summary = track.passage ? summariseTrack(track.passage, track.complexity) : null;
  const alerts = track.passage ? trackAlerts(track.passage, track.complexity) : null;
  const usable = summary !== null;
  const inPlan = t("panel.tracks.row.inPlan");
  const arrival = summary ? fmtClock(summary.arrival) : "—";
  // On the clocks, like the arrival beside it (see `displayRounding`).
  const duration = summary ? fmtSpanSafe(summary.departure, summary.arrival) : "—";
  const distance = summary ? num1(summary.distanceNm) : "—";
  const seaMax = summary && summary.hsMaxM !== null ? num1(summary.hsMaxM) : "—";
  // An engine that never ran says nothing a sailing passage does not.
  const motorText =
    summary && summary.motorPct !== null && summary.motorPct > 0
      ? t("panel.compare.row.motor", { pct: summary.motorPct })
      : null;
  const alertsText = summary && summary.alerts > 0 ? tn("panel.compare.row.alerts", summary.alerts) : null;
  const select = t("panel.tracks.row.select", { n: index + 1 });
  // Phone: the option touched and not retained yet, said in words too.
  const pendingHere = phone && checked && !selected;
  const status = selected ? inPlan : pendingHere ? t("plan.tracks.pending") : null;
  // The columns are spans without headers of their own: the name says each
  // figure with its word and its unit.
  const label = summary
    ? [
        t("panel.tracks.row.aria", {
          option: status ? `${name}, ${status}` : name,
          arrival,
          duration,
          distance,
          sea: seaMax,
        }),
        alertsText,
        motorText,
      ]
        .filter(Boolean)
        .join(", ") + (phone ? "" : `. ${select}`)
    : phone
      ? name
      : `${name} · ${select}`;
  const hasStatus =
    (alerts !== null && (alerts.lines.length > 0 || alerts.others.length > 0)) ||
    motorText !== null ||
    (!summary && (computing || track.error !== null));
  return (
    <div
      style={{
        borderTop: "1px solid var(--ow-line)",
        // Pointing at another option draws it full on the map: the row says
        // which, in the hover grey, and the accent stays the plan's.
        ...(phone
          ? checked
            ? PLAN_ROW
            : null
          : selected
            ? PLAN_ROW
            : highlighted
              ? { background: "var(--ow-bg-2)" }
              : null),
      }}
      onMouseEnter={phone ? undefined : () => onPoint(true)}
      onMouseLeave={phone ? undefined : () => onPoint(false)}
    >
      <button
        type="button"
        onClick={onSelect}
        disabled={!usable}
        role={phone ? "radio" : undefined}
        aria-checked={phone ? checked : undefined}
        aria-pressed={phone ? undefined : selected}
        aria-label={label}
        title={phone ? undefined : select}
        onFocus={phone ? undefined : () => onPoint(true)}
        onBlur={phone ? undefined : () => onPoint(false)}
        className={`block w-full text-left ${phone ? "pl-3 pr-4 pt-3 pb-1.5" : "px-4 pt-2.5 pb-1"} disabled:cursor-default`}
      >
        <span className="items-center" style={phone ? PHONE_GRID : TRACK_GRID}>
          <span className="flex items-center min-w-0" style={{ gap: SWATCH_GAP }}>
            {phone && <Radio checked={checked} />}
            <Swatch index={index} />
            <span className="flex flex-col min-w-0">
              <span className={`truncate ${phone ? "text-[14px]" : "text-[12.5px]"} font-semibold`} style={{ color: "var(--ow-fg-0)" }}>{name}</span>
              {status && (
                <span
                  className="truncate text-[10.5px] font-semibold"
                  style={{ color: selected ? "var(--ow-accent)" : "var(--ow-warn-ink)" }}
                >
                  {status}
                </span>
              )}
            </span>
          </span>
          <span className="text-[13px] font-bold tabular-nums whitespace-nowrap" style={{ color: "var(--ow-fg-0)" }}>
            {arrival}
          </span>
          <DurationPill>{duration}</DurationPill>
          <span className="text-xs font-semibold tabular-nums whitespace-nowrap" style={{ color: "var(--ow-fg-0)" }}>
            {distance}
          </span>
          <span
            className="text-xs font-semibold tabular-nums whitespace-nowrap"
            style={{ color: alerts?.sea ? "var(--ow-warn-ink)" : "var(--ow-fg-0)" }}
          >
            {seaMax}
          </span>
        </span>
      </button>
      {/* Outside the row's button: a button holds no other. The status
          takes the line and pushes the removal under it when both do not
          fit, rather than squeezing an alert into a column of words. No
          line at all for an option with nothing to say and nothing to
          remove. */}
      {delta && (
        <div
          className="text-[11px] leading-snug pt-0.5 pb-1"
          style={{ ...MONO, color: "var(--ow-fg-1)", paddingLeft: PHONE_SUB_PAD, paddingRight: ROW_PAD }}
        >
          {delta}
        </div>
      )}
      {(hasStatus || removable) && (
      <div
        className="flex flex-wrap items-center gap-x-2.5 pb-1"
        style={{
          paddingLeft: phone ? PHONE_SUB_PAD : ROW_PAD + SWATCH_W + SWATCH_GAP,
          paddingRight: ROW_PAD - 8,
        }}
      >
        {hasStatus && (
          <div className="flex-[1_1_160px] min-w-0 flex flex-wrap items-center gap-x-2.5 gap-y-1 py-1">
            {summary && alerts ? (
              <>
                {alerts.lines.map((line, i) => <AlertChip key={i} size="s">{line}</AlertChip>)}
                {alerts.others.length > 0 && (
                  <span className="inline-flex max-w-full" title={alerts.others.join("\n")}>
                    <AlertChip size="s">
                      {alerts.lines.length > 0
                        ? tn("panel.tracks.row.moreAlerts", alerts.others.length)
                        : tn("panel.compare.row.alerts", alerts.others.length)}
                    </AlertChip>
                  </span>
                )}
                {motorText && (
                  <span className="text-[10.5px] tabular-nums" style={{ color: "var(--ow-fg-2)" }}>{motorText}</span>
                )}
              </>
            ) : computing ? (
              <span className="text-[10.5px]" style={{ color: "var(--ow-fg-2)" }}>{t("panel.tracks.row.computing")}</span>
            ) : (
              <>
                <span className="text-[10.5px]" style={{ color: "var(--ow-warn-ink)" }}>{track.error}</span>
                <button
                  type="button"
                  onClick={onRetry}
                  aria-label={`${t("common.retry")}, ${name}`}
                  className="shrink-0 inline-flex items-center min-h-11 px-2 rounded-md text-[11px] font-semibold transition-colors hover:bg-[var(--ow-bg-2)]"
                  style={{ color: "var(--ow-accent)" }}
                >
                  {t("common.retry")}
                </button>
              </>
            )}
          </div>
        )}
        {removable && (
          <button
            type="button"
            onClick={onRemove}
            aria-label={t("panel.tracks.row.remove", { n: index + 1 })}
            title={t("panel.tracks.row.remove", { n: index + 1 })}
            className={`${SUB_BUTTON} ml-auto`}
            style={{ color: "var(--ow-fg-2)" }}
          >
            {t("panel.tracks.row.removeShort")}
          </button>
        )}
      </div>
      )}
    </div>
  );
}

/** The panel while a variant is being drawn on the map. */
function DrawingPanel({ variant, optionNumber }: { variant: [number, number][]; optionNumber: number }) {
  const { t, tn } = useT();
  const pointer = usePointerWording();
  const { actions } = usePlan();
  const complete = isVariantComplete(variant);
  return (
    <div className="px-4 pt-3 pb-3.5 space-y-3" style={{ borderTop: "1px solid var(--ow-line)" }}>
      <div className="flex items-center gap-2">
        <Swatch index={optionNumber - 1} />
        <span className="text-[13px] font-semibold" style={{ color: "var(--ow-fg-0)" }}>
          {t("panel.tracks.drawing.title", { n: optionNumber })}
        </span>
        <span className="ml-auto text-[11px] tabular-nums" style={{ ...MONO, color: "var(--ow-fg-2)" }}>
          {tn("panel.tracks.drawing.points", variant.length)}
        </span>
      </div>
      <p className="text-xs leading-relaxed" style={{ color: "var(--ow-fg-2)" }}>{t(`panel.tracks.drawing.hint.${pointer}`)}</p>
      <div className="flex gap-2">
        <button
          type="button"
          onClick={actions.cancelVariant}
          className="flex-1 rounded-xl px-3 py-2.5 text-[13px] font-semibold"
          style={{ background: "var(--ow-bg-2)", color: "var(--ow-fg-1)", border: "1px solid var(--ow-line)" }}
        >
          {t("common.cancel")}
        </button>
        <button
          type="button"
          onClick={actions.finishVariant}
          disabled={!complete}
          className="flex-[1.4] rounded-xl px-3 py-2.5 text-[13px] font-bold"
          style={{
            background: complete ? "var(--ow-accent)" : "var(--ow-bg-2)",
            color: complete ? "var(--ow-on-accent)" : "var(--ow-fg-3)",
            border: `1px solid ${complete ? "transparent" : "var(--ow-line-2)"}`,
            cursor: complete ? "pointer" : "not-allowed",
          }}
        >
          {t("panel.tracks.drawing.finish")}
        </button>
      </div>
    </div>
  );
}

export function TrackList() {
  const { t } = useT();
  const { state, actions } = usePlan();
  const phone = !useMediaQuery(LG_MEDIA_QUERY);
  const {
    tracks,
    variant,
    tracksStale,
    trackRequests,
    openedTrackId,
    highlightedTrackId,
    pendingTrackId,
    waypoints,
    passage,
    complexity,
    isStale,
  } = state;
  const options: Track[] =
    tracks.length > 0 ? tracks : [planAsTrack(waypoints, isStale ? null : passage, isStale ? null : complexity)];

  if (variant) return <DrawingPanel variant={variant} optionNumber={options.length + 1} />;

  if (tracksStale) {
    return (
      <div>
        <StalePlaceholder>{t("panel.tracks.stale")}</StalePlaceholder>
        <div className="px-4 py-3">
          <button
            type="button"
            onClick={actions.computeTracks}
            className="w-full rounded-xl px-4 py-2.5 text-sm font-bold"
            style={{ background: "var(--ow-accent)", color: "var(--ow-on-accent)" }}
          >
            {t("panel.parts.recompute")}
          </button>
        </div>
      </div>
    );
  }

  // The option that is the plan's route: what the departure axis compares
  // on, and what « ‹ Plan » returns to.
  const selectedId = options.find((o) => waypointsEqual(o.waypoints, waypoints))?.id ?? null;
  const active = highlightedTrackId ?? openedTrackId ?? selectedId ?? options[0].id;
  const canDraw = waypoints.length >= 2 && options.length < MAX_TRACKS;
  // Phone: the option the radio buttons mark, the plan's unless another one
  // was touched.
  const checkedId = pendingTrackId ?? selectedId;
  const planTrack = options.find((o) => o.id === selectedId);
  const planSummary = planTrack?.passage ? summariseTrack(planTrack.passage, planTrack.complexity) : null;
  return (
    <div>
      {phone && options.length > 1 && (
        <p className="px-4 pt-2.5 pb-1 text-[12.5px] leading-snug" style={{ color: "var(--ow-fg-1)", borderTop: "1px solid var(--ow-line)" }}>
          {rich(t("plan.tracks.intro"), {
            b: (chunk) => <b className="font-semibold" style={{ color: "var(--ow-fg-0)" }}>{chunk}</b>,
          })}
        </p>
      )}
      <div
        role={phone ? "radiogroup" : undefined}
        aria-label={phone ? t("panel.door.tracks") : undefined}
        style={{ borderTop: phone && options.length > 1 ? undefined : "1px solid var(--ow-line)" }}
      >
        <TrackColumns phone={phone} />
        {options.map((track) => {
          const summary = track.passage ? summariseTrack(track.passage, track.complexity) : null;
          return (
            <TrackRow
              key={track.id}
              track={track}
              index={options.indexOf(track)}
              selected={track.id === selectedId}
              highlighted={track.id === active}
              computing={track.id in trackRequests}
              removable={
                track.id !== selectedId && tracks.length > 0 && !(phone && track.id === pendingTrackId)
              }
              onSelect={() => (phone ? actions.pickTrack(track.id) : actions.selectTrack(track.id))}
              onRemove={() => actions.removeTrack(track.id)}
              onRetry={() => actions.computeTrack(track.id)}
              onPoint={(on) => actions.highlightTrack(on ? track.id : null)}
              phone={phone}
              checked={track.id === checkedId}
              delta={(() => {
                if (!phone || track.id === selectedId || !summary || !planSummary) return null;
                const parts = deltaParts(summary, planSummary);
                return parts.length > 0 ? <DeltaLine parts={parts} /> : null;
              })()}
            />
          );
        })}
      </div>
      <div className="px-4 pt-2.5 pb-3.5 space-y-1.5" style={{ borderTop: "1px solid var(--ow-line)" }}>
        {/* Dashed: a place for an option that does not exist yet. */}
        <button
          type="button"
          onClick={actions.startVariant}
          disabled={!canDraw}
          className={`w-full rounded-lg px-3 ${phone ? "min-h-11" : "py-[9px]"} text-[12.5px] font-medium transition-colors enabled:hover:bg-[var(--ow-bg-2)]`}
          style={{
            color: canDraw ? "var(--ow-fg-1)" : "var(--ow-fg-3)",
            border: "1px dashed var(--ow-line-2)",
            cursor: canDraw ? "pointer" : "not-allowed",
          }}
        >
          + {t("panel.compare.tracksDraw")}
        </button>
        {options.length >= MAX_TRACKS && (
          <p className="text-[10.5px] text-center" style={{ color: "var(--ow-fg-2)" }}>{t("panel.tracks.max")}</p>
        )}
      </div>
    </div>
  );
}

/**
 * The foot of the route axis on a phone, held at the bottom of the drawer
 * however far the screen scrolls (mounted by `CompareScreen`, around the
 * whole of it): « ‹ Retour au plan », the whole width when alone, and
 * « ✓ Retenir l'option n » beside it once another option than the plan's
 * is selected. « Retenir » makes it the plan's route and goes back to the
 * plan; the note that says so offers the route it replaced again. Nothing
 * under the buttons. Each button takes the width its words need, and a
 * label too long for its half (German at 360 px) goes on two lines rather
 * than losing its end.
 */
export function TrackFoot() {
  const { t } = useT();
  const { state, actions, notify } = usePlan();
  const { tracks, waypoints, pendingTrackId, tracksStale } = state;
  const pendingIndex = pendingTrackId === null || tracksStale ? -1 : tracks.findIndex((o) => o.id === pendingTrackId);
  const pending = pendingIndex >= 0 && tracks[pendingIndex].passage ? tracks[pendingIndex] : null;
  const retain = () => {
    if (!pending) return;
    const previous = tracks.find((o) => waypointsEqual(o.waypoints, waypoints))?.id ?? null;
    actions.selectTrack(pending.id);
    actions.closeCompare();
    notify(
      t("plan.toast.optionKept", { n: pendingIndex + 1 }),
      previous
        ? () => {
            actions.selectTrack(previous);
            notify(t("plan.toast.optionRestored"));
          }
        : undefined,
    );
  };
  return (
    <div
      data-track-foot=""
      className="sticky bottom-0 z-[3] flex gap-2 px-3 pt-3 pb-3"
      style={{ background: "var(--ow-bg-1)", borderTop: "1px solid var(--ow-line)" }}
    >
      <button
        type="button"
        onClick={actions.closeCompare}
        className="flex-auto min-w-0 h-[50px] rounded-full flex items-center justify-center gap-1.5 px-3 text-[14px] font-semibold"
        style={{ border: "1px solid var(--ow-line-2)", background: "var(--ow-bg-1)", color: "var(--ow-fg-0)" }}
      >
        <svg width="9" height="14" viewBox="0 0 8 13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
          <path d="M6.5 1.5 1.5 6.5l5 5" />
        </svg>
        <span className="min-w-0 leading-tight text-center">{t("plan.tracks.back")}</span>
      </button>
      {pending && (
        <button
          type="button"
          onClick={retain}
          className="ow-fade flex-auto min-w-0 h-[50px] rounded-full flex items-center justify-center gap-1.5 px-3 text-[14px] font-bold"
          style={{ background: "var(--ow-accent-strong)", color: "var(--ow-on-accent)", boxShadow: "var(--ow-shadow-1)" }}
        >
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
            <path d="M3 8.5 6.5 12 13 4.5" />
          </svg>
          <span className="min-w-0 leading-tight text-center">{t("plan.tracks.retain", { n: pendingIndex + 1 })}</span>
        </button>
      )}
    </div>
  );
}
