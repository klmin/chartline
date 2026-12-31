// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { SymbolProfile } from "@/lib/api/ranking";

import { SymbolInfo } from "./symbol-info";

const APPLE: SymbolProfile = {
  code: "AAPL",
  source: "Yahoo Finance",
  currency: "USD",
  at: "2026-12-31T17:30:58Z",
  stale: false,
  market_cap: 4_888_480_710_656,
  market_cap_rank: 1,
  outside: null,
  per: 37.46,
  pbr: null,
  shares: 14_532_182_000,
};
const NEXT = { date: "2027-01-28", days_left: 28, estimated: true };

function show(
  code: string,
  profile: SymbolProfile | number,
  next: typeof NEXT | null | "loading" = NEXT,
) {
  const fetchMock = vi.fn(async (url: URL) => {
    if (url.pathname.endsWith("/dividends"))
      return Response.json({ trailing: 1.06, trailing_yield: 0.00315 });
    return typeof profile === "number"
      ? new Response(null, { status: profile })
      : Response.json(profile);
  });
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container } = render(
    <QueryClientProvider client={client}>
      <SymbolInfo
        code={code}
        to="2026-12-31"
        next={next === "loading" ? undefined : next}
        earningsFailed={false}
      />
    </QueryClientProvider>,
  );
  return { fetchMock, container };
}
const valueOf = (name: string) => screen.queryByText(name)?.nextElementSibling?.textContent;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("미국 주식의 값을 보이고 모르는 값은 그렇다고 적는다", async () => {
  show("AAPL", APPLE);
  await waitFor(() => expect(valueOf("시가총액")).toBe("4.9조달러미국 1위"));
  expect(valueOf("PER")).toBe("37.5배");
  await waitFor(() => expect(valueOf("배당수익률")).toBe("0.32%"));
  expect(valueOf("다음 실적 발표")).toBe("2027-01-28(예상)28일 뒤");
  expect(valueOf("PBR")).toBe("제공되지 않음");
  expect(screen.getByText(/^지연 시세 .* 출처 Yahoo Finance$/)).toBeTruthy();
  expect(valueOf("상장주식수")).toBe("145.3억주");
  expect(screen.getByRole("link", { name: "야후 뉴스", hidden: true })).toBeTruthy();
});

it("국내에는 PER, PBR, 배당수익률 칸이 없다", async () => {
  const korea = { ...APPLE, currency: "KRW" as const, per: null, market_cap_rank: null };
  const { fetchMock } = show("005930.KS", { ...korea, outside: 100, at: "2026-12-30" });
  await waitFor(() => expect(valueOf("시가총액")).toBe("4.9조원국내 100위 밖"));
  for (const name of ["PER", "PBR", "배당수익률"]) expect(valueOf(name)).toBeUndefined();
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it("받지 못해도 실적일과 바깥 링크는 남긴다", async () => {
  show("005930.KS", 503);
  await waitFor(() => expect(valueOf("시가총액")).toBe("제공되지 않음"));
  expect(screen.getByText(/인증키가 있어야 보입니다/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "DART 공시", hidden: true })).toBeTruthy();
});

it("다른 나라의 주식은 실적일만 보이고 회사 값을 묻지 않는다", () => {
  const { fetchMock } = show("7203.T", 404);
  expect(valueOf("다음 실적 발표")).toContain("2027-01-28");
  expect(valueOf("시가총액")).toBeUndefined();
  expect(fetchMock).not.toHaveBeenCalled();
  cleanup();
  expect(show("7203.T", 404, null).container.textContent).toBe("");
});

it("다음 실적 발표를 받는 동안에는 제공되지 않는다고 하지 않는다", () => {
  show("AAPL", 502, "loading");
  expect(valueOf("다음 실적 발표")).toBe("…");
  cleanup();
  show("AAPL", 502, null);
  expect(valueOf("다음 실적 발표")).toBe("제공되지 않음");
});
