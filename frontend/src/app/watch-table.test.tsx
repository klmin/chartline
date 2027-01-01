// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { WatchTable } from "./watch-table";

const ITEMS = [
  { code: "005930.KS", name: "삼성전자" },
  { code: "AAPL", name: "애플" },
  { code: "US2Y", name: "미 국채 2년" },
];
const STANDINGS = {
  source: "fake",
  items: [
    {
      code: "005930.KS",
      standing: { as_of: "", rsi: 71.4, from_ma20: 0.051, from_ma60: 0.1, from_high: 0 },
    },
    {
      code: "AAPL",
      standing: { as_of: "", rsi: 28.2, from_ma20: -0.08, from_ma60: null, from_high: -0.3 },
    },
    { code: "US2Y", standing: null },
  ],
};

function show(response: () => Response) {
  const fetchMock = vi.fn(async (url: URL) => (void url, response()));
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <WatchTable items={ITEMS} />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const rows = () =>
  screen
    .getAllByRole("row")
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole("cell")
        .map((cell) => cell.textContent),
    );
const names = () => screen.getAllByRole("link").map((a) => a.querySelector("b")?.textContent);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("상태를 내 순서로 보이고, 제목을 누르면 줄 세운다", async () => {
  const fetchMock = show(() => Response.json(STANDINGS));
  await screen.findByText("과매수");
  expect(fetchMock.mock.calls[0]![0].searchParams.get("codes")).toBe("005930.KS,AAPL,US2Y");
  expect(rows()).toEqual([
    ["71과매수", "+5.1%", "+10.0%", "0.0%"],
    ["28과매도", "-8.0%", "–", "-30.0%"],
    ["–", "–", "–", "–"],
  ]);

  const header = screen.getByRole("columnheader", { name: /RSI/ });
  expect(header.getAttribute("aria-sort")).toBe("none");
  fireEvent.click(within(header).getByRole("button"));
  expect(header.getAttribute("aria-sort")).toBe("ascending");
  expect(names()).toEqual(["애플", "삼성전자", "미 국채 2년"]);
});

it("받지 못해도 종목은 남긴다", async () => {
  show(() => new Response(null, { status: 500 }));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(names()).toHaveLength(3);
});
