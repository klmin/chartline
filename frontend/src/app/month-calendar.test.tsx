// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import * as download from "@/lib/download";
import { watchlist } from "@/lib/watchlist";

import { MonthCalendar } from "./month-calendar";

const SCHEDULE = {
  bea_dates_missing: false,
  releases: [
    { name: "고용", at: "2027-01-08T08:30:00-05:00" },
    { name: "FOMC(연준 금리 결정)", at: "2027-01-27T14:00:00-05:00" },
  ],
  holidays: [
    { day: "2027-01-01", country: "KR" as const, name: "새해 첫날", early_close: false },
    { day: "2027-02-08", country: "KR" as const, name: "설 연휴", early_close: false },
  ],
};
const asked: string[] = [];
const answer = { status: 200, failed: false, ex: {}, wait: Promise.resolve() };
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const calendar = () => screen.getByRole("region", { name: "월 달력" });

beforeEach(() => {
  asked.length = 0;
  Object.assign(answer, { status: 200, failed: false, ex: {}, wait: Promise.resolve() });
  localStorage.clear();
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2027-01-01T03:00:00Z") });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const codes = new URL(String(input), "http://x").searchParams.get("codes")!.split(",");
      asked.push(codes.join());
      const next = { date: "2027-01-28", estimated: true, days_left: 27 };
      await answer.wait;
      if (answer.status !== 200) return new Response(null, { status: answer.status });
      return Response.json({
        source: "yfinance",
        items: codes.map((code) => ({ code, next, failed: answer.failed, ...answer.ex })),
      });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function show(changes: Partial<typeof SCHEDULE> = {}) {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MonthCalendar {...SCHEDULE} {...changes} />
    </QueryClientProvider>,
  );
}
const store = (key: string, items: unknown) => localStorage.setItem(key, JSON.stringify(items));

it("오늘의 일정을 먼저 보이고, 누른 날의 일정으로 바꾼다", () => {
  show();
  expect(button("1월 1일 (금) 일정 1개").getAttribute("aria-current")).toBe("date");
  expect(calendar().textContent).toContain("한국 휴장: 새해 첫날");
  fireEvent.click(button("1월 28일 (목) 일정 1개")); // 미국 27일 14시는 한국 28일이다
  expect(calendar().textContent).toContain("FOMC(연준 금리 결정)04:00");
  expect(button(/1월 28일/).getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(button("1월 5일 (화) 일정 없음"));
  expect(calendar().textContent).toContain("일정이 없습니다.");
});

it("이번 달부터 휴장일을 아는 마지막 달까지만 넘긴다", () => {
  show();
  fireEvent.click(button("이전 달")); // 이미 첫 달이다
  expect(screen.getByRole("heading", { name: "2027년 1월" })).toBeTruthy();
  fireEvent.click(button("다음 달"));
  expect(screen.getByRole("heading", { name: "2027년 2월" })).toBeTruthy();
  expect(calendar().textContent).toContain("날짜를 누르면");
  expect(button("2월 8일 (월) 일정 1개")).toBeTruthy();
  expect(button("다음 달").getAttribute("aria-disabled")).toBe("true");
  fireEvent.click(button("다음 달"));
  expect(screen.getByRole("heading", { name: "2027년 2월" })).toBeTruthy();
});

it("관심종목과 보유 종목의 실적 발표일을 한 번씩만 물어 함께 보인다", async () => {
  store("chartline.watchlist", [
    { code: "AAPL", name: "애플" },
    { code: "BTC-USD", name: "비트코인" },
  ]);
  store("chartline.holdings", [
    { code: "AAPL", name: "애플", quantity: 1, price: 1 },
    { code: "005930.KS", name: "삼성전자", quantity: 1, price: 1 },
  ]);
  show();
  fireEvent.click(await screen.findByRole("button", { name: "1월 28일 (목) 일정 3개" }));
  expect(asked.toSorted()).toEqual(["005930.KS", "AAPL"]);
  const links = within(calendar()).getAllByRole("link", { name: /^(?!.*구글)/ });
  expect(links.map((link) => link.getAttribute("href"))).toEqual([
    "/chart?code=AAPL",
    "/chart?code=005930.KS",
  ]);
  expect(calendar().textContent).toContain("실적 발표 예상");
});

it("고른 종목이 없으면 묻지 않고 넣으라고 알린다", () => {
  show();
  expect(asked).toEqual([]);
  expect(calendar().textContent).toContain("관심종목이나 보유 종목을 넣으면");
});

it("종목을 빼는 동안 나머지의 발표일을 그대로 둔다", async () => {
  const apple = { code: "AAPL", name: "애플" };
  store("chartline.watchlist", [apple, { code: "MSFT", name: "마이크로소프트" }]);
  show();
  await screen.findByRole("button", { name: "1월 28일 (목) 일정 3개" });
  let finish = () => {};
  answer.wait = new Promise((resolve) => (finish = resolve));
  act(() => void watchlist.update(() => [apple]));
  expect(button("1월 28일 (목) 일정 2개")).toBeTruthy();
  expect(calendar().textContent).toContain("받는 중");
  finish();
  await vi.waitFor(() => expect(calendar().textContent).not.toContain("받는 중"));
  expect(button("1월 28일 (목) 일정 2개")).toBeTruthy();
});

it.each([{ status: 500 }, { failed: true }])("실적을 받지 못하면 알린다(%o)", async (changes) => {
  Object.assign(answer, changes);
  store("chartline.watchlist", [{ code: "AAPL", name: "애플" }]);
  show();
  expect(await screen.findByText(/실적 발표일을 받지 못했습니다/)).toBeTruthy();
});

it("켜 둔 채 달이 바뀌면 새 달로 넘어간다", () => {
  show();
  fireEvent.click(button(/1월 5일/));
  vi.setSystemTime(new Date("2027-01-31T15:00:00Z")); // 한국 2월 1일 0시
  act(() => void document.dispatchEvent(new Event("visibilitychange")));
  expect(screen.getByRole("heading", { name: "2027년 2월" })).toBeTruthy();
  expect(button(/2월 1일/).getAttribute("aria-pressed")).toBe("true");
});

it("GDP와 PCE 발표일이 빠졌으면 알린다", () => {
  show({ bea_dates_missing: true });
  expect(calendar().textContent).toContain("GDP와 PCE 발표일을 받지 못해");
});

it("배당락일을 함께 보이고, 그것만 받지 못하면 따로 알린다", async () => {
  store("chartline.watchlist", [{ code: "AAPL", name: "애플" }]);
  answer.ex = { ex_dividend: "2027-01-08", ex_dividend_failed: false };
  show();
  fireEvent.click(await screen.findByRole("button", { name: "1월 8일 (금) 일정 2개" }));
  expect(calendar().textContent).toContain("배당락일");
  cleanup();

  answer.ex = { ex_dividend: null, ex_dividend_failed: true };
  show();
  expect(await screen.findByText(/배당락일을 받지 못했습니다/)).toBeTruthy();
  expect(button("1월 28일 (목) 일정 2개")).toBeTruthy();
});

it("고른 날의 일정을 내 캘린더에 담고, 지난 날과 빈 날에는 두지 않는다", async () => {
  vi.setSystemTime(new Date("2027-01-08T03:00:00Z")); // 오늘의 일정도 담는다
  const handed = vi.spyOn(download, "handOver").mockResolvedValue();
  store("chartline.watchlist", [{ code: "AAPL", name: "애플" }]);
  answer.ex = { ex_dividend: "2027-01-08", ex_dividend_failed: false };
  show();
  fireEvent.click(await screen.findByRole("button", { name: "1월 8일 (금) 일정 2개" }));
  const link = screen.getByRole("link", { name: "고용 구글 캘린더에 추가" });
  expect(link.getAttribute("href")).toContain("dates=20270108T133000Z");
  expect(screen.getByRole("link", { name: "애플 배당락일 구글 캘린더에 추가" })).toBeTruthy();
  fireEvent.click(button("캘린더 파일 받기(.ics)"));
  const file = handed.mock.calls[0]![0];
  expect([file.name, file.type]).toEqual([
    "chartline-2027-01-08.ics",
    "text/calendar;charset=utf-8",
  ]);
  const text = await new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.readAsText(file);
  });
  expect(String(text).match(/SUMMARY:.*/g)).toEqual([
    "SUMMARY:미국 고용 발표",
    "SUMMARY:애플(AAPL) 배당락일",
  ]);
  for (const day of [/1월 1일/, /1월 12일/]) {
    fireEvent.click(button(day));
    expect(calendar().textContent).not.toContain("캘린더 파일");
    expect(screen.queryByRole("link", { name: /구글/ })).toBeNull();
  }
  handed.mockRestore();
});

it("관심종목이 있을 때만 일정 알림을 권한다", async () => {
  // 로그인한 사람을 물으면 로그인하지 않았다고 답한다
  const codes = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, init) =>
    String(input).endsWith("/api/auth/me")
      ? Response.json({ login_enabled: true, user: null })
      : codes(input, init),
  );
  show();
  expect(screen.queryByText(/앱을 꺼도 오는 알림/)).toBeNull();
  act(() => watchlist.update(() => [{ code: "VZ", name: "버라이즌" }]));
  await screen.findByText(/로그인하면 앱을 꺼도 오는 알림/);
});
