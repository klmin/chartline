import type { CandlestickData, HistogramData, Time, UTCTimestamp } from "lightweight-charts";

import type { Candle, Chart } from "@/lib/api/chart";
import type { Minutes } from "@/lib/api/minutes";
import type { ChartColors } from "@/lib/chart-colors";

/**
 * 봉의 시각을 시간축의 값으로. 일봉의 날짜(거래소 현지 YYYY-MM-DD)는 그대로 쓴다 — 시간대를 바꾸면 하루씩 밀린다.
 * 분봉(YYYY-MM-DDTHH:mm)은 초로 바꾼다. 차트는 시각을 UTC 로만 그려, 거래소의 시계를 UTC 인 것처럼 준다
 */
export const barTime = (t: string): Time =>
  t.includes("T") ? ((Date.parse(`${t}Z`) / 1000) as UTCTimestamp) : t;

/** barTime 의 반대. 봉이 없는 자리면 undefined */
export const barOf = (time: Time | undefined): string | undefined =>
  typeof time === "number"
    ? new Date(time * 1000).toISOString().slice(0, 16)
    : typeof time === "string"
      ? time
      : undefined;

export function toCandleData(candles: readonly Candle[]): CandlestickData[] {
  return candles.map(({ t, o, h, l, c }) => ({
    time: barTime(t),
    open: o,
    high: h,
    low: l,
    close: c,
  }));
}

/** 아래쪽 막대: 거래량, 또는 봉마다의 다른 값(거래대금). 값이 없는 봉(null)은 막대를 그리지 않는다. 색은 그날 캔들 방향을 따른다 */
export function toVolumeData(
  candles: readonly Candle[],
  { up, down }: Pick<ChartColors, "up" | "down">,
  values: readonly (number | null)[] = candles.map(({ v }) => v),
): HistogramData[] {
  return candles.flatMap(({ t, o, c }, i) => {
    const value = values[i];
    return value == null ? [] : [{ time: barTime(t), value, color: c >= o ? up : down }];
  });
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

/** 차트에서 고르는 기간. 봉은 늘 전체를 받아 두고 이 기간이 보이게 맞춘다 */
export const VIEW_RANGES = [...RANGES, { key: "all", label: "전체" }] as const;

export type ViewRangeKey = (typeof VIEW_RANGES)[number]["key"];

/** 봉 하나가 담는 기간. date 는 그 봉의 날짜가 뜻하는 것(주봉·월봉·연봉은 마지막 거래일) */
export const INTERVALS = [
  { key: "1d", label: "일", bar: "일봉", date: "날짜" },
  { key: "1w", label: "주", bar: "주봉", date: "마지막 거래일" },
  { key: "1mo", label: "월", bar: "월봉", date: "마지막 거래일" },
  { key: "1y", label: "년", bar: "연봉", date: "마지막 거래일" },
] as const satisfies readonly { key: Chart["interval"]; [text: string]: string }[];

/** 고를 수 있는 분봉의 길이(ADR 0055) */
export const MINUTES = [1, 3, 5, 10, 30, 60, 120, 240] as const satisfies readonly Minutes[];

/** 당일 평균가를 내는 가장 긴 분봉(ADR 0056) */
export const VWAP_MAX_MINUTES = 30;

export type BarInterval = Chart["interval"] | `${Minutes}m`;

/** 봉의 이름과, 그 봉의 시각이 뜻하는 것 */
export const intervalOf = (key: BarInterval): { bar: string; date: string } =>
  INTERVALS.find((i) => i.key === key) ?? { bar: `${parseInt(key)}분봉`, date: "현지 시각" };

/** 봉을 바꿀 때 함께 쓸 기간. 연봉은 짧은 기간이면 봉이 몇 개뿐이라 전체로 넓힌다 */
export const rangeOf = (interval: Chart["interval"], range: ViewRangeKey): ViewRangeKey =>
  interval === "1y" && range !== "10y" ? "all" : range;

/** 서버가 받는 가장 이른 날짜 */
export const FIRST_DAY = "1970-01-01";

/** 오늘(현지)에서 months 개월 전부터 오늘까지 */
export function rangeFor(key: RangeKey, today: Date = new Date()): { from: string; to: string } {
  const months = RANGES.find((r) => r.key === key)?.months ?? 12;
  const from = new Date(today.getFullYear(), today.getMonth() - months, today.getDate());
  return { from: isoDate(from), to: isoDate(today) };
}

/** 차트를 처음 열 때 먼저 받는 봉의 시작. 1년까지의 기간을 다 담는다. 해가 바뀔 때만 달라져 서버의 캐시를 함께 쓴다 */
export const recentStart = (today: Date) => `${today.getFullYear() - 2}-01-01`;

export function isoDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const MISSING_SHOWN = 5;

/** 제공처가 값 없이 보낸 날 안내(휴장일에도 빈 봉을 보내는 종목이 있어 누락이라고 단정하지 않는다). 많으면 최근 것만 적는다 */
export function missingText(days: readonly string[], target = "차트와 지표·금액선 계산"): string {
  const more = days.length > MISSING_SHOWN ? ` 외 ${days.length - MISSING_SHOWN}일` : "";
  return `시세 제공처가 값 없이 보낸 날이 있습니다: ${days.slice(-MISSING_SHOWN).join(", ")}${more}. ${target}에서 뺐습니다(휴장일일 수도 있습니다).`;
}

/** 차트에 보이는 봉 번호의 구간(라이브러리의 logical range) */
export type BarRange = { from: number; to: number };

/** from 날부터 마지막 봉까지. 그 뒤로 봉이 없으면(상장폐지 등) 전체. ahead 는 마지막 봉 뒤로 더 보일 봉 수 */
export function barsSince(candles: readonly Candle[], from: string, ahead = 0): BarRange {
  const first = candles.findIndex(({ t }) => t >= from);
  return { from: Math.max(first, 0), to: candles.length - 1 + ahead };
}

/**
 * 분봉의 마지막 거래일 바로 앞 거래일의 종가. 국내 분봉에는 마지막 동시호가가 없어 분봉이 아니라 일봉에서 찾는다.
 * 분봉은 시차를 뗀 거래소의 시각이라 앞 열 글자가 날짜다
 */
export function previousClose(
  {
    symbol,
    candles,
    missing,
    dividends,
  }: Pick<Chart, "symbol" | "candles" | "missing" | "dividends">,
  lastBar: string,
): number | undefined {
  const day = lastBar.slice(0, 10);
  const previous = candles.findLast(({ t }) => t < day);
  // 값 없이 온 날이 사이에 있으면 이 종가는 전일의 것이 아닐 수 있다
  if (!previous || missing.some((t) => previous.t < t && t < day)) return undefined;
  // 배당락일이면 앞의 일봉에서 그 배당만큼 뺀 값이 온다. 분봉은 배당을 반영하지 않으므로 되돌린다
  // 그날의 일봉이 아직 없으면 배당이 있었는지 알 수 없다. 지수에는 배당이 없다
  if (symbol.kind !== "index" && !candles.some(({ t }) => t === day)) return undefined;
  const dividend = dividends.find(({ t }) => t === day)?.amount ?? 0;
  // 런던은 배당의 단위(펜스)와 일봉에서 뺀 값이 맞지 않아 되돌릴 수 없다
  if (dividend && symbol.code.endsWith(".L")) return undefined;
  return previous.c + dividend;
}

/** 마지막 봉부터 거꾸로 count 개 */
export const lastBars = (candles: readonly Candle[], count: number, ahead = 0): BarRange => ({
  from: Math.max(candles.length - count, 0),
  to: candles.length - 1 + ahead,
});

/** 시간축의 길이: 봉 수와, 마지막 봉 뒤로 더 보이는 자리(앞에 그린 구름) */
export type AxisLength = { bars: number; ahead: number };

/**
 * 봉이나 뒤쪽 자리가 바뀐 뒤에 보일 구간. 마지막 봉을 보고 있었으면 새 마지막 봉을 따라간다.
 * 뒤쪽 자리만 바뀌면 왼쪽 끝은 두고 오른쪽만 늘리거나 줄인다 — 통째로 옮기면 짧은 구간에서 봉이 밀려난다.
 * added 는 앞쪽에 더 받은 봉의 수다. 지난 봉을 보고 있었으면 그만큼 번호를 민다
 */
export function followLast(
  { from, to }: BarRange,
  before: AxisLength,
  after: AxisLength,
  added = 0,
): BarRange {
  const step = to >= before.bars - 1.5 ? after.bars - before.bars : added;
  const more = to >= before.bars + before.ahead - 1.5 ? after.ahead - before.ahead : 0;
  return { from: from + step, to: to + step + more };
}
