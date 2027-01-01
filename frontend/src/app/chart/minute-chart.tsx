import { useQuery } from "@tanstack/react-query";
import {
  CandlestickSeries,
  createChart,
  CrosshairMode,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
  type LogicalRange,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";

import { errorMessage } from "@/lib/api/error-message";
import { type MinuteBar, minuteQuery, type Span } from "@/lib/api/minutes";
import { CHART_COLORS, CHART_FONT, type ChartColors } from "@/lib/chart-colors";
import { compactText } from "@/lib/day-info";
import { useTheme } from "@/lib/hooks/use-theme";
import { barText, wallClock } from "@/lib/minutes";
import { formatPrice } from "@/lib/price-lines";

import { pinchZoom } from "./pinch";
import { MIN_BAR_SPACING } from "./price-chart";

const SPANS: { key: Span; label: string }[] = [
  { key: "1d", label: "1일" },
  { key: "5d", label: "5일" },
  { key: "1mo", label: "1개월" },
];

/** 최근 분봉(ADR 0051). 지표와 금액선은 일봉으로 계산한 것이라 여기에 그리지 않는다 */
export function MinuteView({ code, precision }: { code: string; precision: number }) {
  const [span, setSpan] = useState<Span>("1d");
  const { data, error } = useQuery(minuteQuery(code, span));
  return (
    <>
      <div role="group" aria-label="분봉 기간" className="segments">
        {SPANS.map(({ key, label }) => (
          <button key={key} type="button" aria-pressed={key === span} onClick={() => setSpan(key)}>
            {label}
          </button>
        ))}
      </div>
      {error && data && <p role="status">새 시세를 받지 못해 마지막으로 받은 것을 보입니다.</p>}
      {!data ? (
        error ? (
          <p role="alert">{errorMessage(error, "분봉을 불러오지 못했습니다")}</p>
        ) : (
          <p>불러오는 중…</p>
        )
      ) : data.bars.length === 0 ? (
        <p>이 기간의 거래를 받지 못했습니다. 쉬는 날이면 더 긴 기간을 골라 보세요.</p>
      ) : (
        <>
          <MinuteChart key={span} bars={data.bars} precision={precision} />
          <p className="muted">
            {data.minutes === 60 ? "1시간" : `${data.minutes}분`}봉 · 거래소 현지 시각 · 정규장만 ·
            배당 미반영 · 1분마다 새로 받는 지연 시세 · 출처 {data.source}. 지표와 금액선은 일봉부터
            그립니다.
          </p>
        </>
      )}
    </>
  );
}

type Drawn = { api: IChartApi; price: ISeriesApi<"Candlestick">; volume?: ISeriesApi<"Histogram"> };

function MinuteChart({ bars, precision }: { bars: MinuteBar[]; precision: number }) {
  const container = useRef<HTMLDivElement>(null);
  const drawn = useRef<Drawn>(null);
  const fitted = useRef<Drawn>(null);
  const seen = useRef<LogicalRange>(null); // 테마를 바꾸면 새로 그리므로 보던 자리를 되살린다
  const colors = CHART_COLORS[useTheme()];
  const [hovered, setHovered] = useState<number>();
  const hasVolume = bars.some(({ v }) => v);

  useEffect(() => {
    const element = container.current!;
    const api = createChart(element, {
      layout: {
        background: { color: colors.background },
        textColor: colors.text,
        fontFamily: CHART_FONT,
        panes: { separatorColor: colors.separator },
        attributionLogo: false, // 출처 문구와 링크는 모든 화면의 아래쪽(layout.tsx)에 있다
      },
      grid: { vertLines: { color: colors.grid }, horzLines: { color: colors.grid } },
      crosshair: { mode: CrosshairMode.Normal },
      autoSize: true,
      handleScale: { pinch: false }, // pinchZoom 이 맡는다
      localization: { locale: "ko-KR", dateFormat: "yyyy-MM-dd" },
      timeScale: {
        borderVisible: false,
        timeVisible: true,
        secondsVisible: false,
        minBarSpacing: MIN_BAR_SPACING,
      },
      rightPriceScale: { borderVisible: false, entireTextOnly: true },
    });
    drawn.current = {
      api,
      price: api.addSeries(CandlestickSeries, {
        upColor: colors.up,
        downColor: colors.down,
        wickUpColor: colors.up,
        wickDownColor: colors.down,
        borderVisible: false,
        priceFormat: {
          type: "custom",
          formatter: (value: number) => formatPrice(value, precision),
          minMove: 10 ** -precision,
        },
      }),
      volume: hasVolume
        ? api.addSeries(
            HistogramSeries,
            {
              priceFormat: { type: "custom", formatter: compactText, minMove: 1 },
              priceLineVisible: false,
              lastValueVisible: false,
            },
            1,
          )
        : undefined,
    };
    if (hasVolume) {
      api.panes()[0]?.setStretchFactor(4);
      api.panes()[1]?.setStretchFactor(1);
    }
    api.subscribeCrosshairMove(({ logical }) => setHovered(logical ?? undefined));
    const pinch = pinchZoom(element, api.timeScale());
    return () => {
      pinch.detach();
      if (fitted.current === drawn.current) seen.current = api.timeScale().getVisibleLogicalRange();
      drawn.current = null;
      api.remove();
    };
  }, [colors, hasVolume, precision]);

  // 1분마다 값만 바뀐다. 처음 그릴 때만 화면에 맞추고 그 뒤로는 보던 자리를 둔다
  useEffect(() => {
    const now = drawn.current!;
    now.price.setData(
      bars.map((bar) => ({
        time: wallClock(bar),
        open: bar.o,
        high: bar.h,
        low: bar.l,
        close: bar.c,
      })),
    );
    now.volume?.setData(toVolumes(bars, colors));
    if (fitted.current !== now) {
      const scale = now.api.timeScale();
      if (seen.current) scale.setVisibleLogicalRange(seen.current);
      else scale.fitContent();
    }
    fitted.current = now;
  }, [bars, colors, hasVolume, precision]);

  const shown = bars[hovered ?? -1] ?? bars.at(-1)!;
  return (
    <div className="price-chart">
      <p className="minute-info">{barText(shown, (value) => formatPrice(value, precision))}</p>
      <div ref={container} role="img" aria-label="분봉 차트" />
    </div>
  );
}

const toVolumes = (bars: MinuteBar[], { up, down }: Pick<ChartColors, "up" | "down">) =>
  bars.flatMap((bar) =>
    bar.v ? [{ time: wallClock(bar), value: bar.v, color: bar.c >= bar.o ? up : down }] : [],
  );
