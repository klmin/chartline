"use client";

import { createChart, CrosshairMode, LineSeries, LineStyle } from "lightweight-charts";
import { useEffect, useEffectEvent, useRef } from "react";

import type { ComparedSymbol } from "@/lib/api/compare";
import { CHART_COLORS, CHART_FONT } from "@/lib/chart-colors";
import { returnText } from "@/lib/compare";
import { useTheme } from "@/lib/hooks/use-theme";

/** 종목마다 선 하나. 0% 에 점선을 긋는다. 색은 차례로 쓴다(표와 같다) */
export function CompareChart({
  items,
  onHover,
}: {
  items: readonly ComparedSymbol[];
  /** 십자선이 놓인 날. 차트를 벗어나면 undefined */
  onHover: (day: string | undefined) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const theme = useTheme();
  const hover = useEffectEvent(onHover);

  useEffect(() => {
    if (!container.current) return;
    const colors = CHART_COLORS[theme];
    const crosshair = { labelBackgroundColor: colors.crosshairLabel };
    const api = createChart(container.current, {
      layout: {
        background: { color: colors.background },
        textColor: colors.text,
        fontFamily: CHART_FONT,
        attributionLogo: false, // 출처 문구와 링크는 layout.tsx 에 있다
      },
      grid: { vertLines: { color: colors.grid }, horzLines: { color: colors.grid } },
      crosshair: { mode: CrosshairMode.Normal, vertLine: crosshair, horzLine: crosshair },
      autoSize: true,
      localization: { locale: "ko-KR", dateFormat: "yyyy-MM-dd" },
      timeScale: { borderVisible: false, minBarSpacing: 0.01 },
      rightPriceScale: { borderVisible: false },
    });
    items.forEach(({ points }, i) => {
      const series = api.addSeries(LineSeries, {
        color: colors.lines[i],
        lineWidth: 2,
        priceLineVisible: false,
        priceFormat: { type: "custom", minMove: 0.001, formatter: returnText },
      });
      series.setData(points.map(({ t, v }) => ({ time: t, value: v })));
      if (i === 0)
        series.createPriceLine({
          price: 0,
          color: colors.text,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: false,
          title: "",
        });
    });
    api.timeScale().fitContent();
    api.subscribeCrosshairMove(({ time }) => hover(typeof time === "string" ? time : undefined));
    return () => {
      api.remove();
      hover(undefined); // 새 차트에는 십자선이 없어 벗어났다는 알림이 오지 않는다
    };
  }, [items, theme]);

  return <div ref={container} className="compare-chart" aria-label="수익률 비교 차트" role="img" />;
}
