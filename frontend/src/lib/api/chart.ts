import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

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
  daily: (code: string, range: DateRange, indicators: Record<string, string> = {}) => ({
    queryKey: ["chart", "daily", code, range.from ?? null, range.to ?? null, indicators] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) => getChart(code, range, indicators, signal),
  }),
};
