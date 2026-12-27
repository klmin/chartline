import type { Candle, Chart } from "@/lib/api/chart";
import { changeText } from "@/lib/market-overview";

/** 앞 봉 종가 대비 등락. 첫 봉이라 앞 봉이 없으면 null */
export function changeAt(candles: readonly Candle[], index: number) {
  const day = candles[index];
  const before = candles[index - 1];
  if (!day || !before?.c) return null;
  return changeText("price", {
    price: day.c,
    change: day.c - before.c,
    change_rate: day.c / before.c - 1,
    at: day.t,
  });
}

const COMPACT = new Intl.NumberFormat("ko-KR", { notation: "compact", maximumFractionDigits: 1 });

const UNITS = { KRW: "원", USD: "달러" } as const;

/** 서버가 어림한 거래대금. 모르는 날이면 null */
export function turnoverText(
  { currency, values }: NonNullable<Chart["turnover"]>,
  index: number,
): string | null {
  const value = values[index];
  return value == null ? null : `${COMPACT.format(value)}${UNITS[currency]}`;
}
