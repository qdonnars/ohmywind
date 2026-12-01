// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { fmtMinutes } from "../format";
import { t } from "../../i18n";

/** A gap of time between two choices of a comparison: « 9 mn » under the
    hour, as the legs say it, « 12h52 » past it. Unsigned: the words around
    it say which way. */
export function deltaTime(minutes: number): string {
  return minutes < 60 ? t("panel.legs.durationMinutes", { minutes }) : fmtMinutes(minutes);
}
