// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { themeChoice } from "@/lib/theme";

import { MinuteView } from "./minute-chart";

const chart = vi.hoisted(() => ({
  made: 0,
  fitted: 0,
  restored: undefined as object | undefined,
  hover: (() => {}) as (event: { logical?: number }) => void,
}));
vi.mock("lightweight-charts", () => ({
  CandlestickSeries: "candles",
  HistogramSeries: "volume",
  CrosshairMode: { Normal: 0 },
  createChart: () => {
    chart.made++;
    return {
      addSeries: () => ({ setData: () => {} }),
      panes: () => [],
      timeScale: () => ({
        fitContent: () => chart.fitted++,
        getVisibleLogicalRange: () => ({ from: 3, to: 7 }),
        setVisibleLogicalRange: (range: object) => (chart.restored = range),
      }),
      subscribeCrosshairMove: (listener: typeof chart.hover) => (chart.hover = listener),
      remove: () => {},
    };
  },
}));

const bar = (minute: string, c: number) => ({
  t: `2026-12-31T09:${minute}:00-05:00`,
  o: 10,
  h: 20,
  l: 5,
  c,
  v: 100,
});
const answer = (...bars: unknown[]) => ({ source: "yfinance", minutes: 5, bars });

function show(body: unknown) {
  const asked: string[] = [];
  const server = { body };
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({ matches: false, addEventListener: () => {}, removeEventListener: () => {} })),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: URL) => {
      asked.push(url.search);
      return server.body ? Response.json(server.body) : new Response(null, { status: 502 });
    }),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MinuteView code="AAPL" precision={2} />
    </QueryClientProvider>,
  );
  return { asked, server, client };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("마지막 봉을 보이다가 고른 봉의 값으로 바꾼다", async () => {
  show(answer(bar("30", 11), bar("35", 12)));
  await screen.findByText(/12\. 31\. 09:35 .* 종가 12\.00/);

  act(() => chart.hover({ logical: 0 }));
  screen.getByText(/09:30 .* 종가 11\.00 · 거래량 100/);
  act(() => chart.hover({}));
  screen.getByText(/09:35/);
});

it("새 시세가 오면 보던 자리를 두고 값만 바꾼다. 기간을 바꾸면 새로 맞춘다", async () => {
  const { asked, server, client } = show(answer(bar("30", 11)));
  await screen.findByText(/09:30/);
  const before = { ...chart };

  server.body = answer(bar("30", 11), bar("35", 12));
  await act(() => client.refetchQueries());
  await screen.findByText(/09:35/);
  expect([chart.made, chart.fitted]).toEqual([before.made, before.fitted]);

  server.body = answer(); // 장애가 빈 시세로 왔다
  await act(() => client.refetchQueries());
  await screen.findByRole("status");
  screen.getByText(/09:35/);

  act(() => themeChoice.update(() => "dark"));
  expect([chart.made, chart.restored]).toEqual([before.made + 1, { from: 3, to: 7 }]);

  server.body = answer(bar("30", 11));
  fireEvent.click(screen.getByRole("button", { name: "5일" }));
  await vi.waitFor(() => expect(chart.fitted).toBe(before.fitted + 1));
  expect(asked.at(-1)).toBe("?span=5d");
});

it("받지 못했거나 거래가 없으면 알린다", async () => {
  show(undefined);
  await screen.findByRole("alert");
  cleanup();
  show(answer());
  await screen.findByText(/거래를 받지 못했습니다/);
});
