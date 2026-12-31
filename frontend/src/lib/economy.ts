import type { Indicator, Reading } from "@/lib/api/economy";

/** "2026년 11월", "2026년 3분기" */
export function periodText(start: string, period: Indicator["period"]) {
  const month = Number(start.slice(5, 7));
  return `${start.slice(0, 4)}년 ${period === "month" ? `${month}월` : `${Math.ceil(month / 3)}분기`}`;
}

/** "3.7%", "-0.6만 명", "+14.4만 명". 모르면 "–" */
export function valueText(value: Reading["value"] | undefined, unit: Indicator["unit"]) {
  if (value === null || value === undefined) return "–";
  if (unit === "percent") return `${value.toFixed(1)}%`;
  // 천 명 단위로 온다. 우리말은 만 단위로 읽는다
  const people = (value / 10).toLocaleString("ko-KR", { maximumFractionDigits: 1 });
  return `${value > 0 ? "+" : ""}${people}만 명`;
}

export const rangeText = (low: number, high: number) => `${low.toFixed(2)}~${high.toFixed(2)}%`;
