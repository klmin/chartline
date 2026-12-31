import { describe, expect, it } from "vitest";

import { visibleExtremes } from "./visible-extremes";

const candle = (h: number, l: number, c = l) => ({ t: "2026-12-14", o: l, h, l, c, v: 1 });
const CANDLES = [candle(500, 90), candle(200, 100), candle(180, 80), candle(200, 120, 150)];
const texts = (from: number, to: number, candles = CANDLES) =>
  visibleExtremes(candles, { from, to }, 0).map(({ index, text }) => [index, text]);

describe("visibleExtremes", () => {
  it("보이는 봉에서만 고르고, 현재가가 얼마나 아래와 위인지 적는다", () => {
    expect(texts(0, 3)).toEqual([
      [0, "최고 500 (현재 -70.0%)"],
      [2, "최저 80 (현재 +87.5%)"],
    ]);
  });

  it("같은 값이면 최근 봉을 고른다", () => {
    expect(texts(1, 3)[0]).toEqual([3, "최고 200 (현재 -25.0%)"]);
  });

  it("지난 구간을 보고 있어도 마지막 봉의 종가와 견준다", () => {
    expect(texts(0.6, 1.4)).toEqual([
      [1, "최고 200 (현재 -25.0%)"],
      [1, "최저 100 (현재 +50.0%)"],
    ]);
  });

  it("현재가를 따로 주면 그것과 견준다", () => {
    expect(visibleExtremes(CANDLES, { from: 1, to: 1 }, 0, 100)[0]?.text).toBe(
      "최고 200 (현재 -50.0%)",
    );
  });

  it("봉이 없는 자리만 보이면 적지 않는다", () => {
    expect(texts(10, 20)).toEqual([]);
    expect(texts(-20, -10)).toEqual([]);
    expect(texts(0, 3, [])).toEqual([]);
  });

  it("0 이하의 가격에는 비율을 적지 않는다", () => {
    expect(texts(0, 1, [candle(20, -37), candle(30, 10, 15)])).toEqual([
      [1, "최고 30 (현재 -50.0%)"],
      [0, "최저 -37"],
    ]);
  });
});
