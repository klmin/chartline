// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";

import { chartSettings, DEFAULT_SETTINGS, parseSettings } from "./chart-settings";

afterEach(() => localStorage.clear());

describe("chart-settings", () => {
  it("저장한 설정을 그대로 읽는다", () => {
    const settings = {
      range: "5y" as const,
      compareRange: "3y" as const,
      interval: "1w" as const,
      minutes: 240 as const,
      previousClose: false,
      turnover: true,
      cost: true,
      dividends: true,
      earnings: true,
      toggles: { ...DEFAULT_SETTINGS.toggles, rsi: false, bb: true },
      indicatorParams: { ma: "10,30", bb: "20,2.5" },
      indicatorColors: { ma10: "#123abc" },
      lineToggles: { ...DEFAULT_SETTINGS.lineToggles, buy: true },
      lineParams: { buy: { steps: 4, gap: 1.5 } },
    };
    expect(chartSettings.current().value).toEqual(DEFAULT_SETTINGS);
    chartSettings.update(() => settings);
    expect(JSON.parse(localStorage.getItem("chartline.chart-settings")!)).toEqual(settings);
    expect(chartSettings.current().value).toEqual(settings);
  });

  it("아는 항목 중 형식이 맞는 것만 받고 나머지는 기본값", () => {
    expect(
      parseSettings({
        range: "2y",
        interval: "1h",
        minutes: 7,
        turnover: 1,
        toggles: { rsi: false, ma: "false", old: true },
        indicatorParams: { rsi: "21", ma: [5], bb: "20;drop", gone: "1" },
        indicatorColors: { bb: "#12F4bc", rsi: "red", atr: 3, macd: "#123;x:y" },
        lineToggles: { vp: true, gone: true },
        lineParams: { vp: { lookback: 60, bad: "1", none: null }, gone: { x: 1 }, fib: 3, sr: {} },
      }),
    ).toEqual({
      range: DEFAULT_SETTINGS.range,
      compareRange: DEFAULT_SETTINGS.compareRange,
      interval: "1d",
      minutes: 5,
      previousClose: true,
      turnover: false,
      cost: false,
      dividends: false,
      earnings: false,
      toggles: { ...DEFAULT_SETTINGS.toggles, rsi: false },
      indicatorParams: { rsi: "21" },
      indicatorColors: { bb: "#12F4bc" },
      lineToggles: { ...DEFAULT_SETTINGS.lineToggles, vp: true },
      lineParams: { vp: { lookback: 60 } },
    });
    for (const broken of [null, 1, "x", [], { toggles: null, lineParams: [] }])
      expect(parseSettings(broken)).toEqual(DEFAULT_SETTINGS);
  });

  it("기간을 나누기 전에 저장한 1년은 기본값이었을 수 있어 비교에만 이어 쓴다", () => {
    expect(parseSettings({ range: "1y" })).toMatchObject({ range: "3m", compareRange: "1y" });
    expect(parseSettings({ range: "5y" })).toMatchObject({ range: "5y", compareRange: "5y" });
    // 나눈 뒤에 고른 1년은 그대로 둔다
    const chosen = { range: "1y", compareRange: "3y" };
    expect(parseSettings(chosen)).toMatchObject(chosen);
  });
});
