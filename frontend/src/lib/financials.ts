import type { Financials } from "@/lib/api/feeds";

type Period = Financials["years"][number];

const SPANS: Record<Period["kind"], string> = {
  q1: "1분기",
  half: "상반기",
  q3: "3분기까지",
  year: "",
};

/** "2025년", "2026년 3분기까지" */
export const periodText = ({ year, kind }: Period) => `${year}년 ${SPANS[kind]}`.trim();

/** "+12%". 1,000% 를 넘으면 몇 배인지로 적는다 */
export function growthText(growth: number): string {
  if (growth >= 10) return `${Math.round(growth + 1).toLocaleString("ko-KR")}배`;
  const percent = Math.round(growth * 100) || 0; // -0 을 0 으로
  return `${percent > 0 ? "+" : ""}${percent.toLocaleString("ko-KR")}%`;
}

const times = (value: number | null) => (value === null ? undefined : `${value.toFixed(1)}배`);
const percent = (value: number | null) =>
  value === null ? undefined : `${(value * 100).toFixed(1)}%`;

/** 모르는 값은 뺀다. 적자의 PER 은 없다고 알린다 */
export function ratioItems({ per, pbr, roe, debt_ratio, trailing }: Financials) {
  const loss = pbr !== null && trailing !== null && trailing.net !== null && trailing.net <= 0;
  return [
    { name: "PER", value: times(per) ?? (loss ? "적자" : undefined) },
    { name: "PBR", value: times(pbr) },
    { name: "ROE", value: percent(roe) },
    { name: "부채비율", value: percent(debt_ratio) },
  ].filter((item): item is { name: string; value: string } => item.value !== undefined);
}
