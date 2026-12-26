// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { rangeFor } from "@/lib/chart-data";

import { BacktestPanel } from "./backtest-panel";

const RESULT = {
  symbol: { code: "005930.KS", name: "삼성전자", market: "KOSPI", kind: "stock" },
  source: "yfinance",
  formula: { name: "split_buy", version: 1, params: { steps: 3 } },
  rules: { version: 1, take: 2, max_hold: 60, cost: 0.0015 },
  missing: ["2025-09-19"],
  summary: {
    first_date: "2021-12-23",
    last_date: "2026-12-22",
    bars: 1220,
    strategy: { total_return: 0.1, max_drawdown: 0.2 },
    hold: { total_return: 0.5, max_drawdown: 0.4 },
    trade_count: 1,
    win_rate: 1,
    average_return: null,
    average_win: 0.0153,
    average_loss: null,
    average_bars_held: 5,
    exposure: 0.4,
    ambiguous_bars: 0,
    any_day: null,
  },
  trades: [
    {
      fills: [
        { t: "2026-11-02", step: 1, price: 61000.4, weight: 0.333333 },
        { t: "2026-11-04", step: 2, price: 59000, weight: 0.333333 },
      ],
      end_date: "2026-11-06",
      end_price: 63000,
      reason: "take",
      return_rate: 0.0153,
      bars_held: 5,
    },
  ],
  open_trade: {
    fills: [{ t: "2026-12-10", step: 1, price: 60000, weight: 0.333333 }],
    end_date: "2026-12-22",
    end_price: 58000,
    reason: null,
    return_rate: -0.0121,
    bars_held: 9,
  },
};

/** 매매 방식의 결과: 한 번에 사고, 아무 날이나 샀을 때와의 비교가 있다 */
const BREAKOUT = {
  ...RESULT,
  formula: { name: "breakout", version: 1, params: { lookback: 20, stop: 1.5, reward: 2 } },
  rules: { ...RESULT.rules, take: null },
  summary: {
    ...RESULT.summary,
    average_return: 0.0027,
    any_day: { trade_count: 240, average_return: 0.0042 },
  },
  trades: [
    { ...RESULT.trades[0]!, fills: [{ t: "2026-11-02", step: 1, price: 61000, weight: 1 }] },
  ],
  open_trade: null,
};

function renderPanel(
  response: () => Response | Promise<Response>,
  lineParams?: ComponentProps<typeof BacktestPanel>["lineParams"],
) {
  const fetchMock = vi.fn().mockImplementation(async () => response());
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <BacktestPanel code="005930.KS" precision={0} lineParams={lineParams} />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const run = () => fireEvent.click(screen.getByRole("button", { name: "계산" }));
const choose = (label: string) => {
  const select = screen.getByRole<HTMLSelectElement>("combobox", { name: /^방식/ });
  const option = within(select).getByRole<HTMLOptionElement>("option", { name: label });
  fireEvent.change(select, { target: { value: option.value } });
};
const cells = (table: HTMLElement) =>
  within(table)
    .getAllByRole("row")
    .map((row) => [...row.children].map((c) => c.textContent));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("BacktestPanel", () => {
  it("눌러야 계산하고, 고른 기간과 비용(%)을 비율로 보낸다", async () => {
    const fetchMock = renderPanel(() => Response.json(RESULT));
    expect(fetchMock).not.toHaveBeenCalled();

    fireEvent.change(screen.getByRole("combobox", { name: /^기간/ }), { target: { value: "10y" } });
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "0.2" } });
    run();
    await screen.findByText(/^2021-12-23 ~/);

    const url = fetchMock.mock.calls[0]![0] as URL;
    expect(url.pathname).toBe("/api/symbols/005930.KS/backtest");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      ...rangeFor("10y"),
      formula: "split_buy",
      cost: "0.002",
    });
  });

  it("기본은 5년·서버 기본 비용이고, 계산하는 동안 다시 누를 수 없다", async () => {
    let release: (response: Response) => void = () => {};
    const fetchMock = renderPanel(() => new Promise<Response>((resolve) => (release = resolve)));
    run();
    expect(await screen.findByText("계산하는 중…")).toBeTruthy();
    expect((screen.getByRole("button", { name: "계산" }) as HTMLButtonElement).disabled).toBe(true);

    release(Response.json(RESULT));
    expect(await screen.findByText("계산을 마쳤습니다")).toBeTruthy();
    const url = fetchMock.mock.calls[0]![0] as URL;
    expect(Object.fromEntries(url.searchParams)).toEqual({
      ...rangeFor("5y"),
      formula: "split_buy",
      cost: "0.0015",
    });
  });

  it("단순 보유와의 비교를 먼저, 거래 통계를 그다음에 보여 준다", async () => {
    renderPanel(() => Response.json(RESULT));
    run();
    await screen.findByText("단순 보유보다 누적 수익률이 40.0%p 낮습니다.");

    const [comparison, stats, trades] = screen.getAllByRole("table", { hidden: true });
    expect(cells(comparison!).slice(1)).toEqual([
      ["누적 수익률", "+10.0%", "+50.0%"],
      ["최대 낙폭", "20.0%", "40.0%"],
    ]);
    expect(cells(stats!)).toEqual([
      ["끝난 거래", "1번"],
      ["승률", "100.0%"],
      ["평균 이익", "+1.5%"],
      ["평균 손실", "–"],
      ["평균 보유", "5.0봉"],
      ["보유한 날의 비율", "40.0%"],
    ]);
    expect(
      within(trades!)
        .getAllByRole("row", { hidden: true })
        .slice(1)
        .map((row) => [...row.children].map((c) => c.textContent)),
    ).toEqual([
      ["2026-12-10 1차 60,000", "2026-12-22 58,000 (종가 평가)", "보유 중", "-1.2%", "9봉"],
      ["2026-11-02 1차 61,0002026-11-04 2차 59,000", "2026-11-06 63,000", "익절", "+1.5%", "5봉"],
    ]);
    expect(screen.getByText(/최대 60봉 보유 · 비용 살 때와 팔 때 각각 0.15%/)).toBeTruthy();
    expect(screen.getByText(/2025-09-19\. 백테스트 계산에서 뺐습니다/)).toBeTruthy();
    expect(
      screen.getByText(/수익을 보장하지 않습니다.*모두 체결된 것으로.*split_buy v1 · steps 3/),
    ).toBeTruthy();
    expect(screen.getByText(/끝난 거래가 1번뿐이라/)).toBeTruthy();
  });

  it("매매 방식을 고르면 그 설정으로 계산하고, 아무 날이나 샀을 때와 견준다", async () => {
    const fetchMock = renderPanel(() => Response.json(BREAKOUT), {
      buy: { steps: 4 },
      breakout: { lookback: 60 },
    });
    choose("돌파");
    expect(screen.getByText(/바꾼 돌파 설정\(lookback 60\)으로 계산/)).toBeTruthy();
    run();
    await screen.findByText(/^2021-12-23 ~.*손절 매수가 - 1.5 ATR · 익절 손절 폭의 2배/);

    const query = (fetchMock.mock.calls[0]![0] as URL).searchParams;
    expect([query.get("formula"), query.get("params")]).toEqual(["breakout", "lookback:60"]);
    expect(cells(screen.getByRole("table", { name: "단순 보유와 비교" }))[0]).toEqual([
      "구분",
      "돌파",
      "단순 보유",
    ]);
    expect(cells(screen.getByRole("table", { name: "아무 날이나 샀을 때와 비교" }))).toEqual([
      ["구분", "돌파", "아무 날이나"],
      ["거래당 평균 수익률", "+0.27%", "+0.42%"],
      ["끝난 거래", "1번", "240번"],
    ]);
    expect(screen.getByText(/평균 수익률이 0.15%p 낮습니다.*우연일 수/)).toBeTruthy();
    expect(screen.getByText("2026-11-02 61,000")).toBeTruthy(); // 한 번에 사므로 차수가 없다
    expect(screen.getByText(/가진 돈 전부로.*breakout v1/)).toBeTruthy();
    expect(screen.queryByText(/1차만 산/)).toBeNull();
  });

  it("끝난 거래가 없는 매매 방식은 평균을 비워 둔다", async () => {
    const summary = { ...BREAKOUT.summary, trade_count: 0, average_return: null };
    renderPanel(() => Response.json({ ...BREAKOUT, summary, trades: [] }));
    choose("돌파");
    run();
    const table = await screen.findByRole("table", { name: "아무 날이나 샀을 때와 비교" });
    expect(cells(table).slice(1)).toEqual([
      ["거래당 평균 수익률", "–", "+0.42%"],
      ["끝난 거래", "0번", "240번"],
    ]);
    expect(screen.queryByText(/샀을 때보다/)).toBeNull();
    expect(screen.getByText(/끝난 거래가 없어/)).toBeTruthy();
  });

  it("계산한 뒤 매매 방식을 설정이 있는 다른 방식으로 바꾸면 방식만 알린다", async () => {
    renderPanel(() => Response.json(BREAKOUT), { pullback: { fast: 10 } });
    choose("돌파");
    run();
    await screen.findByText(/^2021-12-23 ~/);
    choose("눌림목");
    expect(screen.getAllByText(/다시 계산하세요/).map((e) => e.textContent)).toEqual([
      "아래는 돌파의 결과입니다. 눌림목 결과를 보려면 다시 계산하세요.",
    ]);
  });

  it("계산한 뒤 기간이나 비용을 바꾸면 이전 결과라고 알린다", async () => {
    renderPanel(() => Response.json(RESULT));
    run();
    await screen.findByText(/^2021-12-23 ~/);
    const range = screen.getByRole("combobox", { name: /^기간/ });
    const stale = () => screen.queryByText(/바꾸기 전의 결과/) !== null;
    expect(stale()).toBe(false);
    fireEvent.change(range, { target: { value: "1y" } });
    expect(stale()).toBe(true);
    fireEvent.change(range, { target: { value: "5y" } });
    expect(stale()).toBe(false);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "0.3" } });
    expect(stale()).toBe(true);
  });

  it("계산한 뒤 방식을 바꾸면 이전 방식의 결과라고 알린다", async () => {
    renderPanel(() => Response.json(RESULT));
    run();
    await screen.findByText(/^2021-12-23 ~/);
    expect(screen.queryByText(/다시 계산하세요/)).toBeNull();
    expect(screen.queryByRole("table", { name: "아무 날이나 샀을 때와 비교" })).toBeNull();
    choose("눌림목");
    expect(screen.getByText(/분할매수의 결과입니다. 눌림목 결과를 보려면 다시/)).toBeTruthy();
    choose("분할매수");
    expect(screen.queryByText(/다시 계산하세요/)).toBeNull();
  });

  it.each(["", "-1", "2.1"])("비용이 범위를 벗어나면(%s) 보내지 않는다", async (value) => {
    const fetchMock = renderPanel(() => Response.json(RESULT));
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value } });
    run();
    // 요청은 클릭 다음 틱에 나간다. 이어서 올바른 값으로 눌러 그 요청 하나만 나갔는지 본다
    await new Promise((resolve) => setTimeout(resolve, 20));
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "2" } });
    run();
    await screen.findByText(/^2021-12-23 ~/);
    expect(fetchMock.mock.calls.map(([url]) => (url as URL).searchParams.get("cost"))).toEqual([
      "0.02",
    ]);
  });

  it("실패를 알리고, 다시 누르면 새 결과로 바꾼다", async () => {
    const responses = [new Response("", { status: 502 }), Response.json(RESULT)];
    renderPanel(() => responses.shift()!);
    run();
    expect((await screen.findByRole("alert")).textContent).toContain("시세를 받지 못했습니다");

    run();
    await screen.findByText(/^2021-12-23 ~/);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("계산할 봉이 없으면 안내만", async () => {
    renderPanel(() =>
      Response.json({ ...RESULT, summary: null, trades: [], open_trade: null, missing: [] }),
    );
    run();
    expect(
      await screen.findByText("계산한 기간에 시세가 없습니다. 기간을 바꿔 보세요"),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
