// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { rich, useT } from "../i18n";
import { NOTE_LINK_CLASS } from "./noteLink";
import { PanelNote } from "./PanelNote";

/**
 * Who the forecast comes from, as the last line of the spot's panel. The
 * Open-Meteo licence asks for a link next to its data, not one page away.
 */
export function ForecastCredit() {
  const { t } = useT();
  return (
    <PanelNote>
      {rich(t("common.forecast.credit"), {
        om: (c) => (
          <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className={NOTE_LINK_CLASS}>
            {c}
          </a>
        ),
      })}
    </PanelNote>
  );
}
