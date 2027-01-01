import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiGet } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("apiGet", () => {
  it("쿼리를 인코딩해 붙이고 undefined 는 뺀다", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiGet("/api/symbols", { q: "삼성 전자&x", limit: 5, skip: undefined });

    const url = fetchMock.mock.calls[0]?.[0] as URL;
    expect(url.pathname).toBe("/api/symbols");
    expect([...url.searchParams]).toEqual([
      ["q", "삼성 전자&x"],
      ["limit", "5"],
    ]);
  });

  it("백엔드 주소가 / 이면 화면과 같은 주소로 부른다", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("location", { href: "https://chart.example.com/chart?code=AAPL" });
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "/");

    await apiGet("/api/symbols", { q: "a" });

    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("https://chart.example.com/api/symbols?q=a");
  });

  it("실패 응답은 상태 코드를 담은 ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 422 })));

    await expect(apiGet("/x")).rejects.toMatchObject({ name: "ApiError", status: 422 });
  });

  it("네트워크 오류는 status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(apiGet("/x")).rejects.toEqual(new ApiError(0, "서버에 연결하지 못했습니다"));
  });

  it("취소(abort)는 ApiError 로 바꾸지 않는다", async () => {
    const controller = new AbortController();
    controller.abort();
    const abort = new DOMException("aborted", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));

    await expect(apiGet("/x", {}, controller.signal)).rejects.toBe(abort);
  });
});
