import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type MarketOverview = components["schemas"]["MarketOverview"];

export type MarketSentiment = components["schemas"]["MarketSentiment"];
export type SentimentMarket = "us" | "kr";

export const REFRESH_MS = 60_000; // 서버 캐시와 같다(ADR 0012)

const SENTIMENT_REFRESH_MS = 600_000; // 하루 한 번 바뀐다. 실패했으면 이때 다시 받는다

export const overviewQueries = {
  market: () => ({
    queryKey: ["market", "overview"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<MarketOverview>("/api/market/overview", {}, signal),
    networkMode: "always" as const, // 오프라인이면 조용히 멈추지 않고 실패로 알린다
    refetchInterval: REFRESH_MS, // 탭이 가려져 있으면 멈춘다(TanStack Query 기본)
  }),
  sentiment: (market: SentimentMarket) => ({
    queryKey: ["market", "sentiment", market] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<MarketSentiment>("/api/market/sentiment", { market }, signal),
    networkMode: "always" as const,
    refetchInterval: SENTIMENT_REFRESH_MS,
  }),
};
