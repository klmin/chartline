import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { STOCKS } from "@/lib/stocks";

import StocksPage from "./page";

it("로봇이 따라갈 수 있게 모든 종목의 링크를 파일에 적는다", () => {
  const html = renderToStaticMarkup(<StocksPage />);
  const links = [...html.matchAll(/href="([^"]+)"/g)].map(([, href]) => href);
  expect(links).toEqual(STOCKS.map(({ slug }) => `/stocks/${slug}`));
});
