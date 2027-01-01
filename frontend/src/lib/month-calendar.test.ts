import { expect, it } from "vitest";

import {
  addMonths,
  calendarEntries,
  comingEntries,
  type Entry,
  monthWeeks,
} from "./month-calendar";

it("일요일부터 한 주씩 나누고 그달이 아닌 칸은 비운다", () => {
  const weeks = monthWeeks("2027-01"); // 1일은 금요일
  expect(weeks).toHaveLength(6);
  expect(weeks[0]).toEqual([null, null, null, null, null, "2027-01-01", "2027-01-02"]);
  expect(weeks[5]).toEqual(["2027-01-31", null, null, null, null, null, null]);
  expect(monthWeeks("2026-02").flat()).toHaveLength(28); // 일요일에 시작하는 28일
  expect(monthWeeks("2028-02").flat()).toContain("2028-02-29");
});

it("해를 넘겨 달을 옮긴다", () => {
  expect(addMonths("2026-12", 1)).toBe("2027-01");
  expect(addMonths("2027-01", -1)).toBe("2026-12");
});

it("지표는 한국 날짜에, 휴장일과 실적은 현지 날짜에 모은다", () => {
  const entries = calendarEntries(
    {
      releases: [
        { name: "FOMC(연준 금리 결정)", at: "2027-01-27T14:00:00-05:00" },
        { name: "PCE(개인소비지출) 물가", at: "2027-01-28T08:30:00-05:00" },
      ],
      holidays: [
        { day: "2027-01-28", country: "US", name: "시험", early_close: false },
        { day: "2027-11-26", country: "US", name: "추수감사절 다음 날", early_close: true },
      ],
    },
    [
      {
        code: "AAPL",
        name: "애플",
        next: { date: "2027-01-28", estimated: true, days_left: 27 },
      },
    ],
    [{ code: "KO", name: "코카콜라", date: "2027-01-28" }],
  );
  expect(entries.get("2027-01-27")).toBeUndefined();
  expect(entries.get("2027-01-28")?.map(({ kind, short }) => [kind, short])).toEqual([
    ["holiday", "미국 휴장"],
    ["release", "FOMC"],
    ["release", "PCE"],
    ["earnings", "애플"],
    ["dividend", "코카콜라"],
  ]);
  expect(entries.get("2027-11-26")?.[0]?.name).toBe("미국 조기 마감: 추수감사절 다음 날");
});

it("미국 휴장일은 미국의 오늘부터 센다", () => {
  const holiday = { day: "2027-01-08", name: "시험", early_close: false };
  const holidays = [
    { ...holiday, country: "KR" as const },
    { ...holiday, country: "US" as const },
  ];
  const entries = calendarEntries({ releases: [], holidays }, [], []);
  const days = comingEntries(entries, { korea: "2027-01-08", us: "2027-01-07" });
  expect(days.map(({ short, daysLeft }) => [short, daysLeft])).toEqual([
    ["한국 휴장", 0],
    ["미국 휴장", 1],
  ]);
});

it("종목의 일정은 모두, 지표와 휴장일은 7일 안의 것만 날짜순으로 둔다", () => {
  const entry = (kind: Entry["kind"], name: string, code?: string, us = false): Entry => ({
    kind,
    name,
    short: name,
    code,
    us,
  });
  const entries = new Map([
    ["2027-01-16", [entry("release", "여드레 뒤")]],
    ["2027-03-01", [entry("dividend", "먼 배당", "KO"), entry("earnings", "먼 실적", "KO")]],
    ["2027-01-15", [entry("release", "이레 뒤")]],
    ["2027-01-08", [entry("holiday", "오늘"), entry("dividend", "미국의 내일", "VZ", true)]],
    // 미국은 아직 7일이다
    [
      "2027-01-07",
      [entry("earnings", "미국의 오늘", "AAPL", true), entry("dividend", "지난 배당", "T")],
    ],
    ["2027-01-06", [entry("holiday", "지난 휴장")]],
  ]);
  expect(
    comingEntries(entries, { korea: "2027-01-08", us: "2027-01-07" }).map(({ name, daysLeft }) => [
      name,
      daysLeft,
    ]),
  ).toEqual([
    ["미국의 오늘", 0],
    ["오늘", 0],
    ["미국의 내일", 1],
    ["이레 뒤", 7],
    ["먼 배당", 52],
    ["먼 실적", 52],
  ]);
});
