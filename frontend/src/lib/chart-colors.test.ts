import { expect, it } from "vitest";

import { CHART_COLORS } from "./chart-colors";
import { LINE_KINDS } from "./price-lines";

/** lightweight-charts 는 이름표 바탕의 이 값이 160 을 넘어야 검은 글자를 쓴다 */
function gray(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [
    number,
    number,
    number,
  ];
  return 0.199 * r + 0.687 * g + 0.114 * b;
}

it("어두운 화면의 이름표는 바탕이 밝아 검은 글자가 나온다", () => {
  const { up, down, lines, band, volumeAverage, rsi, fast, slow } = CHART_COLORS.dark;
  const labels = [up, down, ...lines, band, volumeAverage, rsi, fast, slow];
  const kinds = Object.values(LINE_KINDS).map(({ color }) => color.dark);
  expect([...labels, ...kinds].filter((color) => gray(color) <= 160)).toEqual([]);
});
