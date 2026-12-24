// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useT } from "../i18n";
import { CompassIcon } from "./CompassIcon";

/** The way from the explorer to the planner, over the map at all times. The
    menu leads there too, but nobody opens a menu to find out what an app
    does. `mapQuery` hands the camera over, as the menu's links do. */
export function PlanButton({ mapQuery }: { mapQuery: string }) {
  const { t } = useT();
  return (
    <a
      href={`/plan${mapQuery}`}
      title={t("common.nav.plan.desc")}
      className="ow-plan-button h-12 rounded-full flex items-center gap-2 pl-4 pr-[18px] text-[15px] font-semibold shadow-lg transition-transform hover:scale-105 active:scale-95"
    >
      <CompassIcon className="w-[18px] h-[18px]" />
      {t("common.nav.plan.title")}
    </a>
  );
}
