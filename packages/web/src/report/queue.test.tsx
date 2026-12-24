// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SendOutcome } from "../api/currentReports";
import { LOCAL_STORAGE_KEYS } from "../storage/keys";
import { flushReportQueue, queueReport } from "./queue";
import type { CurrentReport } from "./report";

const KEY = LOCAL_STORAGE_KEYS.reportQueue;
const DAY = 24 * 3_600_000;
const report = (number: string) => ({ v: 1, number, answers: { current: "weaker" } }) as unknown as CurrentReport;
const waiting = (): string[] =>
  (JSON.parse(localStorage.getItem(KEY) ?? "[]") as { report: { number: string } }[]).map((q) => q.report.number);
/** Answers in order, then "sent". */
const answering = (...outcomes: SendOutcome[]) =>
  vi.fn<(report: CurrentReport) => Promise<SendOutcome>>(async () => outcomes.shift() ?? "sent");

beforeEach(() => localStorage.clear());

describe("reports waiting for a network", () => {
  it("leave once, in order, and the key goes with the last", async () => {
    queueReport(report("AAA-AAA"));
    queueReport(report("BBB-BBB"));
    const send = answering();
    await Promise.all([flushReportQueue(send), flushReportQueue(send)]);
    expect(send.mock.calls.map(([r]) => r.number)).toEqual(["AAA-AAA", "BBB-BBB"]);
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it("the same report kept twice waits once", () => {
    queueReport(report("AAA-AAA"));
    queueReport(report("AAA-AAA"));
    expect(waiting()).toEqual(["AAA-AAA"]);
  });

  it("stay while nobody answers, however often", async () => {
    queueReport(report("AAA-AAA"));
    queueReport(report("BBB-BBB"));
    for (let i = 0; i < 40; i++) {
      const send = answering("unreachable");
      await flushReportQueue(send);
      expect(send).toHaveBeenCalledTimes(1);
    }
    expect(waiting()).toEqual(["AAA-AAA", "BBB-BBB"]);
  });

  it("one refused for good does not hold back the next", async () => {
    queueReport(report("AAA-AAA"));
    queueReport(report("BBB-BBB"));
    await flushReportQueue(answering("refused", "sent"));
    expect(waiting()).toEqual([]);
  });

  it("one the server keeps failing on is dropped in the end", async () => {
    queueReport(report("AAA-AAA"));
    for (let i = 0; i < 14; i++) await flushReportQueue(answering("later"));
    expect(waiting()).toEqual(["AAA-AAA"]);
    await flushReportQueue(answering("later"));
    expect(waiting()).toEqual([]);
  });

  it("draw another number when theirs is taken", async () => {
    queueReport(report("AAA-AAA"));
    const send = answering("taken", "sent");
    await flushReportQueue(send);
    expect(send.mock.calls[1][0].number).not.toBe("AAA-AAA");
    expect(send.mock.calls[1][0].answers).toEqual({ current: "weaker" });
    expect(waiting()).toEqual([]);
  });

  it("are dropped after four weeks, unsent", async () => {
    queueReport(report("AAA-AAA"), Date.now() - 29 * DAY);
    const send = answering();
    await flushReportQueue(send);
    expect(send).not.toHaveBeenCalled();
    expect(waiting()).toEqual([]);
  });

  it("never pile up without end", () => {
    for (let i = 10; i < 40; i++) queueReport(report(`AAA-A${i}`));
    expect(waiting()).toHaveLength(20);
    expect(waiting().at(-1)).toBe("AAA-A39");
  });

  it("one added while the others leave is not lost", async () => {
    queueReport(report("AAA-AAA"));
    await flushReportQueue(async () => {
      queueReport(report("BBB-BBB"));
      return "sent";
    });
    expect(waiting()).toEqual(["BBB-BBB"]);
  });

  it("a storage written by something else is an empty queue", async () => {
    localStorage.setItem(KEY, '[{"report":null},3]');
    const send = answering();
    await flushReportQueue(send);
    expect(send).not.toHaveBeenCalled();
  });
});
