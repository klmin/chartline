import type { LineData, WhitespaceData } from "lightweight-charts";

import type { Candle, Chart } from "@/lib/api/chart";
import type { ChartColors } from "@/lib/chart-colors";
import { barTime } from "@/lib/chart-data";
import type { LiveChart } from "@/lib/live-chart";

export type IndicatorKey =
  "ma" | "ema" | "bb" | "volume_ma" | "rsi" | "macd" | "stoch" | "atr" | "ichimoku" | "vwap";
export type Toggles = Record<IndicatorKey, boolean>;

/** 기본값과 다른 파라미터만 둔다. 값은 쿼리에 쓰는 글자 그대로다("5,20") */
export type IndicatorParams = Partial<Record<IndicatorKey, string>>;

const dotted = (param: string) => param.replaceAll(",", "·");

/** 바꾼 색만 둔다. 이름은 선마다 다르다: 이평은 기간까지("ma20"), 나머지는 INDICATORS 의 colors */
export type IndicatorColors = Readonly<Record<string, string>>;
export const NO_COLORS: IndicatorColors = {};
export const colorOf = (own: IndicatorColors, id: string, base: string) => own[id] ?? base;

/** 입력 칸 하나. 범위는 서버(indicator_params.py)와 같고 서버가 다시 검사한다 */
export type IndicatorField = { label: string; min: number; max: number; step?: number };
const period = (label: string, max = 250): IndicatorField => ({ label, min: 2, max });

export type Indicator = {
  key: IndicatorKey;
  label: string;
  /** 기본 파라미터(phase1-chart.md) */
  param: string;
  /** 화면에 함께 보일 계산 근거 */
  basis: (param: string) => string;
  fields: readonly IndicatorField[];
  /** 기간을 여섯 개까지 적는 이평. 칸마다 선 하나다. 값은 기본 색이 CHART_COLORS.lines 의 몇 번째부터인지 */
  lines?: number;
  /** 분봉에만 있다. 서버가 늘 주므로 쿼리로 묻지 않는다 */
  minuteOnly?: boolean;
  /** 앞의 이만큼은 차례로 커야 한다 */
  ascending?: number;
  colors: readonly { id: string; label: string; base: (colors: ChartColors) => string }[];
};

export const INDICATORS: readonly Indicator[] = [
  {
    key: "ma",
    label: "이동평균",
    param: "5,20,60,120",
    basis: (p) => `SMA ${dotted(p)}`,
    fields: [period("기간")],
    lines: 0,
    colors: [],
  },
  {
    key: "ema",
    label: "지수이평",
    param: "12,26",
    basis: (p) => `EMA ${dotted(p)}(첫 값은 SMA 시드)`,
    fields: [period("기간", 100)],
    lines: 4,
    colors: [],
  },
  {
    key: "bb",
    label: "볼린저밴드",
    param: "20,2",
    basis: (p) => `BB ${p.replace(",", ", ±")}σ(모표준편차)`,
    fields: [period("기간"), { label: "배수", min: 0.5, max: 5, step: 0.1 }],
    colors: [{ id: "bb", label: "선", base: (c) => c.band }],
  },
  {
    key: "volume_ma",
    label: "거래량 이평",
    param: "20",
    basis: (p) => `거래량 SMA ${p}`,
    fields: [period("기간")],
    colors: [{ id: "volume_ma", label: "선", base: (c) => c.volumeAverage }],
  },
  {
    key: "rsi",
    label: "RSI",
    param: "14",
    basis: (p) => `RSI ${p}(Wilder)`,
    fields: [period("기간", 100)],
    colors: [{ id: "rsi", label: "선", base: (c) => c.rsi }],
  },
  {
    key: "macd",
    label: "MACD",
    param: "12,26,9",
    basis: (p) => `MACD ${dotted(p)}`,
    fields: [period("빠른 기간", 100), period("느린 기간", 100), period("시그널", 100)],
    ascending: 2,
    colors: [
      { id: "macd", label: "MACD", base: (c) => c.fast },
      { id: "macd_signal", label: "시그널", base: (c) => c.slow },
    ],
  },
  {
    key: "stoch",
    label: "스토캐스틱",
    param: "14,3,3",
    basis: (p) => {
      const [k, smooth, d] = p.split(",");
      return `스토캐스틱 %K ${k}(평활 ${smooth})·%D ${d}`;
    },
    fields: [period("%K 기간"), period("%K 평활"), period("%D 기간")],
    colors: [
      { id: "stoch_k", label: "%K", base: (c) => c.fast },
      { id: "stoch_d", label: "%D", base: (c) => c.slow },
    ],
  },
  {
    key: "atr",
    label: "ATR",
    param: "14",
    basis: (p) => `ATR ${p}(Wilder, 봉 하나의 평균 변동폭)`,
    fields: [period("기간", 100)],
    colors: [{ id: "atr", label: "선", base: (c) => c.atr }],
  },
  {
    key: "ichimoku",
    label: "일목균형표",
    param: "9,26,52",
    basis: (p) => {
      const shift = Number(p.split(",")[1]) - 1;
      return `일목균형표 ${dotted(p)}(오늘을 첫 봉으로 세어 구름은 ${shift}봉 앞에, 후행스팬은 ${shift}봉 뒤에 나온 종가를 그린다)`;
    },
    fields: [period("전환선"), period("기준선"), period("선행스팬 2")],
    ascending: 3,
    colors: [
      { id: "conversion", label: "전환선", base: (c) => c.ichimoku.conversion },
      { id: "base", label: "기준선", base: (c) => c.ichimoku.base },
      { id: "spanA", label: "선행스팬 1", base: (c) => c.ichimoku.spanA },
      { id: "spanB", label: "선행스팬 2", base: (c) => c.ichimoku.spanB },
      { id: "lagging", label: "후행스팬", base: (c) => c.ichimoku.lagging },
    ],
  },
  {
    key: "vwap",
    label: "당일 평균가",
    param: "",
    basis: () => "", // 거래량이 오는 종목에만 그려 분봉 차트가 적는다
    fields: [],
    minuteOnly: true,
    colors: [{ id: "vwap", label: "선", base: (c) => c.vwap }],
  },
];

/** 이평 선의 기본 색. index 는 짧은 기간부터 센 차례다 */
export const lineColor = ({ lines }: Pick<ChartColors, "lines">, first: number, index: number) =>
  lines[(first + index) % lines.length]!;

export const DEFAULT_TOGGLES: Toggles = {
  ma: true,
  ema: false,
  bb: false,
  volume_ma: false,
  rsi: true,
  macd: true,
  stoch: false,
  atr: false,
  ichimoku: false,
  vwap: false,
};

/** 켠 지표만 쿼리로. 키 순서를 고정해 같은 조합이면 같은 캐시 키가 되게 한다 */
export function indicatorQuery(
  toggles: Toggles,
  params: IndicatorParams = {},
): Record<string, string> {
  return Object.fromEntries(
    INDICATORS.filter((i) => toggles[i.key] && !i.minuteOnly).map((i) => [
      i.key,
      params[i.key] ?? i.param,
    ]),
  );
}

export function basisText(toggles: Toggles, params: IndicatorParams = {}): string {
  return INDICATORS.filter((i) => toggles[i.key] && !i.minuteOnly)
    .map((i) => i.basis(params[i.key] ?? i.param))
    .join(" · ");
}

/**
 * 지표 값을 캔들 날짜에 맞춘다. null(워밍업 전·정의 없음)인 곳에서는 선이 끊긴다.
 * 라이브러리는 빈 자리의 앞뒤 점을 잇고 그 구간을 앞 점의 색으로 그린다. 그래서 빈 자리 바로 앞 점을 투명하게 둔다
 */
export function toLineData(
  candles: readonly Candle[],
  values: readonly (number | null)[],
): (LineData | WhitespaceData)[] {
  return candles.map((c, i) => {
    const value = values[i];
    const time = barTime(c.t);
    if (value == null) return { time };
    return values[i + 1] === null ? { time, value, color: "transparent" } : { time, value };
  });
}

export type Indicators = Chart["indicators"];
export type Ichimoku = NonNullable<Indicators["ichimoku"]>;

/** 메인 창에 겹쳐 그리는 지표 선. label 이 없는 선은 범례에 따로 적지 않는다(볼린저밴드의 중심·하단) */
export type Overlay = {
  label?: string;
  color: string;
  values: readonly (number | null)[];
  /** 가격이 아닌 축에 그릴 때 */
  scale?: "volume";
};

export function overlays(
  {
    candles,
    indicators: { ma, ema, bb, volume_ma, ichimoku },
    vwap,
  }: Pick<LiveChart, "candles" | "indicators" | "vwap">,
  colors: Pick<ChartColors, "lines" | "band" | "volumeAverage" | "ichimoku" | "vwap">,
  own: IndicatorColors = NO_COLORS,
): Overlay[] {
  const band = colorOf(own, "bb", colors.band);
  const averages = (name: string, series: typeof ma, first: number): Overlay[] =>
    Object.entries(series).map(([n, values], i) => ({
      label: `${name}${n}`,
      color: colorOf(own, `${name.toLowerCase()}${n}`, lineColor(colors, first, i)),
      values,
    }));
  return [
    ...averages("MA", ma, 0),
    ...averages("EMA", ema, 4),
    ...(vwap ? [{ label: "VWAP", color: colorOf(own, "vwap", colors.vwap), values: vwap }] : []),
    ...(bb
      ? [
          { label: `볼린저밴드 ${bb.period}, ±${bb.k}σ`, color: band, values: bb.upper },
          { color: band, values: bb.middle },
          { color: band, values: bb.lower },
        ]
      : []),
    ...(ichimoku ? ichimokuLines(candles, ichimoku, { ...colors.ichimoku, ...own }) : []),
    ...Object.entries(volume_ma).map(([n, values]) => ({
      label: `거래량 MA${n}`,
      color: colorOf(own, "volume_ma", colors.volumeAverage),
      values,
      scale: "volume" as const,
    })),
  ];
}

function ichimokuLines(
  candles: readonly Candle[],
  { periods: [conversion, base], displacement, ...lines }: Ichimoku,
  colors: ChartColors["ichimoku"],
): Overlay[] {
  return [
    { label: `전환선 ${conversion}`, color: colors.conversion, values: lines.conversion },
    { label: `기준선 ${base}`, color: colors.base, values: lines.base },
    { label: "선행스팬 1", color: colors.spanA, values: lines.span_a },
    { label: "선행스팬 2", color: colors.spanB, values: lines.span_b },
    {
      label: "후행스팬",
      color: colors.lagging,
      values: candles.map((_, i) => candles[i + displacement]?.c ?? null), // 뒤에 나온 종가(ADR 0030)
    },
  ];
}
