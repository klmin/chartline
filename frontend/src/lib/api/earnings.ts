import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type Earnings = components["schemas"]["Earnings"];
export type EarningsSchedule = components["schemas"]["EarningsSchedule"];

/** 1시간마다. 요청이 실패했거나 받지 못한 종목이 있으면 5분 뒤에 */
const scheduleRefreshMs = ({
  state: { status, data },
}: {
  state: { status: string; data?: EarningsSchedule };
}) =>
  status === "success" && data?.items.every((item) => !item.failed && !item.ex_dividend_failed)
    ? 3_600_000
    : 300_000;

export const earningsQueries = {
  dates: (code: string) => ({
    queryKey: ["earnings", code] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<Earnings>(`/api/symbols/${encodeURIComponent(code)}/earnings`, {}, signal),
    staleTime: 3_600_000,
  }),
  /** 여러 종목의 다음 발표일 */
  schedule: (codes: readonly string[]) => ({
    queryKey: ["earnings", "schedule", ...codes] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<EarningsSchedule>("/api/market/earnings", { codes: codes.join(",") }, signal),
    networkMode: "always" as const, // PC 앱은 인터넷이 끊겨도 제 서버에 묻는다
    staleTime: scheduleRefreshMs,
    refetchInterval: scheduleRefreshMs,
  }),
};
