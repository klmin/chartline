import type { Candle, Chart } from "@/lib/api/chart";

/** 봉 날짜 → 그 봉에 든 배당락일의 배당금 합 */
export type BarDividends = ReadonlyMap<string, number>;

/** 표시를 껐을 때(같은 참조라 차트를 다시 만들지 않는다) */
export const NO_DIVIDENDS: BarDividends = new Map();

/** 봉 날짜는 묶은 날 중 마지막 거래일이라, 배당락일이 든 봉은 그날이거나 그 뒤의 첫 봉이다. 아직 봉이 없으면 뺀다 */
export function barDividends(
  candles: readonly Candle[],
  dividends: Chart["dividends"],
): BarDividends {
  const sums = new Map<string, number>();
  let at = 0; // 둘 다 날짜 오름차순이다
  for (const { t, amount } of dividends) {
    while (at < candles.length && candles[at]!.t < t) at += 1;
    const bar = candles[at];
    if (bar) sums.set(bar.t, (sums.get(bar.t) ?? 0) + amount);
  }
  return sums;
}
