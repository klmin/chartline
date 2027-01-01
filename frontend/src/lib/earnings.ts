import type { Earnings, EarningsSchedule } from "@/lib/api/earnings";
import type { BarInterval } from "@/lib/chart-data";
import type { Watchlist } from "@/lib/watchlist";

/** 그 날이 든 봉의 첫 날짜. 서버(services/chart/bars.py)와 같다. 주는 월요일부터다 */
function periodStart(day: string, interval: BarInterval): string {
  if (interval === "1d") return day;
  if (interval === "1mo") return `${day.slice(0, 7)}-01`;
  if (interval === "1y") return `${day.slice(0, 4)}-01-01`;
  const date = new Date(day); // 날짜만 적으면 UTC 자정이다
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7));
  return date.toISOString().slice(0, 10);
}

/**
 * 봉의 날짜 → 그 봉에 든 실적 발표일. 봉의 날짜는 묶은 날 중 마지막 거래일이라, 발표일 이후의 첫 봉이 그 봉이다.
 * 쉬는 날에 발표했으면 가격이 처음 움직일 수 있는 다음 봉에 둔다. 봉이 아직 없는 날과 첫 봉의 기간보다 앞선 발표는 뺀다
 */
export function earningsByBar(
  bars: readonly { t: string }[],
  days: readonly string[],
  interval: BarInterval,
): ReadonlyMap<string, string> {
  const first = bars[0] && periodStart(bars[0].t, interval);
  const found = new Map<string, string>();
  let at = 0; // 둘 다 날짜순이라 이어서 찾는다
  for (const day of days) {
    if (first === undefined || day < first) continue;
    while (at < bars.length && bars[at]!.t < day) at += 1;
    const bar = bars[at];
    if (!bar) break;
    const before = found.get(bar.t);
    found.set(bar.t, before ? `${before}, ${day}` : day);
  }
  return found;
}

export type Upcoming = { code: string; name: string; next: NonNullable<Earnings["next"]> };

/** 관심종목의 다음 발표일을 가까운 순으로. 같은 날이면 관심종목 순서다 */
export function upcomingEarnings(items: Watchlist, schedule: EarningsSchedule): Upcoming[] {
  const nexts = new Map(schedule.items.map(({ code, next }) => [code, next]));
  return items
    .flatMap(({ code, name }) => {
      const next = nexts.get(code);
      return next ? [{ code, name, next }] : [];
    })
    .toSorted((a, b) => a.next.date.localeCompare(b.next.date));
}

export type ExDividend = { code: string; name: string; date: string };

/** 제공처가 아는 마지막 배당락일(ADR 0058). 지난 날일 수도 있다 */
export function exDividends(items: Watchlist, schedule: EarningsSchedule): ExDividend[] {
  const dates = new Map(schedule.items.map(({ code, ex_dividend }) => [code, ex_dividend]));
  return items.flatMap(({ code, name }) => {
    const date = dates.get(code); // 배포하는 동안 옛 서버가 답하면 없다
    return date ? [{ code, name, date }] : [];
  });
}

const DAY = new Intl.DateTimeFormat("ko-KR", {
  month: "long",
  day: "numeric",
  weekday: "short",
  timeZone: "UTC", // 날짜만 적으면 UTC 자정이다
});

/** "1월 28일 (목)" */
export const dayText = (date: string) => DAY.format(new Date(date));

const KOREA_DAY = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" });

/** 한국 날짜(yyyy-mm-dd) */
export const koreaDay = (at: Date) => KOREA_DAY.format(at);

/** 한국 날짜로 며칠 뒤인지. today 는 yyyy-mm-dd */
export const koreaDaysLeft = (at: string, today: string) =>
  (Date.parse(koreaDay(new Date(at))) - Date.parse(today)) / 86_400_000;

/** "오늘", "내일", "30일 뒤" */
export const daysLeftText = (days: number) =>
  days <= 0 ? "오늘" : days === 1 ? "내일" : `${days}일 뒤`;
