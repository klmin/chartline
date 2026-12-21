// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChartView } from "./chart-view";

const params = { code: "005930.KS" as string | null };
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(params.code ? { code: params.code } : {}),
}));
// 캔버스를 쓰는 차트 라이브러리는 jsdom 에서 그릴 수 없다 — 받은 데이터만 확인한다
const setData = vi.fn();
// 지금 차트에 그려진 수평선. 차트를 새로 만들면 비운다(이전 차트는 remove 된다)
const drawn: { price: number; title: string }[] = [];
const createPriceLine = vi.fn((options: { price: number; title: string }) => drawn.push(options));
vi.mock("lightweight-charts", () => {
  const series = () => ({
    setData,
    applyOptions: vi.fn(),
    createPriceLine,
    priceScale: () => ({ applyOptions: vi.fn() }),
  });
  return {
    CandlestickSeries: "Candlestick",
    HistogramSeries: "Histogram",
    LineSeries: "Line",
    LineStyle: { Dashed: 2 },
    createChart: () => {
      drawn.length = 0;
      return {
        addSeries: series,
        panes: () => [],
        timeScale: () => ({ fitContent: vi.fn() }),
        remove: vi.fn(),
      };
    },
  };
});

const CHART = {
  symbol: { code: "005930.KS", name: "삼성전자", market: "KOSPI", kind: "stock" },
  interval: "1d",
  adjusted: true,
  source: "yfinance",
  candles: [{ t: "2026-12-14", o: 1, h: 2, l: 0.5, c: 1.5, v: 10 }],
  indicators: {
    ma: { "5": [null] },
    ema: {},
    bb: null,
    volume_ma: {},
    rsi: { period: 14, values: [55.5] },
    macd: null,
  },
  lines: [],
};

const FORMULA = {
  name: "support_resistance",
  version: 1,
  params: { left: 5, right: 5, tol: 0.5 },
};
const LINES = [
  {
    price: 61000,
    kind: "support",
    touches: 3,
    first_touch: "2026-03-02",
    last_touch: "2026-11-20",
    valid_from: "2026-05-11",
    as_of: "2026-12-14",
    formula: FORMULA,
  },
  {
    price: 72500.4,
    kind: "resistance",
    touches: 2,
    first_touch: "2026-06-01",
    last_touch: "2026-10-05",
    valid_from: "2026-10-12",
    as_of: "2026-12-14",
    formula: FORMULA,
  },
];

function renderView() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ChartView />
    </QueryClientProvider>,
  );
}

const FORMULAS = [
  {
    name: "support_resistance",
    version: 1,
    title: "지지선·저항선",
    params: [
      { name: "left", default: 5, min: 2, max: 20, description: "", integer: true },
      { name: "min_touches", default: 2, min: 1, max: 10, description: "", integer: true },
    ],
  },
];

/** sr 을 켠 요청에는 lines 를, /api/formulas 에는 계산식 목록을 준다. hold 가 약속을 주면 그 요청은 풀릴 때까지 기다린다 */
function serve(lines: unknown[] = LINES, hold?: () => Promise<void> | undefined) {
  return vi.fn().mockImplementation(async (url: URL) => {
    await hold?.();
    if (url.pathname === "/api/formulas") return Response.json(FORMULAS);
    return Response.json(url.searchParams.get("sr") ? { ...CHART, lines } : CHART);
  });
}

/** 지지·저항 제목으로 그린 수평선(RSI 70·30 기준선은 뺀다) */
const srLines = () => drawn.filter((o) => /지지|저항/.test(o.title));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  setData.mockClear();
  createPriceLine.mockClear();
  drawn.length = 0;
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

  it("켠 지표만 요청하고 계산 근거를 보여 준다", async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json(CHART)));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });

    const first = (fetchMock.mock.calls[0]?.[0] as URL).searchParams;
    expect([first.get("ma"), first.get("rsi"), first.get("macd"), first.get("bb")]).toEqual([
      "5,20,60,120",
      "14",
      "12,26,9",
      null,
    ]);
    expect(
      screen.getByText(/계산: SMA 5·20·60·120 · RSI 14\(Wilder\) · MACD 12·26·9/),
    ).toBeTruthy();
    // RSI 값(55.5)이 선 데이터로 넘어가고, 워밍업 전(null)은 빈 자리로 넘어간다
    expect(setData).toHaveBeenCalledWith([{ time: "2026-12-14", value: 55.5 }]);
    expect(setData).toHaveBeenCalledWith([{ time: "2026-12-14" }]);

    fireEvent.click(screen.getByRole("checkbox", { name: "볼린저밴드" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "MACD" }));

    // 토글마다 키가 바뀌어 다시 받는다. 마지막 요청이 두 토글을 모두 반영한다
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    const second = (fetchMock.mock.calls[2]?.[0] as URL).searchParams;
    expect([second.get("bb"), second.get("macd")]).toEqual(["20,2", null]);
  });

  it("지지·저항을 켜면 sr=true 로 받아 수평선과 근거 목록을 보여 준다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });

    // 기본은 꺼져 있다: 요청에 sr 이 없고 선·패널도 없다
    expect((fetchMock.mock.calls[0]?.[0] as URL).searchParams.get("sr")).toBeNull();
    expect(screen.queryByRole("region", { name: "지지·저항선" })).toBeNull();
    // RSI 70·30 기준선도 createPriceLine 을 쓴다 — 지지·저항 제목의 선만 본다
    expect(createPriceLine).not.toHaveBeenCalledWith(
      expect.objectContaining({ title: expect.stringMatching(/지지|저항/) }),
    );

    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));

    const panel = await screen.findByRole("region", { name: "지지·저항선" });
    expect((fetchMock.mock.calls[1]?.[0] as URL).searchParams.get("sr")).toBe("true");
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 61000, color: "#2f9e44", lineStyle: 2, title: "지지 3회" }),
    );
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 72500.4, color: "#e03131", title: "저항 2회" }),
    );
    // 높은 가격부터, 국내 주식은 소수점 없이
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "72,500저항2회2026-06-012026-10-052026-10-12",
      "61,000지지3회2026-03-022026-11-202026-05-11",
    ]);
    expect(
      within(panel).getByText(
        /2026-12-14 종가까지 .* support_resistance v1 · left 5 · right 5 · tol 0.5/,
      ),
    ).toBeTruthy();
    expect(within(panel).getByText(/참고값/)).toBeTruthy();
    // 선 하나에 수평선 하나
    expect(srLines().map((o) => o.price)).toEqual([61000, 72500.4]);
  });

  it("해외 종목은 소수 둘째 자리까지", async () => {
    params.code = "AAPL";
    vi.stubGlobal("fetch", serve([{ ...LINES[0], price: 182.5 }]));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));

    const panel = await screen.findByRole("region", { name: "지지·저항선" });
    expect(within(panel).getAllByRole("row")[1]?.textContent).toMatch(/^182\.50지지/);
  });

  it("새 응답을 기다리는 동안은 지난 선을 그리지 않는다", async () => {
    let release = () => {};
    let holding = false;
    const hold = () => (holding ? new Promise<void>((resolve) => (release = resolve)) : undefined);
    vi.stubGlobal("fetch", serve(LINES, hold));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    await screen.findByRole("region", { name: "지지·저항선" });
    expect(srLines()).toHaveLength(2);

    // 켠 채로 기간을 바꾼다: 패널은 계산 중, 차트에는 선이 없다
    holding = true;
    fireEvent.click(screen.getByRole("button", { name: "3개월" }));
    expect(await screen.findByText("지지·저항선을 계산하는 중…")).toBeTruthy();
    expect(srLines()).toEqual([]);
    holding = false;
    release();
    await screen.findByRole("region", { name: "지지·저항선" });
    expect(srLines()).toHaveLength(2);

    // 끄면 sr 없이 다시 받고, 기다리는 동안에도 선·패널이 바로 사라진다
    holding = true;
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    expect(screen.queryByRole("region", { name: "지지·저항선" })).toBeNull();
    expect(screen.queryByText("지지·저항선을 계산하는 중…")).toBeNull();
    expect(srLines()).toEqual([]);
    holding = false;
    release();
  });

  it("선이 없어도 계산 근거(기본 파라미터)를 보여 준다", async () => {
    vi.stubGlobal("fetch", serve([]));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));

    expect(await screen.findByText(/조건에 맞는 선이 없습니다/)).toBeTruthy();
    expect(
      await screen.findByText(/계산 support_resistance v1 · left 5 · min_touches 2/),
    ).toBeTruthy();
    expect(srLines()).toEqual([]);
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
