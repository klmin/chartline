import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type Dividends = components["schemas"]["Dividends"];

export const dividendQueries = {
  /** to 는 차트와 같은 날짜다. 다르면 서버가 일봉을 따로 받는다 */
  paid: (code: string, to: string) => ({
    queryKey: ["dividends", code, to] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<Dividends>(`/api/symbols/${encodeURIComponent(code)}/dividends`, { to }, signal),
    staleTime: 3_600_000,
  }),
};
