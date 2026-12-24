// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  currentSettings,
  DEFAULT_SETTINGS,
  parseSettings,
  subscribeSettings,
  updateSettings,
} from "./chart-settings";

const KEY = "chartline.chart-settings";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("chart-settings", () => {
  it("저장한 설정을 그대로 읽는다", () => {
    const settings = {
      toggles: { ...DEFAULT_SETTINGS.toggles, rsi: false, bb: true },
      lineToggles: { ...DEFAULT_SETTINGS.lineToggles, buy: true },
      lineParams: { buy: { steps: 4, gap: 1.5 } },
    };
    expect(currentSettings()).toEqual(DEFAULT_SETTINGS);
    expect(localStorage.getItem(KEY)).toBeNull(); // 읽기만 해서는 저장하지 않는다
    updateSettings(() => settings);
    expect(JSON.parse(localStorage.getItem(KEY)!)).toEqual(settings);
    expect(currentSettings()).toEqual(settings);
    expect(currentSettings()).toBe(currentSettings());
  });

  it("다른 탭에서 바꾼 것을 남기고 바뀐 것만 고친다", () => {
    const notify = vi.fn();
    const unsubscribe = subscribeSettings(notify);
    expect(currentSettings().lineToggles.vp).toBe(false);
    localStorage.setItem(KEY, JSON.stringify({ lineToggles: { vp: true } })); // 다른 탭
    window.dispatchEvent(new StorageEvent("storage", { key: KEY }));
    expect(notify).toHaveBeenCalledTimes(1);

    updateSettings((s) => ({ ...s, toggles: { ...s.toggles, bb: true } }));
    expect(notify).toHaveBeenCalledTimes(2);
    expect([currentSettings().lineToggles.vp, currentSettings().toggles.bb]).toEqual([true, true]);

    unsubscribe();
    updateSettings(() => DEFAULT_SETTINGS);
    window.dispatchEvent(new StorageEvent("storage", { key: KEY }));
    expect(notify).toHaveBeenCalledTimes(2);
  });

  it("아는 항목 중 형식이 맞는 것만 받고 나머지는 기본값", () => {
    expect(
      parseSettings({
        toggles: { rsi: false, ma: "false", old: true },
        lineToggles: { vp: true, gone: true },
        lineParams: { vp: { lookback: 60, bad: "1", none: null }, gone: { x: 1 }, fib: 3, sr: {} },
      }),
    ).toEqual({
      toggles: { ...DEFAULT_SETTINGS.toggles, rsi: false },
      lineToggles: { ...DEFAULT_SETTINGS.lineToggles, vp: true },
      lineParams: { vp: { lookback: 60 } },
    });
    for (const broken of [null, 1, "x", [], { toggles: null, lineParams: [] }])
      expect(parseSettings(broken)).toEqual(DEFAULT_SETTINGS);
  });

  it("값이 깨졌으면 기본값", () => {
    localStorage.setItem(KEY, "{깨짐");
    expect(currentSettings()).toEqual(DEFAULT_SETTINGS);
  });

  it("저장소가 막혀도 이 탭에서는 바꾼 대로 쓴다", () => {
    const blocked = () => {
      throw new DOMException("막힘", "SecurityError");
    };
    vi.stubGlobal("localStorage", { getItem: blocked, setItem: blocked });
    expect(currentSettings()).toEqual(DEFAULT_SETTINGS);
    updateSettings((s) => ({ ...s, lineToggles: { ...s.lineToggles, vp: true } }));
    expect(currentSettings().lineToggles.vp).toBe(true);

    // 다시 저장할 수 있게 되면 저장소를 따른다
    vi.unstubAllGlobals();
    updateSettings((s) => s);
    expect(JSON.parse(localStorage.getItem(KEY)!).lineToggles.vp).toBe(true);
    localStorage.clear();
    expect(currentSettings()).toEqual(DEFAULT_SETTINGS);
  });
});
