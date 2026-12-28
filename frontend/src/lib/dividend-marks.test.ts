import { expect, it } from "vitest";

import { barDividends } from "./dividend-marks";

const bars = (...days: string[]) => days.map((t) => ({ t, o: 1, h: 1, l: 1, c: 1, v: 1 }));

it("배당락일을 그날이 든 봉에 모은다. 봉이 없는 뒤의 날은 뺀다", () => {
  const dividends = [
    { t: "2026-01-30", amount: 1 }, // 월봉의 마지막 거래일
    { t: "2026-02-02", amount: 2 },
    { t: "2026-02-20", amount: 3 },
    { t: "2026-03-20", amount: 4 },
  ];
  expect([...barDividends(bars("2026-01-30", "2026-02-27", "2026-03-19"), dividends)]).toEqual([
    ["2026-01-30", 1],
    ["2026-02-27", 5],
  ]);
  expect(barDividends([], dividends).size).toBe(0);
});
