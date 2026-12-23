// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { memo, useCallback, useMemo, type CSSProperties, type ReactNode } from "react";
import type { MarineHourly, ModelForecast, MetricView } from "../types";
import { TimelineHeader } from "./TimelineHeader";
import { DirectionArrow } from "./DirectionArrow";
import { useTimezone } from "../hooks/useTimezone";
import { nowParisHourPrefix } from "../domain/datetime";
import { currentsLevel, tidesLevel, waveInk, waveLevel, windLevelVar, windSoftVar, windTextVar } from "../domain/thresholds";
import { useTimelineScroll } from "../hooks/useTimelineScroll";
import { t, useLang, useT, type Key } from "../i18n";
import { numFixed } from "../plan/format";
import { describeCurrentSource, formatGridSize } from "../domain/currentSource";
import { PanelNote } from "./PanelNote";
import { CurrentCaveat } from "./CurrentCaveat";
import { CurrentSourceLine } from "./CurrentSourceLine";
import type { CurrentsPoint } from "../config/currentsLinks";

type MarineMetric = Exclude<MetricView, "wind">;

/** Why the currents of a spot are withheld, one sentence per reason. */
const UNKNOWN_NOTE = {
  managed: "explore.marineTable.unknown.managed",
  unresolved: "explore.marineTable.unknown.unresolved",
  too_weak: "explore.marineTable.unknown.too_weak",
  non_tidal: "explore.marineTable.unknown.non_tidal",
  model_edge: "explore.marineTable.unknown.model_edge",
} as const;

/** "8,5" but "9": the figure as its source prints it. */
const springKt = (kt: number) => numFixed(kt, Number.isInteger(kt) ? 0 : 1);

/** What the warning of a withheld current says on its one line: the place,
    and how strong it gets there when that is known. */
function unknownHeadline({ reason, zone, max_spring_kt: kt }: NonNullable<MarineHourly["current_unknown"]>): string {
  // The model-edge sentence names no place: it is the water itself the model
  // does not describe.
  if (reason === "model_edge" || !zone) return t("explore.marineTable.caveat.unknown");
  return kt != null
    ? t("explore.marineTable.caveat.unknownUpTo", { zone, kt: springKt(kt) })
    : t("explore.marineTable.caveat.unknownAt", { zone });
}

/** Near a known pass, how strong its current gets; elsewhere, or without a
    figure, that the zone runs over 1.5 kt. */
function TidalGapCaveat({ gap, size }: { gap: NonNullable<MarineHourly["tidal_gap"]>; size: string }) {
  if (gap.kind === "pass" && gap.max_spring_kt != null) {
    return (
      <CurrentCaveat
        headline={t("explore.marineTable.caveat.tidalGapPass", { zone: gap.zone, kt: springKt(gap.max_spring_kt) })}
      >
        {t("explore.marineTable.tidalGap.pass", { zone: gap.zone, size })}
      </CurrentCaveat>
    );
  }
  return (
    <CurrentCaveat headline={t("explore.marineTable.caveat.tidalGapZone")}>
      {t("explore.marineTable.tidalGap.zone", { size })}
    </CurrentCaveat>
  );
}

/** The grid the currents on screen were sampled on: "8 km" for the global
    model, the atlas cell otherwise. What the tidal-gap warning names. */
function currentGridSize(marine: MarineHourly): string {
  const src = describeCurrentSource(marine.current_source, marine.marc_resolution_m);
  return src.kind === "marc" ? formatGridSize(src.resolutionM) : "8 km";
}

// One per displayed table row. ``waves`` exposes 3 (direction/height/period),
// ``currents`` 2 (direction/speed), ``tides`` 1. Each row decides its own
// display & colour rules; the timeline header is shared.
type RowKind = "hs" | "wave_dir" | "wave_period" | "tide" | "current" | "current_dir";

interface RowConfig {
  kind: RowKind;
  /** Said once, after the row's name, never in its cells. Null where the
      cells carry their own sign (degrees). */
  unit: string | null;
}

/** Row header per kind. The kind stays the data; the wording is looked up at
    render time, so a row is never stored in one language. */
const ROW_LABEL: Record<RowKind, Key> = {
  hs: "explore.marineTable.row.hs",
  wave_dir: "explore.marineTable.row.waveFrom",
  wave_period: "explore.marineTable.row.period",
  tide: "explore.marineTable.row.tide",
  current: "explore.marineTable.row.current",
  current_dir: "explore.marineTable.row.direction",
};

/** Rows painted with a colour ramp: the quantity the view is about. The
    picked hour is outlined on them, and their name is set in the bolder
    style; the rows around them are context and read quieter. */
const FILLED: ReadonlySet<RowKind> = new Set<RowKind>(["hs", "tide", "current"]);

function rowsForMetric(
  metric: MarineMetric,
  marine: MarineHourly,
): RowConfig[] {
  const tideUnit = marine.tide_height_zh_m != null ? "m ZH" : "m";
  switch (metric) {
    case "waves":
      // Where the sea comes from first, as the wind table opens on its
      // direction, then the height, then the period: a number where it
      // changes and a line over the hours it holds.
      return [
        { kind: "wave_dir", unit: null },
        { kind: "hs", unit: "m" },
        { kind: "wave_period", unit: "s" },
      ];
    case "tides":
      return [{ kind: "tide", unit: tideUnit }];
    case "currents":
      // Read like the sea: where it goes first, in arrows, then how fast.
      return [
        { kind: "current_dir", unit: null },
        { kind: "current", unit: "kn" },
      ];
  }
}

// Nominal cell width (a phone's), the fallback useTimelineScroll uses before
// the table is laid out.
const CELL_W = 38;

// The fill lives on an inner block rather than on the <td>: a collapsed table
// ignores border-radius on its cells. Same geometry as the wind table.
const TD_CLASS = "wind-cell p-0 align-middle cursor-pointer min-w-[38px] lg:min-w-[52px]";

/** Height of a row's cells, the filled one standing out. */
const ROW_HEIGHT: Record<RowKind, string> = {
  wave_dir: "h-[22px]",
  hs: "h-[42px] lg:h-[44px]",
  wave_period: "h-[26px]",
  tide: "h-[42px] lg:h-[44px]",
  current: "h-[42px] lg:h-[44px]",
  current_dir: "h-[22px]",
};

/** The direction row, of the sea or of the current, opens the table body
    under a hairline. */
function rowTopBorder(kind: RowKind): CSSProperties | undefined {
  return kind === "wave_dir" || kind === "current_dir"
    ? { borderTop: "1px solid var(--ow-line)" }
    : undefined;
}

/** Where a cell of the period row stands in its run of equal periods. */
interface PeriodMark {
  /** Prints the number; the other cells of the run carry its line. */
  number: boolean;
  joinsPrev: boolean;
  joinsNext: boolean;
}

/** A run longer than this says its number again: on a phone eight hours are
    on screen, and a line with no number in sight says nothing. */
const PERIOD_REPEAT = 6;

/**
 * The period row, hour by hour: a number where the period changes, then a
 * line over every hour it holds, so « 6 » visibly covers its six hours
 * rather than standing alone among blanks. The number comes back every
 * `PERIOD_REPEAT` hours of a long run.
 */
function periodMarks(values: (number | null)[]): PeriodMark[] {
  const rounded = values.map((v) => (v == null ? null : Math.round(v)));
  let run = 0;
  return rounded.map((v, i) => {
    const joinsPrev = v != null && i > 0 && rounded[i - 1] === v;
    const joinsNext = v != null && rounded[i + 1] === v;
    run = joinsPrev ? run + 1 : 0;
    return { number: run % PERIOD_REPEAT === 0, joinsPrev, joinsNext };
  });
}

interface MarineCellProps {
  row: RowConfig;
  marine: MarineHourly;
  /** The hour this cell reads, handed back to `onSelect`. */
  time: string;
  timeIdx: number | undefined;
  /** The same series one column to the left: the tide's rising/falling
      mark. */
  prevValue: number | null;
  /** Set on the period row only. */
  periodMark?: PeriodMark;
  selected: boolean;
  firstCol: boolean;
  lastCol: boolean;
  /** Takes the hour rather than closing over it, so the parent can pass one
      stable function for the whole table instead of one closure per cell.
      Without that, `memo` below would miss on every render. */
  onSelect: (time: string) => void;
}

/** Rounded at the two ends of a filled row; the picked hour outlined. */
function fillShape(selected: boolean, firstCol: boolean, lastCol: boolean): CSSProperties {
  const r = 7;
  return {
    borderRadius: `${firstCol ? r : 0}px ${lastCol ? r : 0}px ${lastCol ? r : 0}px ${firstCol ? r : 0}px`,
    boxShadow: selected ? "inset 0 0 0 2px var(--ow-fg-0)" : undefined,
  };
}

function MarineCellImpl({
  row,
  marine,
  time,
  timeIdx,
  prevValue,
  periodMark,
  selected,
  firstCol,
  lastCol,
  onSelect,
}: MarineCellProps) {
  // Subscribes the cell to the language, so a switch relabels every cell.
  useLang();
  const select = () => onSelect(time);
  const height = ROW_HEIGHT[row.kind];
  const filled = FILLED.has(row.kind);
  const td = (content: ReactNode, aria?: string) => (
    <td
      role="cell"
      className={TD_CLASS}
      style={rowTopBorder(row.kind)}
      onClick={select}
      aria-label={aria}
    >
      {content}
    </td>
  );

  const value = timeIdx == null ? null : readValue(row.kind, marine, timeIdx);
  if (value == null) {
    // A filled row keeps its band, in grey; a context row just says nothing.
    return td(
      <div
        className={`${height} w-full flex items-center justify-center text-xs ${filled ? "ow-null-cell" : ""}`}
        style={filled ? fillShape(selected, firstCol, lastCol) : { color: "var(--ow-fg-2)" }}
      >
        —
      </div>,
    );
  }

  switch (row.kind) {
    case "wave_dir": {
      // wave_direction is "from" (Open-Meteo convention, mirror of wind):
      // the arrow points where the sea goes. Arrow only, the bearing is in
      // the label.
      const dir = Math.round(value);
      return td(
        <div className={`${height} flex items-center justify-center`} style={{ color: "var(--ow-fg-1)" }}>
          <DirectionArrow deg={value} from size={12} />
        </div>,
        t("explore.marineTable.aria.waveDirection", { dir }),
      );
    }
    case "current_dir": {
      // current_direction is already "to": the arrow points where it goes.
      // Arrow only, like the sea's: the bearing is in the label.
      const dir = Math.round(value);
      return td(
        <div className={`${height} flex items-center justify-center`} style={{ color: "var(--ow-fg-1)" }}>
          <DirectionArrow deg={value} from={false} size={12} />
        </div>,
        t("explore.marineTable.aria.currentDirection", { dir }),
      );
    }
    case "wave_period": {
      // A number where the period changes, and a line over the hours it
      // holds: a row of 7 7 7 7 hides the hour it turns to 9, and a number
      // alone among blanks does not say how long it lasts. The picked hour
      // always shows its number. The label keeps the value for a screen
      // reader either way.
      const shown = Math.round(value);
      const mark = periodMark ?? { number: true, joinsPrev: false, joinsNext: false };
      const line = (on: boolean) => (
        <span className="flex-1 h-px" style={{ background: on ? "var(--ow-fg-3)" : "transparent" }} />
      );
      return td(
        <div
          className={`${height} flex items-center tabular-nums text-[11.5px] font-semibold leading-none`}
          style={{ color: "var(--ow-fg-1)" }}
        >
          {mark.number || selected ? (
            <>
              {line(mark.joinsPrev)}
              <span className="px-[3px]">{shown}</span>
              {line(mark.joinsNext)}
            </>
          ) : (
            line(true)
          )}
        </div>,
        t("explore.marineTable.aria.wavePeriod", { value: String(shown) }),
      );
    }
    case "hs": {
      const display = numFixed(value, 1);
      const dir = timeIdx != null ? marine.wave_direction_deg[timeIdx] : null;
      const aria =
        dir != null
          ? t("explore.marineTable.aria.hsFrom", { value: display, dir: Math.round(dir) })
          : t("explore.marineTable.aria.hs", { value: display });
      return td(
        <div
          className={`${height} w-full flex items-center justify-center tabular-nums text-[15px] font-bold leading-none`}
          style={{
            ...fillShape(selected, firstCol, lastCol),
            background: `var(--ow-wave-${waveLevel(value)})`,
            // The ramp is dark under a metre and light from there.
            color: waveInk(value),
          }}
        >
          {display}
        </div>,
        aria,
      );
    }
    case "current": {
      const display = numFixed(value, 1);
      const level = currentsLevel(value);
      return td(
        <div
          className={`${height} w-full flex items-center justify-center tabular-nums text-[15px] font-bold leading-none`}
          style={{
            ...fillShape(selected, firstCol, lastCol),
            // The softened tints of the wind table, on the current's own
            // bands: one palette, the same strength in both tables.
            background: windSoftVar(level),
            color: windTextVar(level),
          }}
        >
          {display}
        </div>,
        t("explore.marineTable.aria.current", { value: display }),
      );
    }
    case "tide": {
      // Prefer the ZH (chart-datum) series when MARC covers — always ≥ 0,
      // matches what nautical charts display. Fall back to MSL elsewhere.
      const useZh = marine.tide_height_zh_m != null;
      const display = useZh ? numFixed(value, 1) : (value >= 0 ? "+" : "") + numFixed(value, 1);
      let trend = 0;
      if (prevValue != null) {
        const delta = value - prevValue;
        if (delta > 0.01) trend = 1;
        else if (delta < -0.01) trend = -1;
      }
      const tideKey =
        trend > 0
          ? "explore.marineTable.aria.tideRising"
          : trend < 0
            ? "explore.marineTable.aria.tideFalling"
            : "explore.marineTable.aria.tide";
      const level = tidesLevel(Math.abs(value));
      return td(
        <div
          className={`${height} w-full flex flex-col items-center justify-center leading-none gap-[2px]`}
          style={{
            ...fillShape(selected, firstCol, lastCol),
            background: windLevelVar(level),
            color: `var(--ow-cell-text-${level})`,
          }}
        >
          <span className="text-[15px] lg:text-[16px] font-bold tabular-nums leading-none">{display}</span>
          {trend !== 0 && (
            <span className="text-[10px] lg:text-[11px] font-bold leading-none opacity-80" aria-hidden>
              {trend > 0 ? "↑" : "↓"}
            </span>
          )}
        </div>,
        t(tideKey, { value: display, unit: useZh ? "m ZH" : "m" }),
      );
    }
  }
}

/** The number a row reads at one hour, null when the source has none. */
function readValue(kind: RowKind, marine: MarineHourly, i: number): number | null {
  switch (kind) {
    case "hs":
      return marine.wave_height_m[i];
    case "wave_dir":
      return marine.wave_direction_deg[i];
    case "wave_period":
      return marine.wave_period_s[i];
    case "current":
      return marine.current_speed_kn[i];
    case "current_dir":
      return marine.current_direction_to_deg[i];
    case "tide":
      // The series the cell shows: ZH when MARC covers, MSL otherwise.
      return (marine.tide_height_zh_m ?? marine.tide_height_m)[i];
  }
}

/**
 * A 7-day marine timeline is 168 cells per row, and up to three rows, so
 * tapping one hour used to re-render 500 cells to change two. Every prop is a
 * scalar except `row` and `marine`, which the table memoises so the default
 * shallow comparison holds.
 */
const MarineCell = memo(MarineCellImpl);

/** A row's name, with its unit said once, quieter, after it. */
function RowLabel({ row }: { row: RowConfig }) {
  const { t } = useT();
  const filled = FILLED.has(row.kind);
  return (
    <td
      className="sticky left-0 z-10 pl-2 pr-2 text-left whitespace-nowrap leading-none"
      style={{
        background: "var(--ow-bg-1)",
        color: filled ? "var(--ow-fg-0)" : "var(--ow-fg-2)",
        ...rowTopBorder(row.kind),
      }}
      role="rowheader"
    >
      <span className={filled ? "text-[10.5px] lg:text-[12px] font-semibold" : "text-[10px]"}>
        {t(ROW_LABEL[row.kind])}
        {row.unit && (
          <span className="font-medium ml-[3px]" style={{ color: "var(--ow-fg-2)" }}>
            {row.unit}
          </span>
        )}
      </span>
    </td>
  );
}

/**
 * The two rows of a withheld current: one hatched band across the week with
 * « Inconnu » on it, held in view while the hours scroll, and nothing where
 * the arrows would be. Dashes hour by hour read as a hole in the data; this
 * says that we know we do not know.
 */
function UnknownCurrentRow({ row, span }: { row: RowConfig; span: number }) {
  const { t } = useT();
  // The other row stays blank hour by hour: its cells are what keeps the
  // hours of the header at their usual width over the single band.
  if (row.kind !== "current") {
    return (
      <tr>
        <RowLabel row={row} />
        {Array.from({ length: span }, (_, i) => (
          <td key={i} role="cell" className="p-0 min-w-[38px] lg:min-w-[52px]" style={rowTopBorder(row.kind)} />
        ))}
      </tr>
    );
  }
  return (
    <tr>
      <RowLabel row={row} />
      <td role="cell" colSpan={span} className="p-0 align-middle" style={rowTopBorder(row.kind)}>
        <div className={`${ROW_HEIGHT[row.kind]} ow-hatch flex items-center rounded-[7px]`}>
          <span
            className="sticky left-[50%] rounded-[7px] px-3 py-[3px] text-[14.5px] font-bold leading-tight"
            style={{ background: "var(--ow-bg-1)", color: "var(--ow-fg-0)" }}
          >
            {t("currents.unknown")}
          </span>
        </div>
      </td>
    </tr>
  );
}

interface MarineTableProps {
  metric: MarineMetric;
  marine: MarineHourly;
  /** The spot on screen: where the line under the currents leads. */
  point: CurrentsPoint;
  // Wind forecasts power TimelineHeader's weather icons + day grouping; reuse
  // them so the header is consistent across views.
  forecasts: ModelForecast[];
  selectedHour: string | null;
  onSelectHour: (time: string) => void;
}

export function MarineTable({
  metric,
  marine,
  point,
  forecasts,
  selectedHour,
  onSelectHour,
}: MarineTableProps) {
  const { t } = useT();
  const [timezoneMode] = useTimezone();

  const masterTimeline = useMemo(() => {
    // Marine is hourly natively; show every hour to match WindTable's finest
    // resolution (AROME = 1h).
    return marine.time;
  }, [marine.time]);

  const timeIndex = useMemo(() => {
    const m = new Map<string, number>();
    marine.time.forEach((t, i) => m.set(t, i));
    return m;
  }, [marine.time]);

  const nowHour = nowParisHourPrefix();
  const { scrollRef, scrolledEnd } = useTimelineScroll(
    masterTimeline,
    CELL_W,
    nowHour,
  );
  // Memoised so the identity of `row` does not defeat MarineCell's memo.
  const rows = useMemo(() => rowsForMetric(metric, marine), [metric, marine]);

  // The table opens on the current hour, often hours to the right of the
  // last change of period: the number is said there too, or the reader
  // would open on a line and have to scroll back for what it stands for.
  const periodRow = useMemo(() => {
    const marks = periodMarks(
      masterTimeline.map((t) => {
        const idx = timeIndex.get(t);
        return idx == null ? null : marine.wave_period_s[idx];
      }),
    );
    return marks.map((m, i) => (masterTimeline[i].startsWith(nowHour) ? { ...m, number: true } : m));
  }, [masterTimeline, timeIndex, marine, nowHour]);

  // One function for the whole table, not one closure per cell.
  const selectHour = useCallback((t: string) => onSelectHour(t), [onSelectHour]);
  const lastCol = masterTimeline.length - 1;

  return (
    // Flex column down to the scroller, no percentage height: see WindTable.
    <div className="animate-fade-in flex-1 min-h-0 flex flex-col">
      <div className={`scroll-container flex-1 min-h-0 flex flex-col ${scrolledEnd ? "scrolled-end" : ""}`}>
        <div ref={scrollRef} className="relative flex-1 min-h-0 overflow-auto wind-table-scroll">
          {/* The panel floats over the map with no fill of its own: the
              table is what hides it, gaps between the rows included. */}
          <table className="border-collapse" role="table" style={{ background: "var(--ow-bg-1)" }}>
            <thead className="sticky top-0 z-20">
              <TimelineHeader
                times={masterTimeline}
                selectedHour={selectedHour}
                onSelectHour={onSelectHour}
                forecasts={forecasts}
                nowHour={nowHour}
                timezoneMode={timezoneMode}
              />
            </thead>
            <tbody>
              {rows.map((row) => metric === "currents" && marine.current_unknown ? (
                <UnknownCurrentRow key={row.kind} row={row} span={masterTimeline.length} />
              ) : (
                <tr key={row.kind}>
                  <RowLabel row={row} />
                  {masterTimeline.map((t, i) => {
                    const idx = timeIndex.get(t);
                    const prevIdx = i > 0 ? timeIndex.get(masterTimeline[i - 1]) : undefined;
                    const prevValue = prevIdx != null ? readValue(row.kind, marine, prevIdx) : null;
                    return (
                      <MarineCell
                        key={i}
                        row={row}
                        marine={marine}
                        timeIdx={idx}
                        prevValue={prevValue}
                        periodMark={row.kind === "wave_period" ? periodRow[i] : undefined}
                        selected={t === selectedHour}
                        firstCol={i === 0}
                        lastCol={i === lastCol}
                        time={t}
                        onSelect={selectHour}
                      />
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {metric === "currents" && marine.atlas_unreachable && !marine.current_unknown && (
        <PanelNote>{t("explore.marineTable.unreachable.current")}</PanelNote>
      )}
      {metric === "currents" && marine.current_unknown && (
        <CurrentCaveat headline={unknownHeadline(marine.current_unknown)}>
          {t(UNKNOWN_NOTE[marine.current_unknown.reason], { zone: marine.current_unknown.zone })}
        </CurrentCaveat>
      )}
      {metric === "currents" && !marine.current_unknown && marine.tidal_gap && (
        <TidalGapCaveat gap={marine.tidal_gap} size={currentGridSize(marine)} />
      )}
      {metric === "currents" && marine.underestimated && (
        <CurrentCaveat
          headline={t("explore.marineTable.caveat.underestimated", {
            zone: marine.underestimated.zone,
            kt: springKt(marine.underestimated.max_spring_kt),
          })}
        >
          {t("explore.marineTable.underestimated", { zone: marine.underestimated.zone })}
        </CurrentCaveat>
      )}
      {metric === "currents" && <CurrentSourceLine marine={marine} point={point} />}
    </div>
  );
}
