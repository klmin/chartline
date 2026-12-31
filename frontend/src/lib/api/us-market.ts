import type { components, operations } from "@/lib/api/generated/schema";

import { apiGet } from "./client";
import { REFRESH_MS } from "./overview";

export type SectorIndexes = components["schemas"]["SectorIndexes"];
export type Leverage = components["schemas"]["Leverage"];
export type EtfGroup = components["schemas"]["EtfGroup"];
export type EtfGroupKey =
  operations["get_etfs_api_market_etfs_get"]["parameters"]["query"]["group"];
export type BreadthReport = components["schemas"]["BreadthReport"];

const PENDING_REFRESH_MS = 2_000; // 서버가 뒤에서 일봉을 받는 동안
const BREADTH_REFRESH_MS = 600_000; // 하루 한 번 바뀐다

export const usMarketQueries = {
  sectors: () => ({
    queryKey: ["market", "sectors"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<SectorIndexes>("/api/market/sectors", {}, signal),
    networkMode: "always" as const,
    refetchInterval: REFRESH_MS,
  }),
  leverage: () => ({
    queryKey: ["market", "leverage"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<Leverage>("/api/market/leverage", {}, signal),
    networkMode: "always" as const,
    refetchInterval: REFRESH_MS,
  }),
  etfs: (group: EtfGroupKey) => ({
    queryKey: ["market", "etfs", group] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<EtfGroup>("/api/market/etfs", { group }, signal),
    networkMode: "always" as const,
    refetchInterval: ({ state }: { state: { data?: EtfGroup } }) =>
      state.data?.pending ? PENDING_REFRESH_MS : REFRESH_MS,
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
