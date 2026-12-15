import { describe, expect, it } from "vitest";

import { DOWN_COLOR, rangeFor, toCandleData, toVolumeData, UP_COLOR } from "./chart-data";

const candles = [
  { t: "2026-12-11", o: 100, h: 110, l: 90, c: 105, v: 1000 },
  { t: "2026-12-14", o: 105, h: 106, l: 95, c: 96, v: null },
  { t: "2026-12-15", o: 96, h: 99, l: 94, c: 96, v: 500 },
];

describe("chart-data", () => {
  it("일봉 날짜를 시간축 값으로 그대로 쓴다", () => {
    expect(toCandleData(candles)[0]).toEqual({
      time: "2026-12-11",
      open: 100,
      high: 110,
      low: 90,
      close: 105,
    });
  });

  it("거래량 null 은 빼고, 색은 캔들 방향(보합은 상승색)", () => {
    expect(toVolumeData(candles)).toEqual([
      { time: "2026-12-11", value: 1000, color: UP_COLOR },
      { time: "2026-12-15", value: 500, color: UP_COLOR },
    ]);
    expect(toVolumeData([{ ...candles[0]!, c: 99 }])[0]?.color).toBe(DOWN_COLOR);
  });

  it("기간은 오늘에서 개월 수만큼 앞, 현지 날짜로", () => {
    expect(rangeFor("1y", new Date(2026, 11, 15))).toEqual({
      from: "2025-12-15",
      to: "2026-12-15",
    });
    expect(rangeFor("3m", new Date(2026, 0, 5))).toEqual({ from: "2025-10-05", to: "2026-01-05" });
  });
});
