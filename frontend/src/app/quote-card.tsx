import Link from "next/link";

import {
  changeText,
  type OverviewItem,
  priceText,
  timeText,
  TREND_COLORS,
} from "@/lib/market-overview";
import { pricePrecision } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

import { MarketIcon } from "./market-icon";
import { Sparkline } from "./sparkline";

/** 현재값·등락·기준 시각을 보여 주고 차트로 연결하는 카드. 시세가 없어도 연결은 된다. 일봉이 없는 항목은 연결하지 않는다 */
export function QuoteCard({
  code,
  name,
  unit,
  quote,
  has_chart = true,
  trend,
  note,
}: Omit<OverviewItem, "has_chart"> & {
  has_chart?: boolean;
  trend?: readonly number[];
  note?: { text: string; reached: boolean };
}) {
  const change = quote && changeText(unit, quote);
  const color = change ? TREND_COLORS[change.trend] : undefined;
  const content = (
    <>
      <span className="quote-name">
        <MarketIcon code={code} />
        {name}
      </span>
      <strong>{quote ? priceText(unit, quote, pricePrecision(code, quote.price)) : "–"}</strong>
      <span className="change" style={{ color: color && cssColor(color) }}>
        {change?.text ?? "–"}
      </span>
      {quote && (
        <small>
          <time dateTime={quote.at}>{timeText(quote.at)}</time>
        </small>
      )}
      {note && (note.reached ? <b className="reached">{note.text}</b> : <small>{note.text}</small>)}
      {trend && <Sparkline values={trend} />}
    </>
  );
  if (!has_chart) return <div className="quote">{content}</div>;
  return (
    <Link href={{ pathname: "/chart", query: { code } }} className="quote">
      {content}
    </Link>
  );
}
