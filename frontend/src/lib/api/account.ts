import type { components } from "@/lib/api/generated/schema";
import { apiBaseUrl } from "@/lib/config";
import type { Put, Remote } from "@/lib/synced-value";

import { apiGet, apiSend } from "./client";

export type Me = components["schemas"]["Me"];
export type User = components["schemas"]["Account"];

export const loginUrl = () => `${apiBaseUrl()}/api/auth/login`;

export const meQuery = {
  queryKey: ["me"] as const,
  queryFn: ({ signal }: { signal: AbortSignal }) =>
    apiGet<Me>("/api/auth/me", {}, AbortSignal.any([signal, AbortSignal.timeout(20_000)])),
  networkMode: "always" as const,
  retry: false,
};

export type AccountApi = {
  data: () => Promise<Readonly<Record<string, Remote>>>;
  put: (userId: string, ...args: Parameters<Put>) => ReturnType<Put>;
};

export const accountApi: AccountApi = {
  data: () => apiGet("/api/me/data", {}, AbortSignal.timeout(20_000)),
  put: async (userId, kind, value, version) => {
    const { status, data } = await apiSend<Remote>("PUT", `/api/me/data/${kind}`, {
      body: { user_id: userId, value, version },
      accept: 409,
    });
    return { ...data, conflict: status === 409 };
  },
};

export const logout = () =>
  apiSend<components["schemas"]["LoggedOut"]>("POST", "/api/auth/logout").then(({ data }) => data);

/** 다른 탭에서 다른 사람으로 바뀌었으면 지우지 않고 401 이다 */
export const deleteMyData = (userId: string) =>
  apiSend<undefined>("DELETE", `/api/me?user_id=${encodeURIComponent(userId)}`);
