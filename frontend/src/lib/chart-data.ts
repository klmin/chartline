import type { CandlestickData, HistogramData } from "lightweight-charts";

import type { Candle } from "@/lib/api/chart";

/** 국내 관례: 오르면 빨강, 내리면 파랑 */
export const UP_COLOR = "#d6336c";
export const DOWN_COLOR = "#1c7ed6";

/** 일봉 날짜(거래소 현지 YYYY-MM-DD)를 그대로 시간축에 쓴다 — 시간대를 바꾸면 하루씩 밀린다 */
export function toCandleData(candles: readonly Candle[]): CandlestickData[] {
  return candles.map(({ t, o, h, l, c }) => ({ time: t, open: o, high: h, low: l, close: c }));
}

/** 거래량이 없는 봉(null)은 막대를 그리지 않는다. 색은 그날 캔들 방향을 따른다 */
export function toVolumeData(candles: readonly Candle[]): HistogramData[] {
  return candles.flatMap(({ t, o, c, v }) =>
    v == null ? [] : [{ time: t, value: v, color: c >= o ? UP_COLOR : DOWN_COLOR }],
  );
}

export const RANGES = [
  { key: "3m", label: "3개월", months: 3 },
  { key: "6m", label: "6개월", months: 6 },
  { key: "1y", label: "1년", months: 12 },
  { key: "3y", label: "3년", months: 36 },
  { key: "5y", label: "5년", months: 60 },
  { key: "10y", label: "10년", months: 120 },
] as const;

export type RangeKey = (typeof RANGES)[number]["key"];

/** 오늘(현지)에서 months 개월 전부터 오늘까지 */
export function rangeFor(key: RangeKey, today: Date = new Date()): { from: string; to: string } {
  const months = RANGES.find((r) => r.key === key)?.months ?? 12;
  const from = new Date(today.getFullYear(), today.getMonth() - months, today.getDate());
  return { from: isoDate(from), to: isoDate(today) };
}

function isoDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
