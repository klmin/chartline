import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type FedRates = components["schemas"]["FedRates"];

const REFRESH_MS = 600_000; // 서버가 선물 시세와 보도자료를 다시 받는 간격

export const ratesQueries = {
  fed: () => ({
    queryKey: ["market", "rates"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<FedRates>("/api/market/rates", {}, signal),
    networkMode: "always" as const,
    refetchInterval: REFRESH_MS,
  }),
};
