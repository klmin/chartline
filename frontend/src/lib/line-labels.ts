import { LINE_SETS, type PriceLine } from "./price-lines";

/** 가격축 이름표 하나의 높이(픽셀). 이보다 가까우면 라이브러리가 이름표를 밀어내 선과 어긋난다 */
export const LABEL_HEIGHT = 17;
const HALF = Math.floor(LABEL_HEIGHT / 2);

const TRADE_FORMULAS = new Set(LINE_SETS.filter((s) => s.group === "trade").map((s) => s.formula));

/** 라이브러리가 이름표를 그리는 높이. 창 끝에 걸치면 안쪽으로 당기고, 완전히 밖이면 보이지 않는다(null) */
function labelY(y: number | null, height: number) {
  if (y === null || y <= -HALF || y >= height + HALF) return null;
  return Math.min(Math.max(y, HALF), height - HALF);
}

/**
 * 높이가 height 인 창에서 겹치지 않게 이름표를 붙일 선. 매매 방식의 선이 먼저이고, 그다음은 종가에 가까운 순이다.
 * close 는 화면에 보이는 마지막 봉의 종가다. 라이브러리가 종가 이름표를 붙이는 곳이라 그 자리는 비워 둔다.
 */
export function labeledLines(
  lines: readonly PriceLine[],
  close: number,
  toY: (price: number) => number | null,
  height: number,
): ReadonlySet<PriceLine> {
  const place = (price: number) => labelY(toY(price), height);
  const taken = [place(close)].filter((y) => y !== null);
  const rank = (line: PriceLine) => (TRADE_FORMULAS.has(line.formula.name) ? 0 : 1);
  const distance = (line: PriceLine) => Math.abs(line.price - close);
  return new Set(
    lines
      .toSorted((a, b) => rank(a) - rank(b) || distance(a) - distance(b))
      .filter((line) => {
        const y = place(line.price);
        const free = y !== null && taken.every((t) => Math.abs(t - y) >= LABEL_HEIGHT);
        if (free) taken.push(y);
        return free;
      }),
  );
}
