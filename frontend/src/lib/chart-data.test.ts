import { describe, expect, it } from "vitest";

import { missingText, rangeFor, toCandleData, toVolumeData } from "./chart-data";

const COLORS = { up: "#aa0000", down: "#0000aa" };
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
    expect(toVolumeData(candles, COLORS)).toEqual([
      { time: "2026-12-11", value: 1000, color: COLORS.up },
      { time: "2026-12-15", value: 500, color: COLORS.up },
    ]);
    expect(toVolumeData([{ ...candles[0]!, c: 99 }], COLORS)[0]?.color).toBe(COLORS.down);
  });

  it("기간은 오늘에서 개월 수만큼 앞, 현지 날짜로", () => {
    expect(rangeFor("1y", new Date(2026, 11, 15))).toEqual({
      from: "2025-12-15",
      to: "2026-12-15",
    });
    expect(rangeFor("3m", new Date(2026, 0, 5))).toEqual({ from: "2025-10-05", to: "2026-01-05" });
  });

  it("빠진 날은 최근 5일까지 적고 나머지는 센다", () => {
    expect(missingText(["2026-12-22"])).toContain("보낸 날이 있습니다: 2026-12-22. 차트와");
    const days = [1, 2, 3, 4, 7, 8].map((d) => `2026-12-0${d}`);
    expect(missingText(days.slice(1))).not.toContain("외");
    expect(missingText(days)).toContain(
      ": 2026-12-02, 2026-12-03, 2026-12-04, 2026-12-07, 2026-12-08 외 1일.",
    );
  });
});
