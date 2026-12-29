import { describe, expect, it } from "vitest";

import type { Chart } from "@/lib/api/chart";

import { earningsByBar, nextEarningsText } from "./earnings";

const bars = (...days: string[]) => days.map((t) => ({ t }));
const marksOf =
  (interval: Chart["interval"]) =>
  (list: { t: string }[], ...days: string[]) => [...earningsByBar(list, days, interval)];
const marks = marksOf("1d");

describe("earningsByBar", () => {
  it("발표일의 봉에, 쉬는 날이면 다음 봉에 둔다", () => {
    const daily = bars("2026-10-29", "2026-10-30", "2026-11-02");
    expect(marks(daily, "2026-10-30")).toEqual([["2026-10-30", "2026-10-30"]]);
    expect(marks(daily, "2026-10-31")).toEqual([["2026-11-02", "2026-10-31"]]);
  });

  it("주봉은 그 주의 봉에 둔다. 한 봉에 둘이면 함께 적는다", () => {
    const weekly = bars("2026-10-23", "2026-10-30", "2026-11-06");
    expect(marksOf("1w")(weekly, "2026-10-26", "2026-10-30", "2026-11-02")).toEqual([
      ["2026-10-30", "2026-10-26, 2026-10-30"],
      ["2026-11-06", "2026-11-02"],
    ]);
  });

  it("첫 주봉·월봉은 봉의 날짜보다 앞선 발표도 그 기간이면 둔다", () => {
    const first = bars("2026-10-30"); // 금요일
    expect(marksOf("1w")(first, "2026-10-25", "2026-10-26")).toEqual([
      ["2026-10-30", "2026-10-26"],
    ]);
    expect(marksOf("1mo")(first, "2026-09-30", "2026-10-01")).toEqual([
      ["2026-10-30", "2026-10-01"],
    ]);
    // 일요일은 그 주의 끝이다
    expect(marksOf("1w")(bars("2026-11-01"), "2026-10-26")).toHaveLength(1);
  });

  it("첫 봉 앞과 마지막 봉 뒤의 발표는 뺀다", () => {
    const daily = bars("2026-10-29", "2026-10-30");
    expect(marks(daily, "2026-07-30", "2026-10-31")).toEqual([]);
    expect(marks([], "2026-07-30")).toEqual([]);
  });
});

describe("nextEarningsText", () => {
  it("확정하지 않은 날은 예상이라고 적는다", () => {
    const text = (next: { date: string; estimated: boolean } | null) =>
      nextEarningsText({ source: "x", days: [], next });
    expect(text({ date: "2027-01-28", estimated: true })).toBe("다음 실적 발표 2027-01-28(예상)");
    expect(text({ date: "2027-01-14", estimated: false })).toBe("다음 실적 발표 2027-01-14");
    expect(text(null)).toBeUndefined();
  });
});
