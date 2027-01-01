// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { KoreaBreadth } from "./korea-breadth";

const MOVES = {
  advancing: 300,
  declining: 500,
  unchanged: 200,
  surged: 4,
  plunged: 0,
  turnover: 12_300_000_000_000,
};
const BREADTH = {
  source: "금융위원회 주식시세정보",
  as_of: "2026-12-30",
  stale: false,
  markets: [
    { market: "KOSPI", ...MOVES },
    { market: "KOSDAQ", ...MOVES, advancing: 0, declining: 0, unchanged: 0 },
  ],
};

function show(response: () => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response()),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <KoreaBreadth />
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("코스피와 코스닥을 나란히 보인다", async () => {
  show(() => Response.json(BREADTH));
  await screen.findByRole("columnheader", { name: "코스피" });
  const row = (name: RegExp) => screen.getByRole("row", { name }).querySelectorAll("td strong");
  expect([...row(/오른 종목 \/ 내린/)].map((it) => it.textContent)).toEqual(["300 / 500", "0 / 0"]);
  expect([...row(/비율/)].map((it) => it.textContent)).toEqual(["30.0%", "–"]);
  screen.getByText(/2026-12-30 종가 기준 · 출처 금융위원회/);
});

it("인증키가 없는 서버에서는 자리를 두지 않고, 장애는 알린다", async () => {
  const { container } = show(() => new Response("{}", { status: 503 }));
  await waitFor(() => expect(container.innerHTML).toBe(""));
  cleanup();
  show(() => new Response("{}", { status: 502 }));
  await screen.findByRole("alert");
});
