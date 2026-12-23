import { describe, expect, it } from "vitest";

import { basisText, DEFAULT_TOGGLES, indicatorQuery, toLineData } from "./indicators";

describe("indicators", () => {
  it("켠 지표만 쿼리로", () => {
    expect(indicatorQuery(DEFAULT_TOGGLES)).toEqual({
      ma: "5,20,60,120",
      rsi: "14",
      macd: "12,26,9",
    });
    expect(indicatorQuery({ ...DEFAULT_TOGGLES, ma: false, rsi: false, macd: false })).toEqual({});
  });

  it("계산 근거 문장", () => {
    expect(basisText({ ...DEFAULT_TOGGLES, rsi: false, macd: false, bb: true })).toBe(
      "SMA 5·20·60·120 · BB 20, ±2σ(모표준편차)",
    );
  });

  it("스토캐스틱은 기본으로 꺼져 있고 켜면 쿼리와 근거에 들어간다", () => {
    expect(DEFAULT_TOGGLES.stoch).toBe(false);
    const on = { ...DEFAULT_TOGGLES, ma: false, rsi: false, macd: false, stoch: true };
    expect(indicatorQuery(on)).toEqual({ stoch: "14,3,3" });
    expect(basisText(on)).toBe("스토캐스틱 %K 14(평활 3)·%D 3");
  });

  it("null 은 빈 자리로, 길이는 캔들과 같게", () => {
    const candles = [
      { t: "2026-12-11", o: 1, h: 1, l: 1, c: 1, v: 1 },
      { t: "2026-12-14", o: 1, h: 1, l: 1, c: 1, v: 1 },
    ];
    expect(toLineData(candles, [null, 2.5])).toEqual([
      { time: "2026-12-11" },
      { time: "2026-12-14", value: 2.5 },
    ]);
  });
});
