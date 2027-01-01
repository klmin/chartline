import type { UTCTimestamp } from "lightweight-charts";

import type { MinuteBar } from "@/lib/api/minutes";

/** 차트는 시각을 UTC 로만 그린다. 시차를 떼어 거래소의 시계를 UTC 인 것처럼 준다 */
export const wallClock = ({ t }: Pick<MinuteBar, "t">) =>
  (Date.parse(`${t.slice(0, 19)}Z`) / 1000) as UTCTimestamp;

/** 차트는 시각이 늘어나기만 해야 그린다. 서머타임이 끝나 거래소의 시계가 되돌아간 봉은 뺀다 */
export function ascending(bars: readonly MinuteBar[]): MinuteBar[] {
  let last = -Infinity;
  return bars.filter((bar) => {
    const at = wallClock(bar);
    if (at <= last) return false;
    last = at;
    return true;
  });
}

/** 2026-12-31T09:30:00-05:00 → 12. 31. 09:30 */
export const clockText = (t: string) =>
  `${Number(t.slice(5, 7))}. ${Number(t.slice(8, 10))}. ${t.slice(11, 16)}`;

/** 고른 봉의 값을 한 줄로 */
export function barText(bar: MinuteBar, price: (value: number) => string): string {
  const volume = bar.v == null ? "" : ` · 거래량 ${Math.round(bar.v).toLocaleString()}`;
  return `${clockText(bar.t)} · 시가 ${price(bar.o)} · 고가 ${price(bar.h)} · 저가 ${price(bar.l)} · 종가 ${price(bar.c)}${volume}`;
}
