// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { Financials } from "./financials";

const NOTHING = { revenue: null, operating: null, net: null };
const DATA = {
  source: "금융감독원 DART",
  url: "https://a.b/1",
  currency: "KRW",
  consolidated: true,
  latest: {
    year: 2026,
    kind: "q3",
    results: { revenue: 2.5e14, operating: 3e13, net: null },
    growth: { revenue: 0.12, operating: -0.3, net: null },
  },
  years: [
    {
      year: 2025,
      kind: "year",
      results: { revenue: 3e14, operating: 4e13, net: 3e13 },
      growth: NOTHING,
    },
  ],
  trailing: NOTHING,
  per: 12.3,
  pbr: 1.4,
  roe: 0.09,
  debt_ratio: 0.27,
  price_day: "2026-12-30",
};

function show(code: string, filings: boolean, status = 200) {
  const asked: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL) => {
      asked.push(url.pathname);
      if (url.pathname === "/api/feeds") return Response.json({ filings, news: false });
      return status === 200 ? Response.json(DATA) : new Response(null, { status });
    }),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } });
  const { container } = render(
    <QueryClientProvider client={client}>
      <Financials code={code} />
    </QueryClientProvider>,
  );
  return { asked, container };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("최근 분기와 지난해의 실적, 비율을 보인다", async () => {
  show("005930.KS", true);
  const row = await screen.findByRole("row", { name: /2026년 3분기까지/ });
  expect(row.textContent).toBe("2026년 3분기까지250조원+12%30조원-30%–");
  expect(screen.getByRole("row", { name: /2025년/ }).textContent).toBe("2025년300조원40조원30조원");
  expect(screen.getByText("12.3배")).toBeTruthy();
  expect(screen.getByRole("link", { name: "보고서 원문" }).getAttribute("href")).toBe(
    "https://a.b/1",
  );
});

it("키가 없거나 국내가 아니면 부르지 않는다", async () => {
  const off = show("005930.KS", false);
  await waitFor(() => expect(off.asked).toEqual(["/api/feeds"]));
  cleanup();
  const us = show("AAPL", true);
  await waitFor(() => expect(us.asked).toEqual(["/api/feeds"]));
  expect(us.container.innerHTML).toBe("");
});

it("보고서를 내지 않는 종목은 자리를 만들지 않고, 장애면 다시 시도하게 한다", async () => {
  const none = show("069500.KS", true, 404);
  await waitFor(() => expect(none.asked).toContain("/api/symbols/069500.KS/financials"));
  await waitFor(() => expect(none.container.innerHTML).toBe(""));
  cleanup();
  show("005930.KS", true, 502);
  expect(await screen.findByRole("button", { name: "다시 시도" })).toBeTruthy();
});
