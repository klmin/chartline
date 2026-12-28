// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { holdings } from "@/lib/holdings";

import { Holdings } from "./holdings";

const PRICES: Record<string, number> = { "005930.KS": 120, AAPL: 90 };
const respond = async (url: URL) =>
  Response.json({
    source: "yahoo-quote",
    items: url.searchParams
      .get("codes")!
      .split(",")
      .map((code) => ({
        code,
        unit: "price",
        quote: PRICES[code]
          ? { price: PRICES[code], change: null, change_rate: 0, at: "2026-12-23T11:05:40Z" }
          : null,
      })),
  });

function show(fetchMock = vi.fn().mockImplementation(respond)) {
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Holdings />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const own = (code: string, name: string, quantity: number, price: number) =>
  act(() => holdings.update((all) => [...all, { code, name, quantity, price }]));
const X = "×";
const rows = () =>
  within(screen.getByRole("table"))
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map((c) => c.textContent));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Holdings", () => {
  it("평가금액과 손익, 통화마다의 합계를 보인다", async () => {
    own("005930.KS", "삼성전자", 10, 100);
    own("AAPL", "Apple", 2, 100);
    own("NOPE.T", "없음", 1, 5);
    const fetchMock = show();
    await screen.findByText("원 합계");
    expect(rows()).toEqual([
      ["삼성전자", "10", "100원", "120원", "1,200원", "+200원 (+20.0%)", X],
      ["Apple", "2", "100.00달러", "90.00달러", "180.00달러", "-20.00달러 (-10.0%)", X],
      ["없음", "1", "5.00", "–", "–", "–", X],
      ["원 합계", "", "1,200원", "+200원 (+20.0%)", ""],
      ["달러 합계", "", "180.00달러", "-20.00달러 (-10.0%)", ""],
    ]);
    // 수량과 산 가격은 보내지 않는다
    const url = fetchMock.mock.calls[0]?.[0] as URL;
    expect([...url.searchParams.keys()]).toEqual(["codes"]);
  });

  it("시세를 받지 못해도 적은 것은 보이고 알린다", async () => {
    own("AAPL", "Apple", 2, 100);
    show(vi.fn().mockImplementation(async () => new Response("", { status: 502 })));
    expect((await screen.findByRole("alert")).textContent).toContain("받지 못했습니다");
    expect(rows()).toEqual([["Apple", "2", "100.00달러", "–", "–", "–", X]]);
  });

  it("시세가 없어진 종목 때문에 합계를 비우면 알리고, 여기서 지울 수 있다", async () => {
    own("AAPL", "Apple", 2, 100);
    own("GONE", "상장폐지", 1, 5);
    show();
    expect(await screen.findByText(/시세가 없는 종목\(상장폐지\)/)).toBeTruthy();
    expect(screen.queryByText("달러 합계")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "상장폐지 보유에서 지우기" }));
    expect(await screen.findByText("달러 합계")).toBeTruthy();
    expect(screen.queryByText(/시세가 없는 종목/)).toBeNull();
  });

  it("적은 것이 없으면 칸도 요청도 없다", () => {
    const fetchMock = show();
    expect(screen.queryByRole("region", { name: "보유 종목" })).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
