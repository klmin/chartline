import type { EconomicCalendar } from "@/lib/api/economy";
import { type ExDividend, koreaDay, type Upcoming } from "@/lib/earnings";

const KINDS = {
  holiday: "휴장",
  release: "지표·금리",
  earnings: "실적",
  dividend: "배당락",
} as const;
export type Kind = keyof typeof KINDS;
/** 칸 안에서도 이 순서로 놓는다 */
export const KIND_NAMES = Object.entries(KINDS) as [Kind, string][];

const COUNTRY = { KR: "한국", US: "미국" } as const;

export type Entry = {
  kind: Kind;
  /** 좁은 칸에 적을 짧은 이름 */
  short: string;
  name: string;
  /** 지표의 발표 시각 */
  at?: string;
  /** 종목의 일정이면 코드와 무슨 일정인지 */
  code?: string;
  note?: string;
};
/** 날짜(yyyy-mm-dd) → 그날의 일정 */
export type Entries = ReadonlyMap<string, readonly Entry[]>;

/** 지표는 한국 날짜에, 휴장일, 실적, 배당락일은 현지 날짜에 둔다(ADR 0057) */
export function calendarEntries(
  { releases, holidays }: Pick<EconomicCalendar, "releases" | "holidays">,
  earnings: readonly Upcoming[],
  dividends: readonly ExDividend[],
): Entries {
  const dated: [string, Entry][] = [
    ...holidays.map(({ day, country, name, early_close }): [string, Entry] => {
      const short = `${COUNTRY[country]} ${early_close ? "조기 마감" : "휴장"}`;
      return [day, { kind: "holiday", short, name: `${short}: ${name}` }];
    }),
    ...releases.map(({ name, at }): [string, Entry] => [
      koreaDay(new Date(at)),
      { kind: "release", short: name.split("(")[0]!, name, at },
    ]),
    ...earnings.map(({ code, name, next }): [string, Entry] => [
      next.date,
      {
        kind: "earnings",
        short: name,
        name,
        code,
        note: `실적 발표${next.estimated ? " 예상" : ""}`,
      },
    ]),
    ...dividends.map(({ code, name, date }): [string, Entry] => [
      date,
      { kind: "dividend", short: name, name, code, note: "배당락일" },
    ]),
  ];
  const entries = new Map<string, Entry[]>();
  for (const [day, entry] of dated) entries.set(day, [...(entries.get(day) ?? []), entry]);
  return entries;
}

/** 달(yyyy-mm)을 옮긴다 */
export function addMonths(month: string, count: number): string {
  const date = new Date(`${month}-01`); // 날짜만 적으면 UTC 자정이다
  date.setUTCMonth(date.getUTCMonth() + count);
  return date.toISOString().slice(0, 7);
}

/** 일요일부터 시작하는 주. 그달이 아닌 칸은 null */
export function monthWeeks(month: string): (string | null)[][] {
  const blanks = new Date(`${month}-01`).getUTCDay();
  const length = new Date(Date.parse(`${addMonths(month, 1)}-01`) - 86_400_000).getUTCDate();
  return Array.from({ length: Math.ceil((blanks + length) / 7) }, (_, week) =>
    Array.from({ length: 7 }, (_, weekday) => {
      const day = week * 7 + weekday - blanks + 1;
      return day < 1 || day > length ? null : `${month}-${String(day).padStart(2, "0")}`;
    }),
  );
}
