import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";
import { REFRESH_MS } from "./overview";

export type SymbolQuotes = components["schemas"]["SymbolQuotes"];

type Trends = components["schemas"]["Trends"];
export type Standings = components["schemas"]["Standings"];
export type WatchStanding = Standings["items"][number];
type TrailingDividends = components["schemas"]["TrailingDividends"];

/** 1시간마다. 요청이 실패했거나 받지 못한 종목이 있으면 서버가 다시 받는 5분 뒤에 */
const refreshMs =
  <T>(known: (value: T) => boolean) =>
  ({ state }: { state: { status: string; data?: ReadonlyMap<string, T> } }) =>
    state.status === "success" && state.data && [...state.data.values()].every(known)
      ? 3_600_000
      : 300_000;
const trendRefreshMs = refreshMs<number[]>((closes) => closes.length > 0);
const standingRefreshMs = refreshMs<WatchStanding>(({ failed }) => !failed);
const dividendRefreshMs = refreshMs<number | null>((trailing) => trailing !== null);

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
  /** RSI 와 이동평균·52주 고점까지의 거리. 종목 → 상태 */
  standings: (codes: readonly string[]) => ({
    queryKey: ["market", "standings", ...codes] as const,
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const { items } = await apiGet<Standings>(
        "/api/market/standings",
        { codes: codes.join(",") },
        signal,
      );
      return new Map(items.map((item) => [item.code, item]));
    },
    staleTime: standingRefreshMs,
    refetchInterval: standingRefreshMs,
  }),
  /** 최근 1년의 한 주 배당금. 종목 → 금액(배당이 없으면 0, 모르면 null) */
  trailingDividends: (codes: readonly string[]) => ({
    queryKey: ["market", "dividends", ...codes] as const,
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const { items } = await apiGet<TrailingDividends>(
        "/api/market/dividends",
        { codes: codes.join(",") },
        signal,
      );
      return new Map(items.map(({ code, trailing }) => [code, trailing]));
    },
    staleTime: dividendRefreshMs,
    refetchInterval: dividendRefreshMs,
  }),
};
