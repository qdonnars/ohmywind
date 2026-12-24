// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { ReactNode } from "react";
import { rich, useT } from "../i18n";
import { formatForecastWhen } from "../offline/freshness";
import { NOTE_LINK_CLASS } from "./noteLink";
import { PanelNote } from "./PanelNote";

/**
 * Who the forecast comes from, as the last line of the spot's panel. The
 * Open-Meteo licence asks for a link next to its data, not one page away.
 * And when it was fetched, always readable: at sea a number is worth its age.
 * `null` when the date is already said above the table (`ForecastStamp`).
 */
export function ForecastCredit({ fetchedAt }: { fetchedAt: number | null }) {
  const { t } = useT();
  const om = (c: ReactNode) => (
    <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className={NOTE_LINK_CLASS}>
      {c}
    </a>
  );
  return (
    <PanelNote>
      {fetchedAt === null ? (
        rich(t("common.forecast.credit"), { om })
      ) : (
        <span className="text-[11px] tabular-nums" style={{ color: "var(--ow-fg-1)" }}>
          {t("common.forecast.from", { when: formatForecastWhen(fetchedAt) })} · {om("Open-Meteo.com")}
        </span>
      )}
    </PanelNote>
  );
}
