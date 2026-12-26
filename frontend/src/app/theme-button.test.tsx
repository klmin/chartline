// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { THEME_SCRIPT, themeChoice } from "@/lib/theme";

import { ThemeButton } from "./theme-button";

const KEY = "chartline.theme";
const applied = () => document.documentElement.dataset.theme;
/** 운영체제 설정. 돌려준 함수로 바꾼다 */
function stubSystem(dark: boolean) {
  const query = Object.assign(new EventTarget(), { matches: dark });
  vi.stubGlobal("matchMedia", () => query);
  return (next: boolean) => {
    query.matches = next;
    act(() => void query.dispatchEvent(new Event("change")));
  };
}
const label = () => screen.getByRole("button").textContent;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});

describe("ThemeButton", () => {
  it("고르기 전에는 운영체제 설정을 따르고 아무것도 저장하지 않는다", () => {
    const setSystem = stubSystem(true);
    render(<ThemeButton />);
    expect(label()).toContain("밝게");
    setSystem(false);
    expect(label()).toContain("어둡게");
    expect([applied(), localStorage.getItem(KEY)]).toEqual([undefined, null]);
  });

  it("고른 화면을 적용하고 기억한다. 운영체제 설정이 바뀌어도 그대로다", () => {
    const setSystem = stubSystem(false);
    render(<ThemeButton />);
    fireEvent.click(screen.getByRole("button"));
    expect([applied(), localStorage.getItem(KEY)]).toEqual(["dark", '"dark"']);
    setSystem(true);
    fireEvent.click(screen.getByRole("button"));
    expect([applied(), label()]).toEqual(["light", "☾ 어둡게"]);
  });

  it("다른 탭에서 바꾸거나 지운 것을 따라간다", () => {
    stubSystem(false);
    render(<ThemeButton />);
    const change = (value: string | null) => {
      if (value) localStorage.setItem(KEY, value);
      else localStorage.removeItem(KEY);
      act(() => void window.dispatchEvent(new StorageEvent("storage", { key: KEY })));
    };
    change('"dark"');
    expect(applied()).toBe("dark");
    change(null);
    expect(applied()).toBeUndefined();
  });

  it("다른 탭에서 운영체제와 같은 화면을 골라도 고른 것으로 기억한다", () => {
    const setSystem = stubSystem(true);
    render(<ThemeButton />);
    localStorage.setItem(KEY, '"dark"');
    act(() => void window.dispatchEvent(new StorageEvent("storage", { key: KEY })));
    setSystem(false);
    expect([applied(), label()]).toEqual(["dark", "☀ 밝게"]);
  });
});

describe("THEME_SCRIPT", () => {
  const run = () => new Function(THEME_SCRIPT)();

  it("저장된 선택을 React 보다 먼저 적용한다", () => {
    themeChoice.update(() => "dark");
    run();
    expect(applied()).toBe("dark");
  });

  it.each([null, '"blue"', "{깨짐", "null"])("%s 이면 운영체제 설정에 맡긴다", (value) => {
    if (value) localStorage.setItem(KEY, value);
    run();
    expect(applied()).toBeUndefined();
    expect(themeChoice.current().value).toBeNull();
  });
});
