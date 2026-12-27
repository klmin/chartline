import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";
import { REFRESH_MS } from "./overview";

export type SymbolQuotes = components["schemas"]["SymbolQuotes"];

type Trends = components["schemas"]["Trends"];

/** 서버 캐시와 같다. 받지 못한 종목이 있으면 5분 뒤 다시 받는다 */
const trendRefreshMs = ({ state }: { state: { data?: ReadonlyMap<string, number[]> } }) =>
  state.data && [...state.data.values()].every((closes) => closes.length > 0) ? 3_600_000 : 300_000;

export const quoteQueries = {
  symbols: (codes: readonly string[]) => ({
    queryKey: ["market", "quotes", ...codes] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<SymbolQuotes>("/api/market/quotes", { codes: codes.join(",") }, signal),
    networkMode: "always" as const, // 오프라인이면 조용히 멈추지 않고 실패로 알린다
    refetchInterval: REFRESH_MS,
  }),
  /** 최근 한 달 종가. 종목 → 날짜순 종가 */
  trends: (codes: readonly string[]) => ({
    queryKey: ["market", "trends", ...codes] as const,
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const { items } = await apiGet<Trends>(
        "/api/market/trends",
        { codes: codes.join(",") },
        signal,
      );
      return new Map(items.map(({ code, closes }) => [code, closes]));
    },
    staleTime: trendRefreshMs,
    refetchInterval: trendRefreshMs,
  }),
};
