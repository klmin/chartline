import { keepPreviousData } from "@tanstack/react-query";

import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

export type VisitStats = components["schemas"]["VisitStats"];
export type VisitLogPage = components["schemas"]["VisitLogPage"];

/** 관리자만 받는다. 아니면 404 다(ADR 0045) */
export const visitQueries = {
  stats: (days: number) => ({
    queryKey: ["admin", "visits", days] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<VisitStats>("/api/admin/visits", { days }, signal),
    placeholderData: keepPreviousData<VisitStats>, // 기간을 바꾸는 동안 화면이 비지 않게
    retry: false,
  }),
  logs: (before: number | undefined) => ({
    queryKey: ["admin", "visit-logs", before] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      apiGet<VisitLogPage>("/api/admin/visit-logs", { before }, signal),
    placeholderData: keepPreviousData<VisitLogPage>,
    retry: false,
  }),
};
