// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { FedRates as Rates } from "@/lib/api/rates";

import { FedRates } from "./fed-rates";

const RATES: Rates = {
  rate: { day: "2026-12-30", low: 4, high: 4.25, effective: 4.14 },
  meetings: [
    {
      start: "2027-10-26",
      end: "2027-10-27",
      decides: false,
      ends_at: "2027-10-27T14:00:00-04:00",
    },
    { start: "2027-11-16", end: "2027-11-17", decides: true, ends_at: "2027-11-17T14:00:00-05:00" },
  ],
  schedule_changed_on: null,
  outlook: {
    before: 4.136,
    after: 4.36,
    at: "2026-12-31T16:00:41Z",
    contracts: ["ZQF27.CBT", "ZQG27.CBT"],
    outcomes: [
      { change_bp: 0, probability: 0.1 },
      { change_bp: 25, probability: 0.9 },
    ],
  },
  outlook_missing: null,
  releases: [{ name: "GDP(국내총생산)", at: "2027-01-28T13:30:00Z" }],
  bea_dates_missing: false,
  news: [
    {
      title: "FOMC statement",
      url: "https://www.federalreserve.gov/a",
      at: "2026-12-09T19:00:00Z",
    },
  ],
};

async function renderCard(changes: Partial<Rates> | null) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      changes ? Response.json({ ...RATES, ...changes }) : new Response(null, { status: 500 }),
    ),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <FedRates />
    </QueryClientProvider>,
  );
  if (changes) await screen.findByText("다음 금리 결정");
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("금리, 결정 시각, 확률, 일정, 출처 고지를 보인다", async () => {
  await renderCard({});
  expect(screen.getByText("4.00~4.25%")).toBeTruthy();
  // 금리를 정하지 않는 10월 회의는 건너뛴다
  expect(screen.getByText("11월 18일 (목) 04:00")).toBeTruthy();
  expect(screen.getByText("금리를 정하지 않는 회의")).toBeTruthy();
  expect(screen.getAllByRole("row").map((row) => row.textContent)).toEqual([
    "동결약 10%",
    "0.25%p 인상약 90%",
  ]);
  expect(screen.getByText(/CME FedWatch 가 아닙니다.*매매 신호가 아닙니다/)).toBeTruthy();
  expect(screen.getByText("1월 28일 (목) 22:30")).toBeTruthy();
  expect(screen.getByRole<HTMLAnchorElement>("link", { name: /공식 확률 보기/ }).hostname).toBe(
    "www.cmegroup.com",
  );
  expect(screen.getByRole<HTMLAnchorElement>("link", { name: "FOMC statement" }).href).toBe(
    "https://www.federalreserve.gov/a",
  );
  expect(document.body.textContent).toContain(
    "The Effective Federal Funds Rate data is subject to the Terms of Use posted at newyorkfed.org. " +
      "The New York Fed is not responsible for publication of the Effective Federal Funds Rate data " +
      "by chartline, does not sanction or endorse any particular republication, and has no liability for your use.",
  );
});

it("받지 못한 칸만 비우고, 확률이 없는 까닭을 적는다", async () => {
  await renderCard({
    rate: null,
    outlook: null,
    outlook_missing: "선물 시세를 받지 못했습니다",
    news: null,
    bea_dates_missing: true,
  });
  expect(screen.getByText("GDP와 PCE 발표일을 받지 못했습니다.")).toBeTruthy();
  expect(screen.getByText("지금 금리를 받지 못했습니다.")).toBeTruthy();
  expect(screen.getByText(/선물 시세를 받지 못했습니다\./)).toBeTruthy();
  expect(screen.getByText("보도자료를 받지 못했습니다.")).toBeTruthy();
  expect(screen.getByText("GDP(국내총생산)")).toBeTruthy();
});

it("확률을 끄면 확률에 관한 말을 하지 않는다", async () => {
  await renderCard({ outlook: null });
  expect(screen.queryByRole("table")).toBeNull();
  expect(document.body.textContent).not.toMatch(/확률|FedWatch/);
});

it("연준이 새 일정을 냈으면 알린다", async () => {
  await renderCard({ schedule_changed_on: "2027-08-10" });
  expect(screen.getByRole("status").textContent).toContain("2027-08-10에 새 회의 일정");
});

it("실패하면 알린다", async () => {
  await renderCard(null);
  expect((await screen.findByRole("alert")).textContent).toContain("기준금리를 받지 못했습니다");
});
