"use client";

import {
  CandlestickSeries,
  createChart,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type PriceFormatCustom,
  type ISeriesApi,
  type MouseEventParams,
  type SeriesType,
} from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";

import type { Chart } from "@/lib/api/chart";
import { CHART_COLORS, type ChartColors } from "@/lib/chart-colors";
import { toCandleData, toVolumeData } from "@/lib/chart-data";
import { turnoverUnit } from "@/lib/day-info";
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

import { DayInfo } from "./day-info";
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
  const { candles } = chart;
  const [hovered, setHovered] = useState<string>(); // 십자선이 놓인 날
  const [pinned, setPinned] = useState<string>(); // 눌러서 고정한 날. 마우스가 벗어나도 남는다
  const indexOf = useMemo(() => new Map(candles.map(({ t }, i) => [t, i])), [candles]);
  const find = (day?: string) => (day === undefined ? undefined : indexOf.get(day));
  const pinnedIndex = find(pinned);
  const unit = turnoverUnit(chart.symbol);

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
      // 기본값(Magnet)은 가로선을 종가에 붙인다. 마우스가 놓인 가격을 그대로 읽게 한다
      crosshair: { mode: CrosshairMode.Normal, vertLine: crosshair, horzLine: crosshair },
      autoSize: true,
      localization: { locale: "ko-KR" },
      timeScale: { borderVisible: false },
      rightPriceScale: { borderVisible: false },
    });
    draw(api, chart, lines, precision, theme);
    api.timeScale().fitContent();
    api.subscribeCrosshairMove((event) => setHovered(dayOf(event)));
    // 같은 날을 다시 누르면 푼다
    api.subscribeClick((event) => {
      const day = dayOf(event);
      if (day) setPinned((current) => (current === day ? undefined : day));
    });
    return () => {
      api.remove();
      setHovered(undefined); // 새 차트에는 십자선이 없어 벗어났다는 알림이 오지 않는다
    };
  }, [chart, lines, precision, theme]);

  const legend = overlays(chart.indicators, CHART_COLORS[theme]).filter(({ label }) => label);
  return (
    <>
      <DayInfo
        candles={candles}
        index={find(hovered) ?? pinnedIndex ?? candles.length - 1}
        precision={precision}
        unit={unit}
        onUnpin={pinnedIndex === undefined ? undefined : () => setPinned(undefined)}
      />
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
      {unit && (
        <p className="muted">
          거래대금은 평균 가격 × 거래량으로 어림합니다. 배당을 반영한 수정주가라 오래된 날일수록
          실제보다 작습니다.
        </p>
      )}
    </>
  );
}

/** 봉이 없는 자리나 차트 밖이면 undefined. 시간축에는 YYYY-MM-DD 문자열만 넣는다(toCandleData) */
function dayOf({ time }: MouseEventParams): string | undefined {
  return typeof time === "string" ? time : undefined;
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
