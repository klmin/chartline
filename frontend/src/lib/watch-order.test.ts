import { describe, expect, it } from "vitest";

import { sortByChange, watchOrder } from "./watch-order";

const RATES: Record<string, number | null> = { A: 0.01, B: null, C: -0.02, D: 0.03, E: 0.01 };
const items = ["A", "B", "C", "D", "E", "F"].map((code) => ({ code }));
const quoteOf = (code: string) =>
  code in RATES ? { price: 1, change: null, change_rate: RATES[code]!, at: "" } : undefined;
const sorted = (order: "mine" | "up" | "down") =>
  sortByChange(items, order, quoteOf)
    .map(({ code }) => code)
    .join("");

describe("sortByChange", () => {
  it("등락률로 줄 세우고, 모르는 종목은 뒤에, 같으면 내 순서로 둔다", () => {
    expect(sorted("mine")).toBe("ABCDEF");
    expect(sorted("up")).toBe("DAECBF");
    expect(sorted("down")).toBe("CAEDBF");
  });
});

describe("watchOrder", () => {
  it("모르는 값이 저장돼 있으면 내 순서다", () => {
    expect(watchOrder.current().value).toBe("mine");
  });
});
