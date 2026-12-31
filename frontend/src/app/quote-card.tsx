import Link from "next/link";

import {
  changeText,
  type OverviewItem,
  type OverviewQuote,
  priceText,
  sessionText,
  timeText,
  TREND_COLORS,
} from "@/lib/market-overview";
import { pricePrecision } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

import { ExtendedPrice } from "./extended-price";
import { Sparkline } from "./sparkline";
import { SymbolName } from "./symbol-name";

/** 현재값·등락·기준 시각을 보여 주고 차트로 연결하는 카드. 시세가 없어도 연결은 된다. 일봉이 없는 항목은 연결하지 않는다 */
export function QuoteCard({
  code,
  name,
  unit,
  quote,
  has_chart = true,
  trend,
  extended,
  note,
  memo,
}: Omit<OverviewItem, "has_chart"> & {
  has_chart?: boolean;
  trend?: readonly number[];
  /** 시간외 거래가 없는 지수를 따라가는 ETF 의 시세 */
  extended?: { code: string; quote: OverviewQuote };
  note?: { text: string; reached: boolean };
  /** 직접 적은 메모의 첫 줄 */
  memo?: string;
}) {
  const change = quote && changeText(unit, quote);
  const color = change ? TREND_COLORS[change.trend] : undefined;
  const session = quote && sessionText(quote);
  const content = (
    <>
      <SymbolName code={code} name={name} />
      <strong>{quote ? priceText(unit, quote, pricePrecision(code, quote.price)) : "–"}</strong>
      <span className="change" style={{ color: color && cssColor(color) }}>
        {change?.text ?? "–"}
      </span>
      {quote && (
        <small>
          {session && `${session} · `}
          <time dateTime={quote.at}>{timeText(quote.at)}</time>
        </small>
      )}
      {quote?.extended && <ExtendedPrice code={code} quote={quote} />}
      {extended && <ExtendedPrice {...extended} changeOnly />}
      {note && (note.reached ? <b className="reached">{note.text}</b> : <small>{note.text}</small>)}
      {memo && <small className="memo">{memo}</small>}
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
