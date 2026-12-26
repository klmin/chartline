"use client";

import {
  CandlestickSeries,
  createChart,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type ISeriesApi,
  type SeriesType,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Chart } from "@/lib/api/chart";
import { CHART_COLORS, type ChartColors } from "@/lib/chart-colors";
import { toCandleData, toVolumeData } from "@/lib/chart-data";
import { useTheme } from "@/lib/hooks/use-theme";
import { toLineData } from "@/lib/indicators";
import { LINE_KINDS, lineTitle, NO_LINES, priceRangeWith, type PriceLine } from "@/lib/price-lines";
import type { Theme } from "@/lib/theme";
import { volumeBars } from "@/lib/volume-bars";

import { VolumeBarsPrimitive } from "./volume-bars-primitive";

const VOLUME_TOP = 0.8; // 가격 창에서 거래량 막대가 시작하는 높이

/**
 * 메인 창: 캔들 + 금액선(수평선, 매물대는 가로 막대도) + 이동평균·볼린저밴드 + 거래량(아래 20% 겹침, 거래량 이평).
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

  return <div ref={container} className="price-chart" aria-label="가격 차트" role="img" />;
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
  const line = (pane: number, values: readonly (number | null)[], color: string, title: string) => {
    const s: ISeriesApi<SeriesType> = api.addSeries(
      LineSeries,
      { color, lineWidth: 1, title, priceLineVisible: false, lastValueVisible: false },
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
    priceFormat: { type: "price", precision, minMove: 10 ** -precision },
    autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
      const base = original();
      return base?.priceRange
        ? { ...base, priceRange: priceRangeWith(base.priceRange, lines) }
        : base;
    },
  });
  price.priceScale().applyOptions({ scaleMargins: { top: 0.05, bottom: 0.25 } });
  price.setData(toCandleData(candles));
  for (const line of lines) {
    price.createPriceLine({
      price: line.price,
      color: LINE_KINDS[line.kind].color[theme],
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: lineTitle(line),
    });
  }
  const bars = volumeBars(lines);
  if (bars.length > 0) {
    const color = LINE_KINDS.volume_profile.color[theme];
    price.attachPrimitive(new VolumeBarsPrimitive(bars, VOLUME_TOP, color));
  }

  Object.entries(indicators.ma).forEach(([n, v], i) => line(0, v, colors.lines[i % 6]!, `MA${n}`));
  Object.entries(indicators.ema).forEach(([n, v], i) =>
    line(0, v, colors.lines[(i + 3) % 6]!, `EMA${n}`),
  );
  if (indicators.bb) {
    line(0, indicators.bb.upper, colors.band, "BB 상단");
    line(0, indicators.bb.middle, colors.band, "BB 중심");
    line(0, indicators.bb.lower, colors.band, "BB 하단");
  }

  const volume = api.addSeries(HistogramSeries, {
    priceScaleId: "volume",
    priceFormat: { type: "volume" },
    lastValueVisible: false,
    priceLineVisible: false,
  });
  volume.priceScale().applyOptions({ scaleMargins: { top: VOLUME_TOP, bottom: 0 } });
  volume.setData(toVolumeData(candles, colors));
  for (const [n, v] of Object.entries(indicators.volume_ma)) {
    const s = api.addSeries(LineSeries, {
      color: colors.volumeAverage,
      lineWidth: 1,
      priceScaleId: "volume",
      title: `거래량 MA${n}`,
      lastValueVisible: false,
      priceLineVisible: false,
    });
    s.setData(toLineData(candles, v));
  }

  let lastPane = 0;
  const newPane = () => (lastPane += 1); // 0 은 메인 창
  if (indicators.rsi) {
    const pane = newPane();
    const rsi = line(pane, indicators.rsi.values, colors.rsi, `RSI${indicators.rsi.period}`);
    drawGuides(rsi, 70, 30, colors);
  }
  if (indicators.macd) {
    const m = indicators.macd;
    const pane = newPane();
    const hist = api.addSeries(
      HistogramSeries,
      { priceLineVisible: false, lastValueVisible: false },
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
    line(pane, m.macd, colors.fast, `MACD ${m.fast},${m.slow}`);
    line(pane, m.signal_line, colors.slow, `시그널 ${m.signal}`);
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
