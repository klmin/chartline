import type { components } from "@/lib/api/generated/schema";

import { ApiError, apiGet } from "./client";

type Schemas = components["schemas"];
export type FeedInfo = Schemas["FeedInfo"];
export type Filings = Schemas["Filings"];
export type RecentFilings = Schemas["RecentFilings"];
export type Financials = Schemas["Financials"];
export type News = Schemas["News"];

/** 30분마다. 받지 못한 종목이 있으면 5분 뒤에 */
const recentRefreshMs = ({
  state: { status, data },
}: {
  state: { status: string; data?: RecentFilings };
}) => (status === "success" && data?.failed === 0 ? 1_800_000 : 300_000);

type Signal = { signal: AbortSignal };

const symbolPath = (code: string) => `/api/symbols/${encodeURIComponent(code)}`;

export const feedQueries = {
  /** 서버에 키가 있는 것 */
  info: {
    queryKey: ["feeds"] as const,
    queryFn: ({ signal }: Signal) => apiGet<FeedInfo>("/api/feeds", {}, signal),
    staleTime: Infinity,
    retry: 1,
  },
  filings: (code: string) => ({
    queryKey: ["feeds", "filings", code] as const,
    queryFn: ({ signal }: Signal) => apiGet<Filings>(`${symbolPath(code)}/filings`, {}, signal),
    staleTime: 600_000,
  }),
  /** 정기보고서를 내지 않는 종목이면 null */
  financials: (code: string) => ({
    queryKey: ["feeds", "financials", code] as const,
    queryFn: ({ signal }: Signal) =>
      apiGet<Financials>(`${symbolPath(code)}/financials`, {}, signal).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }),
    staleTime: 3_600_000,
    retry: 1,
  }),
  /** 여러 국내 종목의 최근 공시 */
  recentFilings: (codes: readonly string[]) => ({
    queryKey: ["feeds", "recent-filings", ...codes] as const,
    queryFn: ({ signal }: Signal) =>
      apiGet<RecentFilings>("/api/market/filings", { codes: codes.join(",") }, signal),
    staleTime: recentRefreshMs,
    refetchInterval: recentRefreshMs,
  }),
  /** 부를 때마다 제공처의 하루 한도를 쓴다. 다시 시도하거나 탭으로 돌아왔다고 다시 부르지 않는다 */
  news: (code: string) => ({
    queryKey: ["feeds", "news", code] as const,
    queryFn: ({ signal }: Signal) => apiGet<News>(`${symbolPath(code)}/news`, {}, signal),
    staleTime: 600_000,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  }),
};
