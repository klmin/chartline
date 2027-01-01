import { expect, it } from "vitest";

import type { Chart } from "@/lib/api/chart";

import { type QuoteItem, withQuote } from "./live-chart";

const bar = (t: string, c: number) => ({ t, o: 100, h: 110, l: 90, c, v: 1 });
const chart = { candles: [bar("2026-12-30", 100), bar("2026-12-31", 105)] } as Chart;
const item = (day: string | null, price: number, code = "NVDA"): QuoteItem => ({
  code,
  unit: "price",
  day,
  quote: day ? { price, change: null, change_rate: null, at: `${day}T05:00:00Z` } : null,
});

it("같은 날의 봉은 종가를 현재가에 맞추고, 고가와 저가를 넘으면 함께 넓힌다", () => {
  const { current, candles } = withQuote(chart, item("2026-12-31", 120));
  expect(current).toBe(120);
  expect(candles).toEqual([chart.candles[0], { ...bar("2026-12-31", 120), h: 120 }]);
  expect(chart.candles[1]!.c).toBe(105); // 받은 값은 그대로 둔다
});

it("그날의 봉이 없으면 지어내지 않고 현재가만 준다", () => {
  expect(withQuote(chart, item("2027-01-01", 120))).toEqual({ ...chart, current: 120 });
});

it("선물은 날짜가 같아도 다음 거래일의 값일 수 있어 봉을 두고 현재가만 준다", () => {
  expect(withQuote(chart, item("2026-12-31", 120, "CL=F"))).toEqual({ ...chart, current: 120 });
});

it("같은 날인데 크게 벌어지면 한쪽만 분할이 반영된 것이라 쓰지 않는다", () => {
  expect(withQuote(chart, item("2026-12-31", 1050))).toBe(chart);
});

it("봉보다 오래된 시세이거나 받지 못했으면 그대로 둔다", () => {
  for (const old of [item("2026-12-30", 120), item(null, 0), undefined])
    expect(withQuote(chart, old)).toBe(chart);
});
