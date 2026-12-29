// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { holdings } from "@/lib/holdings";

import { Holdings } from "./holdings";

const PRICES: Record<string, number> = { "005930.KS": 120, "035720.KQ": 600, AAPL: 90 };
const CHANGES: Record<string, number> = { "005930.KS": 20, AAPL: -10 };
const DIVIDENDS: Record<string, number | null> = {};
const respond = async (url: URL) =>
  url.pathname === "/api/market/dividends" ? dividends(url) : quotes(url);
const dividends = (url: URL) =>
  Response.json({
    source: "fake",
    items: url.searchParams
      .get("codes")!
      .split(",")
      .map((code) => ({ code, trailing: DIVIDENDS[code] ?? (code in DIVIDENDS ? null : 0) })),
  });
const quotes = (url: URL) =>
  Response.json({
    source: "yahoo-quote",
    items: url.searchParams
      .get("codes")!
      .split(",")
      .map((code) => ({
        code,
        unit: "price",
        quote: PRICES[code]
          ? {
              price: PRICES[code],
              change: CHANGES[code] ?? null,
              change_rate: 0,
              at: "2026-12-23T11:05:40Z",
            }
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
  return Object.assign(fetchMock, { client });
}
const own = (code: string, name: string, quantity: number, price: number) =>
  act(() => holdings.update((all) => [...all, { code, name, quantity, price }]));
const X = "×";
const rows = () =>
  within(screen.getByRole("table"))
    .getAllByRole("row")
    .slice(1)
    .map((row) =>
      [...row.children].map((c) => (c.querySelector(".symbol-name b") ?? c).textContent),
    );

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete PRICES["KRW=X"];
  for (const code of Object.keys(DIVIDENDS)) delete DIVIDENDS[code];
});

describe("Holdings", () => {
  it("평가금액과 손익, 통화마다의 합계를 보인다", async () => {
    own("005930.KS", "삼성전자", 10, 100);
    own("AAPL", "Apple", 2, 80);
    own("NOPE.T", "없음", 1, 5);
    const fetchMock = show();
    await screen.findByText("원 합계");
    expect(rows()).toEqual([
      [
        "삼성전자",
        "10",
        "100원",
        "120원",
        "1,200원 (100.0%)",
        "+200원 (+20.0%)",
        "+200원 (+20.0%)",
        X,
      ],
      [
        "Apple",
        "2",
        "80.00달러",
        "90.00달러",
        "180.00달러 (100.0%)",
        "-20.00달러 (-10.0%)",
        "+20.00달러 (+12.5%)",
        X,
      ],
      ["없음", "1", "5.00", "–", "–", "–", "–", X],
      ["원 합계", "", "1,200원", "+200원 (+20.0%)", "+200원 (+20.0%)", ""],
      ["달러 합계", "", "180.00달러", "-20.00달러 (-10.0%)", "+20.00달러 (+12.5%)", ""],
    ]);
    // 수량과 산 가격은 보내지 않는다
    const urls = fetchMock.mock.calls.map(([url]) => url as URL);
    expect(urls.map((url) => url.pathname)).toEqual([
      "/api/market/quotes",
      "/api/market/dividends",
      "/api/market/quotes",
    ]);
    for (const url of urls) expect([...url.searchParams.keys()]).toEqual(["codes"]);
    // 배당하는 종목이 없으면 칸도 없다
    expect(screen.queryByRole("columnheader", { name: /1년 배당/ })).toBeNull();
  });

  it("최근 1년의 배당에 수량을 곱해 보이고 통화마다 합한다", async () => {
    own("005930.KS", "삼성전자", 10, 100);
    own("035720.KQ", "카카오", 1, 600);
    own("AAPL", "Apple", 2, 80);
    Object.assign(DIVIDENDS, { "005930.KS": 1.2, AAPL: 0.9 });
    show();
    await screen.findByRole("columnheader", { name: /1년 배당/ });
    await screen.findByText("원 합계");
    expect(rows().map((row) => row.at(-2))).toEqual([
      "12원 (1.00%)",
      "없음",
      "1.80달러 (1.00%)",
      "12원 (0.67%)",
      "1.80달러 (1.00%)",
    ]);
  });

  it("배당을 모르는 종목이 있으면 알리고 그 통화의 배당 합계만 비운다", async () => {
    own("005930.KS", "삼성전자", 10, 100);
    own("035720.KQ", "카카오", 1, 600);
    own("AAPL", "Apple", 2, 80);
    Object.assign(DIVIDENDS, { "005930.KS": 1.2, "035720.KQ": null, AAPL: 0.9 });
    show();
    expect(await screen.findByText("1년 배당을 알 수 없는 종목: 카카오")).toBeTruthy();
    await screen.findByText("원 합계");
    expect(rows().map((row) => row.at(-2))).toEqual([
      "12원 (1.00%)",
      "–",
      "1.80달러 (1.00%)",
      "–",
      "1.80달러 (1.00%)",
    ]);
  });

  it("비중은 같은 통화 안에서 낸다. 등락을 모르는 종목이 있으면 전 거래일 대비 합계는 비운다", async () => {
    own("005930.KS", "삼성전자", 10, 100);
    own("035720.KQ", "카카오", 3, 600);
    own("AAPL", "Apple", 2, 100);
    show();
    await screen.findByText("원 합계");
    expect(rows().map((row) => row[4])).toEqual([
      "1,200원 (40.0%)",
      "1,800원 (60.0%)",
      "180.00달러 (100.0%)",
      "+200원 (+7.1%)",
      "-20.00달러 (-10.0%)",
    ]);
    expect(rows()[3]).toEqual(["원 합계", "", "3,000원", "–", "+200원 (+7.1%)", ""]);
  });

  it("환율을 알면 평가금액을 원화로 합치고 비중도 모두에서 낸다", async () => {
    PRICES["KRW=X"] = 1000.5;
    own("005930.KS", "삼성전자", 10, 100);
    own("AAPL", "Apple", 2, 80);
    own("NOPE.T", "없음", 1, 5);
    show();
    await screen.findByText("원화로 모두");
    expect(rows().map((row) => row[4])).toEqual([
      "1,200원 (0.7%)",
      "180.00달러 (99.3%)",
      "–",
      "+200원 (+20.0%)",
      "+20.00달러 (+12.5%)",
      undefined,
    ]);
    expect(rows().at(-1)).toEqual(["원화로 모두", "", "181,290원", ""]);
    expect(screen.getByText(/^1달러 = 1,000.5원으로/).textContent).toContain(
      "통화를 알 수 없는 종목은 넣지 않았습니다.",
    );
  });

  it("환율만 새로 받지 못하면 마지막 값으로 합치고 알린다", async () => {
    PRICES["KRW=X"] = 1000;
    own("AAPL", "Apple", 2, 80);
    const fetchMock = show();
    await screen.findByText("원화로 모두");
    expect(screen.queryByText(/마지막으로 받은 값을 썼습니다/)).toBeNull();
    fetchMock.mockImplementation(async (url: URL) =>
      url.searchParams.get("codes") === "KRW=X" ? new Response("", { status: 502 }) : respond(url),
    );
    await act(() => fetchMock.client.refetchQueries());
    expect(await screen.findByText(/환율을 새로 받지 못해 마지막으로 받은 값/)).toBeTruthy();
    expect(screen.getByText("원화로 모두")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("환율을 모르면 합치지 않고 알린다. 원화뿐이면 환율을 묻지 않는다", async () => {
    own("AAPL", "Apple", 2, 80);
    show();
    expect(await screen.findByText(/^원\/달러 환율을 받지 못해/)).toBeTruthy();
    expect(screen.queryByText("원화로 모두")).toBeNull();
    cleanup();
    act(() => holdings.update(() => []));
    own("005930.KS", "삼성전자", 10, 100);
    const fetchMock = show();
    await screen.findByText("원 합계");
    expect(fetchMock.mock.calls.map(([url]) => (url as URL).search).join()).not.toContain("KRW");
    expect(screen.queryByText(/환율을 받지 못해/)).toBeNull();
  });

  it("시세를 모르는 종목이 있으면 원화로도 합치지 않는다", async () => {
    PRICES["KRW=X"] = 1000;
    own("005930.KS", "삼성전자", 10, 100);
    own("AAPL", "Apple", 2, 80);
    own("GONE", "상장폐지", 1, 5);
    show();
    await screen.findByText(/시세가 없는 종목/);
    expect(screen.queryByText("원화로 모두")).toBeNull();
    expect(rows()[0]![4]).toBe("1,200원 (100.0%)");
  });

  it("시세를 받지 못해도 적은 것은 보이고 알린다", async () => {
    own("AAPL", "Apple", 2, 100);
    show(vi.fn().mockImplementation(async () => new Response("", { status: 502 })));
    expect((await screen.findByRole("alert")).textContent).toContain("받지 못했습니다");
    expect(rows()).toEqual([["Apple", "2", "100.00달러", "–", "–", "–", "–", X]]);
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
