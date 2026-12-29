import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type Earnings = components["schemas"]["Earnings"];

export const earningsQueries = {
  dates: (code: string) => ({
    queryKey: ["earnings", code] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<Earnings>(`/api/symbols/${encodeURIComponent(code)}/earnings`, {}, signal),
    staleTime: 3_600_000,
  }),
};
