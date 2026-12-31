import type { Ranking, SymbolProfile } from "@/lib/api/ranking";
import { countryOf, tickerText } from "@/lib/symbol-name";

// "94.8억", "1,612억". 네 자리가 넘으면 소수를 뗀다
const COMPACT = new Intl.NumberFormat("ko-KR", {
  notation: "compact",
  maximumFractionDigits: 1,
  maximumSignificantDigits: 4,
  roundingPriority: "lessPrecision",
  useGrouping: "always",
});
const UNITS = { KRW: "원", USD: "달러" } as const;

/** "4.9조달러", "591.9조원" */
export const amountText = (value: number, currency: Ranking["currency"]) =>
  COMPACT.format(value) + UNITS[currency];

/** "6,169만주" */
export const sharesText = (value: number) => `${COMPACT.format(value)}주`;

/** 순위를 매긴 값 */
export const valueText = ({ by, currency }: Ranking, value: number) =>
  by === "volume" ? sharesText(value) : amountText(value, currency);

/** "3위", "100위 밖". 순위를 받지 못했으면 undefined */
export function rankText({
  market_cap_rank,
  outside,
}: Pick<SymbolProfile, "market_cap_rank" | "outside">): string | undefined {
  if (market_cap_rank !== null) return `${market_cap_rank}위`;
  return outside === null ? undefined : `${outside}위 밖`;
}

/** 공시와 뉴스를 볼 수 있는 바깥 화면. 국내와 미국이 아니면 비운다 */
export function outsideLinks(code: string): { label: string; href: string }[] {
  const ticker = encodeURIComponent(tickerText(code) ?? code);
  switch (countryOf(code)) {
    case "KR":
      return [
        {
          label: "DART 공시",
          href: `https://dart.fss.or.kr/dsab001/main.do?autoSearch=true&textCrpNm=${ticker}`,
        },
        {
          label: "네이버 금융",
          href: `https://finance.naver.com/item/main.naver?code=${ticker}`,
        },
        {
          label: "네이버 뉴스",
          href: `https://finance.naver.com/item/news.naver?code=${ticker}`,
        },
      ];
    case "US":
      return [
        { label: "야후 뉴스", href: `https://finance.yahoo.com/quote/${ticker}/news/` },
        {
          label: "SEC 공시(영어)",
          href: `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${ticker}&owner=include&count=40`,
        },
      ];
    default:
      return [];
  }
}
