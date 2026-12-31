import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";
import { REFRESH_MS } from "./overview";

export type MarketSectors = components["schemas"]["MarketSectors"];
export type BreadthReport = components["schemas"]["BreadthReport"];

const BREADTH_REFRESH_MS = 600_000; // 하루 한 번 바뀐다

export const usMarketQueries = {
  sectors: () => ({
    queryKey: ["market", "sectors"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<MarketSectors>("/api/market/sectors", {}, signal),
    networkMode: "always" as const,
    refetchInterval: REFRESH_MS,
  }),
  breadth: () => ({
    queryKey: ["market", "breadth"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<BreadthReport>("/api/market/breadth", {}, signal),
    networkMode: "always" as const,
    // 서버가 처음 계산하는 동안에는 자주 묻는다
    refetchInterval: ({ state }: { state: { data?: BreadthReport } }) =>
      state.data?.breadth ? BREADTH_REFRESH_MS : REFRESH_MS,
  }),
};
