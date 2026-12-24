// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useState } from "react";
import { AlertChip, AlertIcon } from "../../components/AlertChip";
import { ChevronIcon } from "../compare/icons";
import { useT, type Key } from "../../i18n";
import { ALERT_KINDS, type Alert, type AlertKind } from "./alerts";

const KIND_KEYS: Record<AlertKind, Key> = {
  wind: "panel.results.alertKind.wind",
  sea: "panel.results.alertKind.sea",
  current: "panel.results.alertKind.current",
  night: "panel.results.alertKind.night",
  other: "panel.results.alertKind.other",
};

/**
 * The alerts of a computed passage, folded into one line that says how
 * many and about what (« 2 alertes · vent, mer »), unfolded on a tap.
 * Three of them open took a third of the panel before the first leg.
 * One that says the plan does not hold stays open above that line.
 */
export function Warnings({ alerts: all }: { alerts: Alert[] }) {
  const { t, tn } = useT();
  const [open, setOpen] = useState(false);
  const urgent = all.filter((a) => a.urgent);
  const alerts = all.filter((a) => !a.urgent);
  if (all.length === 0) return null;
  const kinds = ALERT_KINDS.filter((k) => alerts.some((a) => a.kind === k));
  return (
    <div style={{ borderBottom: "1px solid var(--ow-line)" }}>
      {urgent.length > 0 && (
        <div className="px-4 py-2.5 flex flex-col items-start gap-1.5">
          {urgent.map((a, i) => <AlertChip key={i}>{a.message}</AlertChip>)}
        </div>
      )}
      {alerts.length > 0 && <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="w-full flex items-center gap-2 px-4 py-2 text-left"
      >
        <span className="shrink-0 flex" style={{ color: "var(--ow-warn-ink)" }}>
          <AlertIcon size={12} />
        </span>
        <span className="min-w-0 truncate text-[11px]" style={{ color: "var(--ow-fg-1)" }}>
          <span className="font-semibold">{tn("panel.compare.row.alerts", alerts.length)}</span>
          <span style={{ color: "var(--ow-fg-3)" }}> · </span>
          <span>{kinds.map((k) => t(KIND_KEYS[k])).join(", ")}</span>
        </span>
        <span className="ml-auto flex" style={{ color: "var(--ow-fg-3)" }}>
          <ChevronIcon direction={open ? "down" : "right"} size={10} />
        </span>
      </button>}
      {open && (
        <div className="px-4 pb-2.5 flex flex-col items-start gap-1.5">
          {alerts.map((a, i) => <AlertChip key={i}>{a.message}</AlertChip>)}
        </div>
      )}
    </div>
  );
}
