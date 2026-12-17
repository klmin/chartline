// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChartView } from "./chart-view";

const params = { code: "005930.KS" as string | null };
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(params.code ? { code: params.code } : {}),
}));
// 캔버스를 쓰는 차트 라이브러리는 jsdom 에서 그릴 수 없다 — 받은 데이터만 확인한다
const setData = vi.fn();
vi.mock("lightweight-charts", () => {
  const series = () => ({
    setData,
    applyOptions: vi.fn(),
    priceScale: () => ({ applyOptions: vi.fn() }),
  });
  return {
    CandlestickSeries: "Candlestick",
    HistogramSeries: "Histogram",
    createChart: () => ({
      addSeries: series,
      timeScale: () => ({ fitContent: vi.fn() }),
      remove: vi.fn(),
    }),
  };
});

const CHART = {
  symbol: { code: "005930.KS", name: "삼성전자", market: "KOSPI", kind: "stock" },
  interval: "1d",
  adjusted: true,
  source: "yfinance",
  candles: [{ t: "2026-12-14", o: 1, h: 2, l: 0.5, c: 1.5, v: 10 }],
};

function renderView() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ChartView />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  setData.mockClear();
  params.code = "005930.KS";
});

describe("ChartView", () => {
  it("종목 정보와 캔들을 그린다", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json(CHART));
    vi.stubGlobal("fetch", fetchMock);
    renderView();

    expect(await screen.findByRole("heading", { name: /삼성전자/ })).toBeTruthy();
    expect(screen.getByText("KOSPI · 일봉 · 수정주가 · 출처 yfinance")).toBeTruthy();
    expect(screen.getByRole("img", { name: "가격 차트" })).toBeTruthy();
    expect(setData).toHaveBeenCalledWith([
      { time: "2026-12-14", open: 1, high: 2, low: 0.5, close: 1.5 },
    ]);
    const url = fetchMock.mock.calls[0]?.[0] as URL;
    expect(url.pathname).toBe("/api/symbols/005930.KS/chart");
    expect(url.searchParams.get("from")).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it("기간을 바꾸면 그 기간으로 다시 받는다", async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json(CHART)));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });

    fireEvent.click(screen.getByRole("button", { name: "3개월" }));

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    const [first, second] = fetchMock.mock.calls.map((c) =>
      (c[0] as URL).searchParams.get("from")!,
    );
    expect(second! > first!).toBe(true);
    expect(screen.getByRole("button", { name: "3개월" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("없는 종목은 404 안내", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 404 })));
    renderView();

    expect((await screen.findByRole("alert")).textContent).toBe("종목을 찾지 못했습니다");
  });

  it("빈 기간은 안내만", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ ...CHART, candles: [] })));
    renderView();

    expect(await screen.findByText("이 기간에는 시세가 없습니다")).toBeTruthy();
  });

  it("code 가 없으면 요청하지 않는다", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    params.code = null;
    renderView();

    expect(screen.getByRole("heading", { name: "종목을 고르세요" })).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
