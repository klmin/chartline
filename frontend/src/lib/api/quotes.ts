import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";
import { REFRESH_MS } from "./overview";

export type SymbolQuotes = components["schemas"]["SymbolQuotes"];

export const quoteQueries = {
  symbols: (codes: readonly string[]) => ({
    queryKey: ["market", "quotes", ...codes] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<SymbolQuotes>("/api/market/quotes", { codes: codes.join(",") }, signal),
    networkMode: "always" as const, // 오프라인이면 조용히 멈추지 않고 실패로 알린다
    refetchInterval: REFRESH_MS,
  }),
};
