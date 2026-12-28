// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Dividends } from "./dividends";

const PAID = {
  source: "fake",
  years: [
    { year: 2026, amount: 0.8, count: 3 },
    { year: 2025, amount: 0, count: 0 },
    { year: 2024, amount: 1.6, count: 4 },
  ],
  recent: [{ t: "2026-08-10", amount: 0.27 }],
  last: "2026-12-11",
  trailing: 0.8,
  trailing_count: 3,
  trailing_yield: 0.00234,
};
const NONE = {
  source: "fake",
  years: [],
  recent: [],
  last: null,
  trailing: null,
  trailing_count: null,
  trailing_yield: null,
};

function show(response: () => Response) {
  const fetchMock = vi.fn().mockImplementation(async () => response());
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Dividends code="AAPL" to="2026-12-28" />
    </QueryClientProvider>,
  );
  return fetchMock;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Dividends", () => {
  it("최근 1년의 배당과 연도별 합을 보인다", async () => {
    const fetchMock = show(() => Response.json(PAID));
    const section = await screen.findByRole("region", { name: "배당" });
    const url = fetchMock.mock.calls[0]?.[0] as URL;
    expect(url.pathname + url.search).toBe("/api/symbols/AAPL/dividends?to=2026-12-28");
    expect(section.textContent).toContain("최근 1년 3번 0.8달러, 2026-12-11 종가의 0.23%");
    const rows = within(section).getAllByRole("row").slice(1);
    expect(rows.map((row) => row.textContent)).toEqual(["20260.8달러3", "2025–0", "20241.60달러4"]);
    expect(rows.map((row) => row.querySelector("i")?.style.width)).toEqual(["50%", "0%", "100%"]);
  });

  it("끊긴 배당은 최근 1년이 없다고 적는다", async () => {
    show(() => Response.json({ ...PAID, trailing: 0, trailing_count: 0, trailing_yield: 0 }));
    expect(await screen.findByText("최근 1년 동안은 배당이 없습니다.")).toBeTruthy();
  });

  it("배당이 없는 종목에는 칸을 두지 않고, 실패하면 알린다", async () => {
    const fetchMock = show(() => Response.json(NONE));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("region", { name: "배당" })).toBeNull();
    cleanup();
    show(() => new Response("", { status: 502 }));
    expect((await screen.findByRole("alert")).textContent).toBeTruthy();
  });
});
