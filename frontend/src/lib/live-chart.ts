import type { Candle, Chart } from "@/lib/api/chart";
import type { SymbolQuotes } from "@/lib/api/quotes";
import type { BarInterval } from "@/lib/chart-data";

export type QuoteItem = SymbolQuotes["items"][number];
/** current 는 현재가. 마지막 봉의 종가와 다를 수 있다(선물은 야후가 오늘 봉을 늦게 준다) */
export type LiveChart = Omit<Chart, "interval"> & {
  interval: BarInterval;
  current?: number;
  /** 분봉의 당일 평균가 */
  vwap?: readonly (number | null)[];
};

const SPLIT_GAP = 0.2; // 같은 날의 두 값이 이만큼 벌어지면 한쪽에만 분할이 반영된 것으로 본다

/** 마지막 봉과 같은 날이거나 더 새로운 시세만 쓴다. 단위가 다른 값도 뺀다 */
export function freshQuote(candles: readonly Candle[], item: QuoteItem | undefined) {
  const last = candles.at(-1);
  if (!last || !item?.quote || !item.day || item.day < last.t) return undefined;
  if (item.day === last.t && Math.abs(item.quote.price / last.c - 1) > SPLIT_GAP) return undefined;
  return { ...item, quote: item.quote, day: item.day };
}

/**
 * 일봉과 현재값은 야후의 서로 다른 응답이라 1분쯤 어긋난다. 같은 날의 봉이면 종가를 현재가에 맞춘다.
 * 선물은 저녁부터 다음 거래일이라 날짜가 같아도 다른 봉의 값일 수 있어 맞추지 않는다.
 * 그날의 봉이 아직 없으면 시가·고가·저가를 모르므로 봉을 지어내지 않고 현재가만 준다.
 */
export function withQuote(chart: Chart, item: QuoteItem | undefined): LiveChart {
  const fresh = freshQuote(chart.candles, item);
  if (!fresh) return chart;
  const current = fresh.quote.price;
  const last = chart.candles.at(-1)!;
  if (last.t !== fresh.day || fresh.code.endsWith("=F")) return { ...chart, current };
  const live = { ...last, c: current, h: Math.max(last.h, current), l: Math.min(last.l, current) };
  return { ...chart, current, candles: [...chart.candles.slice(0, -1), live] };
}
