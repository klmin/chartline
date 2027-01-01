import type { components, operations } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type Ranking = components["schemas"]["Ranking"];
export type KoreaBreadth = components["schemas"]["KoreaBreadth"];
export type SymbolProfile = components["schemas"]["SymbolProfile"];
export type RankingQuery = operations["get_ranking_api_market_ranking_get"]["parameters"]["query"];

const REFRESH_MS = 120_000; // 서버는 미국을 5분, 국내를 3시간 둔다

export const rankingQueries = {
  list: ({ market, by }: RankingQuery) => ({
    queryKey: ["ranking", market, by] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<Ranking>("/api/market/ranking", { market, by }, signal),
    networkMode: "always" as const,
    refetchInterval: REFRESH_MS,
  }),
  koreaBreadth: () => ({
    queryKey: ["ranking", "korea-breadth"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<KoreaBreadth>("/api/market/korea-breadth", {}, signal),
    networkMode: "always" as const,
    refetchInterval: 600_000, // 하루 한 번 바뀐다
  }),
  profile: (code: string) => ({
    queryKey: ["profile", code] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<SymbolProfile>(`/api/symbols/${encodeURIComponent(code)}/profile`, {}, signal),
    staleTime: 3_600_000,
  }),
};
