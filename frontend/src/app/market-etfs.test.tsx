// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { MarketEtfs } from "./market-etfs";

let query = "";
vi.mock("next/navigation", () => ({
  usePathname: () => "/sectors",
  useSearchParams: () => new URLSearchParams(query),
}));

const EMPTY = { as_of: null, return_20: null, return_60: null, rsi: null, from_average: null };
const SECTOR = {
  source: "yfinance",
  base: "SPY",
  base_change_rate: -0.01135,
  as_of: "2026-12-30",
  quoted_at: "2026-12-31T16:35:00Z",
  pending: false,
  items: [
    {
      code: "XLE",
      name: "에너지",
      change_rate: -0.0012,
      as_of: "2026-12-30",
      return_20: 0.0312,
      return_60: 0,
      rsi: 58.4,
      from_average: 0.021,
    },
    {
      code: "XLU",
      name: "유틸리티",
      change_rate: 0.01,
      as_of: "2026-12-29",
      return_20: -0.02,
      return_60: null,
      rsi: null,
      from_average: null,
    },
    { code: "XLB", name: "소재", change_rate: null, ...EMPTY },
  ],
};

function renderCard(response: (url: string) => Response) {
  const fetch = vi.fn(async (url: string | URL) => response(String(url)));
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MarketEtfs />
    </QueryClientProvider>,
  );
  return fetch;
}
const text = () => screen.getByRole("region", { name: "대표 ETF" }).textContent;
beforeEach(() => {
  query = "";
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("받은 값을 보이고, 모르는 값은 비우고, 늦은 ETF 에는 날짜를 적는다", async () => {
  renderCard(() => Response.json(SECTOR));
  const link = await screen.findByRole("link", { name: "에너지" });
  expect(link.getAttribute("href")).toBe("/chart?code=XLE");
  expect(screen.getAllByRole("row").map((row) => row.textContent)).toEqual([
    "ETF등락20일 상대60일 상대RSI50일선 거리",
    "에너지 XLE-0.1%+3.1%0.0%58+2.1%",
    "유틸리티 XLU (2026-12-29 까지)+1.0%-2.0%–––",
    "소재 XLB–––––",
  ]);
  expect(text()).toContain("같은 때 S&P 500 ETF(SPY)는 -1.1%");
  expect(text()).toContain("2026-12-30 종가까지");
  expect(text()).toContain("매매 신호나 추천이 아닙니다");
  expect(screen.getByRole("status").textContent).toContain("받지 못했습니다");
});

it("일봉을 받는 동안에는 등락을 먼저 보인다", async () => {
  renderCard(() => Response.json({ ...SECTOR, pending: true }));
  await screen.findByRole("link", { name: "에너지" });
  expect(screen.getByRole("status").textContent).toContain("받고 있습니다");
});

it("주소의 묶음만 받고, 고르면 주소를 바꾼다", async () => {
  query = "etf=bond";
  const replace = vi.spyOn(window.history, "replaceState");
  const fetch = renderCard(() => Response.json({ ...SECTOR, base: null, base_change_rate: null }));
  await screen.findByRole("link", { name: "에너지" });
  expect(fetch.mock.calls.map(([url]) => String(url).split("?")[1])).toEqual(["group=bond"]);
  expect(screen.getByRole("button", { name: "채권" }).ariaPressed).toBe("true");
  expect(screen.getAllByRole("row")[0]?.textContent).toBe(
    "ETF등락20일 수익률60일 수익률RSI50일선 거리",
  );
  fireEvent.click(screen.getByRole("button", { name: "국내" }));
  expect(replace).toHaveBeenCalledWith(null, "", "/sectors?etf=domestic");
});

it("모르는 묶음이면 업종을 보이고, 받지 못하면 알린다", async () => {
  query = "etf=x";
  renderCard(() => Response.json({ detail: "장애" }, { status: 502 }));
  expect((await screen.findByRole("alert")).textContent).toContain("받지 못했습니다");
  expect(screen.getByRole("button", { name: "업종" }).ariaPressed).toBe("true");
});
