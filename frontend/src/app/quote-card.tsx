import Link from "next/link";

import {
  changeText,
  type OverviewItem,
  priceText,
  timeText,
  TREND_COLORS,
} from "@/lib/market-overview";

/** 현재값·등락·기준 시각을 보여 주고 차트로 연결하는 카드. 시세가 없어도 연결은 된다 */
export function QuoteCard({
  code,
  name,
  unit,
  quote,
  precision,
}: OverviewItem & { precision?: number }) {
  const change = quote && changeText(unit, quote);
  return (
    <Link href={{ pathname: "/chart", query: { code } }}>
      <span>{name}</span>
      <strong>{quote ? priceText(unit, quote, precision) : "–"}</strong>
      <span style={{ color: change ? TREND_COLORS[change.trend] : undefined }}>
        {change?.text ?? "–"}
      </span>
      {quote && (
        <small>
          <time dateTime={quote.at}>{timeText(quote.at)}</time>
        </small>
      )}
    </Link>
  );
}
