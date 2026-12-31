import { SITE_URL } from "./site";
import { countryOf } from "./symbol-name";
import type { Theme } from "./theme";

/** 뉴스를 고르는 단위. TradingView 가 정한 이름이다 */
export type NewsMarket = "stock" | "index" | "forex" | "crypto";

export type Widget =
  | { kind: "chart"; symbol: string }
  | { kind: "news"; market: NewsMarket }
  | { kind: "news"; symbol: string };

/** 공식 스크립트가 만드는 것과 같은 iframe 주소(ADR 0048). 무엇을 볼지는 물음표 뒤에, 모양은 # 뒤에 적는다 */
export function widgetUrl(widget: Widget, theme: Theme): string {
  const chart = widget.kind === "chart";
  const name = chart ? "mini-symbol-overview" : "timeline";
  const feed: Record<string, string> =
    "market" in widget ? { market: widget.market } : { symbol: widget.symbol };
  const url = new URL(`https://www.tradingview-widget.com/embed-widget/${name}/`);
  // 뉴스는 한국어로 부르면 비어 있다
  url.search = new URLSearchParams(chart ? { locale: "kr" } : feed).toString();
  const site = new URL(SITE_URL).host;
  const settings = {
    ...feed,
    ...(chart
      ? { dateRange: "12M" }
      : { feedMode: "market" in widget ? "market" : "symbol", displayMode: "regular" }),
    colorTheme: theme,
    isTransparent: true,
    width: "100%",
    height: "100%",
    utm_source: site,
    utm_medium: "widget",
    utm_campaign: name,
    "page-uri": site,
  };
  url.hash = encodeURIComponent(JSON.stringify(settings));
  return url.href;
}

/** 뉴스가 있는 종목의 심볼. 미국 종목만 있다: BRK-B 는 BRK.B */
export const newsSymbol = (code: string): string | undefined =>
  countryOf(code) === "US" ? code.replace("-", ".") : undefined;
