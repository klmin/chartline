// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { MarketBreadth } from "./market-breadth";

const BREADTH = {
  source: "yahoo-spark",
  as_of: "2026-12-30",
  counted: 500,
  missing: 3,
  advancing: 68,
  declining: 430,
  above_20: { count: 250, total: 500 },
  above_50: { count: 211, total: 500 },
  above_200: { count: 0, total: 0 },
  new_high: { count: 10, total: 497 },
  new_low: { count: 3, total: 497 },
  overbought: { count: 9, total: 497 },
  oversold: { count: 0, total: 497 },
};

function renderCard(response: () => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response()),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MarketBreadth />
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("비율과 종목 수, 빠진 종목 수를 보인다", async () => {
  renderCard(() => Response.json({ breadth: BREADTH, failed: false }));
  await screen.findByText("68 / 430");
  const values = screen.getAllByRole("cell").map((cell) => cell.textContent);
  expect(values).toEqual(["68 / 430", "50.0%", "42.2%", "–", "10개", "3개", "1.8%", "0.0%"]);
  const text = screen.getByRole("region").textContent;
  expect(text).toContain("2026-12-30 종가 기준, 500종목");
  expect(text).toContain("3종목은 시세를 받지 못해");
  expect(text).toContain("매매 신호가 아닙니다");
  expect(screen.queryByRole("alert")).toBeNull();
});

it("실패하면 마지막 값을 기준일과 함께 보인다", async () => {
  renderCard(() => Response.json({ breadth: BREADTH, failed: true }));
  expect((await screen.findByRole("alert")).textContent).toContain("2026-12-30 의 값");
  expect(screen.getByText("68 / 430")).toBeTruthy();
});

it("처음 계산하는 동안과 처음부터 실패한 때를 구별한다", async () => {
  renderCard(() => Response.json({ breadth: null, failed: false }));
  await screen.findByText(/계산하고 있습니다/);
  expect(screen.queryByRole("alert")).toBeNull();
  cleanup();
  renderCard(() => Response.json({ breadth: null, failed: true }));
  await screen.findByRole("alert");
  expect(screen.queryByText(/계산하고 있습니다/)).toBeNull();
});
