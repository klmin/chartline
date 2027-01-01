import type { Candle, Chart } from "@/lib/api/chart";
import { changeText } from "@/lib/market-overview";
import { formatPrice } from "@/lib/price-lines";

/** 그 봉의 값(기본은 종가)이 앞 봉 종가에서 얼마나 움직였는지. 첫 봉이라 앞 봉이 없으면 null */
export function changeAt(candles: readonly Candle[], index: number, key: PriceKey = "c") {
  const price = candles[index]?.[key];
  const before = candles[index - 1]?.c;
  if (price === undefined || !before) return null;
  const change = price - before;
  const text = changeText("price", { change, change_rate: price / before - 1 });
  return text && { ...text, change };
}

export type PriceKey = "o" | "h" | "l" | "c";

/** 분봉의 시각(2026-12-31T09:30)은 날짜와 띄운다. 일봉의 날짜는 그대로다 */
export const whenText = (t: string) => t.replace("T", " ");

/** 등락폭: "+1,200" */
export function moveText(change: number, precision: number): string {
  const size = formatPrice(Math.abs(change), precision);
  const sign = Number(size.replaceAll(",", "")) === 0 ? "" : change > 0 ? "+" : "-";
  return `${sign}${size}`;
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
