import type { Candle } from "@/lib/api/chart";
import type { BarRange } from "@/lib/chart-data";
import { returnText } from "@/lib/compare";
import { formatPrice } from "@/lib/price-lines";

/** 화면에 보이는 봉 가운데 가장 높거나 낮은 곳 */
export type Extreme = { side: "high" | "low"; index: number; price: number; text: string };

/** 보이는 구간의 최고가와 최저가. 현재가(모르면 마지막 봉의 종가)가 거기서 몇 % 위나 아래에 있는지 함께 적는다. 값이 같으면 최근 것 */
export function visibleExtremes(
  candles: readonly Candle[],
  { from, to }: BarRange,
  precision: number,
  current = candles.at(-1)?.c,
): Extreme[] {
  const first = Math.max(Math.round(from), 0); // 반쯤 잘린 봉까지 본다
  const last = Math.min(Math.round(to), candles.length - 1);
  if (first > last || current === undefined) return [];
  let high = first;
  let low = first;
  for (let i = first; i <= last; i++) {
    if (candles[i]!.h >= candles[high]!.h) high = i;
    if (candles[i]!.l <= candles[low]!.l) low = i;
  }
  const extreme = (side: Extreme["side"], name: string, index: number, price: number) => {
    // 0 이하의 가격(2020년의 WTI)에서는 비율이 뜻이 없다
    const change = price > 0 ? ` (현재 ${returnText(current / price - 1)})` : "";
    return { side, index, price, text: `${name} ${formatPrice(price, precision)}${change}` };
  };
  return [
    extreme("high", "최고", high, candles[high]!.h),
    extreme("low", "최저", low, candles[low]!.l),
  ];
}
