// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SymbolSearch } from "./symbol-search";

const SAMSUNG = { code: "005930.KS", name: "삼성전자", market: "KOSPI", kind: "stock" };

function renderSearch() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <SymbolSearch debounceMs={200} />
    </QueryClientProvider>,
  );
  return screen.getByRole("searchbox", { name: "종목 검색" });
}

async function type(input: HTMLElement, value: string) {
  fireEvent.change(input, { target: { value } });
  await act(() => vi.advanceTimersByTimeAsync(200)); // 디바운스
  // 응답 처리와 TanStack Query 의 알림(setTimeout 0)까지 흘려 보낸다
  for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("SymbolSearch", () => {
  it("입력이 멈춘 뒤 한 번만 검색하고 결과를 차트 링크로 보여 준다", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json([SAMSUNG]));
    vi.stubGlobal("fetch", fetchMock);
    const input = renderSearch();

    fireEvent.change(input, { target: { value: "삼" } });
    fireEvent.change(input, { target: { value: "삼성" } });
    await type(input, " 삼성 ");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0]?.[0] as URL).searchParams.get("q")).toBe("삼성");
    const link = screen.getByRole("link", { name: /삼성전자/ });
    expect(link.getAttribute("href")).toBe("/chart?code=005930.KS");
  });

  it("빈 입력은 요청하지 않는다", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await type(renderSearch(), "   ");

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("결과가 없거나 실패하면 알려 준다", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(Response.json([]))
        .mockResolvedValueOnce(new Response("", { status: 503 })),
    );
    const input = renderSearch();

    await type(input, "없는종목");
    expect(screen.getByText(/찾는 종목이 없습니다.*6자리 코드/)).toBeTruthy();

    await type(input, "실패");
    expect(screen.getByRole("alert").textContent).toBe("요청이 실패했습니다(HTTP 503)");
  });
});
