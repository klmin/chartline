// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { watchlist } from "@/lib/watchlist";

import { EarningsSchedule } from "./earnings-schedule";

/** 종목 → 며칠 뒤 발표하는지. null 이면 없고, "failed" 면 받지 못했다 */
let days: Record<string, number | null | "failed"> = {};
const respond = async (url: URL) =>
  Response.json({
    source: "yahoo-earnings",
    items: url.searchParams
      .get("codes")!
      .split(",")
      .map((code) => {
        const left = days[code] ?? null;
        const date = `2027-01-${String(10 + Number(left)).padStart(2, "0")}`;
        return {
          code,
          next: typeof left === "number" ? { date, days_left: left, estimated: left > 1 } : null,
          failed: left === "failed",
        };
      }),
  });

function show(...codes: string[]) {
  watchlist.update(() => codes.map((code) => ({ code, name: `이름 ${code}` })));
  const fetchMock = vi.fn().mockImplementation(respond);
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <EarningsSchedule />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const links = () => screen.queryAllByRole("link").map((a) => a.getAttribute("href"));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  days = {};
});

describe("EarningsSchedule", () => {
  it("가까운 순으로 날짜와 남은 날을 보이고 차트로 간다. 상장 종목만 묻는다", async () => {
    days = { AAPL: 18, "005930.KS": 1, SPY: null };
    const fetchMock = show("AAPL", "BTC-USD", "SPY", "^GSPC", "005930.KS");
    expect(screen.getByText(/받는 중/)).toBeTruthy();
    const [first, second] = await screen.findAllByRole("listitem");
    expect(first!.textContent).toContain("1월 11일 (월)내일");
    expect(second!.textContent).toContain("1월 28일 (목) 예상18일 뒤");
    expect(links()).toEqual(["/chart?code=005930.KS", "/chart?code=AAPL"]);
    expect(screen.queryByText(/받는 중|받지 못했/)).toBeNull();
    expect((fetchMock.mock.calls[0]![0] as URL).searchParams.get("codes")).toBe(
      "005930.KS,AAPL,SPY",
    );
  });

  it("다섯 개를 먼저 보이고 펼친다", async () => {
    days = Object.fromEntries([..."ABCDEFG"].map((code, i) => [code, i]));
    show(..."ABCDEFG");
    fireEvent.click(await screen.findByRole("button", { name: "2개 더 보기" }));
    expect(links()).toHaveLength(7);
    fireEvent.click(screen.getByRole("button", { name: "가까운 것만 보기" }));
    expect(links()).toHaveLength(5);
  });

  it("발표일이 없는 것과 받지 못한 것을 다르게 알린다", async () => {
    days = { SPY: null };
    show("SPY");
    expect(await screen.findByText("예정된 실적 발표가 없습니다.")).toBeTruthy();
    cleanup();
    days = { AAPL: "failed", TSLA: 3 };
    show("AAPL", "TSLA");
    expect(await screen.findByText(/^1종목의 발표일을 받지 못했습니다/)).toBeTruthy();
    expect(links()).toHaveLength(1);
    cleanup();
    show("AAPL");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    cleanup();
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <EarningsSchedule />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/^실적 발표일을 받지 못했습니다/)).toBeTruthy();
    expect(screen.queryByText("예정된 실적 발표가 없습니다.")).toBeNull();
  });

  it("한 번 받은 뒤에 실패해도 5분 뒤에 다시 받고, 그동안 받은 것을 남긴다", async () => {
    vi.useFakeTimers();
    try {
      const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
      days = { AAPL: 1 };
      const fetchMock = show("AAPL");
      await wait(100);
      fetchMock.mockRejectedValueOnce(new TypeError("down"));
      await wait(3_600_000);
      expect(screen.getByText(/^실적 발표일을 받지 못했습니다/)).toBeTruthy();
      expect(links()).toHaveLength(1);
      expect(fetchMock).toHaveBeenCalledTimes(2);
      await wait(300_100);
      expect(fetchMock).toHaveBeenCalledTimes(3);
      expect(screen.queryByText(/받지 못했습니다/)).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("종목을 빼는 동안 나머지를 그대로 두고, 상장 종목이 없으면 그리지 않는다", async () => {
    days = { AAPL: 1, TSLA: 2 };
    show("AAPL", "TSLA");
    await screen.findAllByRole("link");
    act(() => watchlist.update((list) => list.filter(({ code }) => code !== "AAPL")));
    expect(links()).toEqual(["/chart?code=TSLA"]);
    act(() => watchlist.update(() => [{ code: "BTC-USD", name: "비트코인" }]));
    expect(screen.queryByRole("region")).toBeNull();
  });
});
