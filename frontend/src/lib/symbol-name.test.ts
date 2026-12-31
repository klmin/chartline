import { describe, expect, it } from "vitest";

import { countryOf, tickerText } from "./symbol-name";

describe("symbol-name", () => {
  it.each([
    ["005930.KS", "KR", "005930"],
    ["035720.KQ", "KR", "035720"],
    ["AAPL", "US", "AAPL"],
    ["BRK-B", "US", "BRK-B"],
    ["AAM-WTA", "US", "AAM-WTA"],
    ["7203.T", "JP", "7203.T"],
    ["0700.HK", "HK", "0700.HK"],
    ["AZN.L", undefined, "AZN.L"],
    ["BTC-USD", undefined, "BTC"],
    ["BTC-KRW", undefined, "BTC-KRW"],
    ["^GSPC", undefined, undefined],
    ["CL=F", undefined, undefined],
    ["DX-Y.NYB", undefined, undefined],
    ["000001.SS", undefined, undefined],
    ["600519.SS", undefined, "600519.SS"],
    ["US10Y-US2Y", undefined, undefined],
  ])("%s", (code, country, ticker) => {
    expect(countryOf(code)).toBe(country);
    expect(tickerText(code)).toBe(ticker);
  });
});
