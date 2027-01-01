import { describe, expect, it } from "vitest";

import { CHART_COLORS } from "./chart-colors";
import { basisText, DEFAULT_TOGGLES, indicatorQuery, overlays, toLineData } from "./indicators";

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

  it("당일 평균가는 서버가 늘 주므로 쿼리로 묻지 않는다", () => {
    const on = { ...DEFAULT_TOGGLES, ma: false, rsi: false, macd: false, vwap: true };
    expect(indicatorQuery(on)).toEqual({});
    expect(basisText(on)).toBe("");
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

  it("빈 자리의 앞 점을 투명하게 둬 앞뒤가 이어지지 않는다", () => {
    const candles = ["11", "14", "15", "16"].map((day) => ({
      ...{ o: 1, h: 1, l: 1, c: 1, v: 1 },
      t: `2026-12-${day}`,
    }));
    expect(toLineData(candles, [1, 2, null, 3])).toEqual([
      { time: "2026-12-11", value: 1 },
      { time: "2026-12-14", value: 2, color: "transparent" },
      { time: "2026-12-15" },
      { time: "2026-12-16", value: 3 },
    ]);
  });
});

it("거래량 이평만 거래량 축에 그린다", () => {
  const lines = ["a", "b", "c", "d", "e", "f"];
  const colors = { ...CHART_COLORS.light, lines, band: "band", volumeAverage: "volume" };
  const indicators = { ma: { "5": [1], "20": [2] }, ema: { "12": [3] }, volume_ma: { "20": [4] } };
  const none = { bb: null, rsi: null, macd: null, stoch: null, atr: null, ichimoku: null };
  expect(overlays({ candles: [], indicators: { ...indicators, ...none } }, colors)).toEqual([
    { label: "MA5", color: "a", values: [1] },
    { label: "MA20", color: "b", values: [2] },
    { label: "EMA12", color: "e", values: [3] },
    { label: "거래량 MA20", color: "volume", values: [4], scale: "volume" },
  ]);
});

it("기본 이동평균 4개와 지수이평 2개는 색이 겹치지 않는다", () => {
  const ma = { "5": [1], "20": [1], "60": [1], "120": [1] };
  const none = {
    bb: null,
    volume_ma: {},
    rsi: null,
    macd: null,
    stoch: null,
    atr: null,
    ichimoku: null,
  };
  const indicators = { ma, ema: { "12": [1], "26": [1] }, ...none };
  const lines = overlays({ candles: [], indicators }, CHART_COLORS.light);
  expect(new Set(lines.map((line) => line.color)).size).toBe(6);
});

it("일목균형표의 후행스팬은 displacement 봉 뒤의 종가이고, 마지막 봉들에는 없다", () => {
  const candles = [10, 11, 12, 13].map((c, i) => ({
    ...{ o: c, h: c, l: c, c, v: 1 },
    t: `2026-12-0${i + 1}`,
  }));
  const ichimoku = {
    periods: [2, 3, 4] as [number, number, number],
    displacement: 2,
    ...{ conversion: [1], base: [2], span_a: [3], span_b: [4], ahead_a: [5], ahead_b: [6] },
  };
  const none = {
    ma: {},
    ema: {},
    volume_ma: {},
    bb: null,
    rsi: null,
    macd: null,
    stoch: null,
    atr: null,
  };
  const lines = overlays({ candles, indicators: { ...none, ichimoku } }, CHART_COLORS.light);
  expect(lines.map(({ label, values }) => [label, values])).toEqual([
    ["전환선 2", [1]],
    ["기준선 3", [2]],
    ["선행스팬 1", [3]],
    ["선행스팬 2", [4]],
    ["후행스팬", [12, 13, null, null]],
  ]);
});
