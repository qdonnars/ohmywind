// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { sendCurrentReport, type SendOutcome } from "../api/currentReports";
import { LOCAL_STORAGE_KEYS } from "../storage/keys";
import { drawReportNumber, type CurrentReport } from "./report";

/**
 * Reports made without a network, kept on the device until one comes back.
 *
 * Sent at the next opening of the app, or when the browser says it is online
 * again. A report leaves the queue once the server has it, once the server
 * refuses it for good, or when it is too old to be of use. Two tabs may send
 * the same one: its number makes the second a repeat, not a duplicate.
 */

const KEY = LOCAL_STORAGE_KEYS.reportQueue;

/** About 1.5 kB each. Past it the oldest goes: a queue this long means the
    app has not been online for weeks. */
const MAX_QUEUED = 20;
/** Under the 31 days after which the server refuses an observation. */
const MAX_AGE_MS = 28 * 24 * 3_600_000;
/** Times the server was reached and could not take it. */
const MAX_TRIES = 15;

interface Queued {
  report: CurrentReport;
  queuedAt: number;
  tries: number;
}

function isQueued(v: unknown): v is Queued {
  if (typeof v !== "object" || v === null) return false;
  const q = v as Partial<Queued>;
  return (
    typeof q.queuedAt === "number" &&
    typeof q.tries === "number" &&
    typeof q.report === "object" &&
    q.report !== null &&
    typeof q.report.number === "string"
  );
}

function read(): Queued[] {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter(isQueued) : [];
  } catch {
    return [];
  }
}

/** Whether it could be written. */
function write(queue: Queued[]): boolean {
  try {
    if (queue.length === 0) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, JSON.stringify(queue));
    return true;
  } catch {
    return false;
  }
}

/** Keep a report for later. False when the device would not: say so then. */
export function queueReport(report: CurrentReport, now = Date.now()): boolean {
  const others = read().filter((q) => q.report.number !== report.number);
  return write([...others, { report, queuedAt: now, tries: 0 }].slice(-MAX_QUEUED));
}

/** Read again before each change: another tab, or the page, may have written. */
function update(number: string, change: (q: Queued) => Queued | null): void {
  write(read().flatMap((q) => {
    if (q.report.number !== number) return [q];
    const next = change(q);
    return next ? [next] : [];
  }));
}

let flushing: Promise<void> | null = null;

/** Send what waits. One pass at a time; never rejects. */
export function flushReportQueue(
  send: (report: CurrentReport) => Promise<SendOutcome> = sendCurrentReport,
  now = Date.now(),
): Promise<void> {
  flushing ??= (async () => {
    for (const { report, queuedAt } of read()) {
      const { number } = report;
      if (now - queuedAt > MAX_AGE_MS) {
        update(number, () => null);
        continue;
      }
      let outcome = await send(report);
      if (outcome === "taken") {
        const renamed = { ...report, number: drawReportNumber() };
        update(number, (q) => ({ ...q, report: renamed }));
        outcome = await send(renamed);
        settle(renamed.number, outcome);
      } else {
        settle(number, outcome);
      }
      // Nobody there, or not now: the next ones would meet the same answer.
      if (outcome === "unreachable" || outcome === "later") return;
    }
  })()
    .catch(() => undefined)
    .finally(() => {
      flushing = null;
    });
  return flushing;
}

function settle(number: string, outcome: SendOutcome): void {
  if (outcome === "sent" || outcome === "refused") update(number, () => null);
  else if (outcome === "later") {
    update(number, (q) => (q.tries + 1 >= MAX_TRIES ? null : { ...q, tries: q.tries + 1 }));
  }
}

/** Called once, at launch. */
export function startReportQueue(): void {
  const flush = () => {
    if (navigator.onLine && read().length > 0) void flushReportQueue();
  };
  window.addEventListener("online", flush);
  // A phone keeps the app in memory: opening it again is often a return, not
  // a launch.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") flush();
  });
  flush();
}
