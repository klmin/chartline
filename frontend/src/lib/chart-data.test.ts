import { describe, expect, it } from "vitest";

import {
  barsSince,
  followLast,
  missingText,
  previousClose,
  rangeFor,
  toCandleData,
  toVolumeData,
} from "./chart-data";

const COLORS = { up: "#aa0000", down: "#0000aa" };
const candles = [
  { t: "2026-12-11", o: 100, h: 110, l: 90, c: 105, v: 1000 },
  { t: "2026-12-14", o: 105, h: 106, l: 95, c: 96, v: null },
  { t: "2026-12-15", o: 96, h: 99, l: 94, c: 96, v: 500 },
];

describe("chart-data", () => {
  it("전일 종가는 분봉의 마지막 거래일보다 앞선 일봉에서 찾는다", () => {
    const symbol = { code: "KO", name: "KO", market: "", kind: "stock" } as const;
    const daily = { symbol, candles, missing: [], dividends: [] };
    expect(previousClose(daily, "2026-12-15T09:05")).toBe(96); // 그날의 일봉이 있다
    const early = { ...daily, candles: candles.slice(0, 1) };
    expect(previousClose(early, "2026-12-14T09:05")).toBeUndefined(); // 아직 없어 배당락일인지 모른다
    const index = { ...early, symbol: { ...symbol, kind: "index" as const } };
    expect(previousClose(index, "2026-12-14T09:05")).toBe(105);
    expect(previousClose(daily, "2026-12-11T09:05")).toBeUndefined();
    // 전일의 값이 오지 않았다
    expect(
      previousClose({ ...index, missing: ["2026-12-14"] }, "2026-12-15T09:05"),
    ).toBeUndefined();
    // 배당락일에는 일봉에서 뺀 배당을 되돌린다
    const dividends = [
      { t: "2026-12-11", amount: 1 },
      { t: "2026-12-15", amount: 4 },
    ];
    expect(previousClose({ ...daily, dividends }, "2026-12-15T09:05")).toBe(100);
    const london = { ...daily, symbol: { ...symbol, code: "BP.L" } };
    expect(previousClose(london, "2026-12-15T09:05")).toBe(96);
    expect(previousClose({ ...london, dividends }, "2026-12-15T09:05")).toBeUndefined();
  });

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

  it("거래대금을 주면 거래량 대신 그 값으로", () => {
    expect(
      toVolumeData(candles, COLORS, [null, 7, 0]).map(({ time, value }) => [time, value]),
    ).toEqual([
      ["2026-12-14", 7],
      ["2026-12-15", 0],
    ]);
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

describe("보이는 봉의 구간", () => {
  const candles = ["2026-12-10", "2026-12-11", "2026-12-14"].map((t) => ({
    ...{ o: 1, h: 1, l: 1, c: 1, v: 1 },
    t,
  }));

  it("그날이 없으면 다음 봉부터, 그 뒤로 봉이 없으면 전체", () => {
    expect(barsSince(candles, "2026-12-12")).toEqual({ from: 2, to: 2 });
    expect(barsSince(candles, "2027-01-01")).toEqual({ from: 0, to: 2 });
    expect(barsSince(candles, "2026-12-12", 25)).toEqual({ from: 2, to: 27 });
  });

  it("마지막 봉이 보일 때만 새 봉만큼 옮긴다", () => {
    const [before, after] = [
      { bars: 100, ahead: 0 },
      { bars: 102, ahead: 0 },
    ];
    expect(followLast({ from: 90, to: 99 }, before, after)).toEqual({ from: 92, to: 101 });
    expect(followLast({ from: 90, to: 97 }, before, after)).toEqual({ from: 90, to: 97 });
  });

  it("뒤쪽 자리가 바뀌면 오른쪽만 늘렸다가 되돌린다", () => {
    const [off, on] = [
      { bars: 100, ahead: 0 },
      { bars: 100, ahead: 25 },
    ];
    expect(followLast({ from: 90, to: 99 }, off, on)).toEqual({ from: 90, to: 124 });
    expect(followLast({ from: 90, to: 124 }, on, off)).toEqual({ from: 90, to: 99 });
    expect(followLast({ from: 50, to: 60 }, off, on)).toEqual({ from: 50, to: 60 });
    // 구름 끝까지 보고 있을 때 새 봉이 나오면 함께 옮긴다
    const next = { bars: 101, ahead: 25 };
    expect(followLast({ from: 90, to: 124 }, on, next)).toEqual({ from: 91, to: 125 });
  });
});
