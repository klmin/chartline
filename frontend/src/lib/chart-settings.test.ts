// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";

import { chartSettings, DEFAULT_SETTINGS, parseSettings } from "./chart-settings";

afterEach(() => localStorage.clear());

describe("chart-settings", () => {
  it("저장한 설정을 그대로 읽는다", () => {
    const settings = {
      range: "5y" as const,
      interval: "1w" as const,
      log: true,
      turnover: true,
      cost: true,
      dividends: true,
      earnings: true,
      toggles: { ...DEFAULT_SETTINGS.toggles, rsi: false, bb: true },
      indicatorParams: { ma: "10,30", bb: "20,2.5" },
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
        log: "yes",
        turnover: 1,
        toggles: { rsi: false, ma: "false", old: true },
        indicatorParams: { rsi: "21", ma: [5], bb: "20;drop", gone: "1" },
        lineToggles: { vp: true, gone: true },
        lineParams: { vp: { lookback: 60, bad: "1", none: null }, gone: { x: 1 }, fib: 3, sr: {} },
      }),
    ).toEqual({
      range: DEFAULT_SETTINGS.range,
      interval: "1d",
      log: false,
      turnover: false,
      cost: false,
      dividends: false,
      earnings: false,
      toggles: { ...DEFAULT_SETTINGS.toggles, rsi: false },
      indicatorParams: { rsi: "21" },
      lineToggles: { ...DEFAULT_SETTINGS.lineToggles, vp: true },
      lineParams: { vp: { lookback: 60 } },
    });
    for (const broken of [null, 1, "x", [], { toggles: null, lineParams: [] }])
      expect(parseSettings(broken)).toEqual(DEFAULT_SETTINGS);
  });
});
