import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type EconomicCalendar = components["schemas"]["EconomicCalendar"];
export type Indicator = components["schemas"]["Indicator"];
export type Reading = components["schemas"]["Reading"];
export type RateDecision = components["schemas"]["RateDecision"];

const REFRESH_MS = 600_000; // 발표 직후에 서버가 다시 받는 간격

export const economyQueries = {
  calendar: () => ({
    queryKey: ["market", "calendar"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<EconomicCalendar>("/api/market/calendar", {}, signal),
    networkMode: "always" as const,
    refetchInterval: REFRESH_MS,
  }),
};
