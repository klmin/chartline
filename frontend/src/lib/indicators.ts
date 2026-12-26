import type { LineData, WhitespaceData } from "lightweight-charts";

import type { Candle, Chart } from "@/lib/api/chart";
import type { ChartColors } from "@/lib/chart-colors";

export type IndicatorKey = "ma" | "ema" | "bb" | "volume_ma" | "rsi" | "macd" | "stoch";
export type Toggles = Record<IndicatorKey, boolean>;

/** 기본 파라미터(phase1-chart.md). 화면에 계산 근거로 함께 보여 준다 */
export const INDICATORS: readonly {
  key: IndicatorKey;
  label: string;
  param: string;
  basis: string;
}[] = [
  { key: "ma", label: "이동평균", param: "5,20,60,120", basis: "SMA 5·20·60·120" },
  { key: "ema", label: "지수이평", param: "12,26", basis: "EMA 12·26(첫 값은 SMA 시드)" },
  { key: "bb", label: "볼린저밴드", param: "20,2", basis: "BB 20, ±2σ(모표준편차)" },
  { key: "volume_ma", label: "거래량 이평", param: "20", basis: "거래량 SMA 20" },
  { key: "rsi", label: "RSI", param: "14", basis: "RSI 14(Wilder)" },
  { key: "macd", label: "MACD", param: "12,26,9", basis: "MACD 12·26·9" },
  {
    key: "stoch",
    label: "스토캐스틱",
    param: "14,3,3",
    basis: "스토캐스틱 %K 14(평활 3)·%D 3",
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
};

/** 켠 지표만 쿼리로. 키 순서를 고정해 같은 조합이면 같은 캐시 키가 되게 한다 */
export function indicatorQuery(toggles: Toggles): Record<string, string> {
  return Object.fromEntries(INDICATORS.filter((i) => toggles[i.key]).map((i) => [i.key, i.param]));
}

export function basisText(toggles: Toggles): string {
  return INDICATORS.filter((i) => toggles[i.key])
    .map((i) => i.basis)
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

/** 메인 창에 겹쳐 그리는 지표 선. label 이 없는 선은 범례에 따로 적지 않는다(볼린저밴드의 중심·하단) */
export type Overlay = {
  label?: string;
  color: string;
  values: readonly (number | null)[];
  /** 가격이 아닌 축에 그릴 때 */
  scale?: "volume";
};

export function overlays(
  { ma, ema, bb, volume_ma }: Indicators,
  { lines, band, volumeAverage }: Pick<ChartColors, "lines" | "band" | "volumeAverage">,
): Overlay[] {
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
          { label: "볼린저밴드", color: band, values: bb.upper },
          { color: band, values: bb.middle },
          { color: band, values: bb.lower },
        ]
      : []),
    ...Object.entries(volume_ma).map(([n, values]) => ({
      label: `거래량 MA${n}`,
      color: volumeAverage,
      values,
      scale: "volume" as const,
    })),
  ];
}
