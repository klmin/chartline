import type { QueryClient } from "@tanstack/react-query";

import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

type Schemas = components["schemas"];
export type MinuteChart = Schemas["MinuteChart"];
/** 봉 하나의 길이(분) */
export type Minutes = Schemas["Minutes"];

/** indicators: 켠 지표의 쿼리 파라미터(ma=5,20 …) */
export const minuteQuery = (
  code: string,
  minutes: Minutes,
  indicators: Record<string, string> = {},
) => {
  const queryKey = ["minutes", code, minutes, indicators] as const;
  return {
    queryKey,
    queryFn: async ({ client, signal }: { client: QueryClient; signal: AbortSignal }) => {
      const path = `/api/symbols/${encodeURIComponent(code)}/minutes`;
      const chart = await apiGet<MinuteChart>(
        path,
        { minutes: String(minutes), ...indicators },
        signal,
      );
      // 제공처 장애가 빈 시세로 올 때가 있다. 보던 차트를 지우지 않게 실패로 본다
      if (!chart.bars.length && client.getQueryData<MinuteChart>(queryKey)?.bars.length)
        throw new Error("시세가 비어 있다");
      return chart;
    },
    staleTime: 60_000,
    refetchInterval: 60_000,
  };
};
