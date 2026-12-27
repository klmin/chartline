import { describe, expect, it } from "vitest";

import { turnoverUnit } from "./day-info";

describe("turnoverUnit", () => {
  it.each([
    ["005930.KS", "stock", "원"],
    ["247540.KQ", "stock", "원"],
    ["AAPL", "stock", "달러"],
    ["BRK-B", "stock", "달러"],
    ["SPY", "etf", "달러"],
    ["7203.T", "stock", null], // 통화를 모른다
    ["^GSPC", "index", null],
    ["GC=F", "future", null],
  ] as const)("%s", (code, kind, unit) => {
    expect(turnoverUnit({ code, kind, name: "", market: "" })).toBe(unit);
  });
});
