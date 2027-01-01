import type { Chart } from "@/lib/api/chart";
import type { Minutes } from "@/lib/api/minutes";
import { INTERVALS, MINUTES, VIEW_RANGES, type ViewRangeKey } from "@/lib/chart-data";
import {
  DEFAULT_TOGGLES,
  type IndicatorColors,
  INDICATORS,
  type IndicatorParams,
  type Toggles,
} from "@/lib/indicators";
import {
  DEFAULT_LINE_TOGGLES,
  LINE_SETS,
  type LineParams,
  type LineSetParams,
  type LineToggles,
} from "@/lib/price-lines";
import { createStoredValue } from "@/lib/stored-value";

/** 브라우저에 기억하는 차트 화면 설정. 모든 종목에 함께 쓴다 */
export type ChartSettings = {
  range: ViewRangeKey;
  /** 종목 비교의 기간. 상관관계에 주봉이 20개 넘게 있어야 해서 차트보다 길게 시작한다 */
  compareRange: ViewRangeKey;
  /** 봉: 일·주·월·년 */
  interval: Chart["interval"];
  /** 분봉을 볼 때의 봉 길이(분). 분봉을 보는 중인지는 기억하지 않는다(ADR 0055) */
  minutes: Minutes;
  /** 분봉에 전일 종가를 긋는다 */
  previousClose: boolean;
  /** 아래쪽 막대를 거래량 대신 거래대금으로 */
  turnover: boolean;
  /** 보유에 적은 산 평균 가격을 긋는다. 저장한 그림에도 들어가므로 켜야만 보인다 */
  cost: boolean;
  /** 배당락일을 점으로 찍는다 */
  dividends: boolean;
  /** 실적 발표일을 점으로 찍는다 */
  earnings: boolean;
  toggles: Toggles;
  /** 바꾼 지표 기간. lineParams 처럼 기본값과 다른 것만 둔다 */
  indicatorParams: IndicatorParams;
  /** 바꾼 지표 색 */
  indicatorColors: IndicatorColors;
  lineToggles: LineToggles;
  /** 기본값과 다른 파라미터만 둔다. 서버의 기본값이 바뀌면 나머지는 새 기본값을 따른다 */
  lineParams: LineSetParams;
};

export const DEFAULT_SETTINGS: ChartSettings = {
  range: "3m",
  compareRange: "1y",
  interval: "1d",
  minutes: 5,
  previousClose: true,
  turnover: false,
  cost: false,
  dividends: false,
  earnings: false,
  toggles: DEFAULT_TOGGLES,
  indicatorParams: {},
  indicatorColors: {},
  lineToggles: DEFAULT_LINE_TOGGLES,
  lineParams: {},
};

export const chartSettings = createStoredValue("chartline.chart-settings", parseSettings);

/** 다른 버전이 남긴 값일 수 있어 아는 항목 중 형식이 맞는 것만 받는다. 파라미터 범위는 서버가 검사한다 */
export function parseSettings(stored: unknown): ChartSettings {
  const own = record(stored);
  // 두 기간을 나누기 전에는 고르지 않은 기본 기간(1년)도 저장했다. 그 값은 비교에만 이어 쓴다
  const split = "compareRange" in own;
  const { interval, minutes, turnover, cost, dividends, earnings, toggles, lineToggles } = own;
  const params = record(own.lineParams);
  const periods = record(own.indicatorParams);
  return {
    range: parseRange(split || own.range !== "1y" ? own.range : undefined, DEFAULT_SETTINGS.range),
    compareRange: parseRange(split ? own.compareRange : own.range, DEFAULT_SETTINGS.compareRange),
    interval: INTERVALS.find(({ key }) => key === interval)?.key ?? DEFAULT_SETTINGS.interval,
    minutes: MINUTES.find((m) => m === minutes) ?? DEFAULT_SETTINGS.minutes,
    previousClose: own.previousClose !== false,
    turnover: turnover === true,
    cost: cost === true,
    dividends: dividends === true,
    earnings: earnings === true,
    toggles: mergeToggles(DEFAULT_TOGGLES, toggles),
    indicatorParams: Object.fromEntries(
      INDICATORS.flatMap(({ key }) => {
        const value = periods[key];
        return typeof value === "string" && /^[\d.,]{1,40}$/.test(value) ? [[key, value]] : [];
      }),
    ),
    indicatorColors: Object.fromEntries(
      Object.entries(record(own.indicatorColors)).filter(
        (entry): entry is [string, string] =>
          typeof entry[1] === "string" && /^#[\da-f]{6}$/i.test(entry[1]),
      ),
    ),
    lineToggles: mergeToggles(DEFAULT_LINE_TOGGLES, lineToggles),
    lineParams: Object.fromEntries(
      LINE_SETS.map(({ key }) => [key, parseParams(params[key])] as const).filter(
        ([, own]) => Object.keys(own).length > 0,
      ),
    ),
  };
}

function parseRange(value: unknown, fallback: ViewRangeKey): ViewRangeKey {
  return VIEW_RANGES.find(({ key }) => key === value)?.key ?? fallback;
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

function mergeToggles<T extends Record<string, boolean>>(defaults: T, stored: unknown): T {
  const own = record(stored);
  return Object.fromEntries(
    Object.entries(defaults).map(([key, base]) => {
      const value = own[key];
      return [key, typeof value === "boolean" ? value : base];
    }),
  ) as T;
}

function parseParams(stored: unknown): LineParams {
  return Object.fromEntries(
    Object.entries(record(stored)).filter(
      (entry): entry is [string, number] => typeof entry[1] === "number",
    ),
  );
}
