import { apiBaseUrl } from "@/lib/config";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** 서버가 적은 까닭. 화면에 그대로 보이지 않고 갈래를 나누는 데만 쓴다 */
    readonly detail?: unknown,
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
  const response = await request(url, { signal, headers: { Accept: "application/json" } });
  if (!response.ok) throw failed(response);
  return (await response.json()) as T;
}

const failed = ({ status }: Response, detail?: unknown) =>
  new ApiError(status, `요청이 실패했습니다(HTTP ${status})`, detail);

async function request(url: string | URL, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init);
  } catch (error) {
    if (init.signal?.aborted && init.signal.reason?.name !== "TimeoutError") throw error;
    throw new ApiError(0, "서버에 연결하지 못했습니다");
  }
}

const SEND_TIMEOUT_MS = 20_000;

/** 바꾸는 요청. 본문이 없는 응답(204)은 undefined. accept 에 든 상태는 실패로 보지 않고 본문을 준다 */
export async function apiSend<T>(
  method: "PUT" | "POST" | "DELETE",
  path: string,
  { body, accept }: { body?: unknown; accept?: number } = {},
): Promise<{ status: number; data: T }> {
  const response = await request(apiBaseUrl() + path, {
    method,
    signal: AbortSignal.timeout(SEND_TIMEOUT_MS),
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok && response.status !== accept) {
    const answer: unknown = await response.json().catch(() => undefined);
    throw failed(response, (answer as { detail?: unknown } | undefined)?.detail);
  }
  const text = await response.text().catch(() => {
    throw new ApiError(0, "서버의 답을 끝까지 받지 못했습니다");
  });
  return { status: response.status, data: (text ? JSON.parse(text) : undefined) as T };
}
