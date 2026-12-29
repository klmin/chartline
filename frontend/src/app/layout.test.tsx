import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import { THEME_SCRIPT } from "@/lib/theme";

import RootLayout from "./layout";

vi.mock("./top-bar", () => ({ TopBar: () => null }));
vi.mock("./price-alerts", () => ({ PriceAlerts: () => null }));

it("고른 화면을 적용하는 스크립트를 본문보다 먼저 넣는다", () => {
  const html = renderToStaticMarkup(<RootLayout>본문</RootLayout>);
  expect(html).toContain(`<head><script>${THEME_SCRIPT}</script></head>`);
});
