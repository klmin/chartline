"use client";

import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  createTextWatermark,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type AutoscaleInfo,
  type IChartApi,
  type IPriceLine,
  type IRange,
  type PriceFormatCustom,
  type ISeriesApi,
  type SeriesType,
} from "lightweight-charts";
import {
  type Ref,
  useEffect,
  useEffectEvent,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from "react";

import type { Earnings } from "@/lib/api/earnings";
import { CHART_COLORS, type ChartColors, CHART_FONT } from "@/lib/chart-colors";
import {
  barOf,
  type BarRange,
  barsSince,
  barTime,
  followLast,
  intervalOf,
  lastBars,
  toCandleData,
  toVolumeData,
} from "@/lib/chart-data";
import { annotate, download } from "@/lib/chart-image";
import { compactText, whenText, volumeText } from "@/lib/day-info";
import { earningsByBar } from "@/lib/earnings";
import { useTheme } from "@/lib/hooks/use-theme";
import { type MyPrice, myPriceNotes, myPriceTitle, NO_PRICES } from "@/lib/my-prices";
import { colorOf, type IndicatorColors, NO_COLORS, overlays, toLineData } from "@/lib/indicators";
import type { LiveChart } from "@/lib/live-chart";
import type { DrawnLine } from "@/lib/line-labels";
import {
  basisNotes,
  formatPrice,
  LINE_KINDS,
  lineTitle,
  NO_LINES,
  priceRangeWith,
  type PriceLine,
} from "@/lib/price-lines";
import { codeText } from "@/lib/symbol-name";
import type { Theme } from "@/lib/theme";
import { volumeBars } from "@/lib/volume-bars";

import { DayInfo } from "./day-info";
import { CloudPrimitive } from "./cloud-primitive";
import { ExtremesPrimitive } from "./extremes-primitive";
import { LineLabelsPrimitive } from "./line-labels-primitive";
import { pinchZoom } from "./pinch";
import { VolumeBarsPrimitive } from "./volume-bars-primitive";

export const MIN_BAR_SPACING = 0.01; // 라이브러리 기본값(0.5)은 1,600봉쯤까지만 한 화면에 담는다

export type PriceChartHandle = {
  /** 지금 보이는 차트를 PNG 로 내려받는다 */
  save: () => void;
};

/** 만들어 둔 차트. 봉이 그대로면 다시 만들지 않고 값만 바꾼다 */
type Drawing = {
  api: IChartApi;
  chart: LiveChart;
  update: (chart: LiveChart) => void;
  /** 거래량 창에 적을 이름과 값 */
  namePanes: (index: number) => void;
};

type View = { from: string } | { bars: number };

/** 배당락일이 든 봉의 날짜 → 배당금 */
type BarDividends = ReadonlyMap<string, number>;
/** 실적 발표일이 든 봉의 날짜 → 발표일 */
type BarEarnings = ReadonlyMap<string, string>;

/**
 * 메인 창: 캔들 + 보이는 구간의 최고·최저 + 금액선(수평선, 매물대는 가로 막대도) + 이동평균·볼린저밴드·일목균형표.
 * 거래량(과 거래량 이평)은 바로 아래 창에 두고, 그 자리에 이름과 고른 날의 값을 적는다.
 * 이 두 창 지표의 이름은 차트 위 범례에 둔다 — 가격축에는 금액선 이름표만 남긴다.
 * RSI·MACD·스토캐스틱·ATR 은 그 아래 창(pane)으로 — 같은 차트라 시간축이 함께 움직인다.
 * 봉이 늘거나 지표 조합, 화면 색이 바뀌면 차트를 다시 만든다(창 구성도 바뀐다). 보던 구간과 손으로 맞춘 가격축은 그대로 둔다.
 * 간격마다 받는 새 시세처럼 값만 바뀌면 그 자리에서 바꾼다. 십자선이 남고, 끄는 도중에도 끊기지 않는다.
 */
export function PriceChart({
  chart,
  view,
  turnover = false,
  dividends = false,
  earnings,
  lines = NO_LINES,
  mine = NO_PRICES,
  previous,
  colors: own = NO_COLORS,
  precision = 2,
  ref,
}: {
  chart: LiveChart;
  /** 이 날부터 마지막 봉까지(또는 마지막 몇 봉이) 보이게 맞춘다. 객체가 바뀔 때만 맞추고, 그 사이에 끌거나 확대한 것은 둔다 */
  view: View;
  /** 아래쪽 막대를 거래대금으로. 거래대금이 없는 종목(지수·환율·선물)은 거래량을 그린다 */
  turnover?: boolean;
  /** 배당락일이 든 봉 아래에 점을 찍고, 고른 날의 시세에 금액을 보인다 */
  dividends?: boolean;
  /** 실적 발표일(날짜순). 주면 그 봉 위에 점을 찍고, 고른 날의 시세에 보인다 */
  earnings?: Earnings["days"];
  /** 그릴 금액선. 근거(패널)와 함께 보일 때만 넘긴다 */
  lines?: readonly PriceLine[];
  /** 직접 적은 가격. 실선으로 그린다 */
  mine?: readonly MyPrice[];
  /** 전일 종가 */
  previous?: number;
  /** 바꾼 지표 색 */
  colors?: IndicatorColors;
  precision?: number;
  ref?: Ref<PriceChartHandle>;
}) {
  const container = useRef<HTMLDivElement>(null);
  const drawn = useRef<Drawing>(null);
  const seen = useRef<{ range: BarRange; ahead: number; candles: LiveChart["candles"] }>(null); // 차트를 다시 만들기 전에 보던 구간
  const held = useRef<IRange<number>>(null); // 손으로 맞춘 가격축의 범위
  const pending = useRef<BarRange>(null); // 맞추라고 했지만 아직 그려지지 않은 구간

  /** 라이브러리는 다음 프레임에 구간을 옮긴다. 가려진 탭에서는 그 프레임이 오지 않아, 그때까지 기억해 둔다 */
  const show = (api: IChartApi, range: BarRange) => {
    api.timeScale().setVisibleLogicalRange(range);
    pending.current = range;
    requestAnimationFrame(() => {
      if (pending.current === range) pending.current = null;
    });
  };
  const theme = useTheme();
  const { candles } = chart;
  const shape = useMemo(() => shapeOf(chart), [chart]);
  const painted = JSON.stringify(own); // 설정을 바꿀 때마다 새 객체다. 색이 그대로면 다시 만들지 않는다
  const paid = useMemo(
    () => new Map(dividends ? chart.dividends.map(({ t, amount }) => [t, amount]) : []),
    [dividends, chart.dividends],
  );
  const announced = useMemo(
    () => earningsByBar(candles, earnings ?? [], chart.interval),
    [candles, earnings, chart.interval],
  );
  const ahead = chart.indicators.ichimoku?.displacement ?? 0; // 마지막 봉 뒤로 이어지는 구름
  const [hovered, setHovered] = useState<string>(); // 십자선이 놓인 날
  const [pinned, setPinned] = useState<string>(); // 눌러서 고정한 날. 마우스가 벗어나도 남는다
  const indexOf = useMemo(() => new Map(candles.map(({ t }, i) => [t, i])), [candles]);
  const find = (day?: string) => (day === undefined ? undefined : indexOf.get(day));
  const pinnedIndex = find(pinned);
  const index = find(hovered) ?? pinnedIndex ?? candles.length - 1;

  // 값만 바뀐 것은 아래의 refresh 가 맡으므로 chart 가 아니라 shape 를 보고 다시 만든다
  const build = useEffectEvent(() => {
    if (!container.current) return;
    const colors = CHART_COLORS[theme];
    const crosshair = { labelBackgroundColor: colors.crosshairLabel };
    const api = createChart(container.current, {
      layout: {
        background: { color: colors.background },
        textColor: colors.text,
        fontFamily: CHART_FONT,
        panes: { separatorColor: colors.separator },
        attributionLogo: false, // 출처 문구와 링크는 모든 화면의 아래쪽(layout.tsx)에 있다
      },
      grid: { vertLines: { color: colors.grid }, horzLines: { color: colors.grid } },
      // 기본값(Magnet)은 가로선을 종가에 붙인다. 마우스가 놓인 가격을 그대로 읽게 한다
      crosshair: { mode: CrosshairMode.Normal, vertLine: crosshair, horzLine: crosshair },
      autoSize: true,
      handleScale: { pinch: false }, // pinchZoom 이 맡는다
      localization: { locale: "ko-KR", dateFormat: "yyyy-MM-dd" },
      timeScale: {
        borderVisible: false,
        minBarSpacing: MIN_BAR_SPACING,
        timeVisible: isIntraday(chart),
        secondsVisible: false,
      },
      rightPriceScale: { borderVisible: false, entireTextOnly: true }, // 창 끝에서 숫자가 잘리지 않게
    });
    const drawing = draw(
      api,
      chart,
      lines,
      mine,
      previous,
      precision,
      theme,
      own,
      paid,
      announced,
      turnover,
    );
    if (seen.current) {
      const { range, candles: old } = seen.current;
      const before = { bars: old.length, ahead: seen.current.ahead };
      const first = candles[0]?.t;
      // 앞에 봉을 더 받았거나, 분봉이 하루 지나 첫 날이 빠졌다
      const dropped = old.findIndex(({ t }) => t === first);
      const added = find(old[0]?.t) ?? -Math.max(dropped, 0);
      show(api, followLast(range, before, { bars: candles.length, ahead }, added));
    }
    const scale = api.priceScale("right");
    if (held.current) scale.setVisibleRange(held.current);
    drawing.namePanes(index);
    drawn.current = { api, chart, ...drawing };
    api.subscribeCrosshairMove((event) => setHovered(barOf(event.time)));
    const pinch = pinchZoom(container.current, api.timeScale());
    // 같은 날을 다시 누르면 푼다
    api.subscribeClick((event) => {
      if (pinch.pinched()) return;
      const day = barOf(event.time);
      if (day) setPinned((current) => (current === day ? undefined : day));
    });
    return () => {
      const range = pending.current ?? api.timeScale().getVisibleLogicalRange();
      const shown = drawn.current?.chart.candles ?? candles; // 만든 뒤에 봉이 늘었을 수 있다
      seen.current = range && { range, ahead, candles: shown };
      held.current = scale.options().autoScale ? null : scale.getVisibleRange();
      drawn.current = null;
      pinch.detach();
      api.remove();
      setHovered(undefined); // 새 차트에는 십자선이 없어 벗어났다는 알림이 오지 않는다
    };
  });
  useEffect(
    () => build(),
    [
      shape,
      turnover,
      dividends,
      chart.dividends,
      earnings,
      lines,
      mine,
      previous,
      painted,
      precision,
      theme,
    ],
  );

  const refresh = useEffectEvent((next: LiveChart) => {
    if (!drawn.current || drawn.current.chart === next) return; // 방금 만들었다
    drawn.current.chart = next;
    drawn.current.update(next);
  });
  useEffect(() => refresh(chart), [chart]);
  useEffect(() => drawn.current?.namePanes(index), [chart, index]); // 위의 refresh 뒤에 돈다

  // 위에서 만든 차트를 맞춘다(효과는 적은 순서대로 돈다). 봉이 바뀔 때는 보던 구간을 둔다
  const fit = useEffectEvent((to: View) => {
    if (!drawn.current) return;
    const range =
      "bars" in to ? lastBars(candles, to.bars, ahead) : barsSince(candles, to.from, ahead);
    show(drawn.current.api, range);
  });
  useEffect(() => fit(view), [view]);

  const colors = CHART_COLORS[theme];
  const legend = [
    ...shownOverlays(chart, colors, own, turnover).filter(({ label }) => label),
    ...(paid.size > 0 ? [{ label: "배당락일", color: colors.dividend }] : []),
    ...(announced.size > 0 ? [{ label: "실적 발표일", color: colors.earnings }] : []),
  ];
  useImperativeHandle(ref, () => ({
    save: () => {
      if (!drawn.current || !container.current) return;
      const { symbol, source } = chart;
      const day = candles.at(-1)?.t ?? "";
      const name =
        symbol.name === symbol.code
          ? symbol.code
          : [symbol.name, codeText(symbol.code)].filter(Boolean).join(" ");
      const title = [name, intervalOf(chart.interval).bar, whenText(day), `출처 ${source}`]
        .filter(Boolean)
        .join(" · ");
      drawn.current.namePanes(candles.length - 1); // 고른 봉이 아니라 제목에 적는 날의 값
      const picture = drawn.current.api.takeScreenshot(true); // 금액선 이름표와 매물대까지
      drawn.current.namePanes(index);
      const image = annotate(
        picture,
        { title, legend, notes: [...myPriceNotes(mine, symbol.code), ...basisNotes(lines)] },
        CHART_COLORS[theme],
        picture.width / container.current.clientWidth, // devicePixelRatio 와 다를 때가 있다
      );
      download(image, `${symbol.code}-${day.replace(":", "")}.png`);
    },
  }));

  return (
    <>
      <DayInfo
        candles={candles}
        index={index}
        precision={precision}
        turnover={chart.turnover}
        dividend={
          paid.size > 0
            ? { code: chart.symbol.code, amount: paid.get(candles[index]?.t ?? "") }
            : undefined
        }
        earnings={announced.get(candles[index]?.t ?? "")}
        dateLabel={intervalOf(chart.interval).date}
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
      {chart.turnover && (
        <p className="muted">
          거래대금은 날마다 평균 가격 × 거래량으로 어림한 값입니다
          {chart.interval !== "1d" && "(주봉·월봉·연봉은 그 합)"}.
          {turnover && " 아래쪽 막대는 거래대금이며, 거래량 이평은 거래량 막대에서만 그립니다."}
        </p>
      )}
    </>
  );
}

/** 거래대금 막대일 때는 단위가 다른 거래량 이평을 뺀다 */
function shownOverlays(
  chart: LiveChart,
  colors: ChartColors,
  own: IndicatorColors,
  turnover: boolean,
) {
  const amounts = turnover && chart.turnover;
  return overlays(chart, colors, own).filter(({ scale }) => !(amounts && scale === "volume"));
}

/**
 * 시리즈와 창의 구성을 정하는 것. 같으면 값만 바꿔 넣을 수 있다. 값의 배열은 길이만 본다.
 * 분봉은 새 봉이 자주 와서 뒤에 느는 것을 값으로 본다 */
function shapeOf(chart: LiveChart): string {
  const { symbol, interval, candles, indicators, turnover, vwap } = chart;
  const growing = isIntraday(chart);
  const isValues = (v: unknown) =>
    Array.isArray(v) && v.every((item) => item === null || typeof item === "number");
  return JSON.stringify(
    [
      symbol.code,
      interval,
      candles[0]?.t,
      !growing && [candles.length, candles.at(-1)?.t],
      hasNegative(candles),
      !!turnover,
      !!vwap,
      indicators,
    ],
    (_key, value: unknown) => (isValues(value) ? growing || (value as unknown[]).length : value),
  );
}

const hasNegative = (candles: LiveChart["candles"]) => candles.some(({ l }) => l < 0);

const isIntraday = ({ interval }: LiveChart) => interval.endsWith("m");

/** 차트를 그리고, 구성이 같은 새 시세로 값만 바꾸는 함수와 아래 창들의 이름에 고른 봉의 값을 적는 함수를 준다 */
function draw(
  api: IChartApi,
  chart: LiveChart,
  lines: readonly PriceLine[],
  mine: readonly MyPrice[],
  previous: number | undefined,
  precision: number,
  theme: Theme,
  own: IndicatorColors,
  paid: BarDividends,
  announced: BarEarnings,
  turnover: boolean,
): Pick<Drawing, "update" | "namePanes"> {
  const colors = CHART_COLORS[theme];
  const { candles, indicators } = chart;
  const fills: ((chart: LiveChart) => void)[] = [];
  /** 지금 채우고, 새 시세가 오면 다시 채운다 */
  const bind = (fill: (chart: LiveChart) => void) => {
    fill(chart);
    fills.push(fill);
  };
  const line = (
    pane: number,
    values: (chart: LiveChart) => readonly (number | null)[] | undefined,
    color: string,
    options?: { priceFormat?: PriceFormatCustom },
  ) => {
    const s: ISeriesApi<SeriesType> = api.addSeries(
      LineSeries,
      {
        color,
        crosshairMarkerBackgroundColor: color, // 빈 자리 앞의 투명한 점에서도 표시점이 보인다
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        ...options,
      },
      pane,
    );
    bind((c) => s.setData(toLineData(c.candles, values(c) ?? [])));
    return s;
  };

  const price = api.addSeries(CandlestickSeries, {
    upColor: colors.up,
    downColor: colors.down,
    wickUpColor: colors.up,
    wickDownColor: colors.down,
    borderVisible: false,
    priceFormat: priceAxisFormat(precision, candles),
    autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
      const base = original();
      // 금액선은 일봉으로 계산해 분봉에서는 멀 수 있다. 축을 넓히면 봉이 납작해진다
      return base?.priceRange && !isIntraday(chart)
        ? {
            ...base,
            priceRange: priceRangeWith(base.priceRange, [...lines, ...mine]),
          }
        : base;
    },
  });
  // 최고·최저 글자의 자리. 자동 맞춤의 margins 로 주면 손으로 맞춘 가격축을 되살릴 때 빠져 축이 튄다
  price.priceScale().applyOptions({ scaleMargins: { top: 0.1, bottom: 0.1 } });
  if (indicators.ichimoku) {
    const { up, down, ichimoku } = colors;
    const cloud = new CloudPrimitive({
      up,
      down,
      spanA: colorOf(own, "spanA", ichimoku.spanA),
      spanB: colorOf(own, "spanB", ichimoku.spanB),
    });
    bind((c) => c.indicators.ichimoku && cloud.setData(c.indicators.ichimoku));
    price.attachPrimitive(cloud);
  }
  bind((c) => {
    price.setData(toCandleData(c.candles));
    const last = c.candles.at(-1);
    price.applyOptions({ priceLineColor: last && last.c >= last.o ? colors.upLabel : "" });
  });
  const extremes = new ExtremesPrimitive(colors, precision, {
    high: new Set(announced.keys()),
    low: new Set(paid.keys()),
  });
  bind((c) => extremes.setData(c.candles, c.current));
  price.attachPrimitive(extremes);
  const drawLine = (at: number, title: string, color: string, lineStyle: LineStyle) =>
    price.createPriceLine({
      price: at,
      color,
      lineWidth: 1,
      lineStyle,
      axisLabelVisible: true,
      title,
    });
  const drawn = new Map<DrawnLine, IPriceLine>([
    ...lines.map((line) => {
      const color = LINE_KINDS[line.kind].color[theme];
      return [line, drawLine(line.price, lineTitle(line), color, LineStyle.Dashed)] as const;
    }),
    ...mine.map((item) => {
      const title = myPriceTitle(item);
      return [item, drawLine(item.price, title, colors.mine, LineStyle.Solid)] as const;
    }),
    ...(previous === undefined
      ? []
      : [
          [
            { price: previous },
            drawLine(previous, "전일 종가", colors.band, LineStyle.Dotted),
          ] as const,
        ]),
  ]);
  if (drawn.size > 0) price.attachPrimitive(new LineLabelsPrimitive(drawn));
  const dots = [
    { days: paid.keys(), position: "belowBar", color: colors.dividend },
    { days: announced.keys(), position: "aboveBar", color: colors.earnings },
  ] as const;
  const marks = dots.flatMap(({ days, position, color }) =>
    [...days].map((time) => ({ day: time, position, color, shape: "circle" as const })),
  );
  if (marks.length > 0)
    createSeriesMarkers(
      price,
      marks
        .toSorted((a, b) => a.day.localeCompare(b.day))
        .map(({ day, ...mark }) => ({ ...mark, time: barTime(day) })),
    );
  const bars = volumeBars(lines);
  if (bars.length > 0) {
    const color = LINE_KINDS.volume_profile.color[theme];
    price.attachPrimitive(new VolumeBarsPrimitive(bars, color));
  }

  let lastPane = 0;
  const newPane = () => (lastPane += 1); // 0 은 메인 창
  const volumePane = newPane();
  const priceFormat = { type: "custom", minMove: 1, formatter: compactText } as const;
  const volume = api.addSeries(
    HistogramSeries,
    { priceFormat, lastValueVisible: false, priceLineVisible: false },
    volumePane,
  );
  volume.priceScale().applyOptions({ scaleMargins: { top: 0.3, bottom: 0 } }); // 위쪽은 이름 자리
  const names: ((index: number) => void)[] = [];
  /** 창의 왼쪽 위에 이름과 고른 봉의 값을 적는다. 라이브러리의 선 이름표는 오른쪽 끝의 최근 값을 가린다 */
  const namePane = (
    series: ISeriesApi<SeriesType>,
    rows: { color: string; text: (chart: LiveChart, index: number) => string }[],
  ) => {
    const name = createTextWatermark(series.getPane(), { horzAlign: "left", vertAlign: "top" });
    let latest = chart;
    bind((c) => (latest = c));
    names.push((index) =>
      name.applyOptions({
        lines: [
          { text: "", fontSize: 1, lineHeight: 4 }, // 경계선에서 띄운다
          ...rows.map(({ color, text }) => ({
            text: text(latest, index),
            color,
            fontSize: 12,
            lineHeight: 14,
            fontFamily: CHART_FONT,
          })),
        ],
      }),
    );
  };
  namePane(volume, [{ color: colors.text, text: (c, i) => volumeText(c, i, turnover) }]);
  bind((c) =>
    volume.setData(toVolumeData(c.candles, colors, turnover ? c.turnover?.values : undefined)),
  );
  shownOverlays(chart, colors, own, turnover).forEach(({ color, scale }, i) =>
    line(
      scale ? volumePane : 0,
      (c) => shownOverlays(c, colors, own, turnover)[i]?.values,
      color,
      scale && { priceFormat },
    ),
  );

  if (indicators.rsi) {
    const { period } = indicators.rsi;
    const color = colorOf(own, "rsi", colors.rsi);
    const rsi = line(newPane(), (c) => c.indicators.rsi?.values, color);
    namePane(rsi, [
      {
        color,
        text: (c, i) => `RSI${period} ${valueText(c.indicators.rsi?.values[i])}`,
      },
    ]);
    drawGuides(rsi, 70, 30, colors);
  }
  if (indicators.macd) {
    const m = indicators.macd;
    const fast = colorOf(own, "macd", colors.fast);
    const slow = colorOf(own, "macd_signal", colors.slow);
    // 가격보다 훨씬 작아 국내 주식도 소수 둘째 자리까지. 환율·싼 코인은 0.00 이 되지 않게 더 늘린다
    const highest = highestOf(m.macd);
    const digits = highest < 1 ? significantDigits(highest) : 2;
    const macdFormat = axisFormat(digits);
    const pane = newPane();
    const hist = api.addSeries(
      HistogramSeries,
      { priceFormat: macdFormat, priceLineVisible: false, lastValueVisible: false },
      pane,
    );
    bind((c) =>
      hist.setData(
        c.candles.map(({ t }, i) => {
          const time = barTime(t);
          const value = c.indicators.macd?.histogram[i];
          return value == null
            ? { time }
            : { time, value, color: value >= 0 ? colors.up : colors.down };
        }),
      ),
    );
    namePane(hist, [
      {
        color: fast,
        text: (c, i) => `MACD ${m.fast},${m.slow} ${valueText(c.indicators.macd?.macd[i], digits)}`,
      },
      {
        color: slow,
        text: (c, i) =>
          `시그널 ${m.signal} ${valueText(c.indicators.macd?.signal_line[i], digits)}`,
      },
    ]);
    line(pane, (c) => c.indicators.macd?.macd, fast, { priceFormat: macdFormat });
    line(pane, (c) => c.indicators.macd?.signal_line, slow, { priceFormat: macdFormat });
  }
  if (indicators.stoch) {
    const s = indicators.stoch;
    const fast = colorOf(own, "stoch_k", colors.fast);
    const slow = colorOf(own, "stoch_d", colors.slow);
    const pane = newPane();
    const k = line(pane, (c) => c.indicators.stoch?.k, fast);
    namePane(k, [
      {
        color: fast,
        text: (c, i) => `%K ${s.period},${s.smooth} ${valueText(c.indicators.stoch?.k[i])}`,
      },
      {
        color: slow,
        text: (c, i) => `%D ${s.signal} ${valueText(c.indicators.stoch?.d[i])}`,
      },
    ]);
    drawGuides(k, 80, 20, colors);
    line(pane, (c) => c.indicators.stoch?.d, slow);
  }
  if (indicators.atr) {
    const { period, values } = indicators.atr;
    const color = colorOf(own, "atr", colors.atr);
    // 마지막 값으로 정하면 거래정지로 0 에 가까워졌을 때 축이 1,000.000000 처럼 길어진다
    const digits = significantDigits(highestOf(values));
    const atr = line(newPane(), (c) => c.indicators.atr?.values, color, {
      priceFormat: axisFormat(digits),
    });
    namePane(atr, [
      {
        color,
        text: (c, i) => `ATR${period} ${valueText(c.indicators.atr?.values[i], digits)}`,
      },
    ]);
  }
  api.panes().forEach((p, i) => i > 0 && p.setStretchFactor(0.35));
  return {
    update: (next) => fills.forEach((fill) => fill(next)),
    namePanes: (index) => names.forEach((name) => name(index)),
  };
}

const highestOf = (values: readonly (number | null)[]) =>
  values.reduce<number>((max, value) => Math.max(max, Math.abs(value ?? 0)), 0);

const valueText = (value: number | null | undefined, digits = 2) =>
  value == null ? "–" : formatPrice(value, digits);

/** 소수 둘째 자리까지. 환율·싼 코인처럼 1 보다 훨씬 작으면 유효숫자 네 자리가 보이게 늘린다 */
function significantDigits(value: number): number {
  return value > 0 ? Math.min(6, Math.max(2, 3 - Math.floor(Math.log10(value)))) : 2;
}

/** 축의 숫자를 표와 같은 모양(쉼표)으로 적는다 */
function axisFormat(precision: number): PriceFormatCustom {
  return {
    type: "custom",
    minMove: 10 ** -precision,
    formatter: (value: number) => formatPrice(value, precision),
  };
}

/** 아래쪽 여백에는 음수 눈금이 생긴다. 음수였던 적이 없는 종목이면 지운다(WTI 는 2020년에 음수였다) */
function priceAxisFormat(precision: number, candles: LiveChart["candles"]): PriceFormatCustom {
  const signed = hasNegative(candles);
  return {
    ...axisFormat(precision),
    formatter: (value: number) => (value < 0 && !signed ? "" : formatPrice(value, precision)),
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
