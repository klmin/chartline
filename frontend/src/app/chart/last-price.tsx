import type { Candle } from "@/lib/api/chart";
import { changeAt } from "@/lib/day-info";
import { TREND_COLORS } from "@/lib/market-overview";
import { formatPrice } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

/**
 * 마지막 봉의 종가와 앞 봉 대비 등락률. 장중이면 지금까지의 값이라 날짜를 적는다.
 * 앞 봉도 날짜를 적는다 — 전 거래일 봉이 빠지는 종목(ADR 0012)에서는 하루 등락이 아니다.
 */
export function LastPrice({
  candles,
  precision,
}: {
  candles: readonly Candle[];
  precision: number;
}) {
  const last = candles.at(-1);
  if (!last) return null;
  const before = candles.at(-2);
  const text = changeAt(candles, candles.length - 1);
  const color = text ? TREND_COLORS[text.trend] : undefined;
  return (
    <p className="last-price">
      <strong>{formatPrice(last.c, precision)}</strong>{" "}
      {text && (
        <span className="change" style={{ color: color && cssColor(color) }}>
          {text.text}
        </span>
      )}{" "}
      <small>
        {last.t} 종가{text && `, ${before?.t.slice(5)} 대비`}
      </small>
    </p>
  );
}
