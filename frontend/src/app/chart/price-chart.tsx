"use client";

import {
  CandlestickSeries,
  createChart,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type PriceFormatCustom,
  type ISeriesApi,
  type SeriesType,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Chart } from "@/lib/api/chart";
import { CHART_COLORS, type ChartColors } from "@/lib/chart-colors";
import { toCandleData, toVolumeData } from "@/lib/chart-data";
import { useTheme } from "@/lib/hooks/use-theme";
import { overlays, toLineData } from "@/lib/indicators";
import {
  formatPrice,
  LINE_KINDS,
  lineTitle,
  NO_LINES,
  priceRangeWith,
  type PriceLine,
} from "@/lib/price-lines";
import type { Theme } from "@/lib/theme";
import { volumeBars } from "@/lib/volume-bars";

import { LineLabelsPrimitive } from "./line-labels-primitive";
import { VolumeBarsPrimitive } from "./volume-bars-primitive";

const VOLUME_TOP = 0.8; // 가격 창에서 거래량 막대가 시작하는 높이

/**
 * 메인 창: 캔들 + 금액선(수평선, 매물대는 가로 막대도) + 이동평균·볼린저밴드 + 거래량(아래 20% 겹침, 거래량 이평).
 * 메인 창 지표의 이름은 왼쪽 위 범례에 둔다 — 가격축에는 금액선 이름표만 남긴다.
 * RSI·MACD·스토캐스틱은 아래 창(pane)으로 — 같은 차트라 시간축이 함께 움직인다.
 * 데이터나 화면 색이 바뀌면 차트를 다시 만든다(지표 조합이 바뀌면 창 구성도 바뀐다).
 */
export function PriceChart({
  chart,
  lines = NO_LINES,
  precision = 2,
}: {
  chart: Chart;
  /** 그릴 금액선. 근거(패널)와 함께 보일 때만 넘긴다 */
  lines?: readonly PriceLine[];
  precision?: number;
}) {
  const container = useRef<HTMLDivElement>(null);
  const theme = useTheme();

  useEffect(() => {
    if (!container.current) return;
    const colors = CHART_COLORS[theme];
    const crosshair = { labelBackgroundColor: colors.crosshairLabel };
    const api = createChart(container.current, {
      layout: {
        background: { color: colors.background },
        textColor: colors.text,
        panes: { separatorColor: colors.separator },
      },
      grid: { vertLines: { color: colors.grid }, horzLines: { color: colors.grid } },
      crosshair: { vertLine: crosshair, horzLine: crosshair },
      autoSize: true,
      localization: { locale: "ko-KR" },
      timeScale: { borderVisible: false },
      rightPriceScale: { borderVisible: false },
    });
    draw(api, chart, lines, precision, theme);
    api.timeScale().fitContent();
    return () => api.remove();
  }, [chart, lines, precision, theme]);

  const legend = overlays(chart.indicators, CHART_COLORS[theme]).filter(({ label }) => label);
  return (
    <div className="price-chart">
      <div ref={container} aria-label="가격 차트" role="img" />
      <ul aria-label="차트 범례">
        {legend.map(({ label, color }) => (
          <li key={label}>
            <i style={{ background: color }} />
            {label}
          </li>
        ))}
      </ul>
    </div>
  );
}

function draw(
  api: IChartApi,
  chart: Chart,
  lines: readonly PriceLine[],
  precision: number,
  theme: Theme,
) {
  const colors = CHART_COLORS[theme];
  const { candles, indicators } = chart;
  const line = (
    pane: number,
    values: readonly (number | null)[],
    color: string,
    title: string,
    options?: { priceScaleId?: string; priceFormat?: PriceFormatCustom },
  ) => {
    const s: ISeriesApi<SeriesType> = api.addSeries(
      LineSeries,
      { color, lineWidth: 1, title, priceLineVisible: false, lastValueVisible: false, ...options },
      pane,
    );
    s.setData(toLineData(candles, values));
    return s;
  };

  const price = api.addSeries(CandlestickSeries, {
    upColor: colors.up,
    downColor: colors.down,
    wickUpColor: colors.up,
    wickDownColor: colors.down,
    borderVisible: false,
    priceFormat: axisFormat(precision),
    autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
      const base = original();
      return base?.priceRange
        ? { ...base, priceRange: priceRangeWith(base.priceRange, lines) }
        : base;
    },
  });
  price.priceScale().applyOptions({ scaleMargins: { top: 0.05, bottom: 0.25 } });
  price.setData(toCandleData(candles));
  const drawn = new Map(
    lines.map((line) => [
      line,
      price.createPriceLine({
        price: line.price,
        color: LINE_KINDS[line.kind].color[theme],
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: lineTitle(line),
      }),
    ]),
  );
  if (drawn.size > 0) price.attachPrimitive(new LineLabelsPrimitive(drawn));
  const bars = volumeBars(lines);
  if (bars.length > 0) {
    const color = LINE_KINDS.volume_profile.color[theme];
    price.attachPrimitive(new VolumeBarsPrimitive(bars, VOLUME_TOP, color));
  }

  const volume = api.addSeries(HistogramSeries, {
    priceScaleId: "volume",
    priceFormat: { type: "volume" },
    lastValueVisible: false,
    priceLineVisible: false,
  });
  volume.priceScale().applyOptions({ scaleMargins: { top: VOLUME_TOP, bottom: 0 } });
  volume.setData(toVolumeData(candles, colors));
  for (const { values, color, scale } of overlays(indicators, colors))
    line(0, values, color, "", scale && { priceScaleId: scale });

  let lastPane = 0;
  const newPane = () => (lastPane += 1); // 0 은 메인 창
  if (indicators.rsi) {
    const pane = newPane();
    const rsi = line(pane, indicators.rsi.values, colors.rsi, `RSI${indicators.rsi.period}`);
    drawGuides(rsi, 70, 30, colors);
  }
  if (indicators.macd) {
    const m = indicators.macd;
    const macdFormat = axisFormat(2); // 가격보다 훨씬 작아 국내 주식도 소수점까지
    const pane = newPane();
    const hist = api.addSeries(
      HistogramSeries,
      { priceFormat: macdFormat, priceLineVisible: false, lastValueVisible: false },
      pane,
    );
    hist.setData(
      candles.map((c, i) => {
        const value = m.histogram[i];
        return value == null
          ? { time: c.t }
          : { time: c.t, value, color: value >= 0 ? colors.up : colors.down };
      }),
    );
    line(pane, m.macd, colors.fast, `MACD ${m.fast},${m.slow}`, { priceFormat: macdFormat });
    line(pane, m.signal_line, colors.slow, `시그널 ${m.signal}`, { priceFormat: macdFormat });
  }
  if (indicators.stoch) {
    const s = indicators.stoch;
    const pane = newPane();
    drawGuides(line(pane, s.k, colors.fast, `%K ${s.period},${s.smooth}`), 80, 20, colors);
    line(pane, s.d, colors.slow, `%D ${s.signal}`);
  }
  const panes = api.panes();
  panes.slice(1).forEach((p) => p.setStretchFactor(0.35));
}

/** 축의 숫자를 표와 같은 모양(쉼표)으로 적는다 */
function axisFormat(precision: number): PriceFormatCustom {
  return {
    type: "custom",
    minMove: 10 ** -precision,
    formatter: (value: number) => formatPrice(value, precision),
  };
}

/** 과매수·과매도 기준선(점선, 축 라벨 없음) */
function drawGuides(
  series: ISeriesApi<SeriesType>,
  upper: number,
  lower: number,
  colors: ChartColors,
) {
  for (const [price, color] of [
    [upper, colors.overbought],
    [lower, colors.oversold],
  ] as const) {
    series.createPriceLine({
      price,
      color,
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: false,
      title: "",
    });
  }
}
