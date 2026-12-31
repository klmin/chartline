// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { Leverage } from "./leverage";
import { SectorIndexes } from "./sector-indexes";

function renderCards(body: unknown, status = 200) {
  const fetch = vi.fn(async () => Response.json(body, { status }));
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return {
    fetch,
    show: (card: React.ReactNode) =>
      render(<QueryClientProvider client={client}>{card}</QueryClientProvider>),
  };
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("레버리지 표는 펼쳤을 때만 받고, 없는 배수는 비운다", async () => {
  const { fetch, show } = renderCards({
    source: "yahoo",
    quoted_at: null,
    rows: [
      {
        name: "반도체",
        note: "추종 지수가 다르다",
        etfs: [
          { code: "SOXX", change_rate: 0.012 },
          null,
          { code: "SOXL", change_rate: null },
          null,
          null,
          { code: "122630.KS", change_rate: -0.036 },
        ],
      },
    ],
  });
  show(<Leverage />);
  expect(fetch).not.toHaveBeenCalled();
  const details = screen.getByRole("group") as HTMLDetailsElement;
  details.open = true;
  details.dispatchEvent(new Event("toggle"));
  const link = await screen.findByRole("link", { name: "SOXX" });
  expect(link.getAttribute("href")).toBe("/chart?code=SOXX");
  expect(screen.getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
    "SOXX+1.2%",
    "–",
    "SOXL–",
    "–",
    "–",
    "122630-3.6%",
  ]);
  const text = screen.getByRole("region").textContent;
  for (const word of ["하루 등락", "손실이 커질 수", "추천이 아닙니다", "내릴 때 오르고"])
    expect(text).toContain(word);
});

it("업종지수가 ETF 가 아닌 지수라고 적고, 모르는 값만 비운다", async () => {
  renderCards({
    source: "yahoo",
    quoted_at: null,
    items: [
      { name: "에너지", change_rate: 0.012 },
      { name: "소재", change_rate: null },
    ],
  }).show(<SectorIndexes />);
  await screen.findByText("+1.2%");
  expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "에너지 +1.2%",
    "소재 –",
  ]);
  expect(screen.getByRole("region").textContent).toContain("ETF 가 아니라");
});

it("업종지수를 받지 못하면 알린다", async () => {
  renderCards({ detail: "장애" }, 502).show(<SectorIndexes />);
  expect((await screen.findByRole("alert")).textContent).toContain("받지 못했습니다");
});
