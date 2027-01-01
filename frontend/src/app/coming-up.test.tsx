// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { holdings } from "@/lib/holdings";
import { watchlist } from "@/lib/watchlist";

import { ComingUp } from "./coming-up";

const CALENDAR = {
  bea_dates_missing: false,
  releases: [
    { name: "고용", at: "2027-01-08T08:30:00-05:00" },
    { name: "CPI", at: "2027-02-10T08:30:00-05:00" }, // 7일보다 멀다
  ],
  holidays: [{ day: "2027-01-04", country: "KR", name: "시험", early_close: false }],
};
/** 종목 → 받은 것. 없으면 예정이 없는 종목이다 */
let found: Record<string, object> = {};
let calendar: object | number = CALENDAR;
const asked: string[] = [];
const earnings = (date: string, estimated = false) => ({
  next: { date, days_left: 1, estimated },
});

beforeEach(() => {
  found = {};
  calendar = CALENDAR;
  asked.length = 0;
  vi.useFakeTimers({
    toFake: ["Date", "setTimeout", "clearTimeout", "setInterval", "clearInterval"],
    now: new Date("2027-01-04T03:00:00Z"),
    shouldAdvanceTime: true,
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: URL) => {
      if (input.pathname.endsWith("/calendar"))
        return typeof calendar === "number"
          ? new Response(null, { status: calendar })
          : Response.json(calendar);
      const codes = input.searchParams.get("codes")!;
      asked.push(codes);
      const none = { next: null, failed: false, ex_dividend: null, ex_dividend_failed: false };
      const items = codes.split(",").map((code) => ({ code, ...none, ...found[code] }));
      return Response.json({ source: "x", items });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

function show(...codes: string[]) {
  watchlist.update(() => codes.map((code) => ({ code, name: `이름 ${code}` })));
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ComingUp />
    </QueryClientProvider>,
  );
}
const rows = () => screen.queryAllByRole("listitem").map((row) => row.textContent);
const settled = () => vi.waitFor(() => expect(screen.queryByText(/받는 중/)).toBeNull());

it("내 종목, 지표, 휴장일을 날짜순으로 섞고 종목은 차트로 간다", async () => {
  found = { AAPL: earnings("2027-01-28", true), VZ: { ex_dividend: "2027-01-08" } };
  show("AAPL", "BTC-USD", "VZ");
  await settled();
  expect(rows()).toEqual([
    "한국 휴장: 시험1월 4일 (월)오늘",
    "미국 고용1월 8일 (금) 22:304일 뒤",
    expect.stringMatching(/이름 VZ.*1월 8일 \(금\)배당락일 · 5일 뒤/),
    expect.stringMatching(/이름 AAPL.*1월 28일 \(목\)실적 발표 예상 · 25일 뒤/),
  ]);
  const links = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(links).toEqual(["/chart?code=VZ", "/chart?code=AAPL", "/calendar"]);
  expect(asked).toEqual(["AAPL,VZ"]); // 코인은 묻지 않는다
  expect(screen.queryByText(/받지 못한/)).toBeNull();
});

it("보유 종목도 보이고, 지표를 새로 받지 못하면 전에 받은 것을 둔다", async () => {
  holdings.update(() => [{ code: "VZ", name: "이름 VZ", quantity: 1, price: 1 }]);
  found = { VZ: { ex_dividend: "2027-01-08" } };
  show("AAPL");
  await settled();
  expect(asked).toEqual(["AAPL", "VZ"]);
  expect(rows().join()).toContain("이름 VZ");
  calendar = 500;
  await act(() => vi.advanceTimersByTimeAsync(600_100));
  expect(screen.getByText(/전에 받은 것을 보입니다/)).toBeTruthy();
  expect(screen.queryByText(/받지 못한 것이/)).toBeNull();
  expect(rows()).toHaveLength(3);
});

it("종목이 없어도 지표와 휴장일을 보이고, 아무것도 없으면 그렇다고 적는다", async () => {
  show();
  await settled();
  expect(rows()).toHaveLength(2);
  expect(asked).toEqual([]);
  cleanup();
  calendar = { ...CALENDAR, releases: [], holidays: [] };
  show();
  expect(await screen.findByText("7일 안에 일정이 없습니다.")).toBeTruthy();
});

it("여섯 개를 먼저 보이고 펼친다", async () => {
  const codes = [..."ABCDEF"];
  found = Object.fromEntries(codes.map((code) => [code, earnings("2027-01-28")]));
  show(...codes);
  fireEvent.click(await screen.findByRole("button", { name: "2개 더 보기" }));
  expect(rows()).toHaveLength(8);
  fireEvent.click(screen.getByRole("button", { name: "가까운 것만 보기" }));
  expect(rows()).toHaveLength(6);
});

it("받지 못한 것만 알리고 나머지는 보인다", async () => {
  calendar = 500;
  found = {
    AAPL: { failed: true },
    VZ: { ex_dividend: "2027-01-08" },
  };
  show("AAPL", "VZ");
  expect(await screen.findByText(/지표와 휴장일, 실적 발표일, 배당락일\./)).toBeTruthy();
  expect(rows()).toHaveLength(1);
  cleanup();
  calendar = { ...CALENDAR, releases: [], holidays: [], bea_dates_missing: true };
  show();
  expect(await screen.findByText(/GDP와 PCE 발표일/)).toBeTruthy();
  expect(screen.queryByText(/일정이 없습니다/)).toBeNull();
});

it("옛 서버가 답해도 종목의 일정은 보인다", async () => {
  calendar = { bea_dates_missing: false, events: [] };
  found = { AAPL: earnings("2027-01-05") };
  show("AAPL");
  await settled();
  expect(rows()).toHaveLength(1);
});

it("실적을 받지 못하면 5분 뒤에 다시 받는다", async () => {
  found = { AAPL: { failed: true } };
  show("AAPL");
  await screen.findByText(/받지 못한 것이 있습니다: 실적 발표일, 배당락일/);
  found = { AAPL: earnings("2027-01-05") };
  await act(() => vi.advanceTimersByTimeAsync(300_100));
  expect(asked).toHaveLength(2);
  expect(screen.queryByText(/받지 못한/)).toBeNull();
  expect(rows().join()).toContain("이름 AAPL");
});

it("종목을 빼는 동안 나머지를 그대로 둔다", async () => {
  found = { AAPL: earnings("2027-01-05"), TSLA: earnings("2027-01-06") };
  show("AAPL", "TSLA");
  await settled();
  act(() => void watchlist.update((list) => list.filter(({ code }) => code !== "AAPL")));
  expect(rows().join()).toContain("이름 TSLA");
  expect(rows().join()).not.toContain("이름 AAPL");
});
