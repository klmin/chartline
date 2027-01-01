import type { Candle } from "@/lib/api/chart";
import { changeAt } from "@/lib/day-info";
import { freshQuote, type QuoteItem } from "@/lib/live-chart";
import {
  changeText,
  delayText,
  priceText,
  sessionText,
  timeText,
  TREND_COLORS,
} from "@/lib/market-overview";
import { formatPrice } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

import { ExtendedPrice } from "../extended-price";

/**
 * 현재가와 전 거래일 대비 등락, 그 값의 시각. 시세를 받지 못하면 마지막 봉의 가격을 앞 봉과 견준다.
 * 그때는 앞 봉도 날짜를 적는다 — 전 거래일 봉이 빠지는 종목(ADR 0012)에서는 하루 등락이 아니다.
 */
export function LastPrice({
  candles,
  precision,
  item,
  receivedAt,
}: {
  candles: readonly Candle[];
  precision: number;
  item?: QuoteItem;
  /** 시세를 받은 시각(ms). 얼마나 늦은 값인지 셈한다 */
  receivedAt: number;
}) {
  const last = candles.at(-1);
  if (!last) return null;
  const fresh = freshQuote(candles, item);
  if (!fresh) {
    const before = candles.at(-2);
    const change = changeAt(candles, candles.length - 1);
    return (
      <p className="last-price">
        <Price text={formatPrice(last.c, precision)} change={change} />{" "}
        <small>
          {last.t} 기준{change && `, ${before?.t.slice(5)} 대비`}
        </small>
      </p>
    );
  }
  const { code, unit, quote, day } = fresh;
  const notes = [
    sessionText(quote),
    delayText(quote, receivedAt),
    day > last.t && `차트의 마지막 봉은 ${last.t.slice(5)}`,
  ].filter(Boolean);
  return (
    <>
      <p className="last-price">
        <Price text={priceText(unit, quote, precision)} change={changeText(unit, quote)} />{" "}
        <small>
          <time dateTime={quote.at}>{timeText(quote.at)}</time> 기준
          {notes.map((note) => ` · ${note}`)}
        </small>
      </p>
      {quote.extended && (
        <p className="session">
          <ExtendedPrice code={code} quote={quote} /> <small>정규장 종가 대비</small>
        </p>
      )}
    </>
  );
}

function Price({ text, change }: { text: string; change: ReturnType<typeof changeText> }) {
  const color = change ? TREND_COLORS[change.trend] : undefined;
  return (
    <>
      <strong>{text}</strong>{" "}
      {change && (
        <span className="change" style={{ color: color && cssColor(color) }}>
          {change.text}
        </span>
      )}
    </>
  );
}
