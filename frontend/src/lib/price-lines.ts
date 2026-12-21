import type { Chart } from "@/lib/api/chart";

export type PriceLine = Chart["lines"][number];
export type LineKind = PriceLine["kind"];
export type FormulaRef = PriceLine["formula"];

/** 지지는 초록, 저항은 빨강 점선(phase4-support-resistance.md "화면") */
export const LINE_KINDS: Record<LineKind, { label: string; color: string }> = {
  support: { label: "지지", color: "#2f9e44" },
  resistance: { label: "저항", color: "#e03131" },
};

/** 켜면 서버 기본 파라미터로 받는다. 파라미터 편집은 다음 계산식부터(같은 문서) */
export const SR_QUERY: Readonly<Record<string, string>> = { sr: "true" };

/** 차트 축 라벨 옆 제목: "지지 3회" */
export function lineTitle(line: PriceLine): string {
  return `${LINE_KINDS[line.kind].label} ${line.touches}회`;
}

/** 위(높은 가격)부터 — 차트에서 보는 순서와 같다 */
export function byPriceDesc(lines: readonly PriceLine[]): PriceLine[] {
  return [...lines].sort((a, b) => b.price - a.price);
}

/** 계산 근거: "support_resistance v1 · left 5 · right 5 · …"(서버가 준 순서) */
export function formulaText({ name, version, params }: FormulaRef): string {
  return [`${name} v${version}`, ...Object.entries(params).map(([k, v]) => `${k} ${v}`)].join(
    " · ",
  );
}

export function formatPrice(price: number, precision: number): string {
  return price.toLocaleString("ko-KR", {
    minimumFractionDigits: precision,
    maximumFractionDigits: precision,
  });
}
