// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useId, useState, type ReactNode } from "react";

import { DirectionArrow } from "../components/DirectionArrow";
import { useTheme } from "../design/useTheme";
import { CURRENT_PARTS, type CurrentHours, type Flow } from "../domain/currentHours";
import { CURRENT_SOURCE_NAME, type CurrentSourceId } from "../domain/currentSource";
import { utcMsToParisIso } from "../domain/datetime";
import { speedInk, speedRgb } from "../domain/tidalRaster";
import { useTimezone, type TimezoneMode } from "../hooks/useTimezone";
import { t, useLang } from "../i18n";
import { getLocale } from "../i18n/store";
import { ChevronIcon } from "../plan/compare/icons";
import { numFixed } from "../plan/format";
import { formatHour, zoneName } from "../utils/format";

/** Where the text explains the three parts (a heading of the French and of the
    English text, each with its own anchor). */
const CALCULATION_ANCHOR = { fr: "les-trois-parts-du-courant", other: "the-three-parts-of-the-current" };

/** « 0,6 », « 0,37 », « 1 »: no zero that says nothing. */
function inFigures(weight: number): string {
  const hundredths = Math.round(weight * 100);
  return numFixed(hundredths / 100, hundredths % 100 === 0 ? 0 : hundredths % 10 === 0 ? 1 : 2);
}

interface Column {
  at: number;
  hour: string;
  /** The weekday, on the first hour of a day. */
  day: string | null;
}

function columnsOf(times: readonly number[], mode: TimezoneMode): Column[] {
  const timeZone = mode === "boat" ? "Europe/Paris" : mode === "utc" ? "UTC" : undefined;
  const weekday = new Intl.DateTimeFormat(getLocale(), { weekday: "short", timeZone });
  return times.map((at) => {
    const hour = formatHour(utcMsToParisIso(at), mode);
    return { at, hour, day: hour === "0" ? weekday.format(at) : null };
  });
}

/** One line of the table, coloured as the map is. Under the first decimal
    there is no direction to show. */
function FlowRow({ name, under, flow, columns }: { name: string; under: ReactNode; flow: Flow; columns: Column[] }) {
  const { resolvedTheme } = useTheme();
  return (
    <tr>
      <th scope="row">
        {name}
        <small>{under}</small>
      </th>
      {columns.map(({ at }, i) => {
        const [kt, to] = [flow.speedKn[i], flow.toDeg[i]];
        if (kt == null || to == null) return <td key={at}>—</td>;
        const rgb = speedRgb(kt, resolvedTheme);
        const speed = numFixed(kt, 1);
        const still = Math.round(kt * 10) === 0;
        return (
          <td key={at} style={{ background: `rgb(${rgb.join(" ")})`, color: speedInk(rgb) }}>
            {!still && <DirectionArrow deg={to} from={false} size={12} />}
            <span aria-hidden="true">{speed}</span>
            <span className="sr-only">
              {still ? t("currents.hours.still") : t("currents.hours.cell", { speed, dir: Math.round(to) })}
            </span>
          </td>
        );
      })}
    </tr>
  );
}

/** The current of the coming hours, and, unfolded, what it is made of. */
export function HourlyCurrent({ hours, source }: { hours: CurrentHours; source: CurrentSourceId }) {
  const lang = useLang();
  const [mode] = useTimezone();
  const [open, setOpen] = useState(false);
  const id = useId();
  const columns = columnsOf(hours.times, mode);
  const zone = hours.times.length > 0 ? zoneName(hours.times[0], mode, getLocale()) : null;
  const { detail } = hours;
  const from = { tide: source, general: detail?.mix.generalSource ?? "smoc", waves: "smoc" } as const;
  return (
    <div className="cur-box cur-hours">
      {/* Scrolls sideways: focusable, so that the arrows scroll it too. */}
      <div className="cur-hours-scroll" role="region" aria-label={t("currents.hours.label")} tabIndex={0}>
        <table>
          <thead>
            <tr>
              <td>
                <small>{zone}</small>
              </td>
              {columns.map(({ at, hour, day }, i) => (
                <th key={at} scope="col">
                  {i === 0 ? (
                    t("explore.timeline.now")
                  ) : (
                    <>
                      {day && <small>{day} </small>}
                      {hour}
                    </>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="is-total">
            <FlowRow name={t("currents.hours.total")} under={t("explore.windTable.unit")} flow={hours.total} columns={columns} />
          </tbody>
          {detail && (
            <tbody id={id} hidden={!open}>
              {CURRENT_PARTS.map((part) => (
                <FlowRow
                  key={part}
                  name={t(`currents.calc.${part}`)}
                  under={`${CURRENT_SOURCE_NAME[from[part]]} ×\u00a0${inFigures(detail.mix[part])}`}
                  flow={detail.parts[part]}
                  columns={columns}
                />
              ))}
            </tbody>
          )}
        </table>
      </div>
      {hours.tideOnly && (
        <div className="cur-calc is-note">
          <p>{t("currents.hours.tideOnly")}</p>
        </div>
      )}
      {detail && (
        <>
          <button type="button" className="cur-hours-fold" aria-expanded={open} aria-controls={id} onClick={() => setOpen((v) => !v)}>
            <span>{t(open ? "currents.hours.hide" : "currents.hours.show")}</span>
            <ChevronIcon direction={open ? "down" : "right"} size={13} />
          </button>
          {open && (
            <div className="cur-calc">
              <p>{t(detail.mix.general || detail.mix.waves ? "currents.calc.sum" : "currents.calc.enclosed")}</p>
              <a href={`#${lang === "fr" ? CALCULATION_ANCHOR.fr : CALCULATION_ANCHOR.other}`}>{t("currents.calc.more")}</a>
            </div>
          )}
        </>
      )}
    </div>
  );
}
