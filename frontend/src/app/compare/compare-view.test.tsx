// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { chartSettings } from "@/lib/chart-settings";

import { CompareView } from "./compare-view";

let codes = "";
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams({ codes }) }));
// 캔버스를 쓰는 차트 라이브러리는 jsdom 에서 그릴 수 없다 — 받은 데이터만 확인한다
let lines: { time: string; value: number }[][] = [];
let moveTo: (time?: string) => void = () => {};
vi.mock("lightweight-charts", () => ({
  LineSeries: "Line",
  LineStyle: { Dashed: 2 },
  CrosshairMode: { Normal: 0 },
  createChart: () => {
    lines = [];
    return {
      addSeries: () => ({
        setData: (data: (typeof lines)[number]) => lines.push(data),
        createPriceLine: () => {},
      }),
      timeScale: () => ({ fitContent: () => {} }),
      subscribeCrosshairMove: (handler: (event: { time?: string }) => void) => {
        moveTo = (time) => act(() => handler({ time }));
      },
      remove: () => {},
    };
  },
}));

const item = (code: string, name: string, returns: Record<string, number>) => ({
  symbol: { code, name, market: "", kind: "stock" },
  total_return: Object.values(returns).at(-1),
  max_drawdown: 0.25,
  points: Object.entries(returns).map(([t, v]) => ({ t, v })),
});
const RESULT = {
  source: "yfinance",
  base_date: "2026-01-02",
  items: [
    item("005930.KS", "삼성전자", { "2026-01-02": 0, "2026-01-05": -0.1, "2026-12-14": 0.5 }),
    item("AAPL", "Apple", { "2026-01-02": 0, "2026-12-14": 0.2 }),
  ],
  unavailable: ["NOPE"],
};

const fetchMock = vi.fn();
const lastUrl = () => fetchMock.mock.calls.at(-1)?.[0] as URL;
function renderView(text: string) {
  codes = text;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <CompareView />
    </QueryClientProvider>,
  );
}
const hrefOf = (name: string) =>
  decodeURIComponent(screen.getByRole("link", { name }).getAttribute("href") ?? "");
const rows = () => screen.getAllByRole("row").map((row) => row.textContent);

beforeEach(() => {
  fetchMock.mockReset().mockImplementation(async () => Response.json(RESULT));
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  chartSettings.update((s) => ({ ...s, range: "1y" }));
});

describe("CompareView", () => {
  it("종목마다 선을 그리고 수익률과 근거를 보인다", async () => {
    renderView("005930.KS,AAPL,NOPE");

    expect(await screen.findByRole("img", { name: "수익률 비교 차트" })).toBeTruthy();
    expect(lastUrl().searchParams.get("codes")).toBe("005930.KS,AAPL,NOPE");
    expect(lines.map((points) => points.at(-1)?.value)).toEqual([0.5, 0.2]);
    expect(rows()).toEqual([
      "종목수익률최대 낙폭",
      "삼성전자+50.0%25.0%빼기",
      "Apple+20.0%25.0%빼기",
    ]);
    expect(screen.getByText(/2026-01-02 종가를 0%로/)).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("뺀 종목");
    expect(hrefOf("NOPE 빼기")).toBe("/compare?codes=005930.KS,AAPL");
    expect(hrefOf("Apple 빼기")).toBe("/compare?codes=005930.KS,NOPE");
  });

  it("십자선이 놓인 날의 수익률을 보인다. 쉰 종목은 앞 거래일의 값", async () => {
    renderView("005930.KS,AAPL");
    await screen.findByRole("img", { name: "수익률 비교 차트" });

    moveTo("2026-01-05");
    expect(rows()).toEqual([
      "종목수익률 (2026-01-05)최대 낙폭",
      "삼성전자-10.0%25.0%빼기",
      "Apple0.0%25.0%빼기",
    ]);
    moveTo(undefined);
    expect(rows()[1]).toContain("+50.0%");
  });

  it("기간을 바꾸면 그 기간으로 다시 묻는다", async () => {
    renderView("AAPL");
    await screen.findByRole("img", { name: "수익률 비교 차트" });
    fireEvent.click(screen.getByRole("button", { name: "전체" }));
    await waitFor(() => expect(lastUrl().searchParams.get("from")).toBe("1970-01-01"));
  });

  it("종목이 없으면 묻지 않고, 다섯이면 더 넣지 못한다", async () => {
    renderView("");
    expect(screen.getByText("비교할 종목을 검색해 넣으세요.")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
    cleanup();

    renderView("A,B,C,D,E");
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByText(/5개까지 비교합니다/)).toBeTruthy();
    await screen.findByRole("img", { name: "수익률 비교 차트" });
  });

  it("검색해 고른 종목은 지금 종목 뒤에 붙는다", async () => {
    renderView("AAPL");
    await screen.findByRole("img", { name: "수익률 비교 차트" });
    fetchMock.mockImplementation(async () =>
      Response.json([{ code: "MSFT", name: "Microsoft", market: "NASDAQ", kind: "stock" }]),
    );
    const input = screen.getByRole<HTMLInputElement>("combobox");
    fireEvent.change(input, { target: { value: "micro" } });
    const option = await screen.findByRole("option", { name: /Microsoft/ });
    expect(decodeURIComponent(option.getAttribute("href") ?? "")).toBe("/compare?codes=AAPL,MSFT");

    fireEvent.click(option);
    expect(input.value).toBe(""); // 같은 화면에 남으므로 비우고 닫는다
    expect(screen.queryByRole("option")).toBeNull();
  });

  it("받지 못하면 이유를 알리고 종목을 뺄 수 있다", async () => {
    fetchMock.mockImplementation(async () => Response.json({ detail: "장애" }, { status: 502 }));
    renderView("AAPL,MSFT");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(hrefOf("MSFT 빼기")).toBe("/compare?codes=AAPL");
  });
});
