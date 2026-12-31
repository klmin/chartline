import type { Candle, Chart } from "@/lib/api/chart";
import { changeText } from "@/lib/market-overview";
import { formatPrice } from "@/lib/price-lines";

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

/** 아래쪽 막대의 이름과 그날의 값: "거래량 45,867,504", "거래대금(어림) 62.2억달러" */
export function volumeText(
  { candles, turnover }: Pick<Chart, "candles" | "turnover">,
  index: number,
  amounts: boolean,
): string {
  if (amounts && turnover) return `거래대금(어림) ${turnoverText(turnover, index) ?? "–"}`;
  const volume = candles[index]?.v;
  return `거래량 ${volume == null ? "–" : formatPrice(volume, 0)}`;
}

/** 거래량 축의 눈금: "4,587만" */
export const compactText = (value: number) => COMPACT.format(value);

const UNITS = { KRW: "원", USD: "달러" } as const;

/** 서버가 어림한 거래대금. 모르는 날이면 null */
export function turnoverText(
  { currency, values }: NonNullable<Chart["turnover"]>,
  index: number,
): string | null {
  const value = values[index];
  return value == null ? null : `${COMPACT.format(value)}${UNITS[currency]}`;
}
