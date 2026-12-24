// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { ReactNode } from "react";
import type { MarineHourly } from "../types";
import { weakestLevel } from "../domain/currentConfidence";
import { CURRENT_SOURCE_NAME, currentSourceId, SHOM_REACH_M } from "../domain/currentSource";
import { resolutionAt } from "../currents/describe";
import { currentsHref, openExplorerOnCurrents, type CurrentsPoint } from "../config/currentsLinks";
import { t, useLang } from "../i18n";
import { ChevronIcon } from "../plan/compare/icons";
import { ConfidenceGauge } from "./ConfidenceGauge";

function Block({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span className="min-w-0">
      <span className="block text-[11px] leading-[1.3]" style={{ color: "var(--ow-fg-1)" }}>
        {label}
      </span>
      {children}
    </span>
  );
}

/**
 * The line under the currents table: the source and its resolution, how far it
 * can be trusted (the weaker of its speed and its hours), and the way to the
 * page about this very point. One link, 44 px high, touched anywhere.
 */
export function CurrentSourceLine({ marine, point }: { marine: MarineHourly; point: CurrentsPoint }) {
  useLang();
  const unknown = marine.current_unknown;
  // Withheld, the series no longer names its source: the withholding does.
  // Where no source describes the water at all, that is what the line says.
  const id = unknown ? (unknown.source ? currentSourceId(unknown.source) : null) : currentSourceId(marine.current_source);
  const name = id ? CURRENT_SOURCE_NAME[id] : unknown && !unknown.source ? t("currents.source.none") : null;
  const level = unknown ? null : weakestLevel(marine.confidence);
  // Said in words where nothing was compared, as on the card of the currents.
  const notYet = !unknown && !level && !!name;
  const resolution = id ? resolutionAt(unknown ? unknown.source : marine.current_source) : null;
  // Room for a figure only: the SHOM's points say « < 500 m ».
  const shown = id === "shom" ? `< ${SHOM_REACH_M}\u00a0m` : resolution;
  const spoken = [
    name && `${t("currents.source.label")} ${name}`,
    resolution && `${t("currents.resolution.label")} ${resolution}`,
    level && `${t("currents.confidence.label")} ${t(`currents.level.${level}`)}`,
    notYet && `${t("currents.confidence.label")} ${t("currents.sheet.notYet")}`,
    t("currents.detail"),
  ]
    .filter(Boolean)
    .join(". ");
  return (
    <a
      href={currentsHref(point)}
      onClick={openExplorerOnCurrents}
      aria-label={spoken}
      className="shrink-0 flex items-center gap-3.5 min-h-[44px] border-t px-3 pt-[5px] pb-1.5 no-underline leading-tight"
      style={{ background: "var(--ow-bg-1)", borderColor: "var(--ow-line-2)", color: "var(--ow-fg-0)" }}
    >
      {name && (
        <Block label={t("currents.source.label")}>
          <span className="block text-[13px] whitespace-nowrap">
            <b className="font-semibold">{name}</b>
            {shown && ` ${shown}`}
          </span>
        </Block>
      )}
      {level && (
        <Block label={t("currents.confidence.label")}>
          <span className="flex items-center gap-[6px] text-[13px] whitespace-nowrap">
            <ConfidenceGauge level={level} />
            {t(`currents.level.${level}`)}
          </span>
        </Block>
      )}
      {notYet && (
        <Block label={t("currents.confidence.label")}>
          <span className="block text-[13px] whitespace-nowrap">{t("currents.sheet.notYet")}</span>
        </Block>
      )}
      <span
        className="ml-auto inline-flex items-center gap-1 text-[13px] font-semibold whitespace-nowrap"
        style={{ color: "var(--ow-accent)" }}
      >
        {t("currents.detail")}
        <ChevronIcon direction="right" size={11} />
      </span>
    </a>
  );
}
