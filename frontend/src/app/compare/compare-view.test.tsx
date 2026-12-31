// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CHART_COLORS } from "@/lib/chart-colors";
import { chartSettings } from "@/lib/chart-settings";
import { holdings } from "@/lib/holdings";
import { watchlist } from "@/lib/watchlist";

import { CompareView } from "./compare-view";

let codes = "";
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams({ codes }) }));
// 캔버스를 쓰는 차트 라이브러리는 jsdom 에서 그릴 수 없다 — 받은 데이터만 확인한다
let lines: { time: string; value: number }[][] = [];
let lineColors: (string | undefined)[] = [];
let moveTo: (time?: string) => void = () => {};
vi.mock("lightweight-charts", () => ({
  LineSeries: "Line",
  LineStyle: { Dashed: 2 },
  CrosshairMode: { Normal: 0 },
  createChart: () => {
    lines = [];
    lineColors = [];
    return {
      addSeries: (_type: string, { color }: { color?: string }) => {
        lineColors.push(color);
        return {
          setData: (data: (typeof lines)[number]) => lines.push(data),
          createPriceLine: () => {},
        };
      },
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
  correlations: [{ a: "005930.KS", b: "AAPL", value: -0.4321, weeks: 49 }],
  unavailable: ["NOPE"],
};

const fetchMock = vi.fn();
const lastUrl = () => fetchMock.mock.calls.at(-1)?.[0] as URL;
function renderView(text: string) {
  codes = text;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ui = () => (
    <QueryClientProvider client={client}>
      <CompareView />
    </QueryClientProvider>
  );
  const { rerender } = render(ui());
  /** 주소의 종목이 바뀐다 */
  return (next: string) => {
    codes = next;
    rerender(ui());
  };
}
const hrefOf = (name: string) =>
  decodeURIComponent(screen.getByRole("link", { name }).getAttribute("href") ?? "");
/** jsdom 은 색을 rgb 로 적는다 */
function rgb(color?: string) {
  const probe = document.createElement("i");
  probe.style.background = color ?? "";
  return probe.style.background;
}
const rowsOf = (table?: HTMLElement) =>
  within(table!)
    .getAllByRole("row")
    .map((row) => row.textContent);
const rows = () => rowsOf(screen.getAllByRole("table")[0]);

beforeEach(() => {
  fetchMock.mockReset().mockImplementation(async () => Response.json(RESULT));
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  chartSettings.update((s) => ({ ...s, compareRange: "1y" }));
});

describe("CompareView", () => {
  it("관심·보유 종목을 눌러 더한다. 이미 넣은 종목과 겹친 종목은 한 번만 보인다", async () => {
    watchlist.update(() => [
      { code: "AAPL", name: "애플" },
      { code: "BTC-USD", name: "비트코인" },
      { code: "GOOG", name: "GOOG" }, // 이름을 찾지 못한 채 저장했다
    ]);
    holdings.update(() => [
      { code: "BTC-USD", name: "BTC-USD", quantity: 1, price: 1 },
      { code: "GOOG", name: "Alphabet", quantity: 1, price: 1 },
      { code: "000660.KS", name: "SK하이닉스", quantity: 1, price: 1 },
    ]);
    const go = renderView("AAPL");
    const list = screen.getByRole("list", { name: "관심·보유 종목에서 더하기" });
    const links = within(list).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "비트코인 BTC 더하기",
      "Alphabet GOOG 더하기",
      "SK하이닉스 000660 더하기",
    ]);
    expect(decodeURIComponent(links[2]!.getAttribute("href")!)).toBe(
      "/compare?codes=AAPL,000660.KS",
    );
    // 두 번 누른 것의 두 번째는 다른 종목을 더하지 않는다
    expect(fireEvent.click(links[1]!, { detail: 2 })).toBe(false);
    expect(document.activeElement).toBe(document.body);
    fireEvent.click(links[0]!, { detail: 1 });
    expect(document.activeElement).toBe(screen.getByRole("heading", { name: "종목 비교" }));

    go("A,B,C,D,E"); // 다 찼다
    expect(screen.queryByRole("list", { name: "관심·보유 종목에서 더하기" })).toBeNull();
    act(() => {
      watchlist.update(() => []);
      holdings.update(() => []);
    });
    go("AAPL");
    expect(screen.queryByRole("list", { name: "관심·보유 종목에서 더하기" })).toBeNull();
  });

  it("종목끼리 같이 움직인 정도를 표로 보인다", async () => {
    renderView("005930.KS,AAPL,NOPE");
    const region = await screen.findByRole("region", { name: "상관관계 표" });
    expect(rowsOf(region)).toEqual(["삼성전자Apple", "삼성전자–-0.43", "Apple-0.43–"]);
    expect(screen.getByText(/함께 거래한 49주로/)).toBeTruthy();
  });

  it("종목이 하나면 같이 움직인 정도를 보이지 않는다", async () => {
    const one = { ...RESULT, items: RESULT.items.slice(0, 1), correlations: [] };
    fetchMock.mockImplementation(async () => Response.json(one));
    renderView("005930.KS");
    await screen.findByRole("table");
    expect(screen.queryByText("같이 움직인 정도")).toBeNull();
  });

  it("종목마다 선을 그리고 수익률과 근거를 보인다", async () => {
    renderView("005930.KS,AAPL,NOPE");

    expect(await screen.findByRole("img", { name: "수익률 비교 차트" })).toBeTruthy();
    expect(lastUrl().searchParams.get("codes")).toBe("005930.KS,AAPL,NOPE");
    expect(lines.map((points) => points.at(-1)?.value)).toEqual([0.5, 0.2]);
    const { lines: colors } = CHART_COLORS.light;
    expect(lineColors).toEqual([colors[0], colors[1]]);
    const marks = [...document.querySelectorAll<HTMLElement>(".compare i")];
    expect(marks.map((mark) => mark.style.background)).toEqual(lineColors.map(rgb));
    expect(rows()).toEqual([
      "종목수익률최대 낙폭",
      "삼성전자 005930+50.0%25.0%빼기",
      "Apple AAPL+20.0%25.0%빼기",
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
      "삼성전자 005930-10.0%25.0%빼기",
      "Apple AAPL0.0%25.0%빼기",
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

  it("바꾸는 동안 이전 비교를 두되, 겹치는 종목이 없으면 두지 않는다", async () => {
    const go = renderView("005930.KS,AAPL");
    await screen.findByRole("img", { name: "수익률 비교 차트" });
    moveTo("2026-01-05");
    let release = () => {};
    fetchMock.mockImplementation(async () => {
      await new Promise<void>((resolve) => (release = resolve));
      return Response.json({ ...RESULT, items: RESULT.items.slice(1), unavailable: [] });
    });

    go("AAPL");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(rows()).toHaveLength(3);
    await act(async () => release());
    await waitFor(() => expect(rows()).toHaveLength(2));
    expect(rows()[0]).not.toContain("2026-01-05"); // 새 차트에는 십자선이 없다

    go("");
    go("MSFT");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("누른 것이 사라지면 초점을 제목으로 옮긴다", async () => {
    renderView("005930.KS,AAPL");
    fireEvent.click(await screen.findByRole("link", { name: "Apple 빼기" }));
    expect(document.activeElement).toBe(screen.getByRole("heading", { name: "종목 비교" }));
  });

  it("일찍 끝난 종목은 마지막 날을 적는다", async () => {
    const ended = item("OLD", "Old", { "2026-01-02": 0, "2026-03-02": 0.3 });
    fetchMock.mockImplementation(async () =>
      Response.json({ ...RESULT, items: [RESULT.items[1], ended] }),
    );
    renderView("AAPL,OLD");
    await screen.findByRole("img", { name: "수익률 비교 차트" });
    expect(rows()[1]).toBe("Apple AAPL+20.0%25.0%빼기");
    expect(rows()[2]).toContain("2026-03-02까지의 시세");
  });

  it("받지 못하면 이유를 알리고 종목을 뺄 수 있다", async () => {
    fetchMock.mockImplementation(async () => Response.json({ detail: "장애" }, { status: 502 }));
    renderView("AAPL,MSFT");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(hrefOf("MSFT 빼기")).toBe("/compare?codes=AAPL");
  });
});
