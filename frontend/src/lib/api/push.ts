import type { components } from "@/lib/api/generated/schema";

import { apiGet, apiSend } from "./client";

type Subscribe = components["schemas"]["Subscribe"];

/** 서버가 알림을 보내지 않으면 404 */
export const pushInfo = (signal?: AbortSignal) =>
  apiGet<components["schemas"]["PushInfo"]>("/api/me/push", {}, signal);

export const pushQuery = (userId: string) => ({
  queryKey: ["push", userId] as const,
  queryFn: ({ signal }: { signal: AbortSignal }) => pushInfo(signal),
  staleTime: Infinity,
  retry: false,
});

export const putPush = (body: Subscribe) => apiSend<undefined>("PUT", "/api/me/push", { body });

export const deletePush = (endpoint: string) =>
  apiSend<undefined>("POST", "/api/me/push/off", { body: { endpoint } });
