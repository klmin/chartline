import type { components } from "@/lib/api/generated/schema";

import { apiGet, apiSend } from "./client";

type Schemas = components["schemas"];
export type CommunityInfo = Schemas["CommunityInfo"];
export type PostSummary = Schemas["PostSummary"];
export type PostPage = Schemas["PostPage"];
export type PostDetail = Schemas["PostDetail"];
export type CommentItem = Schemas["CommentItem"];
export type CommentPage = Schemas["CommentPage"];
export type PostAuthor = Schemas["Author"];
export type Refusal = Schemas["Refusal"];
export type ReportReason = Schemas["Reason"];
export type ReportedItem = Schemas["ReportedItem"];
export type Ban = Schemas["Ban"];
export type Sort = Schemas["Sort"];
export type Target = Schemas["Target"];

type Signal = { signal: AbortSignal };

const BASE = "/api/community";
const ADMIN = "/api/admin/community";

export const communityQueries = {
  /** 켜져 있는지. 꺼진 서버에서는 메뉴에 넣지 않는다 */
  info: {
    queryKey: ["community", "info"] as const,
    queryFn: ({ signal }: Signal) => apiGet<CommunityInfo>(BASE, {}, signal),
    staleTime: Infinity,
    retry: 1,
  },
  posts: (sort: Sort, symbol?: string) => ({
    queryKey: ["community", "posts", sort, symbol] as const,
    queryFn: ({ signal, pageParam }: Signal & { pageParam: string | undefined }) =>
      apiGet<PostPage>(`${BASE}/posts`, { sort, symbol, cursor: pageParam }, signal),
    staleTime: 0, // 글을 보거나 쓰고 돌아오면 수가 바뀌어 있다
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page: PostPage) => page.next_cursor ?? undefined,
  }),
  post: (id: string) => ({
    queryKey: ["community", "post", id] as const,
    queryFn: ({ signal }: Signal) => apiGet<PostDetail>(`${BASE}/posts/${id}`, {}, signal),
    staleTime: 0, // 보는 사람마다 답이 다르다
    retry: false,
  }),
  comments: (id: string) => ({
    queryKey: ["community", "post", id, "comments"] as const,
    queryFn: ({ signal, pageParam }: Signal & { pageParam: number }) =>
      apiGet<CommentPage>(`${BASE}/posts/${id}/comments`, { after: pageParam }, signal),
    staleTime: 0,
    initialPageParam: 0,
    getNextPageParam: (page: CommentPage) => page.next_after ?? undefined,
  }),
  /** 관리자만 받는다. 아니면 404 다 */
  reports: {
    queryKey: ["admin", "community", "reports"] as const,
    queryFn: ({ signal }: Signal) => apiGet<ReportedItem[]>(`${ADMIN}/reports`, {}, signal),
    retry: false,
  },
  bans: {
    queryKey: ["admin", "community", "bans"] as const,
    queryFn: ({ signal }: Signal) => apiGet<Ban[]>(`${ADMIN}/bans`, {}, signal),
    retry: false,
  },
};

const send = <T>(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown) =>
  apiSend<T>(method, path, { body }).then(({ data }) => data);

/** userId 는 화면에 보이는 사람. 다른 탭에서 계정을 바꿨으면 401 이다 */
export const communityApi = {
  write: (userId: string, post: { title: string; body: string; symbol: string | null }) =>
    send<Schemas["Created"]>("POST", `${BASE}/posts`, { ...post, user_id: userId }),
  comment: (userId: string, postId: number, body: string) =>
    send<Schemas["Created"]>("POST", `${BASE}/posts/${postId}/comments`, { user_id: userId, body }),
  vote: (userId: string, postId: number, value: number) =>
    send<Schemas["Votes"]>("PUT", `${BASE}/posts/${postId}/vote`, { user_id: userId, value }),
  view: (postId: number) => send<undefined>("POST", `${BASE}/posts/${postId}/view`),
  report: (userId: string, target: Target, id: number, reason: ReportReason) =>
    send<undefined>("POST", `${BASE}/${target}s/${id}/reports`, { user_id: userId, reason }),
  remove: (userId: string, target: Target, id: number) =>
    send<undefined>("DELETE", `${BASE}/${target}s/${id}?user_id=${encodeURIComponent(userId)}`),
  resolve: (target: Target, id: number, answer: { remove: boolean; ban: boolean }) =>
    send<undefined>("POST", `${ADMIN}/${target}s/${id}`, answer),
  unban: (userId: string) => send<undefined>("DELETE", `${ADMIN}/bans/${userId}`),
};
