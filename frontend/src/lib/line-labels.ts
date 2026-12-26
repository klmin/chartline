import { LINE_SETS, type PriceLine } from "./price-lines";

/** 가격축 이름표 하나의 높이(픽셀). 이보다 가까우면 라이브러리가 이름표를 밀어내 선과 어긋난다 */
export const LABEL_HEIGHT = 17;

const TRADE_FORMULAS = new Set(LINE_SETS.filter((s) => s.group === "trade").map((s) => s.formula));

/**
 * 겹치지 않게 이름표를 붙일 선. 매매 방식의 선이 먼저이고, 그다음은 마지막 종가에 가까운 순이다.
 * 마지막 종가의 이름표 자리는 늘 비워 둔다. toY 가 null 이면(아직 그리기 전) 모두 붙인다.
 */
export function labeledLines(
  lines: readonly PriceLine[],
  close: number,
  toY: (price: number) => number | null,
): ReadonlySet<PriceLine> {
  const closeY = toY(close);
  if (closeY === null) return new Set(lines);
  const taken = [closeY];
  const zoneLast = (line: PriceLine) => (TRADE_FORMULAS.has(line.formula.name) ? 0 : 1);
  const distance = (line: PriceLine) => Math.abs(line.price - close);
  return new Set(
    lines
      .toSorted((a, b) => zoneLast(a) - zoneLast(b) || distance(a) - distance(b))
      .filter((line) => {
        const y = toY(line.price);
        const free = y !== null && taken.every((t) => Math.abs(t - y) >= LABEL_HEIGHT);
        if (free) taken.push(y);
        return free;
      }),
  );
}
