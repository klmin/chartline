import { expect, it } from "vitest";

import { minuteChart } from "./minutes";

it("봉의 시각은 시차를 떼어 거래소의 시계로 둔다", () => {
  const bar = { t: "2026-12-31T09:30:00-05:00", o: 1, h: 2, l: 1, c: 2, v: null };
  const indicators = { ma: { "5": [null] } } as never;
  const symbol = { code: "AAPL", name: "Apple", market: "NASDAQ", kind: "stock" } as const;
  expect(
    minuteChart(symbol, { source: "yfinance", minutes: 120, bars: [bar], indicators }),
  ).toMatchObject({
    symbol,
    interval: "120m",
    candles: [{ ...bar, t: "2026-12-31T09:30" }],
    indicators,
  });
  const old = { source: "yfinance", minutes: 5, bars: [bar] } as never;
  expect(minuteChart(symbol, old).indicators.ma).toEqual({});
});
