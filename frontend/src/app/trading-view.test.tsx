// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { TradingView } from "./trading-view";

const chart = <TradingView symbol="FRED:VIXCLS" title="VIX" href="https://www.tradingview.com/" />;

beforeEach(() => {
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: true }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("TradingView 에 사이트 주소까지만 알리고, 우리 화면을 옮기지 못하게 한다", () => {
  render(chart);
  const frame = screen.getByTitle<HTMLIFrameElement>("VIX");
  const settings = JSON.parse(decodeURIComponent(new URL(frame.src).hash.slice(1))) as object;
  expect(settings).toMatchObject({
    symbol: "FRED:VIXCLS",
    colorTheme: "dark",
    "page-uri": "chart.klmin.dev",
  });
  expect(frame.getAttribute("referrerpolicy")).toBe("strict-origin-when-cross-origin");
  expect(frame.getAttribute("loading")).toBe("lazy");
  expect(frame.getAttribute("sandbox")).not.toContain("top-navigation");
  expect(screen.getByRole("link", { name: "VIX by TradingView" })).toBeTruthy();
});

it("미리 만든 HTML 에는 틀을 넣지 않는다. 어두운 화면에서 두 번 부르게 된다", () => {
  expect(renderToString(chart)).not.toContain("<iframe");
});
