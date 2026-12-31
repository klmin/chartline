import { expect, it } from "vitest";

import { newsSymbol, type Widget, widgetUrl } from "./trading-view";

function parts(widget: Widget) {
  const url = new URL(widgetUrl(widget, "dark"));
  return {
    path: url.pathname,
    query: Object.fromEntries(url.searchParams),
    settings: JSON.parse(decodeURIComponent(url.hash.slice(1))) as Record<string, unknown>,
  };
}

it("무엇을 볼지를 TradingView 가 읽는 자리에 적는다", () => {
  const chart = parts({ kind: "chart", symbol: "FRED:VIXCLS" });
  expect(chart.path).toBe("/embed-widget/mini-symbol-overview/");
  expect(chart.settings).toMatchObject({ symbol: "FRED:VIXCLS", colorTheme: "dark" });

  // 뉴스는 주소의 물음표 뒤만 본다. # 뒤에만 적으면 모든 뉴스가 나온다
  expect(parts({ kind: "news", market: "forex" }).query).toEqual({ market: "forex" });
  expect(parts({ kind: "news", symbol: "BRK.B" }).query).toEqual({ symbol: "BRK.B" });
});

it("보는 화면의 전체 주소를 보내지 않는다", () => {
  expect(parts({ kind: "news", market: "stock" }).settings["page-uri"]).toBe("chart.klmin.dev");
});

it("미국 종목에만 뉴스가 있다", () => {
  expect(["NVDA", "BRK-B", "005930.KS", "BTC-USD", "^GSPC"].map(newsSymbol)).toEqual([
    "NVDA",
    "BRK.B",
    undefined,
    undefined,
    undefined,
  ]);
});
