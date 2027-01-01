import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

type Schemas = components["schemas"];
export type MinuteBar = Schemas["MinuteBar"];
export type MinuteChart = Schemas["MinuteChart"];
export type Span = Schemas["Span"];

export const minuteQuery = (code: string, span: Span) => ({
  queryKey: ["minutes", code, span] as const,
  queryFn: ({ signal }: { signal: AbortSignal }) =>
    apiGet<MinuteChart>(`/api/symbols/${encodeURIComponent(code)}/minutes`, { span }, signal),
  staleTime: 60_000,
  refetchInterval: 60_000,
});
