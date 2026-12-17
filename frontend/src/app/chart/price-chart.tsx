"use client";

import {
  CandlestickSeries,
  createChart,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Candle } from "@/lib/api/chart";
import { DOWN_COLOR, toCandleData, toVolumeData, UP_COLOR } from "@/lib/chart-data";

type Series = {
  chart: IChartApi;
  candles: ISeriesApi<"Candlestick">;
  volume: ISeriesApi<"Histogram">;
};

/** 캔들 + 거래량(아래 20% 겹침). 차트는 한 번 만들고 데이터만 바꾼다 */
export function PriceChart({
  candles,
  precision = 2,
}: {
  candles: readonly Candle[];
  precision?: number;
}) {
  const container = useRef<HTMLDivElement>(null);
  const series = useRef<Series | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const chart = createChart(container.current, {
      autoSize: true,
      localization: { locale: "ko-KR" },
      timeScale: { borderVisible: false },
      rightPriceScale: { borderVisible: false },
    });
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: UP_COLOR,
      downColor: DOWN_COLOR,
      wickUpColor: UP_COLOR,
      wickDownColor: DOWN_COLOR,
      borderVisible: false,
    });
    candleSeries.priceScale().applyOptions({ scaleMargins: { top: 0.05, bottom: 0.25 } });
    const volume = chart.addSeries(HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      lastValueVisible: false,
      priceLineVisible: false,
    });
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
    series.current = { chart, candles: candleSeries, volume };
    return () => {
      series.current = null;
      chart.remove();
    };
  }, []);

  useEffect(() => {
    const s = series.current;
    if (!s) return;
    s.candles.applyOptions({
      priceFormat: { type: "price", precision, minMove: 10 ** -precision },
    });
    s.candles.setData(toCandleData(candles));
    s.volume.setData(toVolumeData(candles));
    s.chart.timeScale().fitContent();
  }, [candles, precision]);

  return <div ref={container} className="price-chart" aria-label="가격 차트" role="img" />;
}
