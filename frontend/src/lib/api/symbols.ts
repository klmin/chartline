import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

/** 종목. code 는 시세 제공처 형식(005930.KS, AAPL, CL=F) */
export type MarketSymbol = components["schemas"]["Symbol"];

export const SYMBOL_QUERY_MAX = 50;

export function searchSymbols(
  q: string,
  limit = 20,
  signal?: AbortSignal,
): Promise<MarketSymbol[]> {
  return apiGet<MarketSymbol[]>("/api/symbols", { q, limit }, signal);
}

export const symbolQueries = {
  search: (q: string) => ({
    queryKey: ["symbols", "search", q] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) => searchSymbols(q, 20, signal),
  }),
};
