// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { chartSettings } from "@/lib/chart-settings";
import { CHART_COLORS } from "@/lib/chart-colors";
import { annotate, download } from "@/lib/chart-image";
import { timeText } from "@/lib/market-overview";
import { notes } from "@/lib/notes";
import { recentSymbols } from "@/lib/recent-symbols";

import { ThemeButton } from "../theme-button";
import { ChartView } from "./chart-view";
import { CloudPrimitive } from "./cloud-primitive";
import { LineLabelsPrimitive } from "./line-labels-primitive";
import { VolumeBarsPrimitive } from "./volume-bars-primitive";

const params = { code: "005930.KS" as string | null };
// 차트가 부르는 것만 센다. 글은 community.test.tsx 가 본다
vi.mock("./push-switch", () => ({ PushSwitch: () => null })); // push-switch.test.tsx 가 본다
vi.mock("../community/symbol-posts", () => ({ SymbolPosts: () => null }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(params.code ? { code: params.code } : {}),
}));
// 따로 요청하는 칸이라 여기서는 어느 종목인지만 본다(monthly-returns.test.tsx)
vi.mock("./monthly-returns", () => ({
  MonthlyReturns: ({ code }: { code: string }) => <p>월별 {code}</p>,
}));
vi.mock("./dividends", () => ({ Dividends: ({ code }: { code: string }) => <p>배당 {code}</p> }));
// 다음 발표일을 넘겨받는지만 본다(symbol-info.test.tsx)
vi.mock("./financials", () => ({ Financials: () => null }));
vi.mock("./symbol-feeds", () => ({ SymbolFeeds: () => null }));
vi.mock("./symbol-info", () => ({
  SymbolInfo: ({ next, earningsFailed }: { next?: { date: string }; earningsFailed: boolean }) => (
    <p>종목 정보 {earningsFailed ? "실패" : next?.date}</p>
  ),
}));
/** 따로 요청하는 현재값. 여기서 정한다 */
let live: { item?: object; receivedAt: number } = { receivedAt: 0 };
vi.mock("@/lib/hooks/use-quote", () => ({ useQuote: () => live }));
/** 따로 요청하는 값이라 여기서 정한다 */
let earnings: { earnings?: object; failed: boolean } = { failed: false };
const useEarnings = vi.fn<(code: string, enabled: boolean) => typeof earnings>(() => earnings);
vi.mock("@/lib/hooks/use-earnings", () => ({
  useEarnings: (code: string, enabled: boolean) => useEarnings(code, enabled),
}));
vi.mock("@/lib/chart-image", () => ({ annotate: vi.fn(), download: vi.fn() }));
// 캔버스를 쓰는 차트 라이브러리는 jsdom 에서 그릴 수 없다 — 받은 데이터만 확인한다
const setData = vi.fn();
/** 점을 찍은 날(배당락일, 실적 발표일) */
let marked: string[] = [];
/** 지금 차트의 선·막대: 창 번호, 옵션, 마지막 값 */
let series: {
  pane: number;
  color?: string;
  value?: number;
  format?: (value: number) => string;
  minMove?: number;
}[] = [];
// 지금 차트에 그려진 수평선. 차트를 새로 만들면 비운다(이전 차트는 remove 된다)
const drawn: { price: number; title: string }[] = [];
/** 차트를 새로 만든 횟수 */
let created = 0;
/** 지금 차트의 바탕색 */
let background: string | undefined;
/** 지금 차트의 제목 있는 선 → 창 번호(0 은 메인 창) */
const panes = new Map<number, string>(); // 창마다 왼쪽 위의 글자
/** 지금 차트에서 이름표를 감춘 선의 제목 */
const unlabeled = new Set<string>();
const createPriceLine = vi.fn((options: { price: number; title: string }) => {
  drawn.push(options);
  return {
    applyOptions: ({ axisLabelVisible }: { axisLabelVisible: boolean }) => {
      if (axisLabelVisible) unlabeled.delete(options.title);
      else unlabeled.add(options.title);
    },
  };
});
/** 지금 차트에 붙은 그림(매물대 막대, 이름표 정리) */
let primitives: object[] = [];
const attached = <T extends object>(type: new (...args: never[]) => T) =>
  primitives.filter((p): p is T => p instanceof type);
/** 거래량 창에 적은 이름과 값 */
/** 종가 이름표의 색. 비면 마지막 봉의 색이다 */
let lastLabel: string | undefined;
/** 지금 차트의 십자선 이동·누르기 처리와 십자선 방식 */
let moveTo: (time?: string) => void = () => {};
let clickOn: (time?: string) => void = () => {};
let crosshairMode: number | undefined;
/** 지금 차트에 보이는 봉 번호 */
let visible: { from: number; to: number } | null = null;
/** 지금 차트에서 손으로 맞춘 가격축. 자동이면 null */
let prices: { from: number; to: number } | null = null;
/** 가려진 탭에서는 프레임이 오지 않아 라이브러리가 구간을 아직 옮기지 않은 채로 답한다 */
let hidden = false;
let minBarSpacing = 0;
/** 시간축에 시각까지 적는지 */
let timeVisible = false;
vi.mock("lightweight-charts", () => {
  const addSeries = (
    _type: string,
    options?: {
      title?: string;
      color?: string;
      priceFormat?: { formatter?: (value: number) => string; minMove?: number };
    },
    pane = 0,
  ) => {
    const { color } = options ?? {};
    const { formatter: format, minMove } = options?.priceFormat ?? {};
    let close = 0;
    const entry: (typeof series)[number] = { pane, color, format, minMove };
    const api = {
      setData: (data: { value?: number; close?: number }[]) => {
        setData(data);
        close = data.at(-1)?.close ?? 0;
        entry.value = data.at(-1)?.value;
        if (!series.includes(entry)) series.push(entry);
      },
      applyOptions: ({ priceLineColor }: { priceLineColor: string }) => {
        lastLabel = priceLineColor;
      },
      createPriceLine,
      attachPrimitive: (primitive: { attached: (param: object) => void }) => {
        primitives.push(primitive);
        primitive.attached({ series: api });
      },
      priceScale: () => ({
        applyOptions: () => {},
      }),
      // 높이 400 인 창, 200원이 1픽셀, 맨 위가 80,000원
      lastValueData: () => ({ noData: false, price: close }),
      priceToCoordinate: (price: number) => (80000 - price) / 200,
      getPane: () => ({ getHeight: () => 400, index: pane }),
    };
    return api;
  };
  return {
    CandlestickSeries: "Candlestick",
    HistogramSeries: "Histogram",
    LineSeries: "Line",
    createSeriesMarkers: (_series: unknown, marks: { time: string }[]) => {
      marked = marks.map(({ time }) => time);
    },
    createTextWatermark: ({ index }: { index: number }) => ({
      applyOptions: ({ lines }: { lines: { text: string }[] }) => {
        panes.set(index, lines.flatMap(({ text }) => text || []).join(" | "));
      },
    }),
    LineStyle: { Dashed: 2 },
    CrosshairMode: { Normal: 0, Magnet: 1 },
    createChart: (
      _el: unknown,
      options: {
        layout: { background: { color: string } };
        crosshair: { mode?: number };
        timeScale: { minBarSpacing: number; timeVisible: boolean };
      },
    ) => {
      crosshairMode = options.crosshair.mode;
      timeVisible = options.timeScale.timeVisible;
      visible = null;
      prices = null;
      minBarSpacing = options.timeScale.minBarSpacing;
      created += 1;
      marked = [];
      background = options.layout.background.color;
      drawn.length = 0;
      unlabeled.clear();
      primitives = [];
      panes.clear();
      series = [];
      return {
        addSeries,
        panes: () => [],
        priceScale: () => ({
          options: () => ({ autoScale: prices === null }),
          getVisibleRange: () => prices,
          setVisibleRange: (range: { from: number; to: number }) => (prices = range),
        }),
        timeScale: () => ({
          width: () => 100,
          getVisibleLogicalRange: () => (hidden ? { from: -100, to: 0 } : visible),
          setVisibleLogicalRange: (range: { from: number; to: number }) => (visible = range),
        }),
        subscribeCrosshairMove: (handler: (event: { time?: string }) => void) => {
          moveTo = (time) => act(() => handler({ time }));
        },
        subscribeClick: (handler: (event: { time?: string }) => void) => {
          clickOn = (time) => act(() => handler({ time }));
        },
        takeScreenshot: () => document.createElement("canvas"),
        remove: vi.fn(),
      };
    },
  };
});

/** 먼저 받는 봉의 시작. 그 시험이 아니면 전체만 받게 한다 */
let recentFrom = "9999-12-31";
vi.mock("@/lib/chart-data", async (original) => ({
  ...(await original<typeof import("@/lib/chart-data")>()),
  recentStart: () => recentFrom,
}));

const CHART = {
  symbol: { code: "005930.KS", name: "삼성전자", market: "KOSPI", kind: "stock" },
  interval: "1d",
  adjusted: true,
  source: "yfinance",
  candles: [{ t: "2026-12-14", o: 1, h: 2, l: 0.5, c: 1.5, v: 10 }],
  missing: [] as string[],
  indicators: {
    ma: { "5": [null] },
    ema: {},
    bb: null,
    volume_ma: {},
    rsi: { period: 14, values: [55.5] },
    macd: null,
    stoch: null,
    atr: null,
    ichimoku: null as object | null,
  },
  turnover: null,
  dividends: [] as { t: string; amount: number }[],
  year_range: null as object | null,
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
    close: 62500,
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
    close: 62500,
    formula: FORMULA,
  },
];

const BUY_FORMULA = { name: "split_buy", version: 1, params: { steps: 2, gap: 1 } };
const BUY_LINES = [
  {
    price: 61000,
    kind: "buy",
    touches: 3,
    first_touch: "2026-03-02",
    last_touch: "2026-11-20",
    valid_from: "2026-05-11",
    as_of: "2026-12-14",
    close: 62500,
    buy: { step: 1, weight: 0.5, average_price: 61000, source: "support" },
    loss_rate: null,
    formula: BUY_FORMULA,
  },
  {
    price: 59000,
    kind: "buy",
    touches: null,
    first_touch: null,
    last_touch: null,
    valid_from: "2026-12-14",
    as_of: "2026-12-14",
    close: 62500,
    buy: { step: 2, weight: 0.5, average_price: 59983.3, source: "atr" },
    loss_rate: null,
    formula: BUY_FORMULA,
  },
  {
    price: 57000,
    kind: "stop",
    touches: null,
    first_touch: null,
    last_touch: null,
    valid_from: "2026-12-14",
    as_of: "2026-12-14",
    close: 62500,
    buy: null,
    loss_rate: 0.04974,
    formula: BUY_FORMULA,
  },
];

const fibLine = (ratio: number, price: number, truncated = false) => ({
  price,
  kind: "fibonacci",
  touches: null,
  first_touch: null,
  last_touch: null,
  valid_from: "2026-11-20",
  as_of: "2026-12-14",
  close: 62500,
  buy: null,
  loss_rate: null,
  swing: {
    ratio,
    start_date: "2026-08-03",
    start_price: 50000,
    end_date: "2026-11-20",
    end_price: 75000,
    truncated,
  },
  formula: { name: "fibonacci", version: 1, params: { lookback: 120 } },
});

const pivotLine = (name: string, level: string, price: number) => ({
  ...fibLine(0, price),
  kind: "pivot_point",
  swing: null,
  pivot: {
    level,
    start_date: "2026-12-07",
    end_date: "2026-12-11",
    bars: 4,
    high: 65000,
    low: 60000,
    close: 62500,
  },
  formula: { name, version: 1, params: {} },
});

const profileLine = (level: string, price: number) => ({
  ...fibLine(0, price),
  kind: "volume_profile",
  swing: null,
  profile: {
    level,
    start_date: "2026-06-30",
    value_area_share: 0.712,
    low: 57500,
    high: 67500,
    shares: [0.1, 0.4, 0.312, 0.188],
  },
  formula: { name: "volume_profile", version: 1, params: { lookback: 120 } },
});

const tradeLine = (kind: string, price: number, extra: object) => ({
  ...fibLine(0, price),
  kind,
  swing: null,
  valid_from: "2026-12-14",
  ...extra,
  formula: { name: "pullback", version: 1, params: { fast: 20, slow: 60 } },
});
const PULLBACK_LINES = [
  tradeLine("buy", 60000, { entry: { basis: "ma", period: 20 } }),
  tradeLine("stop", 57000, { loss_rate: 0.05 }),
  tradeLine("target", 66000, { gain_rate: 0.1 }),
];

const breakoutLine = (kind: string, price: number, extra: object) => ({
  ...tradeLine(kind, price, extra),
  formula: { name: "breakout", version: 1, params: { lookback: 20 } },
});
const BREAKOUT_LINES = [
  breakoutLine("buy", 65000, { entry: { basis: "high", period: 20 } }),
  breakoutLine("stop", 61750, { loss_rate: 0.05 }),
  breakoutLine("target", 71500, { gain_rate: 0.1 }),
];

const oversoldLine = (kind: string, price: number, extra: object) => ({
  ...tradeLine(kind, price, extra),
  formula: { name: "oversold", version: 1, params: { period: 14, level: 25 } },
});
const OVERSOLD_LINES = [
  oversoldLine("buy", 63000, { entry: { basis: "rsi", period: 14 } }),
  oversoldLine("stop", 59850, { loss_rate: 0.05 }),
  oversoldLine("target", 69300, { gain_rate: 0.1 }),
];

function renderView() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = () => (
    <QueryClientProvider client={client}>
      <ChartView />
      <ThemeButton />
    </QueryClientProvider>
  );
  const { rerender } = render(view());
  return { rerender: () => rerender(view()) };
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
  {
    name: "split_buy",
    version: 1,
    title: "분할매수 가격",
    params: [{ name: "steps", default: 3, min: 1, max: 5, description: "", integer: true }],
  },
  {
    name: "fibonacci",
    version: 1,
    title: "피보나치 되돌림",
    params: [{ name: "lookback", default: 120, min: 20, max: 500, description: "", integer: true }],
  },
  { name: "pivot_month", version: 1, title: "피벗 포인트(월)", params: [] },
  {
    name: "volume_profile",
    version: 1,
    title: "매물대",
    params: [{ name: "lookback", default: 120, min: 20, max: 500, description: "", integer: true }],
  },
  {
    name: "oversold",
    version: 1,
    title: "과매도 반등 매수",
    params: [{ name: "period", default: 14, min: 5, max: 30, description: "", integer: true }],
  },
  {
    name: "breakout",
    version: 1,
    title: "돌파 매수",
    params: [{ name: "lookback", default: 20, min: 5, max: 250, description: "", integer: true }],
  },
  {
    name: "pullback",
    version: 1,
    title: "눌림목 매수",
    params: [
      { name: "fast", default: 20, min: 5, max: 60, description: "", integer: true },
      { name: "slow", default: 60, min: 20, max: 240, description: "", integer: true },
    ],
  },
];

/** sr 을 켠 요청에는 lines 를, buy 를 켠 요청에는 buyLines 를, fib 를 켠 요청에는 fibLines 를, pivot_week 를 켠 요청에는 pivotLines 를(pivot_month 는 늘 빈 목록), /api/formulas 에는 계산식 목록을 준다. hold 가 약속을 주면 그 요청은 풀릴 때까지 기다린다 */
function serve(
  lines: unknown[] = LINES,
  hold?: () => Promise<void> | undefined,
  buyLines: unknown[] = BUY_LINES,
  fibLines: unknown[] = [fibLine(0, 75000), fibLine(0.5, 62500), fibLine(1, 50000)],
  pivotLines: unknown[] = [
    pivotLine("pivot_week", "R1", 65000),
    pivotLine("pivot_week", "P", 62500),
  ],
  profileLines: unknown[] = [
    profileLine("VAH", 65000),
    profileLine("POC", 62500),
    profileLine("VAL", 60000),
  ],
  pullbackLines: unknown[] = PULLBACK_LINES,
  breakoutLines: unknown[] = BREAKOUT_LINES,
  oversoldLines: unknown[] = OVERSOLD_LINES,
) {
  return vi.fn().mockImplementation(async (url: URL) => {
    await hold?.();
    if (url.pathname === "/api/formulas") return Response.json(FORMULAS);
    const on = (key: string) => url.searchParams.get(key) === "true";
    return Response.json({
      ...CHART,
      // 앞뒤 봉의 종가를 다르게 둔다 — 종가 대비는 기준 봉(12-14)의 종가로만 계산해야 한다
      candles: [
        { t: "2026-12-11", o: 50000, h: 51000, l: 49000, c: 50000, v: 10 },
        { t: "2026-12-14", o: 62000, h: 63000, l: 61500, c: 62500, v: 10 },
        { t: "2026-12-15", o: 70000, h: 71000, l: 69000, c: 70000, v: 10 },
      ],
      lines: [
        ...(on("sr") ? lines : []),
        ...(on("buy") ? buyLines : []),
        ...(on("fib") ? fibLines : []),
        ...(on("pivot_week") ? pivotLines : []),
        ...(on("vp") ? profileLines : []),
        ...(on("pullback") ? pullbackLines : []),
        ...(on("breakout") ? breakoutLines : []),
        ...(on("oversold") ? oversoldLines : []),
      ],
    });
  });
}

/** 차트 API 의 n 번째 요청(계산식 목록 요청은 세지 않는다) */
const chartQuery = (fetchMock: ReturnType<typeof serve>, n: number) => {
  const urls = fetchMock.mock.calls.map(([url]) => url as URL);
  return urls.filter((url) => url.pathname.endsWith("/chart"))[n]!.searchParams;
};
/** 색을 바꾸면 차트를 다시 만든다 */
const redraw = () =>
  act(() => chartSettings.update((s) => ({ ...s, indicatorColors: { rsi: "#123456" } })));
/** 설정 칸을 바꾸고 적용한다 */
const applySetting = async (label: string, name: RegExp, value: string) => {
  const form = await screen.findByRole("form", { name: `${label} 설정`, hidden: true });
  fireEvent.change(within(form).getByRole("spinbutton", { name, hidden: true }), {
    target: { value },
  });
  fireEvent.click(within(form).getByRole("button", { name: "적용", hidden: true }));
  return form;
};

/** "주의할 점"을 눌러야 보이는 안내 */
const resetButton = (label: string) =>
  within(screen.getByRole("form", { name: `${label} 설정`, hidden: true })).getByRole("button", {
    name: "기본값으로",
    hidden: true,
  });
const caution = (panel: HTMLElement) =>
  within(panel).getByText("주의할 점").closest("details")?.textContent;

/** 지지·저항 제목으로 그린 수평선(RSI 70·30 기준선은 뺀다) */
const srLines = () => drawn.filter((o) => /지지|저항/.test(o.title));
const buyTitles = () => drawn.filter((o) => /매수|손절/.test(o.title)).map((o) => o.title);

afterEach(() => {
  cleanup();
  live = { receivedAt: 0 };
  vi.useRealTimers();
  vi.unstubAllGlobals();
  setData.mockClear();
  createPriceLine.mockClear();
  drawn.length = 0;
  created = 0;
  hidden = false;
  prices = null;
  params.code = "005930.KS";
  localStorage.clear();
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

  describe("분봉", () => {
    const bars = Array.from({ length: 200 }, (_, i) => ({
      t: `2026-12-${30 + Math.floor(i / 100)}T${String(9 + Math.floor((i % 100) / 60)).padStart(2, "0")}:${String((i % 100) % 60).padStart(2, "0")}:00+09:00`,
      ...{ o: 100, h: 120, l: 90, c: 110, v: 7 },
    }));
    const ma = { "5": bars.map((_, i) => (i < 4 ? null : 105)) };
    const answers = { bars: bars as unknown[], status: 200, noVolume: false };
    const open = async () => {
      Object.assign(answers, { bars, status: 200, noVolume: false });
      const daily = serve();
      const fetchMock = vi.fn(async (url: URL) => {
        if (url.pathname.endsWith("/chart")) {
          const body = await (await daily(url)).json();
          const today = { ...body.candles.at(-1), t: "2026-12-31" }; // 분봉의 마지막 날
          return Response.json({ ...body, candles: [...body.candles, today] });
        }
        if (!url.pathname.endsWith("/minutes")) return daily(url);
        const minutes = Number(url.searchParams.get("minutes"));
        const indicators = { ...CHART.indicators, ma, rsi: null };
        const body = {
          source: "yfinance",
          minutes,
          bars: answers.bars,
          indicators,
          vwap: minutes > 30 || answers.noVolume ? null : bars.map(() => 104),
        };
        return Response.json(body, { status: answers.status });
      });
      vi.stubGlobal("fetch", fetchMock);
      const view = renderView();
      await screen.findByRole("img", { name: "가격 차트" });
      fireEvent.click(screen.getByRole("button", { name: "분봉" }));
      await screen.findByText(/계산\(5분봉\): SMA/);
      await vi.waitFor(() => expect(timeVisible).toBe(true));
      const asked = () =>
        fetchMock.mock.calls.flatMap(([url]) =>
          url.pathname.endsWith("/minutes") ? [url.searchParams] : [],
        );
      return { ...view, asked };
    };

    it("길이를 고르면 그 봉과 지표를 받아 마지막 봉들을 보인다", async () => {
      const { asked } = await open();
      expect(screen.queryByRole("group", { name: "기간" })).toBeNull();
      const lengths = within(screen.getByRole("group", { name: "분봉 길이" }));
      expect(lengths.getAllByRole("button").map((b) => b.textContent)).toEqual([
        "1",
        "3",
        "5",
        "10",
        "30",
        "60",
        "120",
        "240",
      ]);
      expect(screen.getByText("KOSPI · 5분봉 · 배당 미반영 · 출처 yfinance")).toBeTruthy();
      expect(Object.fromEntries(asked()[0]!)).toMatchObject({ minutes: "5", ma: "5,20,60,120" });
      expect(visible).toEqual({ from: 80, to: 199 });
      expect(series.find(({ color }) => color === CHART_COLORS.light.lines[0])?.value).toBe(105);

      visible = { from: 10, to: 20 };
      prices = { from: 1, to: 2 };
      fireEvent.click(lengths.getByRole("button", { name: "120분봉" }));
      await screen.findByText("KOSPI · 120분봉 · 배당 미반영 · 출처 yfinance");
      await vi.waitFor(() => expect(visible).toEqual({ from: 80, to: 199 }));
      expect(prices).toBeNull();
      expect(asked().at(-1)?.get("minutes")).toBe("120");
      expect(chartSettings.current().value.minutes).toBe(120);
    });

    it("당일 평균가와 전일 종가를 그리고, 끄면 뺀다", async () => {
      await open();
      const vwap = () => series.find(({ color }) => color === CHART_COLORS.light.vwap)?.value;
      const previous = () => drawn.find(({ title }) => title === "전일 종가")?.price;
      expect(vwap()).toBeUndefined(); // 새 지표는 꺼 둔다
      fireEvent.click(screen.getByRole("checkbox", { name: "당일 평균가" }));
      await vi.waitFor(() => expect(vwap()).toBe(104));
      expect(previous()).toBe(70000); // 2026-12-15 의 일봉
      screen.getByText(/당일 평균가\(VWAP\): 장이 열린 때부터/);

      fireEvent.click(screen.getByRole("checkbox", { name: "당일 평균가" }));
      fireEvent.click(screen.getByRole("button", { name: "전일 종가" }));
      await vi.waitFor(() => expect([vwap(), previous()]).toEqual([undefined, undefined]));

      // 일봉과 긴 분봉에는 없다
      fireEvent.click(screen.getByRole("button", { name: "60분봉" }));
      expect(screen.queryByRole("checkbox", { name: "당일 평균가" })).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "일봉" }));
      expect(screen.queryByRole("button", { name: "전일 종가" })).toBeNull();
    });

    it("거래량이 없는 종목만 당일 평균가가 없다고 알린다", async () => {
      await open();
      const note = () => screen.queryByText(/분봉 거래량이 오지 않아/);
      fireEvent.click(screen.getByRole("checkbox", { name: "당일 평균가" }));
      fireEvent.click(screen.getByRole("button", { name: "60분봉" }));
      await vi.waitFor(() => expect(series.at(-1)).toBeDefined());
      await screen.findByText(/계산\(60분봉\)/);
      await vi.waitFor(() => expect(screen.queryByText(/당일 평균가\(VWAP\)/)).toBeNull());
      expect(note()).toBeNull();

      answers.noVolume = true;
      fireEvent.click(screen.getByRole("button", { name: "3분봉" }));
      expect(note()).toBeNull(); // 아직 60분봉의 응답이다
      await vi.waitFor(() => expect(note()).not.toBeNull());
    });

    it("고른 봉의 시각과 값을 적고, 내 가격선과 금액선을 함께 긋는다", async () => {
      await open();
      const info = within(screen.getByRole("group", { name: "고른 날의 시세" }));
      info.getByText("2026-12-31 10:39");
      moveTo((Date.parse("2026-12-30T09:05Z") / 1000) as never);
      info.getByText("2026-12-30 09:05");

      fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
      await vi.waitFor(() => expect(drawn.map(({ price }) => price)).toContain(61000));
      expect(screen.getByText("금액선은 봉을 바꿔도 일봉으로 계산합니다.")).toBeTruthy();
    });

    it("새 봉이 와도 차트를 다시 만들지 않는다. 첫 봉이 바뀌면 보던 봉을 따라 새로 만든다", async () => {
      await open();
      const refetch = async (next: unknown[], close: number) => {
        answers.bars = next.map((bar) => ({ ...(bar as object), c: close }));
        vi.useFakeTimers({ toFake: ["Date"], now: Date.now() + 120_000 });
        act(() => window.dispatchEvent(new Event("visibilitychange")));
        await within(screen.getByRole("group", { name: "고른 날의 시세" })).findByText(`${close}`);
      };
      const before = created;
      const added = { ...bars[0]!, t: "2026-12-31T10:40:00+09:00" };
      await refetch([...bars, added], 111);
      expect(created).toBe(before);

      visible = { from: 110, to: 130 };
      await refetch([...bars.slice(100), added], 112);
      expect(created).toBe(before + 1);
      expect(visible).toEqual({ from: 10, to: 30 });
    });

    it("일봉으로 돌아오고, 다른 종목은 일봉으로 연다", async () => {
      const { rerender } = await open();
      fireEvent.click(screen.getByRole("button", { name: "일봉" }));
      await vi.waitFor(() => expect(timeVisible).toBe(false));
      expect(screen.queryByRole("group", { name: "분봉 길이" })).toBeNull();

      fireEvent.click(screen.getByRole("button", { name: "분봉" }));
      await vi.waitFor(() => expect(timeVisible).toBe(true));
      params.code = "000660.KS";
      rerender();
      await screen.findByRole("group", { name: "기간" });
    });

    it("받지 못했거나 거래가 없으면 알린다", async () => {
      await open();
      answers.status = 502;
      fireEvent.click(screen.getByRole("button", { name: "1분봉" }));
      expect((await screen.findByRole("alert")).textContent).toContain("시세를 받지 못했습니다");
      Object.assign(answers, { bars: [], status: 200 });
      fireEvent.click(screen.getByRole("button", { name: "3분봉" }));
      await screen.findByText(/최근 거래를 받지 못했습니다/);
    });
  });

  it("제공처가 값 없이 보낸 날이 있으면 알린다", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ ...CHART, missing: ["2026-12-11"] })),
    );
    renderView();

    expect((await screen.findByRole("status")).textContent).toContain("2026-12-11");
  });

  it("빠진 날이 없으면 알리지 않는다", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(CHART)));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });

    expect(screen.queryByRole("status")).toBeNull();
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
      screen.getByText(/계산\(일봉\): SMA 5·20·60·120 · RSI 14\(Wilder\) · MACD 12·26·9/),
    ).toBeTruthy();
    // RSI 값(55.5)이 선 데이터로 넘어가고, 워밍업 전(null)은 빈 자리로 넘어간다
    expect(setData).toHaveBeenCalledWith([{ time: "2026-12-14", value: 55.5 }]);
    expect(setData).toHaveBeenCalledWith([{ time: "2026-12-14" }]);

    fireEvent.click(screen.getByRole("checkbox", { name: "볼린저밴드" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "MACD" }));

    // 토글마다 키가 바뀌어 다시 받는다. 마지막 요청이 두 토글을 모두 반영한다
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    expect(screen.getByText("월별 005930.KS")).toBeTruthy();
    expect(screen.getByText("배당 005930.KS")).toBeTruthy();
    const second = (fetchMock.mock.calls[2]?.[0] as URL).searchParams;
    expect([second.get("bb"), second.get("macd")]).toEqual(["20,2", null]);
  });

  it("어두운 화면에서 오른 날의 종가 이름표는 흰 글자가 읽히는 색이다", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() => Promise.resolve(Response.json(CHART))),
    );
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("button", { name: /어둡게/ }));
    expect(lastLabel).toBe(CHART_COLORS.dark.upLabel);
  });

  it("단추 설명은 눌러서 편다. 거래대금이 없으면 그 설명을 뺀다", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(CHART)));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    const help = screen.getByText("단추 설명").closest("details")!;
    expect(help.open).toBe(false);
    expect(help.textContent).toMatch(/분·일·주·월·년캔들 하나가/);
    expect(help.textContent).not.toMatch(/거래대금 막대/);
  });

  it("마지막 종가와 앞 봉 대비 등락률을 보여 준다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    const price = await screen.findByText("70,000", { selector: "strong" }); // 12-14 종가 62,500 → 12-15 종가 70,000
    expect(price.parentElement?.textContent).toBe("70,000 +12.00% 2026-12-15 기준, 12-14 대비");
  });

  it("내리면 하락 색으로, 봉이 빠진 날이 있으면 실제로 비교한 날을 적는다", async () => {
    const day = (t: string, c: number) => ({ t, o: c, h: c, l: c, c, v: 1 });
    const candles = [day("2026-12-22", 4000), day("2026-12-24", 3948)];
    const chart = { ...CHART, candles, missing: ["2026-12-23"] };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(chart)));
    renderView();
    const change = await screen.findByText("-1.30%", { selector: "span" });
    expect(change.style.color).toContain("rgb(28, 126, 214)");
    expect(change.parentElement?.textContent).toContain("2026-12-24 기준, 12-22 대비");
  });

  it("지수는 뜻 없는 코드(^IXIC)를 제목에 적지 않는다", async () => {
    params.code = "^IXIC";
    const symbol = { code: "^IXIC", name: "나스닥 종합", market: "미국", kind: "index" };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ ...CHART, symbol })));
    renderView();
    const title = await screen.findByRole("heading", { name: /나스닥 종합/ });
    expect(title.textContent).not.toContain("^");
  });

  describe("현재가를 받으면", () => {
    const AT = "2026-12-15T05:00:00Z";
    const receive = async (day: string, quote: object = {}, receivedAt = Date.now()) => {
      const value = { price: 71000, change: 8500, change_rate: 0.136, at: AT, session: null };
      live = { item: { code: "X", unit: "price", day, quote: { ...value, ...quote } }, receivedAt };
      vi.stubGlobal("fetch", serve());
      renderView();
      const price = await screen.findByText("71,000", { selector: "strong" });
      return price.parentElement!.textContent;
    };

    it("같은 날의 봉을 맞추고, 그 값의 시각을 적는다", async () => {
      expect(await receive("2026-12-15")).toBe(`71,000 +13.60% ${timeText(AT)} 기준`);
      const bars = setData.mock.calls.map(([data]) => data as { close?: number }[]);
      expect(bars.some((data) => data.at(-1)?.close === 71000)).toBe(true);
    });

    it("그날의 봉이 아직 없으면 봉은 두고 어느 날까지인지 알린다", async () => {
      expect(await receive("2026-12-16")).toContain("차트의 마지막 봉은 12-15");
      const bars = setData.mock.calls.map(([data]) => data as { close?: number }[]);
      expect(bars.some((data) => data.at(-1)?.close === 71000)).toBe(false);
    });

    it("장중인데 늦은 값이면 얼마나 늦었는지 적는다", async () => {
      const at = new Date(Date.now() - 20 * 60_000).toISOString();
      expect(await receive("2026-12-15", { session: "regular", at })).toContain(
        "정규장 · 약 20분 지연",
      );
    });

    it("시간외 가격은 정규장 종가와 따로 보인다", async () => {
      const extended = { price: 72000, change_rate: 0.0141, at: AT };
      expect(await receive("2026-12-15", { session: "post", extended })).toContain("정규장 종가");
      expect(screen.getByText("애프터마켓").closest("p")?.textContent).toBe(
        `애프터마켓 72,000.00 +1.41% ${timeText(AT)} 정규장 종가 대비`,
      );
    });
  });

  it("봉이 하나면 등락률 없이 종가만 보여 준다", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(CHART)));
    renderView();
    const day = await screen.findByText("2026-12-14 기준");
    expect(day.parentElement?.textContent).not.toMatch(/%|대비/);
  });

  it("금액선을 가격대와 매매 방식으로 묶는다", () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    const labels = (name: string) =>
      within(screen.getByRole("group", { name }))
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent);
    expect(labels("가격대")).toEqual(["지지·저항", "피보나치", "피벗(주)", "피벗(월)", "매물대"]);
    expect(labels("매매 방식")).toEqual(["분할매수", "눌림목", "돌파", "과매도 반등"]);
  });

  it("메인 창 지표의 이름은 범례에 둔다", async () => {
    const bb = { period: 20, k: 2, upper: [3], middle: [2], lower: [1] };
    const indicators = { ...CHART.indicators, bb, volume_ma: { "20": [10] } };
    const chart = { ...CHART, indicators };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(chart)));
    renderView();
    const legend = await screen.findByRole("list", { name: "차트 범례" });
    const items = within(legend).getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual([
      "MA5",
      "볼린저밴드 20, ±2σ",
      "거래량 MA20",
    ]);
    // 모두 메인 창에, 범례와 같은 색으로. 거래량 이평만 거래량 창에 그린다
    const { lines, band, volumeAverage } = CHART_COLORS.light;
    const colors = [lines[0]!, band, volumeAverage];
    items.forEach((item, i) => {
      const probe = document.createElement("i");
      probe.style.background = colors[i]!;
      expect(item.querySelector("i")?.style.background).toBe(probe.style.background);
    });
    expect(series.filter((s) => s.color && s.pane === 0)).toEqual([
      { pane: 0, color: lines[0], value: undefined },
      { pane: 0, color: band, value: 3 },
      { pane: 0, color: band, value: 2 },
      { pane: 0, color: band, value: 1 },
    ]);
    expect(series).toContainEqual(
      expect.objectContaining({ pane: 1, color: volumeAverage, value: 10 }),
    );
  });

  it("아래 창 지표는 서로 다른 창에 그린다", async () => {
    const macd = { fast: 12, slow: 26, signal: 9, macd: [1], signal_line: [1], histogram: [0] };
    const atr = { period: 14, values: [0.1234, 0.000001] };
    const stoch = { period: 14, smooth: 3, signal: 3, k: [81.5], d: [70] };
    const chart = { ...CHART, indicators: { ...CHART.indicators, macd, stoch, atr } };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() => Promise.resolve(Response.json(chart))),
    );
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });

    expect(Object.fromEntries(panes)).toEqual({
      1: "거래량 10",
      2: "RSI14 55.50",
      3: "MACD 12,26 1.00 | 시그널 9 1.00",
      4: "%K 14,3 81.50 | %D 3 70.00",
      5: "ATR14 0.1234",
    });
    expect(setData).toHaveBeenCalledWith([{ time: "2026-12-14", value: 81.5 }]);

    // 자릿수는 가장 큰 값으로 정한다. 작은 종목(환율)이 0.12 로 뭉개지지 않고, 거래정지로 0 에 가까워져도 길어지지 않는다
    expect(series.find((s) => s.pane === 5)?.format?.(0.1234)).toBe("0.1234");

    // MACD(히스토그램, MACD, 시그널)는 값이 작아 국내 주식도 소수 둘째 자리까지
    const macdPane = series.filter((s) => s.pane === 3);
    expect(macdPane.map((s) => s.format?.(-1234.5))).toEqual(Array(3).fill("-1,234.50"));
    expect(macdPane.map((s) => s.minMove)).toEqual(Array(3).fill(0.01));
  });

  it("값이 작은 종목은 MACD 를 0.00 으로 적지 않는다", async () => {
    const macd = { fast: 12, slow: 26, signal: 9, macd: [-0.00312], signal_line: [0.0021] };
    const chart = {
      ...CHART,
      indicators: { ...CHART.indicators, macd: { ...macd, histogram: [0] } },
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(chart)));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    expect(panes.get(3)).toBe("MACD 12,26 -0.003120 | 시그널 9 0.002100");
  });

  it("어두운 화면으로 바꾸면 차트도 어두운 색으로 다시 그린다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    await screen.findByRole("region", { name: "매물대" });
    expect(background).toBe(CHART_COLORS.light.background);

    fireEvent.click(screen.getByRole("button", { name: /어둡게/ }));
    expect(background).toBe(CHART_COLORS.dark.background);
    expect(createPriceLine).toHaveBeenLastCalledWith(expect.objectContaining({ price: 30 }));
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 61000, color: "#51cf66" }),
    );
    expect(attached(VolumeBarsPrimitive)).toEqual([expect.objectContaining({ color: "#c0b13a" })]);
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
    expect(chartQuery(fetchMock, 1).get("sr")).toBe("true");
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

  describe("고른 날의 시세", () => {
    const TURNOVER = { currency: "KRW", values: [100_000, 230_000_000, null] };
    const CANDLES = [
      { t: "2026-12-10", o: 100, h: 110, l: 90, c: 100, v: 1000 },
      { t: "2026-12-11", o: 100, h: 130, l: 95, c: 120, v: 2_000_000 },
      { t: "2026-12-14", o: 120, h: 125, l: 100, c: 108, v: null },
    ];
    const show = async (turnover: object | null = TURNOVER, volume_ma: object = {}) => {
      const chart = {
        ...CHART,
        candles: CANDLES,
        turnover,
        indicators: { ...CHART.indicators, ma: {}, rsi: null, volume_ma },
      };
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(chart))),
      );
      renderView();
      return screen.findByRole("group", { name: "고른 날의 시세" });
    };

    it("마지막 봉을 보이다가 십자선이 놓인 날로 바꾸고, 벗어나면 되돌린다", async () => {
      const info = await show();
      expect(crosshairMode).toBe(0); // 가로선을 종가에 붙이지 않는다
      expect(info.textContent).toBe(
        "날짜2026-12-14시가1200 (0.00%)고가125+5 (+4.17%)저가100-20 (-16.67%)종가108-12 (-10.00%)거래량–거래대금(어림)–가격 아래는 앞 봉 종가 대비 등락입니다.",
      );

      moveTo("2026-12-11");
      expect(info.textContent).toBe(
        "날짜2026-12-11시가1000 (0.00%)고가130+30 (+30.00%)저가95-5 (-5.00%)종가120+20 (+20.00%)거래량2,000,000거래대금(어림)2.3억원가격 아래는 앞 봉 종가 대비 등락입니다.",
      );
      moveTo("2026-12-10"); // 앞 봉이 없으면 등락을 적지 않는다
      expect(info.textContent).toMatch(/종가100거래량1,000거래대금/);
      moveTo(undefined);
      expect(info.textContent).toContain("2026-12-14");
    });

    it("누른 날은 마우스가 벗어나도 남고, 다시 누르거나 단추로 푼다", async () => {
      const info = await show();
      const button = () => screen.queryByRole("button", { name: "고정 풀기" });
      expect(button()).toBeNull();

      clickOn("2026-12-10");
      moveTo("2026-12-11");
      expect(info.textContent).toContain("2026-12-11");
      moveTo(undefined);
      expect(info.textContent).toContain("2026-12-10");
      clickOn(undefined); // 봉이 없는 자리는 무시한다
      expect(info.textContent).toContain("2026-12-10");
      clickOn("2026-12-10");
      expect(info.textContent).toContain("2026-12-14");

      clickOn("2026-12-10");
      fireEvent.click(button()!);
      expect(info.textContent).toContain("2026-12-14");
      expect(button()).toBeNull();
      expect(document.activeElement).toBe(info);
    });

    it("차트를 다시 만들면 십자선이 놓였던 날은 잊고 고정한 날은 남긴다", async () => {
      const info = await show();
      moveTo("2026-12-11"); // 터치로 길게 누르면 손을 떼도 십자선이 남는다
      fireEvent.click(screen.getByRole("button", { name: /어둡게/ }));
      expect(info.textContent).toContain("2026-12-14");

      clickOn("2026-12-10");
      expect(info.textContent).toContain("2026-12-10");
      fireEvent.click(screen.getByRole("button", { name: /밝게/ }));
      expect(info.textContent).toContain("2026-12-10");
    });

    it("고정한 날이 새로 받은 봉에 없으면 마지막 봉을 보이고 단추를 감춘다", async () => {
      const info = await show();
      clickOn("2026-12-10");
      const chart = {
        ...CHART,
        candles: CANDLES.slice(1),
        indicators: { ...CHART.indicators, ma: {}, rsi: null },
      };
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(chart))),
      );
      fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
      await waitFor(() => expect(info.textContent).toContain("2026-12-14"));
      expect(screen.queryByRole("button", { name: "고정 풀기" })).toBeNull();
    });

    it("해외 종목은 소수점까지, 등락은 오르내림 색으로", async () => {
      params.code = "AAPL";
      const info = await show();
      moveTo("2026-12-11");
      for (const text of ["100.00", "130.00", "95.00", "120.00"])
        expect(within(info).getByText(text)).toBeTruthy();
      const move = within(info).getByText("(+20.00%)").parentElement!;
      expect(move.textContent).toBe("+20.00 (+20.00%)");
      expect(move.style.color).toContain("rgb(224, 49, 49)");
    });

    it("서버가 거래대금을 주지 않으면 칸을 두지 않는다", async () => {
      const info = await show(null);
      moveTo("2026-12-11");
      expect(info.textContent).not.toContain("거래대금");
    });

    it("아래쪽 막대를 거래대금으로 바꾸고, 단위가 다른 거래량 이평은 뺀다", async () => {
      await show(TURNOVER, { "20": [null, 1500, 1500] });
      const below = () => series.filter((s) => s.pane === 1).map((s) => s.value);
      const legend = () => screen.getByRole("list", { name: "차트 범례" }).textContent;
      const button = screen.getByRole("button", { name: "거래대금 막대" });
      expect(below()).toEqual([2_000_000, 1500]);
      expect(legend()).toBe("거래량 MA20");

      fireEvent.click(button);
      expect(button.getAttribute("aria-pressed")).toBe("true");
      expect(below()).toEqual([230_000_000]);
      moveTo("2026-12-11");
      expect(panes.get(1)).toBe("거래대금(어림) 2.3억원");
      expect(legend()).toBe("");
      expect(screen.getByText(/거래량 막대에서만/)).toBeTruthy();

      fireEvent.click(button);
      expect(below()).toEqual([2_000_000, 1500]);
    });

    it("거래대금을 켜 두었어도 거래대금이 없는 종목은 거래량을 그리고 단추를 감춘다", async () => {
      chartSettings.update((s) => ({ ...s, turnover: true }));
      await show(null, { "20": [null, 1500, 1500] });
      expect(series.filter((s) => s.pane === 1)).toHaveLength(2);
      expect(panes.get(1)).toBe("거래량 –");
      expect(screen.queryByRole("button", { name: "거래대금 막대" })).toBeNull();
    });

    it("거래량 창에 이름과 고른 날의 값을 적는다", async () => {
      await show();
      expect(panes.get(1)).toBe("거래량 –");
      expect(series.find((s) => s.pane === 1)?.format?.(45_870_000)).toBe("4587만");
      moveTo("2026-12-11");
      expect(panes.get(1)).toBe("거래량 2,000,000");
      clickOn("2026-12-10");
      moveTo(undefined);
      expect(panes.get(1)).toBe("거래량 1,000");
      redraw();
      expect(panes.get(1)).toBe("거래량 1,000");
    });

    it("고가는 빨강, 저가는 파랑으로 적는다", async () => {
      const info = await show();
      const colorOf = (name: string) =>
        (within(info).getByText(name).nextElementSibling as HTMLElement).style.color;
      expect(colorOf("고가")).toContain("rgb(224, 49, 49)");
      expect(colorOf("저가")).toContain("rgb(28, 126, 214)");
      expect(colorOf("시가")).toBe("");
    });

    it("십자선을 움직여도 차트를 다시 만들지 않는다", async () => {
      await show();
      const before = created;
      moveTo("2026-12-11");
      clickOn("2026-12-10");
      expect(created).toBe(before);
    });
  });

  it("가격축도 표처럼 쉼표와 자릿수를 맞춘다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    expect(series[0]!.format?.(183700)).toBe("183,700");
    expect(series[0]!.minMove).toBe(1);
    cleanup();

    params.code = "AAPL";
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    expect(series[0]!.format?.(1234.5)).toBe("1,234.50");
    expect(series[0]!.minMove).toBe(0.01);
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

  it("새 응답을 기다리는 동안 지난 선과 근거를 함께 두고, 끈 것은 바로 뺀다", async () => {
    let release = () => {};
    let holding = false;
    const hold = () => (holding ? new Promise<void>((resolve) => (release = resolve)) : undefined);
    vi.stubGlobal("fetch", serve(LINES, hold));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    await screen.findByRole("region", { name: "지지·저항선" });
    expect(srLines()).toHaveLength(2);

    // 켠 채로 지표를 바꾼다: 선과 패널이 그대로 있고 차트를 다시 만들지 않는다
    holding = true;
    const before = created;
    fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
    expect(await screen.findByText("불러오는 중…")).toBeTruthy();
    expect(screen.getByRole("region", { name: "지지·저항선" })).toBeTruthy();
    expect(srLines()).toHaveLength(2);
    expect(created).toBe(before);
    // 새로 켠 것만 계산 중이라고 적는다
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));
    expect(screen.getAllByText("금액선을 계산하는 중…")).toHaveLength(1);
    expect(screen.queryByText(/매수 가격을 낼 수 없습니다/)).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));
    holding = false;
    release();
    await vi.waitFor(() => expect(screen.queryByText("불러오는 중…")).toBeNull());
    expect(srLines()).toHaveLength(2);

    // 끄면 sr 없이 다시 받고, 기다리는 동안에도 선·패널이 바로 사라진다
    holding = true;
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    expect(screen.queryByRole("region", { name: "지지·저항선" })).toBeNull();
    expect(screen.queryByText("금액선을 계산하는 중…")).toBeNull();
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

  it("분할매수를 켜면 buy=true 로 받아 매수·손절선과 차수별 근거를 보여 준다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));

    const panel = await screen.findByRole("region", { name: "분할매수 가격" });
    const query = chartQuery(fetchMock, 1);
    expect([query.get("buy"), query.get("sr")]).toEqual(["true", null]);
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 61000, color: "#0c8599", title: "1차 매수" }),
    );
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 57000, color: "#6b7480", title: "손절" }),
    );
    expect(buyTitles()).toEqual(["1차 매수", "2차 매수", "손절"]);

    // 종가 62,500 대비: 61000 → -2.4%, 59000 → -5.6%, 57000 → -8.8%
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      [
        "1차 매수",
        "61,000",
        "-2.4%",
        "50.0%",
        "61,000",
        "지지선 반응 3회(2026-03-02 ~ 2026-11-20)",
      ],
      ["2차 매수", "59,000", "-5.6%", "50.0%", "59,983", "ATR 간격(가까운 지지선 없음)"],
      ["손절", "57,000", "-8.8%", "–", "–", "모두 샀을 때 손실 5.0%"],
    ]);
    expect(within(panel).getByText(/2026-12-14 종가까지 .* split_buy v1 · steps 2/)).toBeTruthy();
    expect(within(panel).getByText(/투자 권유가 아닙니다/)).toBeTruthy();
    expect(screen.queryByRole("region", { name: "지지·저항선" })).toBeNull();
  });

  it("최소 간격이 최대 간격보다 크면 지지선을 쓰지 않은 이유를 적는다", async () => {
    const formula = { ...BUY_FORMULA, params: { steps: 2, gap: 4, max_gap: 3 } };
    vi.stubGlobal("fetch", serve(LINES, undefined, [{ ...BUY_LINES[1], formula }]));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));

    expect(await screen.findByText(/gap 이 최대 간격 max_gap 보다 커/)).toBeTruthy();
    expect(screen.queryByText(/가까운 지지선 없음/)).toBeNull();
  });

  it("해외 종목, 응답 순서가 섞임, 기준 봉이 표시 봉에 없음(주봉)", async () => {
    params.code = "AAPL";
    const [first, second, stop] = BUY_LINES;
    const lines = [
      { ...stop, price: 170.126 },
      { ...second, price: 175.5, buy: { ...second!.buy, average_price: 178.244 } },
      { ...first, price: 181.25, buy: { ...first!.buy, average_price: 181.25 } },
    ].map((l) => ({ ...l, as_of: "2026-12-10", close: 185 }));
    vi.stubGlobal("fetch", serve(LINES, undefined, lines));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));

    const panel = await screen.findByRole("region", { name: "분할매수 가격" });
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].slice(0, 5).map((c) => c.textContent))).toEqual([
      ["1차 매수", "181.25", "-2.0%", "50.0%", "181.25"],
      ["2차 매수", "175.50", "-5.1%", "50.0%", "178.24"],
      ["손절", "170.13", "-8.0%", "–", "–"],
    ]);
  });

  it("금액선이 꺼져 있으면 응답을 기다리는 동안 차트를 다시 만들지 않는다", async () => {
    let release = () => {};
    let holding = false;
    const hold = () => (holding ? new Promise<void>((resolve) => (release = resolve)) : undefined);
    vi.stubGlobal("fetch", serve(LINES, hold));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    const before = created;

    holding = true;
    fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
    await screen.findByText("불러오는 중…");
    expect(created).toBe(before);

    holding = false;
    release();
    await vi.waitFor(() => expect(created).toBe(before + 1));
  });

  it("지지·저항과 분할매수를 함께 켜면 각 패널에 자기 선만 보인다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));

    const buy = await screen.findByRole("region", { name: "분할매수 가격" });
    const sr = screen.getByRole("region", { name: "지지·저항선" });
    expect(within(sr).getAllByRole("row")).toHaveLength(1 + LINES.length);
    expect(within(buy).getAllByRole("row")).toHaveLength(1 + BUY_LINES.length);
    expect(srLines()).toHaveLength(LINES.length);
    expect(buyTitles()).toHaveLength(BUY_LINES.length);
  });

  it("피보나치를 켜면 fib=true 로 받아 이은 두 점과 비율별 가격을 보여 준다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "피보나치" }));

    const panel = await screen.findByRole("region", { name: "피보나치 되돌림" });
    expect(chartQuery(fetchMock, 1).get("fib")).toBe("true");
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 62500, color: "#a0703c", title: "되돌림 50%" }),
    );
    expect(
      within(panel).getByText("상승 구간: 2026-08-03 50,000 → 2026-11-20 75,000"),
    ).toBeTruthy();
    expect(within(panel).queryByText(/실제 시작은 더 과거/)).toBeNull();
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      ["되돌림 0%", "75,000", "20.0%"],
      ["되돌림 50%", "62,500", "0.0%"],
      ["되돌림 100%", "50,000", "-20.0%"],
    ]);
    expect(within(panel).getByText(/fibonacci v1 · lookback 120/)).toBeTruthy();
    expect(within(panel).getByText(/닿았다는 것만으로 의미를 두지 .*돌파했는지는/)).toBeTruthy();
  });

  it("되돌림 구간이 잘렸으면 알리고, 하락 구간은 하락으로 적는다", async () => {
    const falling = fibLine(0, 50000, true);
    falling.swing = { ...falling.swing, start_price: 75000, end_price: 50000 };
    vi.stubGlobal("fetch", serve(LINES, undefined, BUY_LINES, [falling]));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "피보나치" }));

    expect(await screen.findByText(/실제 시작은 더 과거/)).toBeTruthy();
    expect(screen.getByText(/^하락 구간: 2026-08-03 75,000/)).toBeTruthy();
  });

  it("되돌림을 낼 수 없으면 이유와 기본 파라미터를 보여 준다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, BUY_LINES, []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "피보나치" }));

    expect(await screen.findByText(/되돌림을 낼 수 없습니다/)).toBeTruthy();
    expect(await screen.findByText(/계산 fibonacci v1 · lookback 120/)).toBeTruthy();
  });

  it("피벗(주)를 켜면 계산한 기간과 단계별 가격을 보여 준다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "피벗(주)" }));

    const panel = await screen.findByRole("region", { name: "피벗 포인트(주)" });
    expect(chartQuery(fetchMock, 1).get("pivot_week")).toBe("true");
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 65000, color: "#9c36b5", title: "주 R1" }),
    );
    expect(
      within(panel).getByText(
        "계산 기간: 2026-12-07 ~ 2026-12-11 (4봉) · 고가 65,000 · 저가 60,000 · 종가 62,500",
      ),
    ).toBeTruthy();
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      ["주 R1", "65,000", "4.0%"],
      ["주 P", "62,500", "0.0%"],
    ]);
    expect(within(panel).getByText(/가장 최근에 끝난 주의 .*근거는 찾지 못했습니다/)).toBeTruthy();
  });

  it("피벗(월)을 낼 수 없으면 이유와 계산식을 보여 준다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "피벗(월)" }));

    expect(await screen.findByText(/끝난 달의 봉이 부족하거나, 거래가 오래 멈췄거나/)).toBeTruthy();
    expect(await screen.findByText(/계산 pivot_month v1/)).toBeTruthy();
  });

  it("매물대를 켜면 계산 기간과 선 셋을 보여 준다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));

    const panel = await screen.findByRole("region", { name: "매물대" });
    expect(chartQuery(fetchMock, 1).get("vp")).toBe("true");
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 62500, color: "#827717", title: "최다 거래" }),
    );
    expect(
      within(panel).getByText(
        "계산 기간: 2026-06-30 ~ 2026-12-14 · 매물대 하단~상단에 거래의 71.2% · 가장 긴 막대는 전체 거래의 40.0%",
      ),
    ).toBeTruthy();
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      ["매물대 상단", "65,000", "4.0%"],
      ["최다 거래", "62,500", "0.0%"],
      ["매물대 하단", "60,000", "-4.0%"],
    ]);
    expect(within(panel).getByText(/어림한 참고값.*근거는 찾지 못했습니다/)).toBeTruthy();
    expect(within(panel).getByText(/막대 하나하나의 길이는 실제와 크게 다를 수/)).toBeTruthy();
    expect(attached(VolumeBarsPrimitive)).toHaveLength(1);
    // 셋이 12.5픽셀씩 떨어져 가운데 선만 이름표를 감춘다
    for (const labels of attached(LineLabelsPrimitive)) labels.updateAllViews();
    expect([...unlabeled]).toEqual(["최다 거래"]);
    expect(screen.getByText(/이름표는 겹치면 일부만/)).toBeTruthy();

    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    await vi.waitFor(() => expect(screen.queryByRole("region", { name: "매물대" })).toBeNull());
    expect(attached(VolumeBarsPrimitive)).toEqual([]);
    expect(attached(LineLabelsPrimitive)).toEqual([]);
    expect(screen.queryByText(/이름표는 겹치면 일부만/)).toBeNull();
  });

  it("매물대를 낼 수 없으면 이유와 기본 파라미터를 보여 준다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, undefined, undefined, undefined, []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));

    expect(await screen.findByText(/거래량이 며칠에 몰려 있는/)).toBeTruthy();
    expect(screen.queryByText(/이름표는 겹치면 일부만/)).toBeNull(); // 그린 선이 없다
    expect(await screen.findByText(/계산 volume_profile v1 · lookback 120/)).toBeTruthy();
  });

  it("눌림목을 켜면 매수·손절·목표와 근거를 보여 준다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "눌림목" }));

    const panel = await screen.findByRole("region", { name: "눌림목 매수" });
    expect(chartQuery(fetchMock, 1).get("pullback")).toBe("true");
    expect(createPriceLine).toHaveBeenCalledWith(
      expect.objectContaining({ price: 66000, color: "#364fc7", title: "눌림목 목표" }),
    );
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      ["눌림목 목표", "66,000", "5.6%", "매수가 대비 수익 10.0%"],
      ["눌림목 매수", "60,000", "-4.0%", "20일 이동평균"],
      ["눌림목 손절", "57,000", "-8.8%", "매수가 대비 손실 5.0%"],
    ]);
    expect(within(panel).getByText(/투자 권유가 아닙니다.*근거는 찾지 못했습니다/)).toBeTruthy();
  });

  it("살 수량은 한 주씩 살 수 있는 종목에만 둔다", async () => {
    const sized = PULLBACK_LINES.map((line) => ({
      ...line,
      quantity_per_loss: line.kind === "buy" ? 1 / 3000 : null,
    }));
    for (const [kind, count] of [
      ["stock", 1],
      ["index", 0],
    ] as const) {
      vi.stubGlobal(
        "fetch",
        vi
          .fn()
          .mockImplementation(async (url: URL) =>
            Response.json(
              url.pathname === "/api/formulas"
                ? FORMULAS
                : { ...CHART, symbol: { ...CHART.symbol, kind }, lines: sized },
            ),
          ),
      );
      renderView();
      fireEvent.click(await screen.findByRole("checkbox", { name: "눌림목" }));
      const panel = await screen.findByRole("region", { name: "눌림목 매수" });
      expect(within(panel).queryAllByRole("region", { name: "살 수량" })).toHaveLength(count);
      cleanup();
      localStorage.clear();
    }
  });

  it("참고값 안내와 계산 근거는 펼치지 않아도 보인다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    const sets = ["지지·저항", "분할매수", "피보나치", "피벗(주)", "매물대"];
    for (const name of [...sets, "눌림목", "돌파", "과매도 반등"])
      fireEvent.click(screen.getByRole("checkbox", { name }));
    await screen.findByRole("region", { name: "과매도 반등 매수" });
    const shown = (text: RegExp) =>
      screen.getAllByText(text, { selector: "p" }).filter((p) => !p.closest("details"));
    expect(shown(/참고값이며 (매매 신호가|투자 권유가) 아닙니다/)).toHaveLength(8);
    expect(shown(/근거는 찾지 못했습니다/)).toHaveLength(5); // 피벗, 매물대, 매매 방식 셋
    expect(shown(/종가까지 확정된 봉 기준.*계산 \w+ v1/)).toHaveLength(8);
  });

  it("받는 중에는 선이 없다고 알리지 않는다", async () => {
    let release = () => {};
    let holding = false;
    const hold = () => (holding ? new Promise<void>((resolve) => (release = resolve)) : undefined);
    vi.stubGlobal("fetch", serve(LINES, hold, [], [], [], [], []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    holding = true;
    fireEvent.click(screen.getByRole("checkbox", { name: "눌림목" }));
    expect(await screen.findByText("금액선을 계산하는 중…")).toBeTruthy();
    expect(screen.queryByText(/지금은 선이 없습니다/)).toBeNull();
    holding = false;
    release();
    expect(await screen.findByText(/^눌림목: 지금은 선이 없습니다/)).toBeTruthy();
  });

  it("그릴 선이 없는 것은 누른 단추 아래에서 알리고 이유로 이어 준다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, [], [], [], [], []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "눌림목" }));

    const notice = await screen.findByText(/^눌림목: 지금은 선이 없습니다/);
    const reason = within(notice).getByRole("link", { name: "이유 보기" }).getAttribute("href")!;
    const card = document.getElementById(reason.slice(1))!;
    expect(within(card).getByText(/상승 추세가 아니거나/)).toBeTruthy();
    expect(screen.queryByText(/^지지·저항: 지금은/)).toBeNull();

    fireEvent.click(screen.getByRole("checkbox", { name: "눌림목" }));
    expect(screen.queryByText(/지금은 선이 없습니다/)).toBeNull();
  });

  it("눌림목이 없으면 추세 조건을, 이동평균 설정이 거꾸로면 설정을 알린다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, [], [], [], [], []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "눌림목" }));
    expect(await screen.findByText(/상승 추세가 아니거나.*pullback v1/)).toBeTruthy();

    await applySetting("눌림목", /slow/, "20");
    expect(await screen.findByText(/fast 20\)이 긴 이동평균\(slow 20\)보다 짧아야/)).toBeTruthy();
    expect(screen.queryByText(/상승 추세가 아니거나/)).toBeNull();
  });

  it("돌파를 눌림목과 함께 켜면 이름과 근거로 나눠 보여 준다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "눌림목" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "돌파" }));

    const panel = await screen.findByRole("region", { name: "돌파 매수" });
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      ["돌파 목표", "71,500", "14.4%", "매수가 대비 수익 10.0%"],
      ["돌파 매수", "65,000", "4.0%", "최근 20일 최고가"],
      ["돌파 손절", "61,750", "-1.2%", "매수가 대비 손실 5.0%"],
    ]);
    expect(within(panel).getByText(/투자 권유가 아닙니다.*근거는 찾지 못했습니다/)).toBeTruthy();
    expect(caution(panel)).toMatch(
      /넘기 전에는 사지 않는.*되밀리는 일이 잦으니.*손실이 표보다 커질/,
    );
    expect(screen.getByRole("region", { name: "눌림목 매수" })).toBeTruthy();
  });

  it("돌파 선이 없으면 이유와 계산 조건을 알린다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, [], [], [], [], [], []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "돌파" }));
    expect(await screen.findByText(/봉이 모자라거나.*breakout v1 · lookback 20/)).toBeTruthy();
  });

  it("과매도 반등을 켜면 근거와 산 뒤의 주의를 보여 준다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "과매도 반등" }));

    const panel = await screen.findByRole("region", { name: "과매도 반등 매수" });
    const rows = within(panel).getAllByRole("row").slice(1);
    expect(rows.map((r) => [...r.children].map((c) => c.textContent))).toEqual([
      ["반등 목표", "69,300", "10.9%", "매수가 대비 수익 10.0%"],
      ["반등 매수", "63,000", "0.8%", "RSI(14)가 기준(25)을 다시 넘는 가격"],
      ["반등 손절", "59,850", "-4.2%", "매수가 대비 손실 5.0%"],
    ]);
    expect(within(panel).getByText(/투자 권유가 아닙니다.*근거는 찾지 못했습니다/)).toBeTruthy();
    expect(caution(panel)).toMatch(/더 떨어질.*종가가 다시 내려오면.*따로 적어 두세요.*오늘 봉/);
  });

  it("과매도가 아니면 드문 일임을 알린다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, [], [], [], [], [], [], []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "과매도 반등" }));
    expect(await screen.findByText(/과매도가 아닙니다.*oversold v1 · period 14/)).toBeTruthy();
  });

  it("설정을 적용하면 바꾼 값만 보내고, 기본값으로 되돌린다", async () => {
    const fetchMock = serve(LINES, undefined, undefined, undefined, undefined, []);
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    expect(await screen.findByText("매물대 설정(기본값)")).toBeTruthy();

    // 선이 없어도 바꾼 값을 근거로 보여 준다
    const form = await applySetting("매물대", /lookback/, "60");
    expect(await screen.findByText(/계산 volume_profile v1 · lookback 60/)).toBeTruthy();
    expect(chartQuery(fetchMock, 2).get("vp_params")).toBe("lookback:60");
    expect(screen.getByText("매물대 설정(lookback 60)")).toBeTruthy();
    expect(screen.getByRole("form", { name: "매물대 설정", hidden: true })).toBe(form);

    // 끄면 보내지 않고, 다시 켜면 바꾼 값이 남아 있다
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    await vi.waitFor(() => expect(screen.queryByText(/^매물대 설정/)).toBeNull());
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    expect(await screen.findByText("매물대 설정(lookback 60)")).toBeTruthy();

    fireEvent.click(resetButton("매물대"));
    expect(await screen.findByText(/계산 volume_profile v1 · lookback 120/)).toBeTruthy();
    const input = screen.getByRole<HTMLInputElement>("spinbutton", {
      name: /lookback/,
      hidden: true,
    });
    expect(input.value).toBe("120");
  });

  it("지표 기간을 바꾸면 그 값으로 다시 받고, 기본값으로 되돌린다", async () => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    chartSettings.update((s) => ({ ...s, toggles: { ...s.toggles, bb: true } }));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    const form = screen.getByRole("form", { name: "지표 숫자·색 바꾸기", hidden: true });
    const field = (name: string | RegExp) =>
      within(form).getByRole<HTMLInputElement>("spinbutton", { name, hidden: true });
    const type = (name: string | RegExp, value: string) =>
      fireEvent.change(field(name), { target: { value } });
    const apply = () =>
      fireEvent.click(within(form).getByRole("button", { name: "적용", hidden: true }));
    expect(field("이동평균 4").value).toBe("120");
    expect(field("이동평균 5").value).toBe("");

    // 짧은 것부터 한 번씩만 보낸다
    type("이동평균 1", "200");
    type("이동평균 4", "20");
    type(/배수/, "2.5");
    type(/^RSI/, "21");
    expect(
      fetchMock.mock.calls.filter(([url]) => (url as URL).pathname.endsWith("/chart")),
    ).toHaveLength(1);
    apply();
    expect(
      await screen.findByText("지표 숫자·색 바꾸기(바꿈: 이동평균·볼린저밴드·RSI)"),
    ).toBeTruthy();
    const query = chartQuery(fetchMock, 1);
    expect([query.get("ma"), query.get("bb"), query.get("rsi"), query.get("macd")]).toEqual([
      "20,60,200",
      "20,2.5",
      "21",
      "12,26,9",
    ]);
    expect(screen.getByText(/SMA 20·60·200 · BB 20, ±2.5σ.* · RSI 21\(Wilder\)/)).toBeTruthy();
    expect(chartSettings.current().value.indicatorParams).toEqual({
      ma: "20,60,200",
      bb: "20,2.5",
      rsi: "21",
    });

    // 범위를 벗어나면 적용하지 않는다
    type(/^RSI/, "101");
    apply();
    expect(chartSettings.current().value.indicatorParams.rsi).toBe("21");

    fireEvent.click(within(form).getByRole("button", { name: "모두 기본값으로", hidden: true }));
    expect(chartSettings.current().value.indicatorParams).toEqual({});
    expect(field(/^RSI/).value).toBe("14");
  });

  it("선마다 색을 바꾼다. 기간을 고쳐도 그 칸의 색이 따라가고, 기본 색이면 저장하지 않는다", async () => {
    vi.stubGlobal("fetch", serve());
    chartSettings.update((s) => ({ ...s, toggles: { ...s.toggles, bb: true, macd: false } }));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    const form = screen.getByRole("form", { name: "지표 숫자·색 바꾸기", hidden: true });
    const type = (name: string, value: string) =>
      fireEvent.change(within(form).getByLabelText(name), { target: { value } });
    const apply = () =>
      fireEvent.click(within(form).getByRole("button", { name: "적용", hidden: true }));
    const saved = () => chartSettings.current().value;
    expect(within(form).queryByLabelText("MACD 빠른 기간")).toBeNull(); // 끈 지표

    type("이동평균 1 색", "#111111");
    type("볼린저밴드 선 색", "#222222");
    type("RSI 선 색", CHART_COLORS.light.rsi);
    apply();
    expect(saved().indicatorColors).toEqual({ ma5: "#111111", bb: "#222222" });
    await vi.waitFor(() => expect(series.map(({ color }) => color)).toContain("#111111"));
    screen.getByText("지표 숫자·색 바꾸기(바꿈: 이동평균·볼린저밴드)");

    type("이동평균 1", "7");
    apply();
    expect(saved().indicatorColors).toEqual({ ma7: "#111111", bb: "#222222" });
    expect(saved().indicatorParams).toEqual({ ma: "7,20,60,120" });
  });

  it("순서가 맞지 않는 기간은 적용하지 않고 알린다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    const form = screen.getByRole("form", { name: "지표 숫자·색 바꾸기", hidden: true });
    fireEvent.change(within(form).getByLabelText("MACD 빠른 기간"), { target: { value: "30" } });
    fireEvent.click(within(form).getByRole("button", { name: "적용", hidden: true }));
    within(form).getByText("MACD: 빠른 기간 < 느린 기간 순서로 커야 합니다");
    expect(chartSettings.current().value.indicatorParams).toEqual({});
  });

  it.each(["", "19", "501", "60.5"])("범위를 벗어난 설정(%s)은 적용하지 않는다", async (value) => {
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    await applySetting("매물대", /lookback/, value);
    expect(screen.getByText("매물대 설정(기본값)")).toBeTruthy();
    // 이어서 올바른 값을 넣으면 그 요청만 나간다
    await applySetting("매물대", /lookback/, "500");
    await screen.findByText("매물대 설정(lookback 500)");
    expect(chartQuery(fetchMock, 2).get("vp_params")).toBe("lookback:500");
  });

  it("파라미터가 없는 계산식에는 설정이 없다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "피벗(월)" }));
    await screen.findByText(/계산 pivot_month v1/);
    expect(screen.queryByText(/^피벗\(월\) 설정/)).toBeNull();
  });

  it("켜 둔 지표·금액선과 바꾼 설정을 다른 종목에서도 처음부터 쓴다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    await applySetting("매물대", /lookback/, "60");
    await screen.findByText("매물대 설정(lookback 60)");
    cleanup();

    params.code = "AAPL";
    const fetchMock = serve();
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    expect(await screen.findByText("매물대 설정(lookback 60)")).toBeTruthy();
    await screen.findByRole("region", { name: "매물대" });
    const first = chartQuery(fetchMock, 0);
    expect([first.get("vp"), first.get("vp_params"), first.get("rsi"), first.get("macd")]).toEqual([
      "true",
      "lookback:60",
      null,
      "12,26,9",
    ]);
  });

  it("기억한 값을 서버가 받지 않으면 되돌리는 방법을 알린다", async () => {
    const stored = { lineToggles: { vp: true }, lineParams: { vp: { old_name: 1 } } };
    localStorage.setItem("chartline.chart-settings", JSON.stringify(stored));
    const ok = serve();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation((url: URL) =>
          url.searchParams.has("vp_params") ? new Response("", { status: 422 }) : ok(url),
        ),
    );
    renderView();
    expect((await screen.findByRole("alert")).textContent).toMatch(/기본값으로 되돌려/);

    await screen.findByRole("form", { name: "매물대 설정", hidden: true });
    fireEvent.click(resetButton("매물대"));
    expect(await screen.findByRole("region", { name: "매물대" })).toBeTruthy();
  });

  it("다시 계산하다 실패해도 설정은 남아 되돌릴 수 있다", async () => {
    const ok = serve();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation((url: URL) =>
          url.searchParams.has("vp_params") ? new Response("", { status: 502 }) : ok(url),
        ),
    );
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "매물대" }));
    await applySetting("매물대", /lookback/, "60");
    await screen.findByRole("alert");

    fireEvent.click(resetButton("매물대"));
    expect(await screen.findByRole("region", { name: "매물대" })).toBeTruthy();
    // 입력 칸도 함께 되돌아온다
    const input = screen.getByRole<HTMLInputElement>("spinbutton", {
      name: /lookback/,
      hidden: true,
    });
    expect(input.value).toBe("120");
  });

  it("매수 가격이 없으면 이유와 기본 파라미터를 보여 준다", async () => {
    vi.stubGlobal("fetch", serve(LINES, undefined, []));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));

    expect(
      await screen.findByText(/매수 가격을 낼 수 없습니다.*split_buy v1 · steps 3/),
    ).toBeTruthy();
  });

  describe("보이는 기간", () => {
    beforeEach(() => chartSettings.update((own) => ({ ...own, range: "1y" })));

    // 2026-12-14 에서 거꾸로 한 달에 한 봉, 4년
    const MONTHLY = Array.from({ length: 48 }, (_, i) => ({
      ...CHART.candles[0]!,
      t: new Date(Date.UTC(2023, i, 14)).toISOString().slice(0, 10),
    }));
    const chart = { ...CHART, candles: MONTHLY, missing: ["2024-01-05", "2026-12-11"] };
    const open = async () => {
      vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 11, 20) });
      const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json(chart)));
      vi.stubGlobal("fetch", fetchMock);
      const { rerender } = renderView();
      await screen.findByRole("img", { name: "가격 차트" });
      await new Promise(requestAnimationFrame); // 맞춘 구간이 그려진 뒤부터 움직일 수 있다
      return { fetchMock, rerender };
    };
    const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

    it("전체를 한 번만 받고, 기간은 보이는 구간만 바꾼다", async () => {
      const { fetchMock } = await open();
      expect(chartQuery(fetchMock, 0).get("from")).toBe("1970-01-01");
      expect(visible).toEqual({ from: 36, to: 47 }); // 1년

      press("3개월");
      expect(visible).toEqual({ from: 45, to: 47 });
      press("전체");
      expect(visible).toEqual({ from: 0, to: 47 });
      expect(screen.getByRole("button", { name: "전체" }).getAttribute("aria-pressed")).toBe(
        "true",
      );
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(created).toBe(1);
      expect(minBarSpacing * 15_000).toBeLessThan(200); // 휴대폰에서도 50년 치가 한 화면에 들어간다
    });

    it("차트를 다시 만들어도 보던 구간을 두고, 같은 기간을 누르면 돌아온다", async () => {
      await open();
      visible = { from: 10.5, to: 20 }; // 끌어서 옮겼다
      redraw();
      expect(created).toBe(2);
      expect(visible).toEqual({ from: 10.5, to: 20 });

      press("1년");
      expect(visible).toEqual({ from: 36, to: 47 });
    });

    it("지표를 바꿔 다시 받아도 보던 구간을 둔다", async () => {
      await open();
      visible = { from: 10.5, to: 20 };
      fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
      await vi.waitFor(() => expect(created).toBe(2));
      expect(visible).toEqual({ from: 10.5, to: 20 });
    });

    it("마지막 봉을 보고 있었으면 새로 생긴 봉을 따라간다", async () => {
      const { fetchMock } = await open();
      const candles = [...MONTHLY, { ...MONTHLY[0]!, t: "2026-12-21" }];
      fetchMock.mockImplementation(async () => Response.json({ ...chart, candles }));
      fireEvent(window, new Event("visibilitychange")); // 탭으로 돌아오면 다시 받는다
      await vi.waitFor(() => expect(created).toBe(2));
      expect(visible).toEqual({ from: 37, to: 48 });
    });

    it("주봉으로 바꾸면 다시 받고, 봉 번호가 달라지므로 고른 기간으로 다시 맞춘다", async () => {
      const { fetchMock } = await open();
      visible = { from: 10.5, to: 20 };
      // 같은 4년을 석 달에 한 봉으로. 봉 수가 달라 옛 번호를 밀어 맞춘 것과 구별된다
      const weekly = { ...chart, interval: "1w", candles: MONTHLY.filter((_, i) => i % 3 === 2) };
      let release = () => {};
      fetchMock.mockImplementation(async () => {
        await new Promise<void>((resolve) => (release = resolve));
        return Response.json(weekly);
      });
      expect(chartQuery(fetchMock, 0).get("interval")).toBeNull();
      press("주봉");
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
      expect(visible).toEqual({ from: 10.5, to: 20 }); // 기다리는 동안은 보던 그대로
      release();
      await vi.waitFor(() => expect(created).toBe(2));
      expect(chartQuery(fetchMock, 1).get("interval")).toBe("1w");
      expect(visible).toEqual({ from: 12, to: 15 });
      expect(screen.getByText(/주봉 · 수정주가/)).toBeTruthy();
      expect(screen.getByText(/^계산\(주봉\)/)).toBeTruthy();
      expect(screen.getByRole("group", { name: "고른 날의 시세" }).textContent).toMatch(
        /^마지막 거래일2026-12-14/,
      );
      expect(screen.queryByText(/금액선은 봉을 바꿔도/)).toBeNull();
      fireEvent.click(screen.getByRole("checkbox", { name: "지지·저항" }));
      expect(screen.getByText(/금액선은 봉을 바꿔도 일봉으로/)).toBeTruthy();
    });

    it("연봉으로 바꾸면 짧은 기간은 전체로 넓히고, 10년은 둔다", async () => {
      const { fetchMock } = await open();
      const range = () =>
        within(screen.getByRole("group", { name: "기간" }))
          .getAllByRole("button")
          .find((b) => b.getAttribute("aria-pressed") === "true")?.textContent;
      press("연봉");
      expect(range()).toBe("전체");
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
      expect(chartQuery(fetchMock, 1).get("interval")).toBe("1y");
      press("10년");
      press("월봉");
      press("연봉");
      expect(range()).toBe("10년");
    });

    it("가려진 탭에서 고른 기간은 그려지기 전에 차트를 다시 만들어도 남는다", async () => {
      await open();
      hidden = true;
      vi.stubGlobal("requestAnimationFrame", vi.fn());
      press("3년");
      redraw();
      expect(created).toBe(2);
      expect(visible).toEqual({ from: 12, to: 47 });
    });

    it("종목을 옮기면 이전 종목의 차트를 남기지 않고 고른 기간부터 보인다", async () => {
      const { fetchMock, rerender } = await open();
      visible = { from: 1, to: 5 };
      let release = () => {};
      fetchMock.mockImplementation(async () => {
        await new Promise<void>((resolve) => (release = resolve));
        return Response.json(chart);
      });
      params.code = "AAPL";
      rerender();
      expect(screen.queryByRole("img", { name: "가격 차트" })).toBeNull();
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
      release();
      await screen.findByRole("img", { name: "가격 차트" });
      expect(visible).toEqual({ from: 36, to: 47 });
    });

    it.each([
      ["음수였던 적이 없으면 지운다", CHART.candles[0]!.l, ""],
      ["음수였던 종목은 그대로 보인다", -40, "-100"],
    ])("가격축의 음수 눈금: %s", async (_name, l, text) => {
      const candles = [{ ...CHART.candles[0]!, l }];
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ ...CHART, candles })));
      renderView();
      await screen.findByRole("img", { name: "가격 차트" });
      expect(series[0]!.format!(-100)).toBe(text);
      expect(series[0]!.format!(1000)).toBe("1,000");
    });

    it("일목균형표는 마지막 봉 뒤의 구름이 보이게 자리를 더 낸다", async () => {
      const line = MONTHLY.map(() => 1);
      const ahead = Array(25).fill(1);
      const ichimoku = {
        ...{ periods: [9, 26, 52], displacement: 25, conversion: line, base: line },
        ...{ span_a: line, span_b: line, ahead_a: ahead, ahead_b: ahead },
      };
      const { fetchMock } = await open();
      const indicators = { ...CHART.indicators, ichimoku };
      fetchMock.mockImplementation(() => Promise.resolve(Response.json({ ...chart, indicators })));
      fireEvent.click(screen.getByRole("checkbox", { name: "일목균형표" }));
      await vi.waitFor(() => expect(visible).toEqual({ from: 36, to: 72 })); // 왼쪽 끝은 그대로다
      expect(attached(CloudPrimitive)).toHaveLength(1);
      press("1년");
      expect(visible).toEqual({ from: 36, to: 72 });
      expect(screen.getByRole("list", { name: "차트 범례" }).textContent).toContain("후행스팬");
      expect(screen.getByText(/후행스팬은 25봉 뒤에 나온 종가/)).toBeTruthy();

      fetchMock.mockImplementation(() => Promise.resolve(Response.json(chart)));
      fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
      await vi.waitFor(() => expect(visible).toEqual({ from: 36, to: 47 })); // 끄면 돌아온다
    });

    it("고른 기간에 봉이 없으면 전체를 보인다", async () => {
      await open();
      vi.setSystemTime(new Date(2028, 11, 20)); // 거래가 끊긴 종목
      press("1년");
      await vi.waitFor(() => expect(visible).toEqual({ from: 0, to: 47 }));
    });

    it("빠진 날은 고른 기간의 것만 알린다", async () => {
      await open();
      const status = () => screen.getByRole("status").textContent;
      expect(status()).not.toContain("2024-01-05");
      press("전체");
      expect(status()).toContain("2024-01-05, 2026-12-11");
    });

    it("보이는 차트를 종목과 마지막 봉 날짜로 이름 지어 저장한다", async () => {
      await open();
      press("이미지 저장");
      expect(vi.mocked(download).mock.calls[0]?.[1]).toMatch(/^005930\.KS-\d{4}-\d{2}-\d{2}\.png$/);
      expect(vi.mocked(annotate).mock.calls[0]?.[1].title).toMatch(
        /^삼성전자 005930\.KS · 일봉 · .* · 출처 /,
      );
    });

    it("전체 화면에도 금액선의 근거가 함께 들어간다", async () => {
      const targets: Element[] = [];
      Object.defineProperty(document, "fullscreenEnabled", { value: true, configurable: true });
      HTMLElement.prototype.requestFullscreen = async function (this: HTMLElement) {
        targets.push(this);
      };
      await open();
      press("전체 화면");
      expect(targets[0]?.contains(screen.getByRole("img", { name: "가격 차트" }))).toBe(true);
      expect(
        targets[0]?.contains(screen.getByRole("complementary", { name: "지표와 금액선" })),
      ).toBe(true);
      Reflect.deleteProperty(document, "fullscreenEnabled");
      Reflect.deleteProperty(HTMLElement.prototype, "requestFullscreen");
    });

    it("고른 기간을 다른 종목에서도 쓰고, 백테스트 기간은 바꾸지 않는다", async () => {
      await open();
      press("3년");
      cleanup();

      params.code = "AAPL";
      await open();
      expect(visible).toEqual({ from: 12, to: 47 });
      const range = screen.getByRole<HTMLSelectElement>("combobox", { name: /^기간/ });
      expect(range.value).toBe("5y");
      expect([...range.options].map((o) => o.text)).not.toContain("전체"); // 백테스트는 10년까지다
    });
  });

  it("직접 적은 가격을 이 종목의 차트에 긋고, 지우면 뺀다", async () => {
    vi.stubGlobal("fetch", serve());
    params.code = "005930.ks"; // 주소에 소문자로 와도 같은 종목이다
    renderView();
    const panel = await screen.findByRole("region", { name: "내 가격선" });
    fireEvent.change(await within(panel).findByRole("spinbutton", { name: "가격" }), {
      target: { value: "80000" },
    });
    fireEvent.change(within(panel).getByRole("textbox", { name: "메모" }), {
      target: { value: "목표" },
    });
    fireEvent.click(within(panel).getByRole("button", { name: "추가" }));

    expect(drawn.map(({ price, title }) => [title, price])).toContainEqual(["목표", 80000]);
    expect(within(panel).getByRole("rowheader").textContent).toBe("목표");
    expect(within(panel).getByRole<HTMLInputElement>("spinbutton").value).toBe("");
    expect(JSON.parse(localStorage.getItem("chartline.my-prices")!)).toEqual({
      "005930.KS": [{ price: 80000, memo: "목표", from: 70000 }],
    });

    fireEvent.click(within(panel).getByRole("button", { name: "목표 80,000 지우기" }));
    expect(drawn.map(({ title }) => title)).not.toContain("목표");
    expect(within(panel).queryByRole("table")).toBeNull();
  });

  it("산 평균 가격은 켜야만 차트에 긋고, 보유를 지우면 뺀다", async () => {
    const own = { code: "005930.KS", name: "삼성전자", quantity: 10, price: 65000 };
    localStorage.setItem("chartline.holdings", JSON.stringify([own]));
    vi.stubGlobal("fetch", serve());
    renderView();
    const panel = await screen.findByRole("region", { name: "보유" });
    const titles = () => drawn.map(({ title }) => title);
    expect(titles()).not.toContain("산 평균 가격"); // 저장한 그림에 모르는 새 들어가지 않는다
    fireEvent.click(screen.getByRole("button", { name: "산 가격 선" }));
    expect(drawn.map(({ price, title }) => [title, price])).toContainEqual(["산 평균 가격", 65000]);
    fireEvent.click(within(panel).getByRole("button", { name: "지우기" }));
    expect(titles()).not.toContain("산 평균 가격");
    expect(screen.queryByRole("button", { name: "산 가격 선" })).toBeNull();
  });

  it("배당락일을 켜면 점을 찍고 고른 날의 배당금을 보인다. 배당이 없는 종목에는 단추가 없다", async () => {
    const [day] = CHART.candles;
    const candles = [{ ...day, t: "2026-12-11" }, day];
    const chart = { ...CHART, candles, dividends: [{ t: "2026-12-11", amount: 370 }] };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async () => Response.json(chart)),
    );
    renderView();
    const button = await screen.findByRole("button", { name: "배당락일" });
    const info = () => screen.getByRole("group", { name: "고른 날의 시세" }).textContent;
    expect(marked).toEqual([]);
    expect(info()).not.toContain("배당금");
    fireEvent.click(button);
    expect(marked).toEqual(["2026-12-11"]);
    expect(screen.getByRole("list", { name: "차트 범례" }).textContent).toContain("배당락일");
    expect(info()).toContain("배당금–");
    moveTo("2026-12-11");
    expect(info()).toContain("배당금370원");
    cleanup();

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async () => Response.json(CHART)),
    );
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    expect(screen.queryByRole("button", { name: "배당락일" })).toBeNull();
  });

  it("다음 실적 발표일을 적고, 켜면 지난 발표일에 점을 찍는다", async () => {
    const [day] = CHART.candles;
    const candles = [{ ...day, t: "2026-12-11" }, day];
    const chart = { ...CHART, candles, dividends: [{ t: day!.t, amount: 370 }] };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async () => Response.json(chart)),
    );
    const next = { date: "2027-01-28", estimated: true };
    earnings = { earnings: { source: "fake", days: ["2026-12-11"], next }, failed: false };
    renderView();
    expect(await screen.findByText("종목 정보 2027-01-28")).toBeTruthy();
    expect(useEarnings).toHaveBeenLastCalledWith("005930.KS", true);
    const info = () => screen.getByRole("group", { name: "고른 날의 시세" }).textContent;
    fireEvent.click(screen.getByRole("button", { name: "배당락일" }));
    fireEvent.click(screen.getByRole("button", { name: "실적 발표일" }));
    expect(marked).toEqual(["2026-12-11", day!.t]); // 날짜순이어야 그려진다
    expect(screen.getByText(/국내 종목의 잠정 실적은 들어 있지 않습니다/)).toBeTruthy();
    expect(info()).not.toContain("실적 발표");
    moveTo("2026-12-11");
    expect(info()).toContain("실적 발표2026-12-11");
    cleanup();

    earnings = { failed: true };
    renderView();
    expect(await screen.findByText("종목 정보 실패")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "실적 발표일" })).toBeNull();
    earnings = { failed: false };
  });

  it("다른 종목의 가격은 긋지 않고, 차트를 받지 못해도 적은 가격은 지울 수 있다", async () => {
    const stored = { AAPL: [{ price: 1, memo: "남" }], "005930.KS": [{ price: 9, memo: "나" }] };
    localStorage.setItem("chartline.my-prices", JSON.stringify(stored));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 502 })));
    renderView();
    const panel = screen.getByRole("region", { name: "내 가격선" });
    expect(
      within(panel)
        .getAllByRole("rowheader")
        .map((th) => th.textContent),
    ).toEqual(["나"]);
    expect(within(panel).queryByRole("spinbutton")).toBeNull();
    await screen.findByRole("alert");
    expect(screen.queryByText(/가격축의 이름표/)).toBeNull();
    expect(screen.queryByRole("region", { name: "메모" })).toBeNull();
    act(() => notes.update(() => ({ "005930.KS": "산 이유" })));
    expect(screen.getByRole("textbox", { name: "이 종목의 메모" })).toBeTruthy();
    fireEvent.click(within(panel).getByRole("button", { name: "나 9 지우기" }));
    expect(within(panel).queryByRole("rowheader")).toBeNull();
  });

  describe("최근 봉을 먼저 받기", () => {
    const bar = CHART.candles[0]!;
    const OLD = Array.from({ length: 10 }, (_, i) => ({ ...bar, t: `2015-01-${10 + i}` }));
    const RECENT = Array.from({ length: 10 }, (_, i) => ({ ...bar, t: `2026-12-${10 + i}` }));
    const open = async (recent: object[] = RECENT) => {
      recentFrom = "2024-01-01";
      vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 11, 20) });
      let release = (() => {}) as (response: Response) => void;
      const full = new Promise<Response>((resolve) => (release = resolve));
      const fetchMock = vi.fn(async (url: URL) =>
        url.searchParams.get("from") === "1970-01-01"
          ? full
          : Response.json({ ...CHART, candles: recent }),
      );
      vi.stubGlobal("fetch", fetchMock);
      renderView();
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
      return (candles = [...OLD, ...RECENT]) =>
        act(async () => release(Response.json({ ...CHART, candles })));
    };
    const shown = async () => {
      await screen.findByRole("img", { name: "가격 차트" });
      await new Promise(requestAnimationFrame);
    };
    afterEach(() => (recentFrom = "9999-12-31"));

    it("최근 봉으로 먼저 그리고, 전체를 받아도 보던 봉을 그대로 둔다", async () => {
      const release = await open();
      await shown();
      expect(visible).toEqual({ from: 0, to: 9 });
      visible = { from: 2, to: 5 }; // 지난 봉을 보고 있다
      await release();
      await vi.waitFor(() => expect(created).toBe(2));
      expect(visible).toEqual({ from: 12, to: 15 });
    });

    it("그 사이에 더 긴 기간을 고르면 차트를 둔 채 기다렸다가 그 기간으로 맞춘다", async () => {
      const release = await open();
      await shown();
      fireEvent.click(screen.getByRole("button", { name: "전체" }));
      expect(visible).toEqual({ from: 0, to: 9 });
      await release();
      await vi.waitFor(() => expect(visible).toEqual({ from: 0, to: 19 }));
    });

    it("전체만 받지 못하면 고른 기간이 다 보이지 않는다고 알린다", async () => {
      recentFrom = "2024-01-01";
      const fetchMock = vi.fn(async (url: URL) =>
        url.searchParams.get("from") === "1970-01-01"
          ? new Response(null, { status: 502 })
          : Response.json({ ...CHART, candles: RECENT }),
      );
      vi.stubGlobal("fetch", fetchMock);
      renderView();
      await shown();
      fireEvent.click(screen.getByRole("button", { name: "전체" }));
      expect(await screen.findByText(/최근 봉만 보입니다/, {}, { timeout: 3000 })).toBeTruthy();
      expect(screen.queryByRole("alert")).toBeNull();
    });

    it("지표를 바꾼 뒤 전체를 받지 못하면 앞의 지표로 받은 최근 봉을 보이지 않는다", async () => {
      const release = await open();
      await shown();
      await release();
      await vi.waitFor(() => expect(created).toBe(2));
      vi.stubGlobal(
        "fetch",
        vi.fn(async () => new Response(null, { status: 502 })),
      );
      fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
      expect(await screen.findByRole("alert", {}, { timeout: 3000 })).toBeTruthy();
      expect(screen.queryByRole("img", { name: "가격 차트" })).toBeNull();
    });

    it("최근 봉이 없으면 전체를 기다린다. 시세가 없다고 하지 않는다", async () => {
      const release = await open([]);
      await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
      expect(screen.queryByText("시세가 없습니다")).toBeNull();
      await release(OLD);
      await shown();
      expect(visible?.to).toBe(9);
    });
  });

  describe("5분마다 새로 받기", () => {
    const BARS = [
      { t: "2026-12-10", o: 100, h: 110, l: 90, c: 100, v: 1000 },
      { t: "2026-12-11", o: 100, h: 130, l: 95, c: 120, v: 2000 },
    ];
    const at = (close: number, rsi: number) => ({
      ...CHART,
      candles: [BARS[0]!, { ...BARS[1]!, c: close }],
      indicators: {
        ...CHART.indicators,
        ma: { "5": [null, close] },
        rsi: { period: 14, values: [null, rsi] },
      },
    });
    const refetch = () => act(() => vi.advanceTimersByTimeAsync(300_000));
    const open = async (first: object = at(120, 55)) => {
      vi.useFakeTimers({ now: new Date(2026, 11, 11, 10) });
      const fetchMock = vi.fn().mockImplementation(async () => Response.json(first));
      vi.stubGlobal("fetch", fetchMock);
      renderView();
      await act(() => vi.advanceTimersByTimeAsync(100));
      return fetchMock;
    };
    const values = () => series.map((s) => s.value).filter((v) => v !== undefined);

    it("값만 바뀌면 차트를 다시 만들지 않고 봉과 지표를 바꾼다", async () => {
      const fetchMock = await open();
      expect(values()).toEqual(expect.arrayContaining([120, 55]));
      moveTo("2026-12-11");
      visible = { from: 0.5, to: 1 };

      fetchMock.mockImplementation(async () => Response.json(at(126, 60)));
      await refetch();
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(created).toBe(1);
      expect(visible).toEqual({ from: 0.5, to: 1 });
      expect(values()).toEqual(expect.arrayContaining([126, 60]));
      expect(values()).not.toContain(120);
      expect(screen.getByRole("group", { name: "고른 날의 시세" }).textContent).toContain(
        "종가126",
      );
    });

    it("받은 값이 같으면 아무것도 다시 넣지 않는다", async () => {
      const fetchMock = await open();
      setData.mockClear();
      await refetch();
      expect(fetchMock).toHaveBeenCalledTimes(2);
      expect(setData).not.toHaveBeenCalled();
    });

    it("새 봉이 생기면 다시 만든다", async () => {
      const fetchMock = await open();
      const next = at(120, 55);
      const candles = [...next.candles, { ...BARS[1]!, t: "2026-12-14" }];
      fetchMock.mockImplementation(async () => Response.json({ ...next, candles }));
      await refetch();
      expect(created).toBe(2);
    });

    it("새로 받는 동안 알리지 않고, 실패하면 차트를 둔 채 알렸다가 다음에 되살린다", async () => {
      const fetchMock = await open();
      let respond: (response: Response) => void = () => {};
      fetchMock.mockImplementation(() => new Promise<Response>((done) => (respond = done)));
      await refetch();
      expect(screen.queryByText("불러오는 중…")).toBeNull();

      fetchMock.mockImplementation(async () => new Response(null, { status: 502 }));
      respond(new Response(null, { status: 502 }));
      await act(() => vi.advanceTimersByTimeAsync(5_000)); // 한 번 더 해 본다
      expect(screen.getByRole("status").textContent).toContain("마지막으로 받은 차트");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(created).toBe(1);

      fetchMock.mockImplementation(async () => Response.json(at(126, 60)));
      await refetch();
      expect(screen.queryByRole("status")).toBeNull();
      expect(values()).toContain(126);
    });

    it("보던 차트가 있으면 404 가 와도 다시 받고, 처음부터 없으면 다시 묻지 않는다", async () => {
      const fetchMock = await open();
      fetchMock.mockImplementation(async () => new Response(null, { status: 404 }));
      await refetch();
      expect(screen.getByRole("status").textContent).toContain("마지막으로 받은 차트");
      fetchMock.mockImplementation(async () => Response.json(at(126, 60)));
      await refetch();
      expect(values()).toContain(126);

      cleanup();
      fetchMock.mockImplementation(async () => new Response(null, { status: 404 }));
      renderView();
      await act(() => vi.advanceTimersByTimeAsync(5_000));
      expect(screen.getByRole("alert").textContent).toContain("종목을 찾지 못했습니다");
      const asked = fetchMock.mock.calls.length;
      await refetch();
      await refetch();
      expect(fetchMock).toHaveBeenCalledTimes(asked);
    });

    it("보던 차트가 있는데 빈 시세가 오면 실패로 보고 차트를 둔다", async () => {
      const fetchMock = await open();
      fetchMock.mockImplementation(async () => Response.json({ ...at(1, 1), candles: [] }));
      await refetch();
      expect(screen.getByRole("status").textContent).toContain("마지막으로 받은 차트");
      expect(screen.queryByText("시세가 없습니다")).toBeNull();
      expect(created).toBe(1);
    });

    it("차트를 다시 만들어도 손으로 맞춘 가격축을 둔다", async () => {
      const fetchMock = await open();
      prices = { from: 80, to: 200 };
      const next = at(120, 55);
      const candles = [...next.candles, { ...BARS[1]!, t: "2026-12-14" }];
      fetchMock.mockImplementation(async () => Response.json({ ...next, candles }));
      await refetch();
      expect(created).toBe(2);
      expect(prices).toEqual({ from: 80, to: 200 });
    });

    it("켜 둔 채 날이 바뀌면 새 날까지 받는다. 그때 실패해도 차트를 둔다", async () => {
      const fetchMock = await open();
      expect(chartQuery(fetchMock, 0).get("to")).toBe("2026-12-11");
      vi.setSystemTime(new Date(2026, 11, 12, 0, 1));
      visible = { from: 0.5, to: 1 };
      fetchMock.mockImplementation(async () => new Response(null, { status: 502 }));
      await refetch();
      expect(chartQuery(fetchMock, fetchMock.mock.calls.length - 1).get("to")).toBe("2026-12-12");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(created).toBe(1);
      expect(visible).toEqual({ from: 0.5, to: 1 });
    });
  });

  it("차트를 받은 종목만 최근 본 종목에 남긴다", async () => {
    vi.stubGlobal("fetch", serve());
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    expect(recentSymbols.current().value).toEqual([{ code: "005930.KS", name: "삼성전자" }]);
    cleanup();

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 404 })));
    params.code = "NOPE";
    renderView();
    await screen.findByRole("alert");
    expect(recentSymbols.current().value).toHaveLength(1);
  });

  it("52주 최고·최저와 현재가까지의 거리를 보인다. 모르면 두지 않는다", async () => {
    const year_range = {
      high: 100000,
      high_date: "2026-06-25",
      from_high: -0.5015,
      low: 60000,
      low_date: "2026-01-02",
      from_low: 0.5974,
    };
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          Response.json({ ...CHART, candles: [{ ...CHART.candles[0], c: 70000 }], year_range }),
        ),
    );
    renderView();
    const text = (await screen.findByText(/52주 최고/)).parentElement!.textContent;
    expect(text).toContain("52주 최저 60,000 2026-01-02 현재가는 16.7% 위");
    expect(text).toContain("52주 최고 100,000 2026-06-25 현재가는 30.0% 아래");
    expect(text).toContain("막대의 세로선이 현재가");
    cleanup();

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(CHART)));
    renderView();
    await screen.findByRole("img", { name: "가격 차트" });
    expect(screen.queryByText(/52주/)).toBeNull();
  });

  it("없는 종목은 404 안내", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 404 })));
    renderView();

    expect((await screen.findByRole("alert")).textContent).toBe("종목을 찾지 못했습니다");
    expect(screen.queryByRole("region", { name: "백테스트" })).toBeNull();
  });

  it("시세가 없으면 안내만", async () => {
    const stored = { lineToggles: { vp: true } };
    localStorage.setItem("chartline.chart-settings", JSON.stringify(stored));
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async ({ pathname }: URL) => {
        return Response.json(pathname === "/api/formulas" ? FORMULAS : { ...CHART, candles: [] });
      }),
    );
    renderView();

    expect(await screen.findByText("시세가 없습니다")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "매물대" })).toBeNull();
  });

  it("code 가 없으면 요청하지 않는다", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    params.code = null;
    renderView();

    expect(screen.getByRole("heading", { name: "종목을 고르세요" })).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  describe("백테스트 패널", () => {
    const FILL = { t: "2026-12-10", step: 1, price: 60000.4, weight: 0.333333 };
    const BACKTEST = {
      symbol: CHART.symbol,
      source: "yfinance",
      formula: BUY_FORMULA,
      rules: { version: 1, take: 2, max_hold: 60, cost: 0.0015 },
      missing: [],
      summary: {
        first_date: "2021-12-23",
        last_date: "2026-12-22",
        bars: 1220,
        strategy: { total_return: 0.1, max_drawdown: 0.2 },
        hold: { total_return: 0.5, max_drawdown: 0.4 },
        trade_count: 0,
        win_rate: null,
        average_return: null,
        average_win: null,
        average_loss: null,
        average_bars_held: null,
        exposure: 0,
        ambiguous_bars: 0,
        any_day: null,
      },
      trades: [],
      open_trade: {
        fills: [FILL],
        end_date: "2026-12-22",
        end_price: 58000,
        reason: null,
        return_rate: -0.01,
        bars_held: 9,
      },
    };
    let chartFails = false;
    const calculate = async () => {
      chartFails = false;
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(async (url: URL) => {
          if (url.pathname.endsWith("/backtest")) return Response.json(BACKTEST);
          return chartFails ? new Response("", { status: 502 }) : Response.json(CHART);
        }),
      );
      const view = renderView();
      await screen.findByRole("img", { name: "가격 차트" });
      fireEvent.click(screen.getByRole("button", { name: "계산" }));
      await screen.findByText(/^2021-12-23 ~/);
      return view;
    };

    it("국내 주식 가격은 소수점 없이 보여 준다", async () => {
      await calculate();
      expect(screen.getByText("2026-12-10 1차 60,000")).toBeTruthy();
    });

    it("바꾼 분할매수 설정으로 계산하고, 그 뒤 설정이 바뀌면 알린다", async () => {
      const chart = serve();
      const fetchMock = vi
        .fn()
        .mockImplementation(async (url: URL) =>
          url.pathname.endsWith("/backtest") ? Response.json(BACKTEST) : chart(url),
        );
      vi.stubGlobal("fetch", fetchMock);
      renderView();
      await screen.findByRole("img", { name: "가격 차트" });
      fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));
      await applySetting("분할매수", /steps/, "4");
      expect(await screen.findByText(/바꾼 분할매수 설정\(steps 4\)으로 계산/)).toBeTruthy();

      fireEvent.click(screen.getByRole("button", { name: "계산" }));
      await screen.findByText(/^2021-12-23 ~/);
      const url = fetchMock.mock.calls
        .map(([u]) => u as URL)
        .find((u) => /backtest/.test(u.pathname));
      expect(url!.searchParams.get("params")).toBe("steps:4");
      expect(screen.queryByText(/설정이 바뀌었습니다/)).toBeNull();

      await applySetting("분할매수", /steps/, "5");
      expect(await screen.findByText(/설정이 바뀌었습니다/)).toBeTruthy();

      // 끄면 설정이 보이지 않으므로 기본값으로 계산한다
      fireEvent.click(screen.getByRole("checkbox", { name: "분할매수" }));
      await vi.waitFor(() => expect(screen.queryByText(/바꾼 분할매수 설정/)).toBeNull());
      fireEvent.click(screen.getByRole("button", { name: "계산" }));
      await vi.waitFor(() => expect(screen.queryByText(/설정이 바뀌었습니다/)).toBeNull());
      const last = fetchMock.mock.calls
        .map(([u]) => u as URL)
        .findLast((u) => /backtest/.test(u.pathname));
      expect(last!.searchParams.has("params")).toBe(false);
    });

    it("매매 방식도 켜 두었을 때만 바꾼 설정으로 계산한다", async () => {
      const chart = serve();
      const fetchMock = vi
        .fn()
        .mockImplementation(async (url: URL) =>
          url.pathname.endsWith("/backtest") ? Response.json(BACKTEST) : chart(url),
        );
      vi.stubGlobal("fetch", fetchMock);
      const sent = () =>
        fetchMock.mock.calls
          .map(([u]) => u as URL)
          .filter((u) => u.pathname.endsWith("/backtest"))
          .map((u) => [u.searchParams.get("formula"), u.searchParams.get("params")]);
      renderView();
      await screen.findByRole("img", { name: "가격 차트" });
      fireEvent.click(screen.getByRole("checkbox", { name: "돌파" }));
      await applySetting("돌파", /lookback/, "60");
      fireEvent.change(screen.getByRole("combobox", { name: /^방식/ }), {
        target: { value: "breakout" },
      });
      expect(await screen.findByText(/바꾼 돌파 설정\(lookback 60\)/)).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: "계산" }));
      await vi.waitFor(() => expect(sent()).toEqual([["breakout", "lookback:60"]]));
      await screen.findByText("계산을 마쳤습니다");

      fireEvent.click(screen.getByRole("checkbox", { name: "돌파" }));
      await vi.waitFor(() => expect(screen.queryByText(/바꾼 돌파 설정/)).toBeNull());
      fireEvent.click(screen.getByRole("button", { name: "계산" }));
      await vi.waitFor(() => expect(sent()[1]).toEqual(["breakout", null]));
    });

    it("차트를 다시 받다 실패해도 결과가 남는다", async () => {
      await calculate();
      chartFails = true;
      fireEvent.click(screen.getByRole("checkbox", { name: "RSI" }));
      await screen.findByRole("alert");
      expect(screen.getByText(/^2021-12-23 ~/)).toBeTruthy();
    });

    it("종목이 바뀌면 앞 종목의 결과를 지운다", async () => {
      const { rerender } = await calculate();
      params.code = "000660.KS";
      rerender();
      expect(screen.queryByText(/^2021-12-23 ~/)).toBeNull();
      expect(screen.getByRole("button", { name: "계산" })).toBeTruthy();
    });
  });
});
