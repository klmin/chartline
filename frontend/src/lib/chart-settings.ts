import type { Chart } from "@/lib/api/chart";
import { INTERVALS, VIEW_RANGES, type ViewRangeKey } from "@/lib/chart-data";
import { DEFAULT_TOGGLES, INDICATORS, type IndicatorParams, type Toggles } from "@/lib/indicators";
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
  /** 봉: 일·주·월·년 */
  interval: Chart["interval"];
  /** 가격축을 로그 눈금으로 */
  log: boolean;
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
  lineToggles: LineToggles;
  /** 기본값과 다른 파라미터만 둔다. 서버의 기본값이 바뀌면 나머지는 새 기본값을 따른다 */
  lineParams: LineSetParams;
};

export const DEFAULT_SETTINGS: ChartSettings = {
  range: "3m",
  interval: "1d",
  log: false,
  turnover: false,
  cost: false,
  dividends: false,
  earnings: false,
  toggles: DEFAULT_TOGGLES,
  indicatorParams: {},
  lineToggles: DEFAULT_LINE_TOGGLES,
  lineParams: {},
};

export const chartSettings = createStoredValue("chartline.chart-settings", parseSettings);

/** 다른 버전이 남긴 값일 수 있어 아는 항목 중 형식이 맞는 것만 받는다. 파라미터 범위는 서버가 검사한다 */
export function parseSettings(stored: unknown): ChartSettings {
  const own = record(stored);
  const { range, interval, log, turnover, cost, dividends, earnings, toggles, lineToggles } = own;
  const params = record(own.lineParams);
  const periods = record(own.indicatorParams);
  return {
    range: VIEW_RANGES.find(({ key }) => key === range)?.key ?? DEFAULT_SETTINGS.range,
    interval: INTERVALS.find(({ key }) => key === interval)?.key ?? DEFAULT_SETTINGS.interval,
    log: log === true,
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
    lineToggles: mergeToggles(DEFAULT_LINE_TOGGLES, lineToggles),
    lineParams: Object.fromEntries(
      LINE_SETS.map(({ key }) => [key, parseParams(params[key])] as const).filter(
        ([, own]) => Object.keys(own).length > 0,
      ),
    ),
  };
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
