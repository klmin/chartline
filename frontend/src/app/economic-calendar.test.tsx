// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { EconomicCalendar as Calendar, Indicator } from "@/lib/api/economy";

import { EconomicCalendar } from "./economic-calendar";

const CPI: Indicator = {
  name: "CPI",
  basis: "1년 전 대비",
  meaning: "소비자가 사는 물건과 서비스의 가격",
  unit: "percent",
  period: "month",
  agency: "bls",
  latest: { period: "2026-11-01", value: 3.7 },
  previous: { period: "2026-10-01", value: null },
  received_at: "2026-12-31T16:30:00Z",
  failed: false,
};
const GDP: Indicator = {
  ...CPI,
  name: "GDP 성장률",
  period: "quarter",
  agency: "bea",
  latest: { period: "2026-07-01", value: 4.3 },
  previous: { period: "2026-04-01", value: 2.2 },
};
const CALENDAR: Calendar = {
  events: Array.from({ length: 10 }, (_, day) => ({
    name: day === 0 ? "CPI(소비자물가)" : `지표 ${day}`,
    at: `2027-01-${13 + day}T08:30:00-05:00`,
  })),
  releases: [],
  holidays: [],
  bea_dates_missing: false,
  bls_dates_checked_on: "2026-12-31",
  indicators: [CPI, GDP],
  decision: {
    decided_on: "2026-12-09",
    previous_low: 3.75,
    previous_high: 4,
    low: 4,
    high: 4.25,
    change_bp: 25,
  },
};

async function renderCard(changes: Partial<Calendar> | null) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      changes ? Response.json({ ...CALENDAR, ...changes }) : new Response(null, { status: 500 }),
    ),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <EconomicCalendar />
    </QueryClientProvider>,
  );
  if (changes) await screen.findByText("최근 결과");
}
const region = (name: string) => screen.getByRole("region", { name }).textContent;
const results = () => within(screen.getByRole("region", { name: "최근 결과" }));
const rows = () =>
  results()
    .getAllByRole("row")
    .map((row) => row.textContent);
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("일정을 한국 시간으로 보이고, 먼 것은 접는다", async () => {
  await renderCard({});
  expect(screen.getByText("1월 13일 (수) 22:30")).toBeTruthy();
  expect(screen.getByText("이후 일정 2개")).toBeTruthy();
  expect(region("다가오는 일정")).toContain("2026-12-31에 확인했고");
  expect(region("다가오는 일정")).toContain("예상치는 무료로 공개해도 되는 출처를 찾지 못해");
});

it("남은 날을 보이고, 켜 둔 채 한국 자정을 넘기면 고친다", async () => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2027-01-12T14:59:00Z") }); // 한국 12일 23:59
  await renderCard({});
  expect(region("다가오는 일정")).toContain("CPI(소비자물가) 내일 1월 13일");
  vi.setSystemTime(new Date("2027-01-12T15:00:00Z"));
  act(() => void document.dispatchEvent(new Event("visibilitychange")));
  expect(region("다가오는 일정")).toContain("CPI(소비자물가) 오늘 1월 13일");
});

it("지표마다 최근 값과 그 전 값, 기준 기간을 보인다", async () => {
  await renderCard({});
  expect(rows().slice(1)).toEqual([
    "CPI 1년 전 대비소비자가 사는 물건과 서비스의 가격3.7%2026년 11월–2026년 10월",
    "GDP 성장률 1년 전 대비소비자가 사는 물건과 서비스의 가격4.3%2026년 3분기2.2%2026년 2분기",
  ]);
  expect(region("최근 결과")).toContain("견줄 달의 값이 없어");
});

it.each([
  [25, "0.25%p 인상 3.75~4.00% → 4.00~4.25%"],
  [0, "동결 4.00~4.25%"],
])("마지막 금리 결정을 보인다(%i)", async (change_bp, text) => {
  await renderCard({ decision: { ...CALENDAR.decision!, change_bp } });
  expect(region("최근 결과")).toContain(text);
});

it("쓴 기관의 정해진 문구와 받은 때를 보인다", async () => {
  const BLS =
    "BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.";
  const BEA =
    "This product uses the Bureau of Economic Analysis (BEA) Data API but is not endorsed or certified by BEA.";
  await renderCard({});
  expect(region("최근 결과")).toContain(BLS);
  expect(region("최근 결과")).toContain(BEA);
  expect(region("최근 결과")).toContain("1월 1일 (금) 01:30에 받음");
  cleanup();

  await renderCard({ indicators: [] }); // 키가 없으면 지표만 빠진다
  expect(results().queryByRole("table")).toBeNull();
  expect(region("최근 결과")).not.toMatch(/BLS|BEA/);
  expect(region("최근 결과")).toContain("0.25%p 인상");
});

it("받지 못한 것만 비우거나 전의 값을 보인다", async () => {
  await renderCard({
    bea_dates_missing: true,
    decision: null,
    indicators: [
      { ...CPI, failed: true },
      { ...GDP, failed: true, latest: null, previous: null, received_at: null },
    ],
  });
  expect(screen.getByText("GDP와 PCE 발표일을 받지 못했습니다.")).toBeTruthy();
  expect(screen.getByText("마지막 결정을 받지 못했습니다.")).toBeTruthy();
  expect(rows()[1]).toContain("전에 받은 값입니다3.7%");
  expect(rows()[2]).toContain("받지 못했습니다––");
});

it("달력의 자료가 없는 옛 응답이면 달력만 뺀다", async () => {
  await renderCard({ releases: undefined, holidays: undefined });
  expect(screen.queryByRole("region", { name: "월 달력" })).toBeNull();
  expect(region("다가오는 일정")).toContain("CPI");
});

it("실패하면 알린다", async () => {
  await renderCard(null);
  expect((await screen.findByRole("alert")).textContent).toContain("경제 일정을 받지 못했습니다");
});
