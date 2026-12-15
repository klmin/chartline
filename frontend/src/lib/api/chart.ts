import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type Chart = components["schemas"]["Chart"];
export type Candle = components["schemas"]["Candle"];

/** 날짜 범위. YYYY-MM-DD, 둘 다 포함. 비우면 서버 기본(오늘까지 1년) */
export type DateRange = { from?: string; to?: string };

export function getChart(
  code: string,
  range: DateRange = {},
  signal?: AbortSignal,
): Promise<Chart> {
  return apiGet<Chart>(`/api/symbols/${encodeURIComponent(code)}/chart`, range, signal);
}

export const chartQueries = {
  daily: (code: string, range: DateRange) => ({
    queryKey: ["chart", "daily", code, range.from ?? null, range.to ?? null] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) => getChart(code, range, signal),
  }),
};
