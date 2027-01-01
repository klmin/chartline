import { expect, it } from "vitest";

import { nextSort, sortByStanding } from "./watch-view";

it("누를 때마다 낮은 것부터, 높은 것부터, 내 순서", () => {
  const low = nextSort(undefined, "rsi");
  const high = nextSort(low, "rsi");
  expect([low?.direction, high?.direction]).toEqual(["ascending", "descending"]);
  expect(nextSort(high, "rsi")).toBeUndefined();
  expect(nextSort(high, "from_high")).toEqual({ key: "from_high", direction: "ascending" });
});

it("모르는 종목은 어느 쪽이든 뒤에 둔다", () => {
  const of = (rsi: number | null) => ({
    as_of: "2026-12-31",
    rsi,
    from_ma20: null,
    from_ma60: null,
    from_high: null,
  });
  const found = new Map([
    ["A", of(50)],
    ["B", null],
    ["C", of(20)],
    ["D", of(null)],
  ] as const);
  const items = ["A", "B", "C", "D"].map((code) => ({ code }));
  const codes = (direction: "ascending" | "descending") =>
    sortByStanding(items, { key: "rsi", direction }, found).map(({ code }) => code);
  expect(codes("ascending")).toEqual(["C", "A", "B", "D"]);
  expect(codes("descending")).toEqual(["A", "C", "B", "D"]);
  expect(sortByStanding(items, undefined, found)).toBe(items);
});
