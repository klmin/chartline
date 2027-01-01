import { expect, it } from "vitest";

import { addMonths, calendarEntries, monthWeeks } from "./month-calendar";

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
