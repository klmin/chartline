import type { Earnings } from "@/lib/api/earnings";

/**
 * 봉의 날짜 → 그 봉에 든 실적 발표일. 봉의 날짜는 묶은 날 중 마지막 거래일이라, 발표일 이후의 첫 봉이 그 봉이다.
 * 쉬는 날에 발표했으면 가격이 처음 움직일 수 있는 다음 봉에 둔다. 봉이 아직 없는 날과 첫 봉 앞의 발표는 뺀다
 */
export function earningsByBar(
  bars: readonly { t: string }[],
  days: readonly string[],
): ReadonlyMap<string, string> {
  const first = bars[0]?.t;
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

/** "다음 실적 발표 2027-01-28(예상)" */
export function nextEarningsText({ next }: Earnings): string | undefined {
  return next ? `다음 실적 발표 ${next.date}${next.estimated ? "(예상)" : ""}` : undefined;
}
