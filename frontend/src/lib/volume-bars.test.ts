import { describe, expect, it } from "vitest";

import type { PriceLine } from "./price-lines";
import { barRects, longestShare, type VolumeBar, volumeBars } from "./volume-bars";

const profileLines = (
  [VAH, POC, VAL]: [number, number, number],
  [low, high]: [number, number],
  shares: number[],
): PriceLine[] =>
  Object.entries({ VAH, POC, VAL }).map(([level, price]) => ({
    price,
    kind: "volume_profile",
    touches: null,
    first_touch: null,
    last_touch: null,
    valid_from: "2026-12-14",
    as_of: "2026-12-14",
    close: 100,
    buy: null,
    entry: null,
    loss_rate: null,
    gain_rate: null,
    quantity_per_loss: null,
    swing: null,
    pivot: null,
    profile: {
      level: level as "VAH" | "POC" | "VAL",
      start_date: "2026-06-30",
      value_area_share: 0.7,
      low,
      high,
      shares,
    },
    formula: { name: "volume_profile", version: 1, params: { lookback: 120 } },
  }));
const zones = (bars: VolumeBar[]) => bars.map((b) => b.zone);

describe("volumeBars", () => {
  it("칸의 가격 범위와 길이, 농도를 정한다", () => {
    // 100~110 다섯 칸. 최다 거래 104~106, 70% 구간 102~106
    const lines = profileLines([106, 105, 102], [100, 110], [0.1, 0.3, 0.4, 0.2, 0]);
    expect(volumeBars(lines)).toEqual([
      { low: 100, high: 102, length: 0.25, zone: "rest" },
      { low: 102, high: 104, length: expect.closeTo(0.75), zone: "area" },
      { low: 104, high: 106, length: 1, zone: "poc" },
      { low: 106, high: 108, length: 0.5, zone: "rest" },
      { low: 108, high: 110, length: 0, zone: "rest" },
    ]);
    expect(longestShare(lines[0])).toBe(0.4);
  });

  it("반올림된 선 가격이 칸 경계에서 어긋나도 같은 칸이다", () => {
    const shares = Array.from({ length: 50 }, (_, i) => (i === 20 ? 0.04 : 0.02));
    const [low, high] = [165_200.123457, 318_900.654321];
    const width = (high - low) / 50;
    for (const error of [-1e-6, 0, 1e-6]) {
      const line = (cell: number) => Number((low + cell * width + error).toFixed(6));
      const got = zones(
        volumeBars(profileLines([line(37), line(20.5), line(11)], [low, high], shares)),
      );
      expect([got.indexOf("area"), got.lastIndexOf("area"), got.indexOf("poc")]).toEqual([
        11, 36, 20,
      ]);
    }
  });

  it("같은 길이가 여럿이면 선이 가리키는 칸만 최다 거래다", () => {
    const lines = profileLines([104, 103, 100], [100, 106], [1 / 3, 1 / 3, 1 / 3]);
    expect(zones(volumeBars(lines))).toEqual(["area", "poc", "rest"]);
  });

  it("매물대가 없으면 막대도 없다", () => {
    expect(volumeBars([])).toEqual([]);
    const [line] = profileLines([1, 1, 1], [0, 2], [1]);
    expect(volumeBars([{ ...line!, kind: "support", profile: null }])).toEqual([]);
    expect(longestShare(undefined)).toBeNull();
  });
});

describe("barRects", () => {
  const area = { right: 800, bottom: 400, maxWidth: 200 };
  const bar = (low: number, high: number, length = 0.5, zone: VolumeBar["zone"] = "rest") => ({
    low,
    high,
    length,
    zone,
  });
  const toY = (price: number) => 500 - price;

  it("오른쪽 끝에 붙고 높이는 가격축을 따른다", () => {
    expect(barRects([bar(200, 210)], toY, area)).toEqual([
      { x: 700, y: 290, width: 100, height: 10, zone: "rest" },
    ]);
  });

  it("거래량 자리에서 자르고 그 아래는 그리지 않는다", () => {
    expect(barRects([bar(95, 105)], toY, area)).toMatchObject([{ y: 395, height: 5 }]);
    expect(barRects([bar(90, 100), bar(99.8, 100)], toY, area)).toEqual([]);
  });

  it("거래가 없는 칸과 좌표를 모르는 칸은 그리지 않는다", () => {
    expect(barRects([bar(200, 210, 0)], toY, area)).toEqual([]);
    expect(barRects([bar(200, 210)], () => null, area)).toEqual([]);
  });

  it.each([0.37, 0.62, 0.93, 1, 1.24, 3.3])(
    "칸 높이가 %f픽셀이어도 겹치거나 빈 줄이 없고 최다 거래 칸이 남는다",
    (height) => {
      for (let poc = 0; poc < 50; poc++) {
        const bars = Array.from({ length: 50 }, (_, i) =>
          bar(200 + i * height, 200 + (i + 1) * height, 1, i === poc ? "poc" : "rest"),
        );
        const rects = barRects(bars, toY, area).sort((a, b) => a.y - b.y);
        rects.slice(1).forEach((r, i) => expect(r.y).toBe(rects[i]!.y + rects[i]!.height));
        expect(rects.filter((r) => r.zone === "poc").map((r) => r.width)).toEqual([200]);
      }
    },
  );

  it("같은 줄이면 긴 칸이 남는다", () => {
    const cells = [bar(200, 200.2, 0.3), bar(200.2, 200.4, 0.9), bar(200.4, 200.45, 0.5)];
    expect(barRects(cells, toY, area).map((r) => r.width)).toEqual([180]);
  });
});
