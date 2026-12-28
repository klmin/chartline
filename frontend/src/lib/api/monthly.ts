import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type MonthlyReturns = components["schemas"]["MonthlyReturns"];

export const monthlyQueries = {
  /** to 는 차트와 같은 날짜다. 다르면 서버가 일봉을 따로 받는다 */
  returns: (code: string, to: string) => ({
    queryKey: ["monthly-returns", code, to] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<MonthlyReturns>(
        `/api/symbols/${encodeURIComponent(code)}/monthly-returns`,
        { to },
        signal,
      ),
    staleTime: 3_600_000, // 달마다의 값이라 자주 다시 받지 않는다
  }),
};
