import { expect, it } from "vitest";

import type { WatchStanding } from "@/lib/api/quotes";

import { lateDays, nextSort, sortByStanding } from "./watch-view";

const of = (rsi: number | null, as_of = "2026-12-31") => ({
  standing: { as_of, rsi, from_ma20: null, from_ma60: null, from_high: null },
});

it("누를 때마다 낮은 것부터, 높은 것부터, 내 순서", () => {
  const low = nextSort(undefined, "rsi");
  const high = nextSort(low, "rsi");
  expect([low?.direction, high?.direction]).toEqual(["ascending", "descending"]);
  expect(nextSort(high, "rsi")).toBeUndefined();
  expect(nextSort(high, "from_high")).toEqual({ key: "from_high", direction: "ascending" });
});

it("모르는 종목은 어느 쪽이든 뒤에 둔다", () => {
  const found = new Map<string, Pick<WatchStanding, "standing">>([
    ["A", of(50)],
    ["B", { standing: null }],
    ["C", of(20)],
    ["D", of(null)],
  ]);
  const items = ["A", "B", "C", "D"].map((code) => ({ code }));
  const codes = (direction: "ascending" | "descending") =>
    sortByStanding(items, { key: "rsi", direction }, found).map(({ code }) => code);
  expect(codes("ascending")).toEqual(["C", "A", "B", "D"]);
  expect(codes("descending")).toEqual(["A", "C", "B", "D"]);
  expect(sortByStanding(items, undefined, found)).toBe(items);
});

it("같은 묶음에서 뒤처진 종목만 날짜를 적는다", () => {
  const items = [
    { code: "005930.KS", ...of(50, "2026-12-30"), failed: false },
    { code: "AAPL", ...of(50, "2026-12-31"), failed: false },
    { code: "MSFT", ...of(50, "2026-12-29"), failed: false },
    { code: "^KS11", ...of(50, "2026-12-30"), failed: false },
    { code: "^GSPC", ...of(50, "2026-12-31"), failed: false },
    { code: "NOPE", standing: null, failed: false },
  ];
  expect([...lateDays(items)]).toEqual([["MSFT", "2026-12-29"]]);
});
