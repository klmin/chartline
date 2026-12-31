// @vitest-environment jsdom
import { onlineManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { timeText } from "@/lib/market-overview";

import { MarketOverview } from "./market-overview";

vi.mock("@/lib/hooks/use-trends", () => ({ useTrends: () => new Map([["^KS11", [1, 2]]]) }));

vi.mock("@/lib/hooks/use-index-extended", () => ({
  useIndexExtended: () =>
    new Map([
      [
        "^KS11",
        {
          code: "SPY",
          quote: {
            price: 723,
            session: "post",
            extended: { price: 722, change_rate: 0.0012, at: "2026-12-31T21:12:00Z" },
          },
        },
      ],
    ]),
}));

const AT = "2026-12-23T11:05:40Z";
const OVERVIEW = {
  source: "yahoo-quote",
  groups: [
    {
      name: "국내",
      items: [
        {
          code: "^KS11",
          name: "코스피",
          unit: "price",
          has_chart: true,
          quote: { price: 5223.44, change: 50.03, change_rate: 0.00967, at: AT },
        },
        { code: "^KQ11", name: "코스닥", unit: "price", has_chart: true, quote: null },
      ],
    },
    {
      name: "환율·금리",
      note: "마이너스(역전)면 짧은 쪽이 더 높다는 뜻입니다.",
      items: [
        {
          code: "^TNX",
          name: "미 국채 10년",
          unit: "percent",
          has_chart: true,
          quote: { price: 5.011, change: -0.052, change_rate: -0.01, at: AT },
        },
        {
          code: "US10Y-US2Y",
          name: "금리차 10년-2년",
          unit: "spread",
          has_chart: false,
          quote: { price: -0.19, change: 0.02, change_rate: null, at: "2026-12-24" },
        },
      ],
    },
  ],
};

function renderOverview() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MarketOverview />
    </QueryClientProvider>,
  );
}

/** 응답 처리와 TanStack Query 의 알림(setTimeout 0)까지 흘려 보낸다 */
const settle = async (ms = 0) => {
  await act(() => vi.advanceTimersByTimeAsync(ms));
  for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
};

const parts = (link: HTMLElement) =>
  [...link.children].map((c) => (c.querySelector(".symbol-name b") ?? c).textContent);

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("MarketOverview", () => {
  it("묶음별로 현재값·등락·기준 시각을 보여 주고 차트로 연결한다", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => Response.json(OVERVIEW));
    vi.stubGlobal("fetch", fetchMock);
    renderOverview();
    expect(screen.getByText("불러오는 중…")).toBeTruthy();
    await settle();

    expect((fetchMock.mock.calls[0]?.[0] as URL).pathname).toBe("/api/market/overview");
    const domestic = within(screen.getByRole("list", { name: "국내" })).getAllByRole("link");
    // 시간외에는 그 지수를 따라가는 ETF 의 등락이 붙는다
    const [extended] = domestic[0]!.getElementsByClassName("extended");
    expect(extended?.textContent).toContain("애프터마켓 SPY +0.12%");
    extended?.remove();
    expect(domestic.map(parts)).toEqual([
      ["코스피", "5,223.44", "+0.97%", timeText(AT), ""], // 마지막은 추세선
      ["코스닥", "–", "–"], // 받지 못한 항목도 차트로는 갈 수 있다
    ]);
    expect(domestic.map((a) => a.getAttribute("href"))).toEqual([
      "/chart?code=%5EKS11",
      "/chart?code=%5EKQ11",
    ]);
    expect(screen.getByText("+0.97%").style.color).toContain("rgb(224, 49, 49)");
    expect(screen.getByText("-5.2bp").style.color).toContain("rgb(28, 126, 214)");
    // 일봉이 없는 항목은 차트로 연결하지 않는다
    const spread = screen.getByText("금리차 10년-2년").closest<HTMLElement>(".quote")!;
    expect(parts(spread)).toEqual(["금리차 10년-2년", "-0.190%p", "+2.0bp", "12. 24. 하루 한 번"]);
    expect(spread.closest("a")).toBeNull();
    // 설명은 그 묶음의 제목 곁에 있다
    const title = screen.getByText(/역전/).closest<HTMLElement>(".info-title")!;
    expect(within(title).getByRole("heading").textContent).toBe("환율·금리");
    // 매매 신호가 아니라는 말은 정보 단추를 열지 않아도 보인다
    expect(screen.getByText(/매매 신호가 아닙니다/).closest(".info")).toBeNull();
    expect(screen.getByText(/비공식 시세/)).toBeTruthy();
    expect(screen.queryByText("불러오는 중…")).toBeNull();
  });

  it("1분마다 다시 받고, 실패하면 알리면서 마지막 값을 남긴다", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => Response.json(OVERVIEW));
    vi.stubGlobal("fetch", fetchMock);
    renderOverview();
    await settle();

    fetchMock.mockImplementation(async () => new Response("", { status: 502 }));
    await settle(60_000);

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("alert").textContent).toMatch(
      /새로 받지 못했습니다.*마지막으로 받은 값/,
    );
    expect(screen.getByText("5,223.44")).toBeTruthy();

    fetchMock.mockImplementation(async () => Response.json(OVERVIEW));
    await settle(60_000);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("오프라인이면 조용히 멈추지 않고 알린다", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async () => Response.json(OVERVIEW)),
    );
    renderOverview();
    await settle();

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    act(() => onlineManager.setOnline(false));
    await settle(60_000);

    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.getByText("5,223.44")).toBeTruthy();
    onlineManager.setOnline(true);
  });

  it("처음부터 실패하면 안내만", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 502 })));
    renderOverview();
    await settle();

    expect(screen.getByRole("alert").textContent).toBe(
      "시황을 받지 못했습니다. 1분마다 다시 시도합니다.",
    );
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.getByText(/비공식 시세/)).toBeTruthy();

    // 다시 시도하는 동안에도 안내가 그대로다
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    await settle(60_000);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.queryByText("불러오는 중…")).toBeNull();
  });
});
