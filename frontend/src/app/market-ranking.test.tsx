// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { Ranking } from "@/lib/api/ranking";

import { MarketRanking } from "./market-ranking";

let search = "";
vi.mock("next/navigation", () => ({
  usePathname: () => "/ranking",
  useSearchParams: () => new URLSearchParams(search),
}));

const RANKING: Ranking = {
  market: "us",
  by: "market_cap",
  source: "Yahoo Finance",
  currency: "USD",
  at: "2026-12-31T17:30:58Z",
  stale: false,
  items: Array.from({ length: 100 }, (_, i) => ({
    rank: i + 1,
    code: `S${String.fromCharCode(65 + (i % 26), 65 + Math.floor(i / 26))}`,
    name: `회사 ${i + 1}`,
    price: 278.535,
    change_rate: i === 0 ? -0.0125 : null,
    value: 3_420_000_000_000,
    others: i === 0 ? ["GOOG"] : [],
  })),
};

function show(query: string, response: () => Response) {
  search = query;
  const fetchMock = vi.fn(async (url: URL) => (void url, response()));
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MarketRanking />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const rows = () => screen.getAllByRole("row").length - 1;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("50개를 먼저 보이고 나머지를 편다", async () => {
  const fetchMock = show("market=us&by=market_cap", () => Response.json(RANKING));
  const name = await screen.findByText("회사 1");
  const link = name.closest("a")!;
  expect(link.getAttribute("href")).toBe("/chart?code=SAA");
  expect(link.closest("tr")!.textContent).toContain("GOOG");
  expect(link.closest("tr")!.textContent).toContain("-1.25%");
  expect(link.closest("tr")!.textContent).toContain("3.4조달러");
  expect(String(fetchMock.mock.calls[0]![0])).toContain("market=us&by=market_cap");
  expect(rows()).toBe(50);
  fireEvent.click(screen.getByRole("button", { name: "50개 더 보기" }));
  expect(rows()).toBe(100);
  expect(screen.getByText(/지연 시세/)).toBeTruthy();
});

it("거래대금은 어림이라고 적고, 고른 것을 주소에 남긴다", async () => {
  const replace = vi.spyOn(window.history, "replaceState");
  show("by=이상한값", () => Response.json({ ...RANKING, by: "turnover" }));
  expect(await screen.findByText("어림")).toBeTruthy();
  expect(screen.getByText(/^거래대금은 어림값이라.*매매 신호가 아닙니다/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "거래대금" }).getAttribute("aria-pressed")).toBe(
    "true",
  );
  fireEvent.click(screen.getByRole("button", { name: "국내" }));
  expect(replace).toHaveBeenCalledWith(null, "", "/ranking?market=kr&by=turnover");
});

it("국내는 기준 날짜와 출처를 적는다", async () => {
  show("market=kr&by=turnover", () =>
    Response.json({
      ...RANKING,
      market: "kr",
      by: "turnover",
      currency: "KRW",
      source: "금융위원회 주식시세정보",
      at: "2026-12-30",
      stale: true,
      items: [{ ...RANKING.items[0]!, code: "005930.KS", price: 100000, value: 1.2e12 }],
    }),
  );
  expect(await screen.findByText(/^2026-12-30 하루 시세/)).toBeTruthy();
  expect(screen.getByText("1.2조원")).toBeTruthy();
  expect(screen.getByText(/출처 금융위원회 주식시세정보\(공공데이터포털\)/)).toBeTruthy();
  expect(screen.getByText("순위는 매매 신호가 아닙니다.")).toBeTruthy();
  expect(screen.getByText(/마지막으로 받은 순위/)).toBeTruthy();
  expect(screen.queryByText("어림")).toBeNull();
});

it("인증키가 없는 것과 장애를 구별한다", async () => {
  show("market=kr", () => new Response(null, { status: 503 }));
  expect(await screen.findByText(/인증키가 있어야 합니다/)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
  cleanup();
  show("market=us", () => new Response(null, { status: 502 }));
  await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("받지 못했습니다"));
});
