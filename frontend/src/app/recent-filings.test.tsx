// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { holdings } from "@/lib/holdings";
import { watchlist } from "@/lib/watchlist";

import { RecentFilings } from "./recent-filings";

const filing = (code: string, n: number) => ({
  code,
  count: n,
  filing: { day: "2026-12-30", title: `보고서 ${n}`, filer: "회사", url: `https://a.b/${n}` },
});
const result = (items: unknown[], failed = 0) => ({ source: "DART", days: 7, items, failed });

function show(body: unknown, on = true) {
  watchlist.update(() => [
    { code: "AAPL", name: "애플" },
    { code: "005930.KS", name: "삼성전자" },
  ]);
  holdings.update(() => [{ code: "000660.KS", name: "SK하이닉스", quantity: 1, price: 1 }]);
  const fetchMock = vi.fn(async (url: URL | string) =>
    Response.json(String(url).includes("/api/feeds") ? { filings: on, news: false } : body),
  );
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(
    <QueryClientProvider client={client}>
      <RecentFilings />
    </QueryClientProvider>,
  );
  return { fetchMock, view };
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

it("관심종목과 보유 종목 가운데 국내 종목만 묻고 원문으로 잇는다", async () => {
  const items = [1, 2, 3, 4, 5, 6].map((n) => filing(n === 1 ? "000660.KS" : "005930.KS", n));
  const { fetchMock } = show(result(items));
  const [first, ...rest] = await screen.findAllByRole("link");
  expect(rest).toHaveLength(4);
  expect(first!.textContent).toContain("보고서 1SK하이닉스");
  expect(first!.getAttribute("href")).toBe("https://a.b/1");
  const asked = new URL(String(fetchMock.mock.calls.at(-1)![0]), "http://a").searchParams;
  expect(asked.get("codes")).toBe("000660.KS,005930.KS");
  expect(rest[0]!.textContent).toContain("보고서 2 외 1건삼성전자");
  fireEvent.click(screen.getByRole("button", { name: "1개 더 보기" }));
  expect(screen.getAllByRole("link")).toHaveLength(6);
});

it("없는 것과 받지 못한 것을 나눠 알린다", async () => {
  show(result([]));
  await screen.findByText(/최근 7일 동안 낸 공시가 없습니다/);
  cleanup();
  show(result([], 2));
  await screen.findByText(/2종목의 공시를 받지 못했습니다/);
  expect(screen.queryByText(/공시가 없습니다/)).toBeNull();
});

it("종목을 더해 새로 받는 동안 공시가 없다고 하지 않는다", async () => {
  show(result([]));
  await screen.findByText(/공시가 없습니다/);
  const answered = fetch;
  vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));
  act(() => watchlist.update((items) => [...items, { code: "035420.KS", name: "네이버" }]));
  await screen.findByText(/받는 중/);
  expect(screen.queryByText(/공시가 없습니다/)).toBeNull();
  vi.stubGlobal("fetch", answered);
});

it("서버에 키가 없으면 자리를 두지 않고 묻지 않는다", async () => {
  const { fetchMock, view } = show(result([]), false);
  await waitFor(() => expect(fetchMock).toHaveBeenCalledOnce());
  expect(view.container.innerHTML).toBe("");
});
