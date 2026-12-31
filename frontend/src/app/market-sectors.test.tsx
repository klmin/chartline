// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { MarketSectors } from "./market-sectors";

const SECTORS = {
  source: "yahoo-spark",
  as_of: "2026-12-30",
  quoted_at: "2026-12-31T16:35:00Z",
  base_change_rate: -0.01135,
  items: [
    {
      code: "XLE",
      name: "에너지",
      change_rate: -0.0012,
      relative_20: 0.0312,
      relative_60: 0,
      rsi: 58.4,
      from_average: 0.021,
    },
    {
      code: "XLB",
      name: "소재",
      change_rate: null,
      relative_20: -0.02,
      relative_60: null,
      rsi: null,
      from_average: null,
    },
  ],
};

function renderCard(response: () => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response()),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MarketSectors />
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("업종마다 값을 보이고 모르는 값은 비운다", async () => {
  renderCard(() => Response.json(SECTORS));
  const link = await screen.findByRole("link", { name: "에너지" });
  expect(link.getAttribute("href")).toBe("/chart?code=XLE");
  expect(screen.getAllByRole("row").map((row) => row.textContent)).toEqual([
    "업종등락20일 상대60일 상대RSI50일선 거리",
    "에너지 XLE-0.1%+3.1%0.0%58+2.1%",
    "소재 XLB–-2.0%–––",
  ]);
  const text = screen.getByRole("region").textContent;
  expect(text).toContain("업종 ETF 기준");
  expect(text).toContain("SPY 는 -1.1%");
  expect(text).toContain("2026-12-30 종가까지");
  expect(text).toContain("매매 신호가 아닙니다");
});

it("받지 못하면 알린다", async () => {
  renderCard(() => Response.json({ detail: "장애" }, { status: 502 }));
  expect((await screen.findByRole("alert")).textContent).toContain("받지 못했습니다");
});
