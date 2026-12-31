import { apiBaseUrl } from "@/lib/config";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Query = Record<string, string | number | undefined>;

/** 백엔드 GET. 실패하면 ApiError(네트워크 오류는 status 0). */
export async function apiGet<T>(path: string, query: Query = {}, signal?: AbortSignal): Promise<T> {
  const url = new URL(apiBaseUrl() + path, globalThis.location?.href);
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }
  let response: Response;
  try {
    response = await fetch(url, { signal, headers: { Accept: "application/json" } });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "서버에 연결하지 못했습니다");
  }
  if (!response.ok)
    throw new ApiError(response.status, `요청이 실패했습니다(HTTP ${response.status})`);
  return (await response.json()) as T;
}
