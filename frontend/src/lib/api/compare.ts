import type { components } from "@/lib/api/generated/schema";

import type { DateRange } from "./chart";
import { apiGet } from "./client";

export type Comparison = components["schemas"]["Comparison"];
export type ComparedSymbol = Comparison["items"][number];

export const compareQueries = {
  returns: (codes: readonly string[], range: DateRange) => ({
    queryKey: ["compare", codes, range.from ?? null, range.to ?? null] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<Comparison>("/api/compare", { codes: codes.join(","), ...range }, signal),
  }),
};
