// F-01: formatting helpers. Run: npm test
import { afterEach, describe, expect, it, vi } from "vitest";
import { formatDate, parseUtc, STATUS_LABEL, timeAgo } from "./format";

describe("parseUtc", () => {
  it("treats a time without a zone as UTC (SQLite drops the Z)", () => {
    expect(parseUtc("2026-12-07T09:00:00").toISOString()).toBe("2026-12-07T09:00:00.000Z");
  });
  it("keeps an explicit zone", () => {
    expect(parseUtc("2026-12-07T09:00:00+05:30").toISOString()).toBe("2026-12-07T03:30:00.000Z");
    expect(parseUtc("2026-12-07T09:00:00Z").toISOString()).toBe("2026-12-07T09:00:00.000Z");
  });
});

describe("timeAgo", () => {
  afterEach(() => vi.useRealTimers());
  it("speaks in minutes, hours and days", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-07T12:00:00Z"));
    expect(timeAgo("2026-12-07T11:59:50")).toBe("just now");
    expect(timeAgo("2026-12-07T11:45:00")).toBe("15 min ago");
    expect(timeAgo("2026-12-07T09:00:00")).toBe("3 h ago");
    expect(timeAgo("2026-12-04T12:00:00")).toBe("3 d ago");
  });
});

describe("formatDate", () => {
  it("shows a plain date as that same day, in any timezone", () => {
    // a date-only value must not shift to the previous day west of UTC
    expect(formatDate("2026-12-01")).toContain("2026");
    expect(formatDate("2026-12-01")).toMatch(/\b1\b/);
  });
  it("shows a dash for nothing", () => {
    expect(formatDate(null)).toBe("—");
  });
});

describe("STATUS_LABEL", () => {
  it("has a plain-language label for every status the backend can send", () => {
    for (const s of ["planning", "in_progress", "waiting_approval", "waiting_response", "waiting_input", "paused",
      "failed", "completed", "upcoming"]) {
      expect(STATUS_LABEL[s], s).toBeTruthy();
    }
  });
});
