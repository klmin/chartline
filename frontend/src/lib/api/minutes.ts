import type { QueryClient } from "@tanstack/react-query";

import type { components } from "@/lib/api/generated/schema";
import { ascending } from "@/lib/minutes";

import { apiGet } from "./client";

type Schemas = components["schemas"];
export type MinuteBar = Schemas["MinuteBar"];
export type MinuteChart = Schemas["MinuteChart"];
export type Span = Schemas["Span"];

export const minuteQuery = (code: string, span: Span) => ({
  queryKey: ["minutes", code, span] as const,
  queryFn: async ({ client, signal }: { client: QueryClient; signal: AbortSignal }) => {
    const path = `/api/symbols/${encodeURIComponent(code)}/minutes`;
    const chart = await apiGet<MinuteChart>(path, { span }, signal);
    // 제공처 장애가 빈 시세로 올 때가 있다. 보던 차트를 지우지 않게 실패로 본다
    if (
      !chart.bars.length &&
      client.getQueryData<MinuteChart>(["minutes", code, span])?.bars.length
    )
      throw new Error("시세가 비어 있다");
    return { ...chart, bars: ascending(chart.bars) };
  },
  staleTime: 60_000,
  refetchInterval: 60_000,
});
