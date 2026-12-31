// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { SymbolNews } from "./symbol-news";

beforeEach(() => {
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: false }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("펼치기 전에는 외부를 부르지 않는다", () => {
  const { container } = render(<SymbolNews code="NVDA" />);
  expect(container.querySelector("iframe")).toBeNull();

  const details = container.querySelector("details")!;
  details.open = true;
  fireEvent(details, new Event("toggle"));
  const frame = screen.getByTitle<HTMLIFrameElement>("NVDA 뉴스");
  expect(new URL(frame.src).searchParams.get("symbol")).toBe("NVDA");
  expect(frame.getAttribute("sandbox")).not.toContain("allow-top-navigation");
  expect(screen.getByRole("link", { name: /by TradingView/ })).toBeTruthy();
});

it("뉴스가 없는 국내 종목에는 칸을 두지 않는다", () => {
  const { container } = render(<SymbolNews code="005930.KS" />);
  expect(container.innerHTML).toBe("");
});
