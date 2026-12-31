import type { LineData, WhitespaceData } from "lightweight-charts";

import type { Candle, Chart } from "@/lib/api/chart";
import type { ChartColors } from "@/lib/chart-colors";

export type IndicatorKey =
  "ma" | "ema" | "bb" | "volume_ma" | "rsi" | "macd" | "stoch" | "atr" | "ichimoku";
export type Toggles = Record<IndicatorKey, boolean>;

/** 기본값과 다른 파라미터만 둔다. 값은 쿼리에 쓰는 글자 그대로다("5,20") */
export type IndicatorParams = Partial<Record<IndicatorKey, string>>;

const dotted = (param: string) => param.replaceAll(",", "·");

/** 기본 파라미터(phase1-chart.md)와, 화면에 함께 보일 계산 근거 */
export const INDICATORS: readonly {
  key: IndicatorKey;
  label: string;
  param: string;
  basis: (param: string) => string;
}[] = [
  { key: "ma", label: "이동평균", param: "5,20,60,120", basis: (p) => `SMA ${dotted(p)}` },
  {
    key: "ema",
    label: "지수이평",
    param: "12,26",
    basis: (p) => `EMA ${dotted(p)}(첫 값은 SMA 시드)`,
  },
  {
    key: "bb",
    label: "볼린저밴드",
    param: "20,2",
    basis: (p) => `BB ${p.replace(",", ", ±")}σ(모표준편차)`,
  },
  { key: "volume_ma", label: "거래량 이평", param: "20", basis: (p) => `거래량 SMA ${p}` },
  { key: "rsi", label: "RSI", param: "14", basis: (p) => `RSI ${p}(Wilder)` },
  { key: "macd", label: "MACD", param: "12,26,9", basis: (p) => `MACD ${dotted(p)}` },
  {
    key: "stoch",
    label: "스토캐스틱",
    param: "14,3,3",
    basis: () => "스토캐스틱 %K 14(평활 3)·%D 3",
  },
  { key: "atr", label: "ATR", param: "14", basis: () => "ATR 14(Wilder, 봉 하나의 평균 변동폭)" },
  {
    key: "ichimoku",
    label: "일목균형표",
    param: "9,26,52",
    basis: () =>
      "일목균형표 9·26·52(오늘을 첫 봉으로 세어 구름은 25봉 앞에, 후행스팬은 25봉 뒤에 나온 종가를 그린다)",
  },
];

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
};

/** 켠 지표만 쿼리로. 키 순서를 고정해 같은 조합이면 같은 캐시 키가 되게 한다 */
export function indicatorQuery(
  toggles: Toggles,
  params: IndicatorParams = {},
): Record<string, string> {
  return Object.fromEntries(
    INDICATORS.filter((i) => toggles[i.key]).map((i) => [i.key, params[i.key] ?? i.param]),
  );
}

export function basisText(toggles: Toggles, params: IndicatorParams = {}): string {
  return INDICATORS.filter((i) => toggles[i.key])
    .map((i) => i.basis(params[i.key] ?? i.param))
    .join(" · ");
}

/** 지표 값을 캔들 날짜에 맞춘다. null(워밍업 전·정의 없음)은 빈 자리로 둬 선이 끊기게 한다 */
export function toLineData(
  candles: readonly Candle[],
  values: readonly (number | null)[],
): (LineData | WhitespaceData)[] {
  return candles.map((c, i) => {
    const value = values[i];
    return value == null ? { time: c.t } : { time: c.t, value };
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
  }: Pick<Chart, "candles" | "indicators">,
  colors: Pick<ChartColors, "lines" | "band" | "volumeAverage" | "ichimoku">,
): Overlay[] {
  const { lines, band, volumeAverage } = colors;
  const averages = (name: string, series: typeof ma, offset: number): Overlay[] =>
    Object.entries(series).map(([n, values], i) => ({
      label: `${name}${n}`,
      color: lines[(i + offset) % lines.length]!,
      values,
    }));
  return [
    ...averages("MA", ma, 0),
    ...averages("EMA", ema, 4),
    ...(bb
      ? [
          { label: `볼린저밴드 ${bb.period}, ±${bb.k}σ`, color: band, values: bb.upper },
          { color: band, values: bb.middle },
          { color: band, values: bb.lower },
        ]
      : []),
    ...(ichimoku ? ichimokuLines(candles, ichimoku, colors.ichimoku) : []),
    ...Object.entries(volume_ma).map(([n, values]) => ({
      label: `거래량 MA${n}`,
      color: volumeAverage,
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
