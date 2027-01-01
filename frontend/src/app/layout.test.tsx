import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import { THEME_SCRIPT } from "@/lib/theme";

import RootLayout from "./layout";

vi.mock("./top-bar", () => ({ TopBar: () => null }));
vi.mock("./price-alerts", () => ({ PriceAlerts: () => null }));
vi.mock("./visit-signal", () => ({ VisitSignal: () => null }));

it("고른 화면을 적용하는 스크립트를 본문보다 먼저 넣고, 차트 라이브러리의 출처를 적는다", () => {
  const html = renderToStaticMarkup(<RootLayout>본문</RootLayout>);
  // 차트 안의 로고를 껐으므로 라이선스가 요구하는 문구와 링크는 여기 있어야 한다
  expect(html).toMatch(/TradingView Lightweight Charts™ Copyright \(c\) 2025 TradingView, Inc\./);
  expect(html).toContain('href="https://www.tradingview.com/"');
  expect(html).toContain(`<head><script>${THEME_SCRIPT}</script></head>`);
});
