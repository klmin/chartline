import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type MonthlyReturns = components["schemas"]["MonthlyReturns"];

export const monthlyQueries = {
  returns: (code: string) => ({
    queryKey: ["monthly-returns", code] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<MonthlyReturns>(
        `/api/symbols/${encodeURIComponent(code)}/monthly-returns`,
        {},
        signal,
      ),
  }),
};
