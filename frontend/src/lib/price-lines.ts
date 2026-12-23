import type { Chart } from "@/lib/api/chart";
import type { Formula } from "@/lib/api/formulas";

export type PriceLine = Chart["lines"][number];
export type LineKind = PriceLine["kind"];
export type FormulaRef = PriceLine["formula"];

/** 색은 phase4-support-resistance.md·phase5-split-buy.md "화면" */
export const LINE_KINDS: Record<LineKind, { label: string; color: string }> = {
  support: { label: "지지", color: "#2f9e44" },
  resistance: { label: "저항", color: "#e03131" },
  buy: { label: "매수", color: "#1c7ed6" },
  stop: { label: "손절", color: "#868e96" },
};

/** 켜면 서버 기본 파라미터로 받는다. 파라미터 편집은 다음 계산식부터(같은 문서) */
export const SR_QUERY: Readonly<Record<string, string>> = { sr: "true" };
export const SR_FORMULA = "support_resistance";
/** 선을 그리지 않을 때 넘긴다(같은 참조라 차트를 다시 만들지 않는다) */
export const NO_LINES: readonly PriceLine[] = [];

/** 선이 없어 응답에 근거가 없을 때, 계산식 목록의 기본값으로 근거를 만든다 */
export function defaultRef(formula: Formula): FormulaRef {
  return {
    name: formula.name,
    version: formula.version,
    params: Object.fromEntries(formula.params.map((p) => [p.name, p.default])),
  };
}

/** 수평선도 가격축 범위에 넣는다 — 짧은 기간을 볼 때 먼 선이 화면 밖으로 빠지지 않게 */
export function priceRangeWith(
  range: { minValue: number; maxValue: number },
  lines: readonly PriceLine[],
): { minValue: number; maxValue: number } {
  return lines.reduce(
    (r, l) => ({
      minValue: Math.min(r.minValue, l.price),
      maxValue: Math.max(r.maxValue, l.price),
    }),
    range,
  );
}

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
