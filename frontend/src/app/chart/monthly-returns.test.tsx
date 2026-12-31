// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { MonthlyReturns } from "./monthly-returns";

const year = (y: number, january: number | null, total: number | null = null) => ({
  year: y,
  months: [january, ...Array<null>(11).fill(null)],
  total,
});
const summary = [
  { count: 12, mean: 0.0123, up_ratio: 7 / 12 },
  ...Array.from({ length: 11 }, () => ({ count: 0, mean: null, up_ratio: null })),
];

const period = (
  months: number | null,
  total: number | null,
  annual: number | null = null,
  monthly_buy: number | null = null,
) => ({
  months,
  base: total === null ? null : "2025-12-30",
  total,
  annual,
  monthly_buy,
  max_drawdown: total === null ? null : 0.255,
});
const periods = [
  period(1, 0.05),
  period(36, 0.728, 0.2, 0.31),
  period(60, null),
  period(null, -0.1),
];

function show(response: () => Response) {
  const fetchMock = vi.fn().mockImplementation(async () => response());
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MonthlyReturns code="^GSPC" to="2026-01-15" />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const texts = (row: HTMLElement) => [...row.children].map((c) => c.textContent);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("MonthlyReturns", () => {
  it("달마다 부호와 함께 적고, 끝나지 않은 달과 해를 구분한다", async () => {
    const years = [year(2026, 0.0512, -0.031), year(2025, -0.2)];
    const fetchMock = show(() =>
      Response.json({ source: "fake", periods, years, summary, ongoing: "2026-01-15" }),
    );
    const table = await screen.findByRole("region", { name: "월별 수익률 표" });
    const url = fetchMock.mock.calls[0]?.[0] as URL;
    expect(url.pathname + url.search).toBe("/api/symbols/%5EGSPC/monthly-returns?to=2026-01-15");

    const [, first, second, mean, up] = within(table).getAllByRole("row");
    expect(texts(first!)).toEqual(["2026", "+5.1", ...Array(11).fill("–"), "-3.1"]);
    expect(texts(second!).slice(0, 2)).toEqual(["2025", "-20.0"]);
    expect(texts(mean!).slice(0, 3)).toEqual(["평균", "+1.2", "–"]);
    expect(texts(up!).slice(0, 3)).toEqual(["오른 해", "7/12", "–"]);
    const ongoing = [...document.querySelectorAll(".ongoing")].map((c) => c.textContent);
    expect(ongoing).toEqual(["+5.1", "-3.1"]);
    expect(screen.getByText(/2026-01-15 까지의 값/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /년/ })).toBeNull();
  });

  it("기간별 수익률은 시세가 있는 기간만 보인다", async () => {
    show(() =>
      Response.json({ source: "fake", periods, years: [year(2026, 0)], summary, ongoing: null }),
    );
    const table = await screen.findByRole("region", { name: "기간별 수익률 표" });
    expect(within(table).getAllByRole("row").map(texts)).toEqual([
      ["기간", "1개월", "3년", "2026년 들어"],
      ["수익률", "+5.0", "+72.8", "-10.0"],
      ["연평균", "–", "+20.0", "–"],
      ["적립식", "–", "+31.0", "–"],
      ["최대 낙폭", "25.5", "25.5", "25.5"],
    ]);
  });

  it("오래된 해는 눌러야 보인다", async () => {
    const years = Array.from({ length: 12 }, (_, i) => year(2026 - i, 0.01));
    show(() => Response.json({ source: "fake", periods, years, summary, ongoing: null }));
    const body = () =>
      within(
        within(screen.getByRole("region", { name: "월별 수익률 표" })).getAllByRole("rowgroup")[1]!,
      ).getAllByRole("row").length;
    const button = await screen.findByRole("button", { name: "2015년부터 모두 보기" });
    expect(body()).toBe(10);
    fireEvent.click(button);
    expect(body()).toBe(12);
    fireEvent.click(screen.getByRole("button", { name: "최근 10년만 보기" }));
    expect(body()).toBe(10);
  });

  it("값이 없거나 받지 못하면 알린다", async () => {
    show(() => Response.json({ source: "fake", periods, years: [], summary, ongoing: null }));
    expect(await screen.findByText(/두 달 이상의 시세/)).toBeTruthy();
    cleanup();
    show(() => new Response("", { status: 502 }));
    expect((await screen.findByRole("alert")).textContent).toBeTruthy();
  });
});
