// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { CurrentReport } from "../report/report";
import { API_BASE } from "./config";

const REPORTS_URL = `${API_BASE}/api/v1/currents/reports`;

/** Longer than the server gives its own storage, so that the answer we hear
    is the server's and not our impatience. */
const TIMEOUT_MS = 25_000;

/**
 * - `sent`: kept by the server, whether by this send or an earlier one;
 * - `taken`: another report has that number, draw a new one;
 * - `refused`: no use sending it again as it is;
 * - `later`: the server answered, and could not take it now;
 * - `unreachable`: nobody answered.
 */
export type SendOutcome = "sent" | "taken" | "refused" | "later" | "unreachable";

export async function sendCurrentReport(report: CurrentReport): Promise<SendOutcome> {
  let resp: Response;
  try {
    resp = await fetch(REPORTS_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(report),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return "unreachable";
  }
  if (resp.ok) return "sent";
  if (resp.status === 409) return "taken";
  // A 400, 413 or 422 is about the report. Everything else is about the
  // server or the moment: a route not deployed yet (404, 405), a limit, an
  // outage, a portal in between.
  return resp.status === 400 || resp.status === 413 || resp.status === 422 ? "refused" : "later";
}
