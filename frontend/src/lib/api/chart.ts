import type { QueryClient } from "@tanstack/react-query";

import type { components } from "@/lib/api/generated/schema";
import { isoDate } from "@/lib/chart-data";

import { apiGet } from "./client";
import { isNotFound } from "./error-message";
const REFRESH_MS = 300_000; // 전체 기간이라 크다. 현재가는 useQuote 가 1분마다 받는다

export type Chart = components["schemas"]["Chart"];
export type Candle = components["schemas"]["Candle"];

/** 날짜 범위. YYYY-MM-DD, 둘 다 포함. 비우면 서버 기본(오늘까지 1년) */
export type DateRange = { from?: string; to?: string };

/** indicators: 켠 지표의 쿼리 파라미터(ma=5,20 …) */
export function getChart(
  code: string,
  range: DateRange = {},
  indicators: Record<string, string> = {},
  signal?: AbortSignal,
): Promise<Chart> {
  return apiGet<Chart>(
    `/api/symbols/${encodeURIComponent(code)}/chart`,
    { ...range, ...indicators },
    signal,
  );
}

export const chartQueries = {
  /** from 부터 오늘까지. 오늘은 받을 때마다 정한다. 켜 둔 채 날이 바뀌어도 같은 차트이므로 키에 넣지 않는다 */
  daily: (code: string, from: string, indicators: Record<string, string> = {}) => {
    const queryKey = ["chart", "daily", code, from, indicators] as const;
    return {
      queryKey,
      queryFn: async ({ client, signal }: { client: QueryClient; signal: AbortSignal }) => {
        const chart = await getChart(code, { from, to: isoDate(new Date()) }, indicators, signal);
        // 제공처 장애가 빈 시세로 올 때가 있다. 보던 차트를 지우지 않게 실패로 본다
        if (chart.candles.length === 0 && client.getQueryData<Chart>(queryKey)?.candles.length)
          throw new Error("시세가 비어 있다");
        return chart;
      },
      networkMode: "always" as const, // 오프라인이면 조용히 멈추지 않고 실패로 알린다
      // 처음부터 없는 종목이면 다시 묻지 않는다
      refetchInterval: ({ state }: { state: { data?: Chart; error: Error | null } }) =>
        state.data || !isNotFound(state.error) ? REFRESH_MS : (false as const),
    };
  },
};
