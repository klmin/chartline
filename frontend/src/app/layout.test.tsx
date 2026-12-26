import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { THEME_SCRIPT } from "@/lib/theme";

import RootLayout from "./layout";

it("고른 화면을 적용하는 스크립트를 본문보다 먼저 넣는다", () => {
  const html = renderToStaticMarkup(<RootLayout>본문</RootLayout>);
  expect(html).toContain(`<head><script>${THEME_SCRIPT}</script></head>`);
});
