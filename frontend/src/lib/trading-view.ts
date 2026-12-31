import { SITE_URL } from "./site";
import type { Theme } from "./theme";

const NAME = "mini-symbol-overview";

/** 최근 1년 차트. 공식 스크립트가 만드는 것과 같은 iframe 주소다(ADR 0048). 모양은 # 뒤에 적는다 */
export function chartUrl(symbol: string, theme: Theme): string {
  const url = new URL(`https://www.tradingview-widget.com/embed-widget/${NAME}/?locale=kr`);
  const site = new URL(SITE_URL).host;
  const settings = {
    symbol,
    dateRange: "12M",
    colorTheme: theme,
    isTransparent: true,
    width: "100%",
    height: "100%",
    utm_source: site,
    utm_medium: "widget",
    utm_campaign: NAME,
    "page-uri": site,
  };
  url.hash = encodeURIComponent(JSON.stringify(settings));
  return url.href;
}
