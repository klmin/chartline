import { describe, expect, it } from "vitest";

import { countryOf, iconText, tickerText } from "./symbol-name";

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

  it.each([
    ["NVDA", "엔비디아", "NVDA"],
    ["GOOGL", "알파벳", "GOOG"],
    ["BRK-B", "버크셔 해서웨이", "BRK"],
    ["F", "포드", "F"],
    ["BTC-KRW", "비트코인", "BTC"],
    ["005930.KS", "삼성전자", "삼"],
    ["000660.KS", "SK하이닉스", "SK"],
    ["035420.KS", "NAVER", "N"],
    ["AZN.L", "astrazeneca", "A"],
  ])("그림의 글자 %s", (code, name, text) => {
    expect(iconText(code, name)).toBe(text);
  });
});
