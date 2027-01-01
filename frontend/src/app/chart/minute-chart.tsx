import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type Ref, useMemo } from "react";

import type { MarketSymbol } from "@/lib/api/symbols";
import { errorMessage } from "@/lib/api/error-message";
import { type Minutes, minuteQuery } from "@/lib/api/minutes";
import type { IndicatorColors } from "@/lib/indicators";
import { minuteChart } from "@/lib/minutes";
import type { MyPrice } from "@/lib/my-prices";
import type { PriceLine } from "@/lib/price-lines";

import { PriceChart, type PriceChartHandle } from "./price-chart";

const VIEW = { bars: 120 }; // 처음에 보이는 봉 수. 나머지는 끌거나 줄여서 본다

/** 최근 분봉(ADR 0055). 일봉과 같은 차트에 그리고, 지표는 이 봉으로 계산한다 */
export function MinuteView({
  symbol,
  minutes,
  indicators,
  precision,
  ref,
  ...drawn
}: {
  symbol: MarketSymbol;
  minutes: Minutes;
  /** 켠 지표의 쿼리 */
  indicators: Record<string, string>;
  colors: IndicatorColors;
  /** 일봉으로 계산한 금액선 */
  lines: readonly PriceLine[];
  mine: readonly MyPrice[];
  precision: number;
  ref: Ref<PriceChartHandle>;
}) {
  const { data, error } = useQuery({
    ...minuteQuery(symbol.code, minutes, indicators),
    placeholderData: keepPreviousData, // 새 봉을 받는 동안 보던 차트를 둔다
  });
  const chart = useMemo(() => data && minuteChart(symbol, data), [symbol, data]);

  if (!chart)
    return error ? (
      <p role="alert">{errorMessage(error, "분봉을 불러오지 못했습니다")}</p>
    ) : (
      <p>불러오는 중…</p>
    );
  return (
    <>
      {error && <p role="status">새 시세를 받지 못해 마지막으로 받은 것을 보입니다.</p>}
      {chart.candles.length === 0 ? (
        <p>최근 거래를 받지 못했습니다. 더 긴 봉을 골라 보세요.</p>
      ) : (
        <PriceChart
          key={chart.interval} // 봉의 길이가 바뀌면 보던 구간과 가격축을 새로 맞춘다
          ref={ref}
          chart={chart}
          view={VIEW}
          precision={precision}
          {...drawn}
        />
      )}
      <p className="muted">
        거래소 현지 시각 · 정규장만 · 배당 미반영 · 1분마다 새로 받는 지연 시세
      </p>
    </>
  );
}
