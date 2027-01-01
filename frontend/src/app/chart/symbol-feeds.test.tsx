// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { SymbolFeeds } from "./symbol-feeds";

const FILINGS = {
  source: "금융감독원 DART",
  items: [{ day: "2026-12-30", title: "사업보고서", filer: "삼성전자", url: "https://a.b/1" }],
};
const NEWS = {
  source: "네이버 뉴스 검색",
  query: "엔비디아 주가",
  items: [
    { title: "먼저 온 기사", url: "https://a.b/2", at: "2026-12-01T00:00:00Z" },
    { title: "더 새 기사", url: "https://a.b/3", at: "2026-12-30T00:00:00Z" },
  ],
};

function show(code: string, info: { filings: boolean; news: boolean }, news: unknown = NEWS) {
  const asked: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL) => {
      asked.push(url.pathname);
      if (url.pathname === "/api/feeds") return Response.json(info);
      if (url.pathname.endsWith("/filings")) return Response.json(FILINGS);
      return news ? Response.json(news) : new Response(null, { status: 502 });
    }),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container } = render(
    <QueryClientProvider client={client}>
      <SymbolFeeds code={code} />
    </QueryClientProvider>,
  );
  return { asked, container };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("국내 종목은 공시를 먼저 보이고 뉴스는 누를 때만 부른다", async () => {
  const { asked } = show("005930.KS", { filings: true, news: true });

  const filing = await screen.findByRole("link", { name: "사업보고서" });
  expect(filing.getAttribute("href")).toBe("https://a.b/1");
  expect(asked).not.toContain("/api/symbols/005930.KS/news");

  fireEvent.click(screen.getByRole("button", { name: "뉴스" }));
  await screen.findByText(/엔비디아 주가/);
  expect(screen.getAllByRole("link").map((link) => link.textContent)).toEqual([
    "먼저 온 기사",
    "더 새 기사",
  ]);
});

it("미국 종목은 공시 없이 뉴스만 있고, 받지 못하면 알린다", async () => {
  const { asked } = show("NVDA", { filings: true, news: true }, null);

  fireEvent.click(await screen.findByRole("button", { name: "뉴스 보기" }));

  fireEvent.click(await screen.findByRole("button", { name: "다시 시도" }));
  await waitFor(() =>
    expect(asked).toEqual(["/api/feeds", "/api/symbols/NVDA/news", "/api/symbols/NVDA/news"]),
  );
});

it.each([
  ["NVDA", { filings: true, news: false }],
  ["005930.KS", { filings: false, news: false }],
])("보일 것이 없으면 자리를 차지하지 않는다: %s", async (code, info) => {
  const { asked, container } = show(code, info);
  await waitFor(() => expect(asked).toHaveLength(1));
  expect(container.textContent).toBe("");
});
